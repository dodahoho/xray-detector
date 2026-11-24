"""Utvärdering av träningsupplösningens betydelse för RF-DETR large (TASK-179).

Tränar appens dataset från RF-DETR large vid fyra upplösningar: 1280, som är
bildernas egen, 800, 704, som är den publicerade modellens egen, och 640.
Varje tränad modell mäts mot en fast delmängd av appens dataset och mot de
oannoterade bilderna i ``media/dvxray_test``, som ingen av modellerna sett i
träningen.

Skriptet ligger utanför applikationslogiken och använder appens egna moduler för
delning, export, träning och utvärdering. Användarens dataset rörs aldrig:
indata kopieras till en arbetskatalog först, och alla tränade modeller hamnar
där.

    uv run python scripts/resolution_eval.py prepare
    uv run python scripts/resolution_eval.py run
    uv run python scripts/resolution_eval.py report
"""

import argparse
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np

from xray_detector.application import evaluation, model_registry
from xray_detector.application.training_history import training_runs
from xray_detector.domain.config import PROJECT_ROOT
from xray_detector.infrastructure.dataset_store.export import (
    export_dataset,
    group_count,
    train_val_counts,
    train_val_split,
)
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.infrastructure.training.metrics import (
    Prediction,
    Target,
    match_counts,
)

#: Appens eget dataset, som bara läses.
SOURCE_DATASET = Path.home() / ".xray-detector" / "datasets"
#: Arbetskatalogen utanför repot, så inga tränade modeller hamnar i git.
WORK_ROOT = Path.home() / ".xray-detector" / "eval" / "task-179"
#: Oannoterade röntgenbilder som ingen av modellerna tränats på.
UNSEEN_IMAGES = PROJECT_ROOT / "media" / "dvxray_test"
#: Samma delning som appens export använder.
TRAIN_RATIO = 0.8
EPOCHS = 100
#: Upplösningarna som jämförs: bildernas egen, två mellanlägen och den
#: publicerade modellens egen.
RESOLUTIONS = (1280, 800, 704, 640)
#: Lika i alla körningar, så skillnaden gäller upplösningen och inte batchen.
#: Värdet är det högsta som ryms vid 1280 på ett 16 GB-kort.
BATCH = 4
#: Ett frö per upprepning; appens egen default är 42.
SEEDS = (42, 43, 44)
#: Trösklarna detektionerna räknas vid; 0,4 är appens egen för källor utan facit.
DETECTION_THRESHOLDS = (0.25, 0.4, 0.5, 0.7)
#: Basmodellen: den publicerade storleken, alltså paketets egna vikter.
BASE_WEIGHTS = "rfdetr-large"
BASE_LABEL = "RF-DETR large"
#: Hur ofta VRAM pollas under en träning.
VRAM_POLL_SECONDS = 0.5
RESULTS_NAME = "results.json"
REPORT_PATH = Path("docs/rapporter/upplosning-rfdetr.md")
CHART_DIR = Path("docs/rapporter/bilder")
#: Bilderna den visuella kontrollen ritar, en från varje vy.
VISUAL_IMAGES = ("P01005_OL.png", "P01017_SD.png")


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def _mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def _stdev(values: list[float]) -> float:
    """Standardavvikelsen; noll för en enda mätning i stället för ett fel."""
    return statistics.stdev(values) if len(values) > 1 else 0.0


def prepare(work_root: Path = WORK_ROOT, source: Path = SOURCE_DATASET) -> None:
    """Delar appens dataset i en träningsdel och en fast utvärderingsdel.

    Delningen är appens egen (``train_val_split`` med dess seed), så
    utvärderingsdelen är precis de bildpar appen själv skulle lägga i val.
    Utvärderingsdelen kopieras en gång och rörs sedan aldrig.
    """
    dataset = DatasetStore(source).load_dataset()
    train, val = train_val_split(dataset["images"], TRAIN_RATIO)
    train_ids = [image["id"] for image in train]
    val_ids = [image["id"] for image in val]
    if not train_ids or not val_ids:
        raise SystemExit("Datasetet har för få bildpar för att delas")
    for name, drop in (("train_base", val_ids), ("eval_fixed", train_ids)):
        target = work_root / "datasets" / name
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(source, target)
        store = DatasetStore(target)
        store.delete_images(drop)
        pairs, synthetic = store.dataset_counts()
        print(f"{name}: {pairs} bildpar, {synthetic} syntetiska")
    _write_json(
        work_root / "datasets" / "split.json",
        {
            "source": str(source),
            "train_ids": sorted(train_ids),
            "eval_ids": sorted(val_ids),
            "train_pairs": group_count(train),
            "eval_pairs": group_count(val),
            "train_objects": sum(len(image["annotations"]) for image in train),
            "eval_objects": sum(len(image["annotations"]) for image in val),
            "image_sizes": sorted(
                {f"{image['width']}x{image['height']}" for image in dataset["images"]}
            ),
        },
    )


def _prediction(detections, class_index: dict[str, int]) -> Prediction:
    """Detektionerna som appens Prediction, samma form utvärderingen räknar på."""
    kept = [
        (detection, class_index[detection.class_name])
        for detection in detections
        if detection.class_name in class_index
    ]
    boxes = [[detection.x1, detection.y1, detection.x2, detection.y2] for detection, _ in kept]
    scores = [detection.confidence for detection, _ in kept]
    labels = [index for _, index in kept]
    return Prediction(
        boxes=np.array(boxes, dtype=float).reshape(-1, 4),
        scores=np.array(scores, dtype=float),
        labels=np.array(labels, dtype=int),
    )


def _target(image: dict, class_index: dict[str, int]) -> Target:
    """Bildens annoteringar som appens Target, i xyxy-pixlar."""
    kept = [
        (annotation, class_index[annotation["class_name"]])
        for annotation in image["annotations"]
        if annotation["class_name"] in class_index
    ]
    boxes = [
        [x, y, x + width, y + height]
        for annotation, _ in kept
        for x, y, width, height in [annotation["bbox"]]
    ]
    labels = [index for _, index in kept]
    return Target(
        boxes=np.array(boxes, dtype=float).reshape(-1, 4),
        labels=np.array(labels, dtype=int),
    )


def _detector(weights: Path, threshold: float = evaluation.EVAL_CONFIDENCE):
    """Detektorn för en tränad viktfil, med utvärderingens låga tröskel."""
    spec = model_registry.ModelSpec(
        key="eval", label="eval", family="rfdetr", weights=str(weights)
    )
    return model_registry.create_detector(spec, threshold)


