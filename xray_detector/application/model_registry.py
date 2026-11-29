"""Modellistan och detektorerna bakom den (TASK-50, TASK-81).

Standardmodellerna ligger i MODEL_SPECS, men listan ägs av models/models.json
när filen finns: användaren lägger till, byter namn på och tar bort modeller i
de globala inställningarna, och då skrivs filen. Vikterna anges relativt
models_dir, så listan följer med när katalogen pekas om i config.yaml.
"""

import contextlib
import os
import shutil
import tempfile
import urllib.request
from dataclasses import dataclass, replace
from json import load as json_load
from pathlib import Path
from urllib.parse import urlparse

from xray_detector.application.training_history import training_runs
from xray_detector.infrastructure.dataset_store.json_io import atomic_write_json
from xray_detector.infrastructure.detectors.base import BaseDetector, cuda_device_label

CATALOG_NAME = "models.json"
CATALOG_VERSION = 1
#: nyckelprefix för en egentränad modell; träningskörningens manifest äger den
TRAINED_KEY_PREFIX = "trained-"
#: bara ordet "trained" får inte heller bli en egen modell: då blir nästa
#: duplikat "trained-2" och ser ut som en träningskörning (TASK-185)
TRAINED_KEY = TRAINED_KEY_PREFIX.removesuffix("-")
# viktfilens ändelse avgör vilken detektor som laddar den
FAMILY_BY_SUFFIX = {".pt": "yolo", ".pth": "rfdetr"}
FAMILIES = tuple(FAMILY_BY_SUFFIX.values())
DOWNLOAD_TIMEOUT_S = 60


@dataclass(frozen=True)
class ModelSpec:
    key: str
    label: str
    family: str
    weights: str
    #: basmodellens visningsnamn för en egen tränad modell (TASK-108)
    base_name: str = ""


MODEL_SPECS: list[ModelSpec] = [
    ModelSpec("yolo26n", "YOLO26 nano", "yolo", "yolo26n.pt"),
    ModelSpec("yolo26s", "YOLO26 small", "yolo", "yolo26s.pt"),
    ModelSpec("yolo26m", "YOLO26 medium", "yolo", "yolo26m.pt"),
    ModelSpec("rfdetr-nano", "RF-DETR nano", "rfdetr", "rfdetr-nano"),
    ModelSpec("rfdetr-small", "RF-DETR small", "rfdetr", "rfdetr-small"),
    ModelSpec("rfdetr-medium", "RF-DETR medium", "rfdetr", "rfdetr-medium"),
    ModelSpec("rfdetr-large", "RF-DETR large", "rfdetr", "rfdetr-large"),
]


def family_for(path: Path) -> str | None:
    """Modellfamiljen ur viktfilens ändelse; None för en okänd typ."""
    return FAMILY_BY_SUFFIX.get(Path(path).suffix.lower())


def _resolve_weights(weights: str, models_dir: Path) -> str:
    """Viktfiler ligger under models_dir; RF-DETR:s storleksnamn lämnas orörda."""
    if family_for(Path(weights)) is None:
        return weights
    return str(Path(models_dir) / weights)


def _slug(text: str) -> str:
    """Nyckel ur ett visningsnamn: gemener, bindestreck i stället för mellanslag."""
    cleaned = "".join(char.lower() if char.isalnum() else "-" for char in text)
    return "-".join(part for part in cleaned.split("-") if part) or "modell"


def _unique_key(label: str, taken: set[str]) -> str:
    base = _slug(label)
    if base == TRAINED_KEY or base.startswith(TRAINED_KEY_PREFIX):
        # en egen modell får aldrig se ut som en tränad körning: då hade den
        # behandlats som en körning och kunnat radera fel post (TASK-185)
        base = f"model-{base}"
    key = base
    index = 2
    while key in taken:
        key = f"{base}-{index}"
        index += 1
    return key


def _label(label: str | None, fallback: str) -> str:
    """Etiketten, eller filstammen när den är tom (TASK-185)."""
    return (label or "").strip() or fallback


