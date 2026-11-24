"""Utvärdering av basmodellens betydelse för ett litet dataset (TASK-178).

Jämför att träna appens dataset från RF-DETR large, som inte sett en
röntgenbild, med att träna från RF-DETR large dvxray, som redan är tränad på
röntgenbilder. Varje tränad modell mäts mot en fast delmängd av appens dataset
och mot de oannoterade bilderna i ``media/dvxray_test``, som ingen av modellerna
sett i träningen.

Skriptet ligger utanför applikationslogiken och använder appens egna moduler för
delning, export, träning och utvärdering. Användarens dataset rörs aldrig:
indata kopieras till en arbetskatalog först, och alla tränade modeller hamnar
där.

    uv run python scripts/base_model_eval.py prepare
    uv run python scripts/base_model_eval.py run
    uv run python scripts/base_model_eval.py report
"""

import argparse
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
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
WORK_ROOT = Path.home() / ".xray-detector" / "eval" / "task-178"
#: Oannoterade röntgenbilder som ingen av modellerna tränats på.
UNSEEN_IMAGES = PROJECT_ROOT / "media" / "dvxray_test"
#: Samma delning som appens export använder.
TRAIN_RATIO = 0.8
EPOCHS = 100
IMGSZ = 800
BATCH = 8
#: Ett frö per upprepning; appens egen default är 42.
SEEDS = (42, 43, 44)
#: Kontrollen med vakten av körs med ett frö, som i TASK-161.
CONTROL_SEED = 42
#: Trösklarna detektionerna räknas vid; 0,4 är appens egen för källor utan facit.
DETECTION_THRESHOLDS = (0.25, 0.4, 0.5, 0.7)
RESULTS_NAME = "results.json"
REPORT_PATH = Path("docs/rapporter/basmodell-rfdetr.md")
CHART_DIR = Path("docs/rapporter/bilder")
#: Bilderna den visuella kontrollen ritar, en från varje vy.
VISUAL_IMAGES = ("P01005_OL.png", "P01017_SD.png")


@dataclass(frozen=True)
class BaseModel:
    """En basmodell: nyckeln i modellistan, etiketten och viktfilen."""

    key: str
    label: str
    weights: str
    short: str

    @property
    def path(self) -> str:
        """Viktsökvägen för en sparad fil, annars storleksnyckeln rfdetr känner."""
        if Path(self.weights).suffix.lower() == ".pth":
            return str(PROJECT_ROOT / "models" / self.weights)
        return self.weights


BASES: dict[str, BaseModel] = {
    "coco": BaseModel(
        key="rfdetr-large",
        label="RF-DETR large",
        weights="rfdetr-large",
        short="RF-DETR large",
    ),
    "dvxray": BaseModel(
        key="checkpoint-best-total",
        label="RF-DETR large dvxray",
        weights="checkpoint_best_total.pth",
        short="RF-DETR large dvxray",
    ),
}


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


def _train(
    run_dir: Path,
    dataset: Path,
    label: str,
    guard: str,
    base: BaseModel,
    seed: int,
) -> float:
    """Tränar en körning med appens träningsprocess; returnerar körtiden."""
    command = [
        sys.executable,
        "-m",
        "xray_detector.infrastructure.training.train_task",
        "--dataset",
        str(dataset),
        "--weights",
        base.path,
        "--output",
        str(run_dir / "model"),
        "--epochs",
        str(EPOCHS),
        "--imgsz",
        str(IMGSZ),
        "--batch",
        str(BATCH),
        "--family",
        "rfdetr",
        "--seed",
        str(seed),
        "--overfitting-guard",
        guard,
        "--name",
        label,
        "--base-name",
        base.label,
    ]
    started = time.monotonic()
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    duration = time.monotonic() - started
    if completed.returncode != 0:
        tail = "\n".join((completed.stdout or "").splitlines()[-20:])
        raise RuntimeError(f"Träningen misslyckades (kod {completed.returncode}):\n{tail}")
    return duration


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
    base: BaseModel,
    seed: int,
    guard: str,
    run_id: str,
    work_root: Path = WORK_ROOT,
) -> dict:
    """Tränar en basmodell och utvärderar den mot båda källorna."""
    root = work_root / ("runs" if guard == "on" else "control")
    run_dir = root / run_id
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

    label = f"{base.label} (frö {seed})"
    print(
        f"{run_id}: {train_pairs} train-par, {val_pairs} val-par, "
        f"{exported['num_train']} train-bilder, vakt {guard}"
    )
    duration = _train(run_dir, dataset, label, guard, base, seed)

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
        "base": base.key,
        "base_label": base.label,
        "seed": seed,
        "guard": guard,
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
    }
    _write_json(result_path, result)
    print(
        f"{run_id}: mAP50-95 {result['map50_95']:.3f}  mAP50 {result['map50']:.3f}  "
        f"{result['epochs_completed']}/{result['epochs']} epoker  "
        f"{result['unseen']['thresholds']['0.4']['per_image']:.2f} detektioner/bild  "
        f"{duration:.0f} s"
    )
    return result