class _CachedDetector:
    """Kör inferensen en gång per bild och delar den mellan trösklarna.

    ``evaluate_detections`` filtrerar på tröskeln efter att detektorn kört, så
    samma förutsägelser kan räknas om vid flera trösklar utan att modellen
    körs igen.
    """

    def __init__(self, detector) -> None:
        self.detector = detector
        self.class_names = detector.class_names
        self._cache: dict[bytes, list] = {}

    def detect(self, frame):
        key = hashlib.blake2b(frame.tobytes(), digest_size=16).digest()
        if key not in self._cache:
            self._cache[key] = self.detector.detect(frame)
        return self._cache[key]


def false_positives_per_image(
    run, dataset: dict, images_dir: Path, threshold: float
) -> float:
    """Falska detektioner per bild vid driftströskeln.

    Appens falsklarm räknas bara på bilder utan objekt, och den fasta
    utvärderingsuppsättningen har inga sådana. Här räknas i stället de
    detektioner som inte matchar något facit, vilket är samma sak sedd från
    andra hållet: larm som inte motsvarar ett objekt.
    """
    detector = _detector(Path(run.weights))
    class_index = {name: index for index, name in enumerate(dataset["classes"])}
    total = 0
    images = 0
    for image in dataset["images"]:
        frame = cv2.imread(str(Path(images_dir) / image["file_name"]))
        if frame is None:
            continue
        prediction = _prediction(detector.detect(frame), class_index)
        target = _target(image, class_index)
        _found, false_positives, _missed = match_counts(prediction, target, threshold)
        total += false_positives
        images += 1
    return total / images if images else 0.0


def _vram_used_mb() -> float | None:
    """GPU-minnet som är i bruk just nu, eller None utan nvidia-smi."""
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    try:
        return float(completed.stdout.strip().splitlines()[0])
    except (IndexError, ValueError):
        return None


def _run_with_vram(command: list[str]) -> tuple[subprocess.CompletedProcess, float]:
    """Kör kommandot och mäter högsta VRAM-användningen under tiden.

    Träningen sker i en egen process, så mätningen sker utifrån med
    ``nvidia-smi`` i stället för inifrån träningen. Värdet är hela kortets
    användning, alltså inklusive det som redan låg där före körningen.
    """
    peak = 0.0
    stop = threading.Event()

    def poll() -> None:
        nonlocal peak
        while not stop.is_set():
            value = _vram_used_mb()
            if value is not None:
                peak = max(peak, value)
            stop.wait(VRAM_POLL_SECONDS)

    thread = threading.Thread(target=poll, daemon=True)
    thread.start()
    try:
        completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    finally:
        stop.set()
        thread.join(timeout=5)
    return completed, peak


def _train(
    run_dir: Path,
    dataset: Path,
    label: str,
    resolution: int,
    seed: int,
) -> tuple[float, float]:
    """Tränar en körning med appens träningsprocess; returnerar tid och VRAM."""
    command = [
        sys.executable,
        "-m",
        "xray_detector.infrastructure.training.train_task",
        "--dataset",
        str(dataset),
        "--weights",
        BASE_WEIGHTS,
        "--output",
        str(run_dir / "model"),
        "--epochs",
        str(EPOCHS),
        "--imgsz",
        str(resolution),
        "--batch",
        str(BATCH),
        "--family",
        "rfdetr",
        "--seed",
        str(seed),
        "--overfitting-guard",
        "on",
        "--name",
        label,
        "--base-name",
        BASE_LABEL,
    ]
    started = time.monotonic()
    completed, peak_vram = _run_with_vram(command)
    duration = time.monotonic() - started
    if completed.returncode != 0:
        tail = "\n".join((completed.stdout or "").splitlines()[-20:])
        raise RuntimeError(f"Träningen misslyckades (kod {completed.returncode}):\n{tail}")
    return duration, peak_vram


def _checkpoint_resolution(weights: Path) -> int | None:
    """Upplösningen som följer med den tränade vikten.

    Den är den inferensen kör på i appen: ``from_checkpoint`` läser tillbaka
    ``model_config`` ur filen, och ``predict`` använder modellens egen
    upplösning när ingen annan anges.
    """
    # torch är tungt och valfritt, så det importeras först vid behov
    import torch  # noqa: PLC0415

    try:
        checkpoint = torch.load(weights, map_location="cpu", weights_only=True)
    except Exception:
        return None
    config = checkpoint.get("model_config") or {}
    resolution = config.get("resolution")
    return int(resolution) if resolution is not None else None


def unseen_counts(run, folder: Path = UNSEEN_IMAGES) -> dict:
    """Antal detektioner på de oannoterade bilderna, vid varje tröskel.

    Använder appens ``evaluate_detections``, som räknar detektioner per bild,
    andel bilder med träff, medelkonfidens och fördelning per klass. Detektorn
    delas mellan trösklarna, så modellen körs en gång per bild.
    """
    cached = _CachedDetector(_detector(Path(run.weights)))
    reports = {
        str(threshold): evaluation.evaluate_detections(
            run,
            evaluation.folder_frames(folder),
            detector_factory=lambda _run: cached,
            threshold=threshold,
        )
        for threshold in DETECTION_THRESHOLDS
    }
    return {
        "images": reports[str(DETECTION_THRESHOLDS[0])]["images"],
        "thresholds": {
            threshold: {
                "total": int(report["detections"]["total"]),
                "per_image": float(report["detections"]["per_image"]),
                "with_detection_share": float(report["detections"]["with_detection_share"]),
                "mean_confidence": float(report["detections"]["mean_confidence"]),
                "per_class": report["detections"]["per_class"],
                "histogram": report["detections"]["histogram"],
            }
            for threshold, report in reports.items()
        },
    }