def _spec_from_entry(entry) -> ModelSpec | None:
    """En post ur models.json; None när posten inte är en komplett modell."""
    if not isinstance(entry, dict):
        return None
    try:
        key = str(entry["key"])
        label = str(entry["label"])
        family = str(entry["family"])
        weights = str(entry["weights"])
    except KeyError:
        return None
    if not key or not label or family not in FAMILIES:
        return None
    return ModelSpec(key=key, label=label, family=family, weights=weights)


class ModelCatalog:
    """Användarens modellista i models/models.json (TASK-81).

    Filen är källan när den finns; annars gäller MODEL_SPECS och filen skrivs
    först när listan ändras. En trasig fil faller tillbaka på standardlistan i
    stället för att appen startar utan modeller.
    """

    def __init__(self, models_dir: Path) -> None:
        self.models_dir = Path(models_dir)
        self.path = self.models_dir / CATALOG_NAME

    def specs(self) -> list[ModelSpec]:
        """Modellerna i listan; standardlistan när filen saknas eller är trasig."""
        entries = self._read()
        return list(MODEL_SPECS) if entries is None else entries

    def save(self, specs: list[ModelSpec]) -> None:
        """Skriver listan; base_name hör till tränade modeller och sparas inte."""
        atomic_write_json(
            self.path,
            {
                "version": CATALOG_VERSION,
                "models": [
                    {
                        "key": spec.key,
                        "label": spec.label,
                        "family": spec.family,
                        "weights": spec.weights,
                    }
                    for spec in specs
                ],
            },
        )

    def add_local(self, source: Path, label: str | None = None) -> ModelSpec:
        """Kopierar en viktfil till models_dir och lägger till den i listan."""
        source = Path(source)
        family = family_for(source)
        if family is None:
            raise ValueError(f"Okänd vikttyp: {source.name}")
        if not source.is_file():
            raise ValueError(f"Filen finns inte: {source}")
        target = self._free_path(source.name)
        shutil.copy2(source, target)
        return self._append(target.name, _label(label, source.stem), family)

    def add_from_url(self, url: str, label: str | None = None) -> ModelSpec:
        """Laddar ner en viktfil till models_dir och lägger till den i listan.

        Bara http och https tillåts, filen strömmas till en temporärfil som
        byts ut atomärt, och en avbruten nedladdning lämnar inget kvar
        (TASK-185).
        """
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError(f"Adressen måste vara http eller https: {url}")
        name = Path(parsed.path).name
        family = family_for(Path(name))
        if family is None:
            raise ValueError(f"Adressen pekar inte på en viktfil: {url}")
        target = self._free_path(name)
        self._download(url, target)
        return self._append(target.name, _label(label, Path(name).stem), family)

    def _download(self, url: str, target: Path) -> None:
        """Strömmar ner filen till en temporärfil och byter ut målet atomärt."""
        handle, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".part")
        try:
            with os.fdopen(handle, "wb") as file:
                with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_S) as response:
                    shutil.copyfileobj(response, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(tmp_name, target)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise

    def remove(self, key: str) -> None:
        """Tar bort modellen ur listan; viktfilen ligger kvar i models_dir."""
        self.save([spec for spec in self.specs() if spec.key != key])

    def rename(self, key: str, label: str) -> None:
        """Byter visningsnamn; nyckeln och viktfilen är oförändrade."""
        label = label.strip()
        if not label:
            raise ValueError("Visningsnamnet får inte vara tomt")
        self.save(
            [
                replace(spec, label=label) if spec.key == key else spec
                for spec in self.specs()
            ]
        )

    def _read(self) -> list[ModelSpec] | None:
        if not self.path.exists():
            return None
        try:
            with open(self.path, encoding="utf-8") as file:
                payload = json_load(file)
        except (OSError, ValueError):
            return None
        entries = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(entries, list):
            return None
        specs = []
        for entry in entries:
            spec = _spec_from_entry(entry)
            if spec is not None:
                specs.append(spec)
        return specs

    def _append(self, weights: str, label: str, family: str) -> ModelSpec:
        specs = self.specs()
        spec = ModelSpec(
            key=_unique_key(label, {existing.key for existing in specs}),
            label=label,
            family=family,
            weights=weights,
        )
        self.save([*specs, spec])
        return spec

    def _free_path(self, name: str) -> Path:
        """Ledig sökväg under models_dir; en befintlig vikt skrivs aldrig över."""
        self.models_dir.mkdir(parents=True, exist_ok=True)
        target = self.models_dir / name
        index = 2
        while target.exists():
            target = self.models_dir / f"{Path(name).stem}_{index}{Path(name).suffix}"
            index += 1
        return target


def create_detector(
    spec: ModelSpec,
    confidence_threshold: float,
) -> BaseDetector:
    """Skapar detektorn för en modell; klassnamnen läses ur modellen (TASK-52)."""
    if spec.family == "yolo":
        # ultralytics är tungt och valfritt, så det laddas först när modellen skapas
        from xray_detector.infrastructure.detectors.yolo_detector import (  # noqa: PLC0415
            YoloDetector,
        )

        return YoloDetector(spec.weights, confidence_threshold)
    if spec.family == "rfdetr":
        # rfdetr är ett valfritt extra, så det laddas först när modellen skapas
        from xray_detector.infrastructure.detectors.rfdetr_detector import (  # noqa: PLC0415
            RfDetrDetector,
        )

        return RfDetrDetector(spec.weights, confidence_threshold)
    raise ValueError(f"Okänd modellfamilj: {spec.family}")


def base_models(models_dir: Path) -> list[ModelSpec]:
    """Modellerna i listan med YOLO-vikterna under models_dir (TASK-50, TASK-81).

    Ultralytics laddar ner en saknad vikt till den sökväg den får, så
    basvikterna hamnar i models/ i stället för i arbetskatalogen. RF-DETR
    bygger modellen ur paketet och behåller därför sitt storleksnamn.
    """
    return [
        replace(spec, weights=_resolve_weights(spec.weights, models_dir))
        for spec in ModelCatalog(models_dir).specs()
    ]


def trained_models(trained_dir: Path) -> list[ModelSpec]:
    """Listar egentränade modeller utifrån training_manifest.json under models/trained/.

    Manifestet läses av training_history, så ett nytt fält bara behöver läggas
    till på ett ställe för att synas i både modellväljaren och historiken
    (TASK-138). Ett manifest utan visningsnamn hoppas över: väljaren kan inte
    visa en post utan etikett.
    """
    specs = [
        ModelSpec(
            key=f"{TRAINED_KEY_PREFIX}{run.run_id}",
            label=run.name,
            family=run.family,
            weights=str(run.weights),
            base_name=run.base_name,
        )
        for run in training_runs(Path(trained_dir))
        if run.name
    ]
    return sorted(specs, key=lambda spec: spec.key)


def is_trained(spec: ModelSpec) -> bool:
    """En egentränad modell ägs av sitt träningsmanifest, inte av models.json."""
    return spec.key.startswith(TRAINED_KEY_PREFIX)


def trained_run_id(spec: ModelSpec) -> str | None:
    """Körnings-id bakom en egentränad modells nyckel; None för en basmodell (TASK-119)."""
    if not is_trained(spec):
        return None
    return spec.key[len(TRAINED_KEY_PREFIX):]


def available_models(models_dir: Path, trained_dir: Path) -> list[ModelSpec]:
    """Alla modeller appen kan använda: basmodellerna plus de egentränade (TASK-115).

    Detektionsvyns väljare och modellistan i de globala inställningarna bygger
    sina listor härifrån, så de visar samma modeller.
    """
    return [*base_models(models_dir), *trained_models(trained_dir)]


def device_status() -> str:
    """Enhetsraden i detektionsvyn, byggd på cuda_device_label (TASK-139).

    Färgen hör till vyn och sätts av ui/colors.device_color, så den här
    modulen slipper känna till CSS.
    """
    return f"Enhet: {cuda_device_label()}"