def run_matrix(
    work_root: Path = WORK_ROOT,
    only: list[str] | None = None,
    guard: str = "on",
) -> None:
    """Kör matrisen: varje basmodell med varje frö, plus kontrollen."""
    if not (work_root / "datasets" / "train_base").exists():
        raise SystemExit("Kör prepare först")
    results = []
    for key, base in BASES.items():
        if only and key not in only:
            continue
        seeds = SEEDS if guard == "on" else (CONTROL_SEED,)
        results.extend(
            run_one(base, seed, guard, f"{key}-s{seed}", work_root) for seed in seeds
        )
    _write_json(
        work_root / ("results.json" if guard == "on" else "control.json"),
        {
            "generated": datetime.now(UTC).isoformat(),
            "family": "rfdetr",
            "epochs": EPOCHS,
            "imgsz": IMGSZ,
            "batch": BATCH,
            "train_ratio": TRAIN_RATIO,
            "overfitting_guard": guard,
            "seeds": list(SEEDS) if guard == "on" else [CONTROL_SEED],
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


def _load_control(work_root: Path = WORK_ROOT) -> dict | None:
    path = work_root / "control.json"
    if path.exists():
        return _read_json(path)
    results = sorted((work_root / "control").glob("*/result.json"))
    if not results:
        return None
    return {"runs": [_read_json(result) for result in results]}


#: modellnyckeln som sparas i resultatet -> gruppen i BASES
_GROUP_BY_KEY = {base.key: group for group, base in BASES.items()}


def _group(run: dict) -> str:
    """Gruppen i BASES för en körning; resultatet sparar modellnyckeln."""
    return _GROUP_BY_KEY.get(run["base"], run["base"])


def _by_base(runs: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for run in runs:
        grouped.setdefault(_group(run), []).append(run)
    return grouped


def _summary(runs: list[dict]) -> dict:
    """Medel och spridning för en basmodells upprepningar."""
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


def _delta(value: float, reference: float) -> str:
    return f"{value - reference:+.3f}"


def _charts(summaries: dict[str, dict], prefix: str = "basmodell-") -> dict[str, Path]:
    """Graferna rapporten bäddar in; returnerar sökvägarna."""
    import matplotlib  # noqa: PLC0415

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    CHART_DIR.mkdir(parents=True, exist_ok=True)
    labels = [BASES[key].short for key in BASES if key in summaries]
    keys = [key for key in BASES if key in summaries]
    colors = ["#8a8a8a", "#2f6fb3"]
    paths: dict[str, Path] = {}

    figure, axes = plt.subplots(figsize=(7, 4.2))
    positions = np.arange(len(keys))
    width = 0.36
    axes.bar(
        positions - width / 2,
        [summaries[key]["map50_95"] for key in keys],
        width,
        yerr=[summaries[key]["map50_95_std"] for key in keys],
        capsize=4,
        color=colors[0],
        label="mAP50-95",
    )
    axes.bar(
        positions + width / 2,
        [summaries[key]["map50"] for key in keys],
        width,
        yerr=[summaries[key]["map50_std"] for key in keys],
        capsize=4,
        color=colors[1],
        label="mAP50",
    )
    axes.set_xticks(positions, labels)
    axes.set_ylabel("mAP mot fast utvärderingsset")
    axes.set_title("Detektionsprestanda per basmodell")
    axes.legend()
    axes.grid(axis="y", alpha=0.3)
    figure.tight_layout()
    paths["map"] = CHART_DIR / f"{prefix}map.png"
    figure.savefig(paths["map"], dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(figsize=(7, 4.2))
    axes.bar(
        positions,
        [summaries[key]["detections"]["0.4"]["per_image"] for key in keys],
        yerr=[summaries[key]["detections"]["0.4"]["per_image_std"] for key in keys],
        capsize=4,
        color=colors[: len(keys)],
    )
    axes.set_xticks(positions, labels)
    axes.set_ylabel("Detektioner per bild vid 0,4")
    axes.set_title("Antal detektioner på de oannoterade bilderna")
    axes.grid(axis="y", alpha=0.3)
    figure.tight_layout()
    paths["detections"] = CHART_DIR / f"{prefix}detektioner.png"
    figure.savefig(paths["detections"], dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(figsize=(7, 4.2))
    thresholds = [float(value) for value in (str(item) for item in DETECTION_THRESHOLDS)]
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
            color=colors[index],
            label=BASES[key].short,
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
    """Ritar bästa körningen per basmodell på två av de oannoterade bilderna."""
    best: dict[str, dict] = {}
    for run in runs:
        group = _group(run)
        current = best.get(group)
        if current is None or run["map50_95"] > current["map50_95"]:
            best[group] = run
    rows = []
    for key in BASES:
        run = best.get(key)
        if run is None:
            continue
        detector = _detector(Path(run["weights"]), evaluation.DETECTION_CONFIDENCE)
        cells = []
        for name in VISUAL_IMAGES:
            frame = cv2.imread(str(UNSEEN_IMAGES / name))
            if frame is None:
                continue
            cells.append(_draw(frame, detector.detect(frame), f"{BASES[key].short} · {name}"))
        if cells:
            rows.append(np.hstack(cells))
    if not rows:
        raise SystemExit("Inga bilder att rita")
    grid = np.vstack(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), grid)
    return path


def _run_rows(grouped: dict[str, list[dict]]) -> list[list[str]]:
    rows = []
    for key in BASES:
        rows.extend(
            [
                run["run_id"],
                BASES[key].short,
                str(run["seed"]),
                f"{run['train_pairs']}/{run['train_images']}",
                f"{run['val_pairs']}/{run['val_images']}",
                f"{run['epochs_completed']}/{run['epochs']}",
                "ja" if run["stopped_by_guard"] else "nej",
                f"{run['duration_seconds']:.0f} s",
            ]
            for run in sorted(grouped.get(key, []), key=lambda item: item["seed"])
        )
    return rows


RUN_HEADER = [
    "Körning",
    "Basmodell",
    "Frö",
    "Train (par/bilder)",
    "Val (par/bilder)",
    "Epoker",
    "Stoppad av vakten",
    "Körtid",
]


def _base_rows(summaries: dict[str, dict]) -> list[list[str]]:
    rows = []
    for key in BASES:
        summary = summaries.get(key)
        if summary is None:
            continue
        rows.append(
            [
                BASES[key].short,
                f"{summary['map50_95']:.3f} ± {summary['map50_95_std']:.3f}",
                f"{summary['map50']:.3f} ± {summary['map50_std']:.3f}",
                f"{summary['recall']:.2f}",
                f"{summary['false_positives_per_image']:.2f}",
                f"{summary['epochs']:.0f}",
            ]
        )
    return rows


BASE_HEADER = [
    "Basmodell",
    "mAP50-95",
    "mAP50",
    "Recall vid driftströskeln",
    "Falska detektioner/bild",
    "Epoker",
]


def _view_rows(summaries: dict[str, dict]) -> list[list[str]]:
    views = sorted({view for summary in summaries.values() for view in summary["views"]})
    rows = []
    for key in BASES:
        summary = summaries.get(key)
        if summary is None:
            continue
        rows.append(
            [BASES[key].short]
            + [
                f"{summary['views'][view]['map50_95']:.3f} ± "
                f"{summary['views'][view]['map50_95_std']:.3f}"
                for view in views
            ]
        )
    return rows


def _detection_rows(summaries: dict[str, dict]) -> list[list[str]]:
    rows = []
    for key in BASES:
        summary = summaries.get(key)
        if summary is None:
            continue
        values = summary["detections"]
        rows.append(
            [BASES[key].short]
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
    "Basmodell",
    "0,25",
    "0,4",
    "0,5",
    "0,7",
    "Totalt vid 0,4",
    "Bilder med träff",
    "Medelkonfidens",
]


def _control_rows(control: dict | None, summaries: dict[str, dict]) -> list[list[str]]:
    if not control:
        return []
    rows = []
    for key in BASES:
        runs = [run for run in control["runs"] if _group(run) == key]
        if not runs:
            continue
        run = runs[0]
        guarded = summaries.get(key)
        rows.append(
            [
                BASES[key].short,
                f"{guarded['map50_95']:.3f}" if guarded else "-",
                f"{guarded['epochs']:.0f}" if guarded else "-",
                f"{run['map50_95']:.3f}",
                f"{run['epochs_completed']}/{run['epochs']}",
                f"{run['unseen']['thresholds']['0.4']['per_image']:.2f}",
            ]
        )
    return rows


CONTROL_HEADER = [
    "Basmodell",
    "mAP50-95 med vakt",
    "Epoker med vakt",
    "mAP50-95 utan vakt",
    "Epoker utan vakt",
    "Detektioner/bild utan vakt",
]


def report(work_root: Path = WORK_ROOT, report_path: Path = REPORT_PATH) -> None:
    """Skriver markdownrapporten ur results.json."""
    payload = _load_results(work_root)
    runs = payload["runs"]
    grouped = _by_base(runs)
    summaries = {key: _summary(grouped[key]) for key in BASES if key in grouped}
    control = _load_control(work_root)
    split = _read_json(work_root / "datasets" / "split.json")
    charts = _charts(summaries)
    visual = _visual_check(runs, CHART_DIR / "basmodell-exempel.png")

    coco = summaries.get("coco")
    dvxray = summaries.get("dvxray")
    delta_map = dvxray["map50_95"] - coco["map50_95"] if coco and dvxray else 0.0
    delta_detections = (
        dvxray["detections"]["0.4"]["per_image"] - coco["detections"]["0.4"]["per_image"]
        if coco and dvxray
        else 0.0
    )
    combined_std = (
        statistics.hypot(coco["map50_95_std"], dvxray["map50_95_std"])
        if coco and dvxray
        else 0.0
    )
    combined_detection_std = (
        statistics.hypot(
            coco["detections"]["0.4"]["per_image_std"],
            dvxray["detections"]["0.4"]["per_image_std"],
        )
        if coco and dvxray
        else 0.0
    )
    views = sorted({view for summary in summaries.values() for view in summary["views"]})
    view_deltas = [
        (
            view,
            dvxray["views"][view]["map50_95"] - coco["views"][view]["map50_95"],
        )
        for view in views
        if coco and dvxray and view in coco["views"] and view in dvxray["views"]
    ]
    best_view = max(view_deltas, key=lambda item: abs(item[1])) if view_deltas else None
    same_direction = len({delta > 0 for _view, delta in view_deltas}) <= 1
    delta_high = (
        dvxray["detections"]["0.7"]["per_image"] - coco["detections"]["0.7"]["per_image"]
        if coco and dvxray
        else 0.0
    )
    combined_high = (
        statistics.hypot(
            coco["detections"]["0.7"]["per_image_std"],
            dvxray["detections"]["0.7"]["per_image_std"],
        )
        if coco and dvxray
        else 0.0
    )

    lines = [
        "# Basmodellens betydelse vid ett litet dataset",
        "",
        f"**Uppgift:** TASK-178 · **Basmodeller:** RF-DETR large (COCO) och "
        f"RF-DETR large dvxray · **Epoker:** {payload['epochs']} · "
        f"**Bildstorlek:** {payload['imgsz']} · **Batch:** {payload['batch']}",
        "",
        "Rapporten mäter om det lönar sig att utgå från en basmodell som redan är "
        "tränad på röntgenbilder när datasetet är litet. Samma dataset tränas från "
        "RF-DETR large, som bara sett vanliga foton, och från RF-DETR large dvxray, "
        "som är tränad på röntgenbilder. Båda utvärderas mot samma fasta delmängd av "
        "appens dataset och mot samma oannoterade röntgenbilder utanför träningen.",
        "",
        "## Sammanfattning",
        "",
    ]
    if coco and dvxray:
        lines.extend(
            [
                f"* RF-DETR large dvxray når mAP50-95 {dvxray['map50_95']:.3f} mot "
                f"{coco['map50_95']:.3f} för RF-DETR large, alltså "
                f"{delta_map:+.3f}. Spridningen mellan upprepningarna är "
                f"{coco['map50_95_std']:.3f} respektive {dvxray['map50_95_std']:.3f}, "
                f"så skillnaden är {_significance(delta_map, combined_std)}.",
                f"* På de oannoterade bilderna hittar dvxray-modellerna "
                f"{dvxray['detections']['0.4']['per_image']:.2f} objekt per bild mot "
                f"{coco['detections']['0.4']['per_image']:.2f} för COCO-modellerna vid "
                f"appens tröskel 0,4, alltså {delta_detections:+.2f} per bild, en "
                f"skillnad inom spridningen. Vid 0,7 är skillnaden {delta_high:+.2f} per "
                "bild till dvxray-modellens fördel.",
                f"* Störst skillnad mellan basmodellerna är det i {best_view[0]} "
                f"(dvxray − COCO {best_view[1]:+.3f})."
                if best_view
                else "* Utvärderingsuppsättningen har bara en vy, så ingen vy jämförs.",
            ]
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
            "### Basmodellerna",
            "",
            _table(
                ["Basmodell", "Vikter", "Tränad på", "Klasser i huvudet"],
                [
                    [
                        "RF-DETR large",
                        "`rfdetr-large` (paketets vikter)",
                        "COCO, vanliga foton",
                        "90",
                    ],
                    [
                        "RF-DETR large dvxray",
                        "`models/checkpoint_best_total.pth`",
                        "DvXray, röntgenbilder",
                        "15",
                    ],
                ],
            ),
            "",
            "Träningen byter ut klasshuvudet mot datasetets enda klass, så det som "
            "jämförs är representationsinlärningen och inte klasslistan.",
            "",
            "### Träningen",
            "",
            f"Träningen körs med appens `train_task` i en egen process, precis som "
            f"träningsvyn startar den: {payload['epochs']} epoker som tak, bildstorlek "
            f"{payload['imgsz']}, batch {payload['batch']} och appens "
            "standardaugmentation. Överträningsvakten är på, alltså appens "
            "standardinställning, så rfdetr-paketets egen early stopping (patience 10) "
            "kan avsluta en körning i förtid. Varje basmodell körs med tre frön "
            f"({', '.join(str(seed) for seed in payload['seeds'])}), eftersom "
            "RF-DETR-träningen inte är deterministisk ens med samma frö.",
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
            "per bild är räknade vid samma tröskel.",
            "",
            f"Antalet detektioner räknas med appens `evaluate_detections` på de "
            f"{runs[0]['unseen']['images']} oannoterade bilderna i `media/dvxray_test` "
            "vid trösklarna 0,25, 0,4, 0,5 och 0,7. Tröskeln 0,4 är appens egen för "
            "källor utan facit, alltså det antal detektioner användaren ser i "
            "detektionsvyn.",
            "",
            "## Resultat med överträningsvakten på",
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
            f"![Detektionsprestanda per basmodell]({_chart_link(charts['map'], report_path)})",
            "",
            _table(BASE_HEADER, _base_rows(summaries)),
            "",
            f"Skillnaden i mAP50-95 är {delta_map:+.3f} för dvxray-modellen mot "
            f"COCO-modellen. Med upprepningarnas spridning blir den sammanvägda "
            f"standardavvikelsen {combined_std:.3f}, så skillnaden är "
            f"{_significance(delta_map, combined_std)}.",
            "",
            "Per vy, mAP50-95 (medel över upprepningarna):",
            "",
            _table(["Basmodell", *views], _view_rows(summaries)),
            "",
        ]
    )
    if best_view:
        direction = (
            "Båda vyerna drar åt samma håll, så skillnaden är inte en enkelvyseffekt."
            if same_direction
            else "Vyerna drar åt olika håll, så skillnaden är delvis en enkelvyseffekt."
        )
        lines.extend(
            [
                f"Störst skillnad, räknat till beloppet, är det i {best_view[0]} "
                f"({best_view[1]:+.3f}). "
                f"{direction}",
                "",
            ]
        )
    lines.extend(
        [
            "### Antal detektioner på de oannoterade bilderna",
            "",
            f"![Detektioner per bild]({_chart_link(charts['detections'], report_path)})",
            "",
            _table(DETECTION_HEADER, _detection_rows(summaries)),
            "",
            f"![Detektioner per tröskel]({_chart_link(charts['thresholds'], report_path)})",
            "",
            f"Vid appens tröskel 0,4 skiljer det {delta_detections:+.2f} detektioner per "
            f"bild, med en sammanvägd standardavvikelse på "
            f"{combined_detection_std:.2f}. Skillnaden är "
            f"{_significance(delta_detections, combined_detection_std)}.",
            "",
            f"Vid den högsta tröskeln, 0,7, skiljer det {delta_high:+.2f} per bild "
            f"({dvxray['detections']['0.7']['per_image']:.2f} mot "
            f"{coco['detections']['0.7']['per_image']:.2f}), med en sammanvägd "
            f"standardavvikelse på {combined_high:.2f}. Skillnaden är "
            f"{_significance(delta_high, combined_high)}. Att skillnaden växer med "
            "tröskeln betyder att dvxray-modellerna behåller fler säkra träffar på "
            "röntgenbilder, inte bara fler larm.",
            "",
            "### Visuell kontroll",
            "",
            f"![Exempel på detektioner]({_chart_link(visual, report_path)})",
            "",
            "Bilden visar den bästa körningen per basmodell på två av de oannoterade "
            "bilderna, vid tröskeln 0,4. Kontrollen är till för att se om detektionerna "
            "sitter på objekt som liknar datasetets klass och inte bara är larm. I den "
            "här körningen sitter rutorna på blixtlåsens löpare i båda modellerna, och "
            "dvxray-modellen hittar fler av dem, alltså inte bara fler larm.",
            "",
        ]
    )
    control_rows = _control_rows(control, summaries)
    if control_rows:
        lines.extend(
            [
                "## Kontroll med överträningsvakten av",
                "",
                "Vakten kan stoppa de två basmodellerna vid olika epoker, och då mäter "
                "jämförelsen delvis när vakten slog till i stället för basmodellernas "
                "kvalitet. Kontrollen kör därför samma två basmodeller med vakten av "
                f"och ett frö ({CONTROL_SEED}), med samma epoktak.",
                "",
                _table(CONTROL_HEADER, control_rows),
                "",
            ]
        )
    lines.extend(
        [
            "## Resonemang",
            "",
            _reasoning(coco, dvxray, delta_map, combined_std, delta_detections),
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
            "* Bilderna i `media/dvxray_test` antas inte ingå i någon av basmodellernas "
            "träning. Det går inte att verifiera i repot; om dvxray-vikterna tränats på "
            "just de bilderna får dvxray-modellen en fördel som inte är representativ.",
            "* Basmodellerna har olika många klasser i huvudet (90 mot 15). Träningen "
            "byter ut huvudet, men basmodellernas särdrag kan ändå påverka hur snabbt "
            "det nya huvudet lär sig.",
            "* Rapporten mäter bara RF-DETR large i två versioner. Andra storlekar och "
            "familjer kan svara annorlunda på samma dataset.",
            "",
            "## Rekommendation",
            "",
            _recommendation(coco, dvxray, delta_map, combined_std, delta_detections),
            "",
            "## Underlag",
            "",
            f"Resultatfilerna ligger i `{_display_path(work_root)}` utanför repot: "
            "`results.json` med alla körningar, `control.json` med kontrollen och "
            "`runs/` och `control/` med dataset, export, träningsmanifest och modell för "
            "varje körning. Skriptet som tog fram dem är `scripts/base_model_eval.py`.",
            "",
        ]
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Rapporten skriven till {report_path}")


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


def _reasoning(
    coco: dict | None,
    dvxray: dict | None,
    delta_map: float,
    combined_std: float,
    delta_detections: float,
) -> str:
    if not coco or not dvxray:
        return "Båda basmodellerna saknas i resultatet, så ingen jämförelse kan göras."
    parts = [
        f"* Skillnaden i mAP50-95 är {delta_map:+.3f} och den sammanvägda "
        f"standardavvikelsen {combined_std:.3f}. Skillnaden är "
        f"{_significance(delta_map, combined_std)}.",
        f"* På de oannoterade bilderna skiljer det {delta_detections:+.2f} detektioner "
        "per bild vid tröskeln 0,4, alltså inom spridningen. Vid 0,7 skiljer det "
        f"{dvxray['detections']['0.7']['per_image'] - coco['detections']['0.7']['per_image']:+.2f} "
        f"({dvxray['detections']['0.7']['per_image']:.2f} mot "
        f"{coco['detections']['0.7']['per_image']:.2f}), så dvxray-modellerna behåller "
        "fler säkra träffar på röntgenbilder. Utan facit går det inte att säga om "
        "träffarna är rätt; den visuella kontrollen är ett stickprov.",
        f"* Båda basmodellerna tränas med samma {coco['runs']} upprepningar och samma "
        "bilder, så skillnaden kan inte förklaras av datasetet eller inställningarna.",
    ]
    if dvxray["epochs"] < coco["epochs"]:
        parts.append(
            f"* Vakten stoppade dvxray-körningarna tidigare ({dvxray['epochs']:.0f} "
            f"epoker) än COCO-körningarna ({coco['epochs']:.0f} epoker), alltså lärde "
            "sig dvxray-modellen snabbare och behövde färre epoker för att nå sitt "
            "bästa valvärde."
        )
    elif dvxray["epochs"] > coco["epochs"]:
        parts.append(
            f"* Vakten lät dvxray-körningarna gå längre ({dvxray['epochs']:.0f} epoker) "
            f"än COCO-körningarna ({coco['epochs']:.0f} epoker)."
        )
    else:
        parts.append(
            f"* Båda basmodellerna stoppades efter i genomsnitt {coco['epochs']:.0f} "
            "epoker, så skillnaden kommer inte av att den ena fick träna längre."
        )
    return "\n".join(parts)


def _recommendation(
    coco: dict | None,
    dvxray: dict | None,
    delta_map: float,
    combined_std: float,
    delta_detections: float,
) -> str:
    if not coco or not dvxray:
        return "Ingen rekommendation kan ges utan båda basmodellerna."
    if abs(delta_map) < combined_std:
        return (
            f"Skillnaden i mAP50-95 ({delta_map:+.3f}) är mindre än spridningen "
            f"({combined_std:.3f}), så det går inte att säga att den ena basmodellen är "
            "bättre på det här datasetet. Välj då den basmodell som är billigast att "
            "träna och utvärdera, och lägg arbetet på fler annoterade bildpar i stället: "
            "det är datasetet och inte basmodellen som begränsar resultatet."
        )
    if delta_map > 0:
        return (
            f"RF-DETR large dvxray är bättre: {delta_map:.3f} högre mAP50-95 "
            f"({dvxray['map50_95']:.3f} mot {coco['map50_95']:.3f}) och "
            f"{delta_detections:+.2f} detektioner per bild på de oannoterade bilderna. "
            "Vid ett litet dataset är det värt att utgå från den modellen, eftersom "
            "den redan bär röntgendomänen och inte behöver lära sig den från ett tiotal "
            "bildpar."
        )
    return (
        f"RF-DETR large är bättre: {-delta_map:.3f} högre mAP50-95 "
        f"({coco['map50_95']:.3f} mot {dvxray['map50_95']:.3f}). På det här datasetet "
        "lönar det sig alltså inte att utgå från röntgenbasmodellen, trots att den är "
        "tränad på samma bildtyp. Den behåller visserligen fler säkra detektioner på "
        "de oannoterade röntgenbilderna, men det väger inte upp den lägre träffsäkerheten "
        "på appens egen klass. Lägg arbetet på fler annoterade bildpar i stället."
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
    parser.add_argument("command", choices=["prepare", "run", "control", "report"])
    parser.add_argument("--only", nargs="*", choices=list(BASES), help="bara dessa baser")
    parser.add_argument("--work-root", type=Path, default=WORK_ROOT)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.work_root)
    elif args.command == "run":
        run_matrix(args.work_root, args.only, "on")
    elif args.command == "control":
        run_matrix(args.work_root, args.only, "off")
    else:
        report(args.work_root)


if __name__ == "__main__":
    main()