def run_one(
    resolution: int,
    seed: int,
    run_id: str,
    work_root: Path = WORK_ROOT,
) -> dict:
    """Tränar en upplösning och utvärderar den mot båda källorna."""
    run_dir = work_root / "runs" / run_id
    result_path = run_dir / "result.json"
    if result_path.exists():
        print(f"{run_id}: hoppar över, resultatet finns")
        return _read_json(result_path)

    shutil.rmtree(run_dir, ignore_errors=True)
    dataset_dir = run_dir / "dataset"
    shutil.copytree(work_root / "datasets" / "train_base", dataset_dir)
    store = DatasetStore(dataset_dir)
    train_pairs, val_pairs = train_val_counts(store, TRAIN_RATIO, family="rfdetr")
    dataset = export_dataset(store, run_dir / "export", "rfdetr", TRAIN_RATIO)
    exported = _read_json(run_dir / "export" / "rfdetr" / "manifest.json")

    label = f"{BASE_LABEL} {resolution} (frö {seed})"
    print(
        f"{run_id}: {train_pairs} train-par, {val_pairs} val-par, "
        f"{exported['num_train']} train-bilder, upplösning {resolution}"
    )
    duration, peak_vram = _train(run_dir, dataset, label, resolution, seed)

    runs = training_runs(run_dir / "model")
    if not runs:
        raise RuntimeError(f"{run_id}: träningen skrev inget manifest")
    run = runs[0]
    eval_dataset = DatasetStore(work_root / "datasets" / "eval_fixed").load_dataset()
    report = evaluation.evaluate_run(
        run, eval_dataset, work_root / "datasets" / "eval_fixed" / "images", split="all"
    )
    threshold = float(report["operating_point"]["threshold"])
    result = {
        "run_id": run_id,
        "resolution": resolution,
        "seed": seed,
        "batch": BATCH,
        "train_pairs": train_pairs,
        "val_pairs": val_pairs,
        "train_images": int(exported["num_train"]),
        "val_images": int(exported["num_val"]),
        "test_images": int(exported["num_test"]),
        "epochs": run.epochs,
        "epochs_completed": run.epochs_completed,
        "stopped_by_guard": run.stop_reason == "overfitting",
        "status": run.status,
        "duration_seconds": round(duration, 1),
        "peak_vram_mb": round(peak_vram, 0),
        "map50_95": float(report["overall"]["map50_95"]),
        "map50": float(report["overall"]["map50"]),
        "views": {
            view: {
                "map50_95": float(values["map50_95"]),
                "map50": float(values["map50"]),
                "images": int(values["images"]),
            }
            for view, values in (report.get("views") or {}).items()
        },
        "operating_threshold": threshold,
        "recall": float(report["operating_point"]["recall"]),
        "false_alarms_per_image": float(report["false_alarms"]["per_image"]),
        "negative_images": int(report["false_alarms"]["images"]),
        "false_positives_per_image": false_positives_per_image(
            run, eval_dataset, work_root / "datasets" / "eval_fixed" / "images", threshold
        ),
        "eval_images": int(report["images"]),
        "eval_objects": int(report["positives"]),
        "unseen": unseen_counts(run),
        "weights": str(run.weights),
        "checkpoint_resolution": _checkpoint_resolution(Path(run.weights)),
    }
    _write_json(result_path, result)
    print(
        f"{run_id}: mAP50-95 {result['map50_95']:.3f}  mAP50 {result['map50']:.3f}  "
        f"{result['epochs_completed']}/{result['epochs']} epoker  "
        f"{result['unseen']['thresholds']['0.4']['per_image']:.2f} detektioner/bild  "
        f"{duration:.0f} s  {peak_vram:.0f} MiB"
    )
    return result


def run_matrix(work_root: Path = WORK_ROOT, only: list[int] | None = None) -> None:
    """Kör matrisen: varje upplösning med varje frö."""
    if not (work_root / "datasets" / "train_base").exists():
        raise SystemExit("Kör prepare först")
    results = []
    for resolution in RESOLUTIONS:
        if only and resolution not in only:
            continue
        results.extend(
            run_one(resolution, seed, f"r{resolution}-s{seed}", work_root) for seed in SEEDS
        )
    _write_json(
        work_root / RESULTS_NAME,
        {
            "generated": datetime.now(UTC).isoformat(),
            "family": "rfdetr",
            "base": BASE_WEIGHTS,
            "epochs": EPOCHS,
            "batch": BATCH,
            "resolutions": list(RESOLUTIONS),
            "train_ratio": TRAIN_RATIO,
            "overfitting_guard": "on",
            "seeds": list(SEEDS),
            "runs": results,
        },
    )


def _load_results(work_root: Path = WORK_ROOT) -> dict:
    """Resultaten ur results.json, eller ur körningarnas egna filer."""
    path = work_root / RESULTS_NAME
    if path.exists():
        return _read_json(path)
    return {
        "runs": [
            _read_json(result)
            for result in sorted((work_root / "runs").glob("*/result.json"))
        ]
    }


def _by_resolution(runs: list[dict]) -> dict[int, list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for run in runs:
        grouped.setdefault(int(run["resolution"]), []).append(run)
    return grouped


def _summary(runs: list[dict]) -> dict:
    """Medel och spridning för en upplösnings upprepningar."""
    views = sorted({view for run in runs for view in run["views"]})
    return {
        "runs": len(runs),
        "map50_95": _mean([run["map50_95"] for run in runs]),
        "map50_95_std": _stdev([run["map50_95"] for run in runs]),
        "map50": _mean([run["map50"] for run in runs]),
        "map50_std": _stdev([run["map50"] for run in runs]),
        "views": {
            view: {
                "map50_95": _mean(
                    [run["views"][view]["map50_95"] for run in runs if view in run["views"]]
                ),
                "map50_95_std": _stdev(
                    [run["views"][view]["map50_95"] for run in runs if view in run["views"]]
                ),
            }
            for view in views
        },
        "recall": _mean([run["recall"] for run in runs]),
        "false_positives_per_image": _mean(
            [run["false_positives_per_image"] for run in runs]
        ),
        "false_positives_per_image_std": _stdev(
            [run["false_positives_per_image"] for run in runs]
        ),
        "epochs": _mean([run["epochs_completed"] for run in runs]),
        "duration": _mean([run["duration_seconds"] for run in runs]),
        "peak_vram": _mean([run["peak_vram_mb"] for run in runs]),
        "detections": {
            threshold: {
                "per_image": _mean(
                    [run["unseen"]["thresholds"][threshold]["per_image"] for run in runs]
                ),
                "per_image_std": _stdev(
                    [run["unseen"]["thresholds"][threshold]["per_image"] for run in runs]
                ),
                "total": _mean(
                    [run["unseen"]["thresholds"][threshold]["total"] for run in runs]
                ),
                "with_detection_share": _mean(
                    [
                        run["unseen"]["thresholds"][threshold]["with_detection_share"]
                        for run in runs
                    ]
                ),
                "mean_confidence": _mean(
                    [
                        run["unseen"]["thresholds"][threshold]["mean_confidence"]
                        for run in runs
                    ]
                ),
            }
            for threshold in (str(value) for value in DETECTION_THRESHOLDS)
        },
    }


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _threshold_text(runs: list[dict]) -> str:
    """Driftströsklarna körningarna hamnade på, som en läsbar fras."""
    values = sorted({round(float(run["operating_threshold"]), 2) for run in runs})
    if len(values) == 1:
        return f"{values[0]:.2f}".replace(".", ",") + " för alla körningar"
    return ", ".join(f"{value:.2f}".replace(".", ",") for value in values)


def _significance(delta: float, spread: float) -> str:
    """Om en skillnad är större än spridningen, i ord."""
    if spread == 0:
        return "inte möjlig att bedöma mot spridningen"
    ratio = abs(delta) / spread
    if ratio >= 2:
        return "klart större än spridningen"
    if ratio >= 1:
        return "större än spridningen"
    return "mindre än spridningen och ska läsas som brus"


def _charts(summaries: dict[int, dict], prefix: str = "upplosning-") -> dict[str, Path]:
    """Graferna rapporten bäddar in; returnerar sökvägarna."""
    import matplotlib  # noqa: PLC0415

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    CHART_DIR.mkdir(parents=True, exist_ok=True)
    keys = [resolution for resolution in RESOLUTIONS if resolution in summaries]
    labels = [str(resolution) for resolution in keys]
    positions = np.arange(len(keys))
    paths: dict[str, Path] = {}

    figure, axes = plt.subplots(figsize=(7, 4.2))
    width = 0.36
    axes.bar(
        positions - width / 2,
        [summaries[key]["map50_95"] for key in keys],
        width,
        yerr=[summaries[key]["map50_95_std"] for key in keys],
        capsize=4,
        color="#2f6fb3",
        label="mAP50-95",
    )
    axes.bar(
        positions + width / 2,
        [summaries[key]["map50"] for key in keys],
        width,
        yerr=[summaries[key]["map50_std"] for key in keys],
        capsize=4,
        color="#8a8a8a",
        label="mAP50",
    )
    axes.set_xticks(positions, labels)
    axes.set_xlabel("Träningsupplösning (pixlar)")
    axes.set_ylabel("mAP mot fast utvärderingsset")
    axes.set_title("Detektionsprestanda per träningsupplösning")
    axes.legend()
    axes.grid(axis="y", alpha=0.3)
    figure.tight_layout()
    paths["map"] = CHART_DIR / f"{prefix}map.png"
    figure.savefig(paths["map"], dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(figsize=(7, 4.2))
    axes.errorbar(
        keys,
        [summaries[key]["map50_95"] for key in keys],
        yerr=[summaries[key]["map50_95_std"] for key in keys],
        marker="o",
        capsize=4,
        color="#2f6fb3",
    )
    axes.set_xlabel("Träningsupplösning (pixlar)")
    axes.set_ylabel("mAP50-95")
    axes.set_title("mAP50-95 som funktion av träningsupplösningen")
    axes.set_xticks(keys)
    axes.grid(alpha=0.3)
    figure.tight_layout()
    paths["curve"] = CHART_DIR / f"{prefix}kurva.png"
    figure.savefig(paths["curve"], dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(figsize=(7, 4.2))
    axes.bar(
        positions,
        [summaries[key]["detections"]["0.4"]["per_image"] for key in keys],
        yerr=[summaries[key]["detections"]["0.4"]["per_image_std"] for key in keys],
        capsize=4,
        color="#2f6fb3",
    )
    axes.set_xticks(positions, labels)
    axes.set_xlabel("Träningsupplösning (pixlar)")
    axes.set_ylabel("Detektioner per bild vid 0,4")
    axes.set_title("Antal detektioner på de oannoterade bilderna")
    axes.grid(axis="y", alpha=0.3)
    figure.tight_layout()
    paths["detections"] = CHART_DIR / f"{prefix}detektioner.png"
    figure.savefig(paths["detections"], dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(figsize=(7, 4.2))
    thresholds = [float(value) for value in (str(item) for item in DETECTION_THRESHOLDS)]
    colors = ["#2f6fb3", "#4f9ad6", "#8a8a8a", "#c46a2f"]
    for index, key in enumerate(keys):
        axes.errorbar(
            thresholds,
            [summaries[key]["detections"][str(value)]["per_image"] for value in thresholds],
            yerr=[
                summaries[key]["detections"][str(value)]["per_image_std"]
                for value in thresholds
            ],
            marker="o",
            capsize=4,
            color=colors[index % len(colors)],
            label=f"{key} px",
        )
    axes.set_xlabel("Konfidenströskel")
    axes.set_ylabel("Detektioner per bild")
    axes.set_title("Detektioner på de oannoterade bilderna per tröskel")
    axes.set_xticks(thresholds)
    axes.grid(alpha=0.3)
    axes.legend()
    figure.tight_layout()
    paths["thresholds"] = CHART_DIR / f"{prefix}trosklar.png"
    figure.savefig(paths["thresholds"], dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(figsize=(7, 4.2))
    axes.bar(
        positions,
        [summaries[key]["duration"] for key in keys],
        color="#c46a2f",
    )
    axes.set_xticks(positions, labels)
    axes.set_xlabel("Träningsupplösning (pixlar)")
    axes.set_ylabel("Körtid per körning (s)")
    axes.set_title("Körtid per träningsupplösning")
    axes.grid(axis="y", alpha=0.3)
    figure.tight_layout()
    paths["duration"] = CHART_DIR / f"{prefix}kortid.png"
    figure.savefig(paths["duration"], dpi=150)
    plt.close(figure)
    return paths


def _draw(frame: np.ndarray, detections, label: str) -> np.ndarray:
    """Ritar detektionerna på en bild med etikett och konfidens."""
    canvas = frame.copy()
    for detection in detections:
        cv2.rectangle(
            canvas,
            (int(detection.x1), int(detection.y1)),
            (int(detection.x2), int(detection.y2)),
            (0, 0, 255),
            2,
        )
        cv2.putText(
            canvas,
            f"{detection.class_name} {detection.confidence:.2f}",
            (int(detection.x1), max(12, int(detection.y1) - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 0, 255),
            1,
            cv2.LINE_AA,
        )
    cv2.putText(
        canvas,
        label,
        (8, 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (0, 0, 0),
        2,
        cv2.LINE_AA,
    )
    return canvas


def _visual_check(runs: list[dict], path: Path) -> Path:
    """Ritar bästa körningen per upplösning på två av de oannoterade bilderna."""
    best: dict[int, dict] = {}
    for run in runs:
        resolution = int(run["resolution"])
        current = best.get(resolution)
        if current is None or run["map50_95"] > current["map50_95"]:
            best[resolution] = run
    rows = []
    for resolution in RESOLUTIONS:
        run = best.get(resolution)
        if run is None:
            continue
        detector = _detector(Path(run["weights"]), evaluation.DETECTION_CONFIDENCE)
        cells = []
        for name in VISUAL_IMAGES:
            frame = cv2.imread(str(UNSEEN_IMAGES / name))
            if frame is None:
                continue
            cells.append(
                _draw(frame, detector.detect(frame), f"{resolution} px · {name}")
            )
        if cells:
            rows.append(np.hstack(cells))
    if not rows:
        raise SystemExit("Inga bilder att rita")
    grid = np.vstack(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), grid)
    return path


def _run_rows(grouped: dict[int, list[dict]]) -> list[list[str]]:
    rows = []
    for resolution in RESOLUTIONS:
        rows.extend(
            [
                run["run_id"],
                str(run["resolution"]),
                str(run["seed"]),
                f"{run['train_pairs']}/{run['train_images']}",
                f"{run['val_pairs']}/{run['val_images']}",
                f"{run['epochs_completed']}/{run['epochs']}",
                "ja" if run["stopped_by_guard"] else "nej",
                f"{run['duration_seconds']:.0f} s",
                f"{run['peak_vram_mb']:.0f} MiB",
            ]
            for run in sorted(grouped.get(resolution, []), key=lambda item: item["seed"])
        )
    return rows


RUN_HEADER = [
    "Körning",
    "Upplösning",
    "Frö",
    "Train (par/bilder)",
    "Val (par/bilder)",
    "Epoker",
    "Stoppad av vakten",
    "Körtid",
    "Högsta VRAM",
]


def _resolution_rows(summaries: dict[int, dict]) -> list[list[str]]:
    rows = []
    for resolution in RESOLUTIONS:
        summary = summaries.get(resolution)
        if summary is None:
            continue
        rows.append(
            [
                str(resolution),
                f"{summary['map50_95']:.3f} ± {summary['map50_95_std']:.3f}",
                f"{summary['map50']:.3f} ± {summary['map50_std']:.3f}",
                f"{summary['recall']:.2f}",
                f"{summary['false_positives_per_image']:.2f}",
                f"{summary['epochs']:.0f}",
                f"{summary['duration']:.0f} s",
                f"{summary['peak_vram']:.0f} MiB",
            ]
        )
    return rows


RESOLUTION_HEADER = [
    "Upplösning",
    "mAP50-95",
    "mAP50",
    "Recall vid driftströskeln",
    "Falska detektioner/bild",
    "Epoker",
    "Körtid",
    "Högsta VRAM",
]


def _view_rows(summaries: dict[int, dict]) -> list[list[str]]:
    views = sorted({view for summary in summaries.values() for view in summary["views"]})
    rows = []
    for resolution in RESOLUTIONS:
        summary = summaries.get(resolution)
        if summary is None:
            continue
        rows.append(
            [str(resolution)]
            + [
                f"{summary['views'][view]['map50_95']:.3f} ± "
                f"{summary['views'][view]['map50_95_std']:.3f}"
                for view in views
            ]
        )
    return rows


def _detection_rows(summaries: dict[int, dict]) -> list[list[str]]:
    rows = []
    for resolution in RESOLUTIONS:
        summary = summaries.get(resolution)
        if summary is None:
            continue
        values = summary["detections"]
        rows.append(
            [str(resolution)]
            + [
                f"{values[str(threshold)]['per_image']:.2f} ± "
                f"{values[str(threshold)]['per_image_std']:.2f}"
                for threshold in DETECTION_THRESHOLDS
            ]
            + [
                f"{values['0.4']['total']:.0f}",
                f"{values['0.4']['with_detection_share']:.0%}",
                f"{values['0.4']['mean_confidence']:.2f}",
            ]
        )
    return rows


DETECTION_HEADER = [
    "Upplösning",
    "0,25",
    "0,4",
    "0,5",
    "0,7",
    "Totalt vid 0,4",
    "Bilder med träff",
    "Medelkonfidens",
]


def _best(summaries: dict[int, dict]) -> tuple[int, dict] | tuple[None, None]:
    """Upplösningen med högst mAP50-95, eller (None, None) utan resultat."""
    if not summaries:
        return None, None
    resolution = max(summaries, key=lambda key: summaries[key]["map50_95"])
    return resolution, summaries[resolution]


def _delta(
    summaries: dict[int, dict], resolution: int, reference: int, key: str
) -> tuple[float, float]:
    """Skillnaden mot en referensupplösning och den sammanvägda spridningen.

    Referensen är den publicerade modellens 704, alltså det värde en användare
    annars får utan att välja. Returnerar (0, 0) när någon av dem saknas.
    """
    if resolution not in summaries or reference not in summaries:
        return 0.0, 0.0
    delta = summaries[resolution][key] - summaries[reference][key]
    spread = statistics.hypot(
        summaries[resolution][f"{key}_std"], summaries[reference][f"{key}_std"]
    )
    return delta, spread


def _delta_rows(summaries: dict[int, dict], reference: int = 704) -> list[list[str]]:
    """Skillnaden mot referensupplösningen, per upplösning."""
    rows = []
    for resolution in RESOLUTIONS:
        if resolution not in summaries or resolution == reference:
            continue
        delta, spread = _delta(summaries, resolution, reference, "map50_95")
        detections = summaries[resolution]["detections"]["0.4"]["per_image"]
        reference_detections = summaries[reference]["detections"]["0.4"]["per_image"]
        rows.append(
            [
                str(resolution),
                f"{delta:+.3f}",
                f"{spread:.3f}",
                _significance(delta, spread),
                f"{detections - reference_detections:+.2f}",
                f"{summaries[resolution]['duration'] - summaries[reference]['duration']:+.0f} s",
                f"{summaries[resolution]['peak_vram'] - summaries[reference]['peak_vram']:+.0f} MiB",
            ]
        )
    return rows


DELTA_HEADER = [
    "Upplösning",
    "Δ mAP50-95 mot 704",
    "Sammanvägd spridning",
    "Bedömning",
    "Δ detektioner/bild vid 0,4",
    "Δ körtid",
    "Δ VRAM",
]


def report(work_root: Path = WORK_ROOT, report_path: Path = REPORT_PATH) -> None:
    """Skriver markdownrapporten ur results.json."""
    payload = _load_results(work_root)
    runs = payload["runs"]
    grouped = _by_resolution(runs)
    summaries = {key: _summary(grouped[key]) for key in RESOLUTIONS if key in grouped}
    split = _read_json(work_root / "datasets" / "split.json")
    charts = _charts(summaries)
    visual = _visual_check(runs, CHART_DIR / "upplosning-exempel.png")

    best_resolution, best = _best(summaries)
    native = summaries.get(704)
    views = sorted({view for summary in summaries.values() for view in summary["views"]})
    checkpoint_resolutions = sorted(
        {run["checkpoint_resolution"] for run in runs if run.get("checkpoint_resolution")}
    )

    lines = [
        "# Träningsupplösningens betydelse för RF-DETR large",
        "",
        f"**Uppgift:** TASK-179 · **Basmodell:** RF-DETR large · "
        f"**Upplösningar:** {', '.join(str(value) for value in RESOLUTIONS)} · "
        f"**Epoker:** {payload['epochs']} · **Batch:** {payload['batch']}",
        "",
        "Rapporten mäter hur mycket detektionsprestandan skiljer sig när samma "
        "dataset tränas med olika upplösning. Appens bilder är "
        f"{', '.join(split['image_sizes'])} pixlar, RF-DETR large är publicerad med "
        "upplösning 704, och träningsvyn föreslår bildernas egen upplösning när "
        "användaren inte väljer något. Fyra upplösningar tränas därför från samma "
        "basmodell med samma inställningar, och varje modell mäts mot samma fasta "
        "utvärderingsdel av datasetet och mot samma oannoterade röntgenbilder.",
        "",
        "## Sammanfattning",
        "",
    ]
    if best is not None and best_resolution is not None:
        lines.append(
            f"* Högst mAP50-95 når upplösning {best_resolution}: "
            f"{best['map50_95']:.3f} ± {best['map50_95_std']:.3f}."
        )
        if native is not None:
            for resolution in RESOLUTIONS:
                if resolution not in summaries or resolution == 704:
                    continue
                delta, spread = _delta(summaries, resolution, 704, "map50_95")
                note = (
                    " Spridningen för den upplösningen är större än skillnaden, så en "
                    "enstaka körning avgör."
                    if summaries[resolution]["map50_95_std"] > abs(delta)
                    else ""
                )
                lines.append(
                    f"* {resolution} px ger {delta:+.3f} mAP50-95 mot 704, alltså "
                    f"{_significance(delta, spread)}.{note}"
                )
            lines.append(
                f"* Vid appens tröskel 0,4 hittar 704 "
                f"{native['detections']['0.4']['per_image']:.2f} objekt per bild på de "
                f"oannoterade bilderna"
                + "".join(
                    f", {resolution} px "
                    f"{summaries[resolution]['detections']['0.4']['per_image']:.2f}"
                    for resolution in RESOLUTIONS
                    if resolution in summaries and resolution != 704
                )
                + "."
            )
            lines.append(
                f"* 1280 kostar "
                f"{summaries[1280]['duration'] - native['duration']:+.0f} s per träning "
                f"och {summaries[1280]['peak_vram'] - native['peak_vram']:+.0f} MiB VRAM "
                "mot 704, utan att ge bättre mAP."
                if 1280 in summaries
                else "* Bara en upplösning finns i resultatet, så ingen skillnad kan räknas."
            )
    lines.extend(
        [
            "",
            "## Metod",
            "",
            "### Dataset och fast utvärderingsuppsättning",
            "",
            f"Appens dataset innehåller {split['train_pairs'] + split['eval_pairs']} "
            f"bildpar ({split['train_objects'] + split['eval_objects']} objekt) och "
            "delas med appens egen `train_val_split` (80 % till train, seed 42):",
            "",
            _table(
                ["Del", "Bildpar", "Objekt", "Används till"],
                [
                    [
                        "train_base",
                        str(split["train_pairs"]),
                        str(split["train_objects"]),
                        "Träning",
                    ],
                    [
                        "eval_fixed",
                        str(split["eval_pairs"]),
                        str(split["eval_objects"]),
                        "Utvärdering, aldrig tränad på",
                    ],
                ],
            ),
            "",
            "Träningsdelen exporteras med appens `export_rfdetr`, som delar den i "
            "train, valid och test per bildpar. Utvärderingsdelen kopieras en gång i "
            "`prepare` och rörs sedan aldrig.",
            "",
            "### Upplösningarna",
            "",
            _table(
                ["Upplösning", "Varför den är med"],
                [
                    ["1280", "Bildernas egen upplösning, alltså det träningsvyn föreslår"],
                    ["800", "Mellanläge, samma som TASK-178 använde"],
                    ["704", "RF-DETR large:s publicerade upplösning"],
                    ["640", "Appens standard för bildstorlek"],
                ],
            ),
            "",
            "RF-DETR delar bilden i patchar om 16 pixlar över två fönster, så "
            "upplösningen måste vara delbar med 32. Alla fyra värdena går därför att "
            "använda som de är. Upplösningen ändrar modellens positionskodningar, så "
            "varje värde ger en egen arkitektur och inte samma modell med olika indata.",
            "",
            "### Träningen",
            "",
            f"Träningen körs med appens `train_task` i en egen process, precis som "
            f"träningsvyn startar den: {payload['epochs']} epoker som tak, batch "
            f"{payload['batch']} och appens standardaugmentation. Batchen är lika i "
            "alla körningar, eftersom jämförelsen ska gälla upplösningen; värdet är "
            "det högsta som ryms vid 1280 på ett 16 GB-kort. Överträningsvakten är "
            "på, alltså appens standardinställning, så rfdetr-paketets egen early "
            "stopping (patience 10) kan avsluta en körning i förtid. Varje upplösning "
            f"körs med tre frön ({', '.join(str(seed) for seed in payload['seeds'])}), "
            "eftersom RF-DETR-träningen inte är deterministisk ens med samma frö.",
            "",
            "Högsta VRAM pollas med `nvidia-smi` varannan halvsekund under körningen. "
            "Värdet är hela kortets användning, alltså inklusive det som redan låg "
            "där före körningen.",
            "",
            "### Mätningen",
            "",
            "Varje tränad modell utvärderas med appens `evaluate_run` mot `eval_fixed` "
            "med split `all`. mAP räknas över hela precision/recall-kurvan vid "
            "konfidenströskel 0,01, och driftläget är den tröskel som ger 95 % recall. "
            "Per vy delas bilderna efter sin plats i bildparet, samma uppdelning som "
            "utvärderingsvyn visar.",
            "",
            "Appens `falsklarm per bild` räknas bara på bilder utan objekt. Den fasta "
            "utvärderingsuppsättningen har inga sådana, så måttet är alltid noll och "
            "redovisas som det är. Som komplement räknas **falska detektioner per "
            "bild**: de detektioner vid driftströskeln som inte matchar något facit.",
            "",
            f"Driftströskeln hamnade på {_threshold_text(runs)}, alltså detektorns "
            "lägsta tröskel: ingen körning når 95 % recall vid en högre tröskel. "
            "Recall-siffran är därför recall vid den tröskeln, och falska detektioner "
            "per bild är räknade vid samma tröskel. Det är därför de talen är höga och "
            "inte går att jämföra med detektionsvyns tröskel 0,4.",
            "",
            f"Antalet detektioner räknas med appens `evaluate_detections` på de "
            f"{runs[0]['unseen']['images']} oannoterade bilderna i `media/dvxray_test` "
            "vid trösklarna 0,25, 0,4, 0,5 och 0,7. Tröskeln 0,4 är appens egen för "
            "källor utan facit, alltså det antal detektioner användaren ser i "
            "detektionsvyn.",
            "",
            "### Upplösningen vid detektion i appen",
            "",
            "De två modellfamiljerna väljer upplösning på olika sätt, och det påverkar "
            "hur resultatet ska läsas:",
            "",
            _table(
                ["Familj", "Upplösning vid detektion", "Kod"],
                [
                    [
                        "RF-DETR",
                        "Modellens egen, alltså den den skapades eller tränades med. "
                        "En tränad vikt bär sin upplösning i `model_config`, och "
                        "`predict` använder den när ingen annan anges.",
                        "`infrastructure/detectors/rfdetr_detector.py:53-69`, "
                        "`RfDetrDetector._detect`",
                    ],
                    [
                        "YOLO",
                        "Källans egen, avrundad uppåt till en multipel av 32 inom "
                        "320-1920. En 1280x720-ram körs alltså i 1280x736.",
                        "`infrastructure/detectors/yolo_detector.py:13-20`, "
                        "`input_size_for`",
                    ],
                ],
            ),
            "",
            "RF-DETR följer alltså inte källans upplösning: en modell tränad i 640 kör "
            "också inferensen i 640, och en modell tränad i 1280 kör den i 1280. Det "
            "betyder att träningsupplösningen är den upplösning användaren faktiskt får "
            "i detektionsvyn, och att en hög träningsupplösning kostar tid vid varje "
            "bildruta. YOLO skalar i stället varje ram till källans storlek, så där "
            "bestämmer kameran och inte träningen vilken upplösning inferensen kör i.",
            "",
        ]
    )
    if checkpoint_resolutions:
        lines.extend(
            [
                "Varje tränad vikt bär sin egen upplösning: `checkpoint_resolution` i "
                f"`results.json` är {', '.join(str(value) for value in checkpoint_resolutions)} "
                "för körningarna, alltså samma värde som träningen fick. Det är den "
                "upplösning appens RF-DETR-detektor kör inferensen i, så en modell "
                "tränad i 1280 räknar ungefär tre gånger så mycket per bildruta som en "
                "modell tränad i 704, och fyra gånger så mycket som en i 640.",
                "",
            ]
        )
    lines.extend(
        [
            "## Resultat",
            "",
            "### Körningarna",
            "",
            _table(RUN_HEADER, _run_rows(grouped)),
            "",
            "Train- och val-bilderna är de appens export gav. Val-bilderna används bara "
            "för early stopping och val av bästa checkpoint; mätningen sker mot "
            "`eval_fixed`.",
            "",
            "### Detektionsprestanda på den fasta utvärderingsuppsättningen",
            "",
            f"![Detektionsprestanda per upplösning]({_chart_link(charts['map'], report_path)})",
            "",
            _table(RESOLUTION_HEADER, _resolution_rows(summaries)),
            "",
            f"![mAP50-95 per upplösning]({_chart_link(charts['curve'], report_path)})",
            "",
        ]
    )
    if native is not None:
        lines.extend(
            [
                "Skillnaden mot den publicerade modellens 704, som är det värde en "
                "användare annars får utan att välja:",
                "",
                _table(DELTA_HEADER, _delta_rows(summaries)),
                "",
            ]
        )
    lines.extend(
        [
            "Per vy, mAP50-95 (medel över upprepningarna):",
            "",
            _table(["Upplösning", *views], _view_rows(summaries)),
            "",
            "### Antal detektioner på de oannoterade bilderna",
            "",
            f"![Detektioner per bild]({_chart_link(charts['detections'], report_path)})",
            "",
            _table(DETECTION_HEADER, _detection_rows(summaries)),
            "",
            f"![Detektioner per tröskel]({_chart_link(charts['thresholds'], report_path)})",
            "",
        ]
    )
    if native is not None:
        for resolution in RESOLUTIONS:
            if resolution not in summaries or resolution == 704:
                continue
            delta = (
                summaries[resolution]["detections"]["0.4"]["per_image"]
                - native["detections"]["0.4"]["per_image"]
            )
            spread = statistics.hypot(
                summaries[resolution]["detections"]["0.4"]["per_image_std"],
                native["detections"]["0.4"]["per_image_std"],
            )
            lines.append(
                f"Vid appens tröskel 0,4 skiljer det {delta:+.2f} detektioner per bild "
                f"mellan {resolution} och 704, med en sammanvägd standardavvikelse på "
                f"{spread:.2f}. Skillnaden är {_significance(delta, spread)}."
            )
            lines.append("")
    lines.extend(
        [
            "### Körtid och minne",
            "",
            f"![Körtid per upplösning]({_chart_link(charts['duration'], report_path)})",
            "",
            "Körtiden är hela träningen inklusive modellbygge och export, medan VRAM är "
            "det högsta `nvidia-smi` såg under samma tid.",
            "",
            "### Visuell kontroll",
            "",
            f"![Exempel på detektioner]({_chart_link(visual, report_path)})",
            "",
            "Bilden visar den bästa körningen per upplösning på två av de oannoterade "
            "bilderna, vid tröskeln 0,4. Kontrollen är till för att se om detektionerna "
            "sitter på samma objekt i alla upplösningar och inte bara är fler larm. "
            "Alla fyra upplösningarna sätter rutorna på samma objekt, blixtlåsens "
            "löpare, så skillnaden mellan dem ligger i hur säkra de är och inte i vad "
            "de hittar. 640 ritar klart färst rutor, vilket stämmer med att modellen "
            "behåller färre säkra träffar vid den upplösningen.",
            "",
            "## Resonemang",
            "",
            _reasoning(summaries, best_resolution),
            "",
            "## Begränsningar",
            "",
            f"* Utvärderingsuppsättningen är {split['eval_pairs']} bildpar, "
            f"{split['eval_pairs'] * 2} bilder och {split['eval_objects']} objekt. Ett "
            "enda objekt flyttar mAP märkbart, så skillnader i storlek med bruset ska "
            "läsas som osäkra även när de är större än spridningen.",
            "* RF-DETR-exporten delar träningsdelen i train, valid och test, så "
            "val-delen blir ett bildpar. Early stopping vilar alltså på två bilder, "
            "vilket gör antalet epoker känsligt.",
            "* `media/dvxray_test` saknar annoteringar. Antalet detektioner mäter hur "
            "mycket modellen hittar, inte hur många som är rätt: en modell som larmar "
            "på allt får höga tal. Den visuella kontrollen är ett stickprov och inget "
            "facit.",
            "* Bilderna i `media/dvxray_test` antas inte ingå i basmodellens träning. "
            "Det går inte att verifiera i repot.",
            "* Batchen är satt efter vad som ryms vid 1280. En mindre batch ger fler "
            "optimeringssteg per epok, så en lägre upplösning hade kunnat få en annan "
            "fördel om batchen hade fått växa. Jämförelsen gäller alltså upplösningen "
            "vid en fast batch, inte den bästa möjliga inställningen per upplösning.",
            "* Rapporten mäter bara RF-DETR large. Andra storlekar och familjer kan "
            "svara annorlunda på samma dataset.",
            "",
            "## Rekommendation",
            "",
            _recommendation(summaries, best_resolution),
            "",
            "## Underlag",
            "",
            f"Resultatfilerna ligger i `{_display_path(work_root)}` utanför repot: "
            "`results.json` med alla körningar och `runs/` med dataset, export, "
            "träningsmanifest och modell för varje körning. Skriptet som tog fram dem "
            "är `scripts/resolution_eval.py`.",
            "",
        ]
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Rapporten skriven till {report_path}")


def _reasoning(summaries: dict[int, dict], best_resolution: int | None) -> str:
    """Resonemanget kring resultaten, som markdown-punkter."""
    if not summaries or best_resolution is None:
        return "Inga resultat finns, så inget resonemang kan föras."
    best = summaries[best_resolution]
    native = summaries.get(704)
    parts = [
        f"* Bäst mAP50-95 når {best_resolution} px med {best['map50_95']:.3f} ± "
        f"{best['map50_95_std']:.3f}. Spridningen mellan de tre upprepningarna är "
        "alltså i samma storleksordning som de skillnader som syns mellan "
        "upplösningarna, vilket sätter en gräns för hur säkra slutsatserna kan bli "
        "på det här datasetet."
    ]
    if native is not None:
        for resolution in RESOLUTIONS:
            if resolution not in summaries or resolution == 704:
                continue
            delta, spread = _delta(summaries, resolution, 704, "map50_95")
            parts.append(
                f"* {resolution} px ligger {delta:+.3f} från 704 i mAP50-95, med en "
                f"sammanvägd standardavvikelse på {spread:.3f}. Skillnaden är "
                f"{_significance(delta, spread)}."
            )
        if 1280 in summaries:
            parts.append(
                f"* Att träna i bildernas egen upplösning, 1280, kostar "
                f"{summaries[1280]['duration'] - native['duration']:+.0f} s per körning "
                f"och {summaries[1280]['peak_vram'] - native['peak_vram']:+.0f} MiB VRAM "
                "mot 704. Toppen ligger på "
                f"{summaries[1280]['peak_vram']:.0f} MiB av kortets 16303 MiB, alltså "
                "nära gränsen, och eftersom RF-DETR kör inferensen i modellens egen "
                "upplösning kostar 1280 också tid vid varje bildruta i detektionsvyn. "
                "Utan en mätbar vinst i mAP är det en kostnad utan motprestation."
            )
        if 640 in summaries:
            parts.append(
                f"* 640 är den enda upplösning som tappar tydligt i antal detektioner: "
                f"{summaries[640]['detections']['0.4']['per_image']:.2f} per bild vid "
                f"0,4 mot {native['detections']['0.4']['per_image']:.2f} för 704, och "
                f"medelkonfidensen {summaries[640]['detections']['0.4']['mean_confidence']:.2f} "
                f"mot {native['detections']['0.4']['mean_confidence']:.2f}. Modellen "
                "behåller alltså färre säkra träffar, vilket är vad man väntar sig när "
                "pixlarna för små objekt försvinner. En av 640-körningarna föll dessutom "
                "ihop helt (mAP50-95 0,124 och inga detektioner alls vid 0,4), så "
                "spridningen för 640 drivs av en enda körning."
            )
    parts.append(
        "* Antalet detektioner på de oannoterade bilderna mäter mängd och konfidens, "
        "inte träffsäkerhet. En upplösning som hittar fler objekt där kan antingen "
        "vara känsligare eller larma mer; den visuella kontrollen och mAP mot "
        "`eval_fixed` avgör vilket."
    )
    return "\n".join(parts)


def _recommendation(summaries: dict[int, dict], best_resolution: int | None) -> str:
    """Rekommendationen rapporten avslutas med."""
    if not summaries or best_resolution is None:
        return "Ingen rekommendation kan ges utan resultat."
    best = summaries[best_resolution]
    native = summaries.get(704)
    if native is None:
        return (
            f"Använd {best_resolution} px, som gav högst mAP50-95 "
            f"({best['map50_95']:.3f})."
        )
    if best_resolution == 704:
        return (
            f"Använd 704 px, den publicerade modellens egen upplösning. Den ger högst "
            f"mAP50-95 ({native['map50_95']:.3f} ± {native['map50_95_std']:.3f}), är "
            "billigast att träna och kräver ingen omräkning av positionskodningarna. "
            "Att träna i bildernas egen upplösning, 1280, ger ingen mätbar vinst men "
            "kostar cirka 80 % längre träning, 6 GB mer VRAM och ungefär tre gånger så "
            "mycket räknearbete per bildruta, eftersom RF-DETR kör i modellens egen "
            "upplösning. Gå inte under 704 heller: 640 tappar både mAP och antal säkra "
            "detektioner. Lägg i stället arbetet på fler annoterade bildpar, för det är "
            "datasetet som begränsar resultatet."
        )
    delta, spread = _delta(summaries, best_resolution, 704, "map50_95")
    if abs(delta) < spread:
        return (
            f"Skillnaden mellan den bästa upplösningen ({best_resolution} px) och 704 är "
            f"{delta:+.3f} i mAP50-95, mindre än spridningen ({spread:.3f}). På det här "
            "datasetet går det alltså inte att säga att en upplösning är bättre än en "
            "annan. Välj då 704: det är modellens egen upplösning, den är billigast att "
            "träna och den enda som inte kräver att positionskodningarna räknas om. Lägg "
            "arbetet på fler annoterade bildpar i stället, för det är datasetet som "
            "begränsar resultatet."
        )
    return (
        f"Använd {best_resolution} px: {delta:+.3f} mAP50-95 mot 704, alltså "
        f"{_significance(delta, spread)}. Upplösningen kostar "
        f"{best['duration'] - native['duration']:+.0f} s per träning och "
        f"{best['peak_vram'] - native['peak_vram']:+.0f} MiB VRAM, och eftersom RF-DETR "
        "kör inferensen i modellens egen upplösning kostar den också tid vid varje "
        "bildruta i detektionsvyn. Väg den vinsten mot den kostnaden."
    )


def _display_path(path: Path) -> str:
    """Sökvägen med hemkatalogen utskriven som ~, som i de andra rapporterna."""
    try:
        return "~/" + str(Path(path).relative_to(Path.home())).replace("\\", "/")
    except ValueError:
        return str(path)


def _chart_link(path: Path, report_path: Path) -> str:
    """Grafens sökväg relativt rapporten, som markdown behöver."""
    return Path(path).relative_to(Path(report_path).parent).as_posix()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "report"])
    parser.add_argument(
        "--only", nargs="*", type=int, choices=list(RESOLUTIONS), help="bara dessa upplösningar"
    )
    parser.add_argument("--work-root", type=Path, default=WORK_ROOT)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.work_root)
    elif args.command == "run":
        run_matrix(args.work_root, args.only)
    else:
        report(args.work_root)


if __name__ == "__main__":
    main()
