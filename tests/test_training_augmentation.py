"""Bildvariationen under träningen, per modellfamilj (TASK-177).

YOLO och RF-DETR har olika augmentationsparametrar: YOLO har mosaic och
bildblandning, RF-DETR har egen omskalning och en albumentations-pipeline.
Augmentationen ligger därför i en familjeneutral ``Augmentation`` i domain, och
mappningen till ramverkens egna namn görs av ``yolo_augmentation`` och
``rfdetr_augmentation``. Testerna täcker mappningen, överföringen till
träningsprocessen, manifestet och vyns familjeväxling.
"""

import json
import sys
import types

import numpy as np
import pytest

from xray_detector.domain.dataset import AnnotatedImage
from xray_detector.domain.training import (
    Augmentation,
    TrainConfig,
    rfdetr_augmentation,
    yolo_augmentation,
)
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.infrastructure.training.train_task import TrainArgs
from xray_detector.ui.settings_dialog import AUGMENTATION_KEY, AugmentationSection, augmentation
from xray_detector.ui.training_view import TrainingView


def _view(config, settings) -> TrainingView:
    return TrainingView(config, DatasetStore(config.dataset_dir), settings)


def _sample() -> AnnotatedImage:
    return AnnotatedImage(
        np.zeros((20, 30, 3), np.uint8),
        [{"class_name": "kniv", "bbox": [1, 1, 4, 4]}],
    )


def _args(tmp_path, **overrides) -> TrainArgs:
    values = {
        "dataset": str(tmp_path / "data.yaml"),
        "weights": "yolo26n.pt",
        "epochs": 5,
        "imgsz": 640,
        "batch": 16,
        "device": "cpu",
        "output_path": tmp_path / "out",
        "overfitting_guard": "off",
    }
    values.update(overrides)
    return TrainArgs(**values)


# --- Augmentationen i domain ---


def test_the_defaults_keep_the_yolo_values_chosen_for_xray():
    """Utan egna val ska en körning bete sig som före TASK-177 (TASK-92)."""
    defaults = Augmentation()

    assert defaults.mosaic == 0.3
    assert defaults.close_mosaic == 15
    assert defaults.degrees == 30
    assert defaults.translate == 0.1
    assert defaults.scale == 0.5
    assert defaults.fliplr == 0.5
    assert defaults.flipud == 0.0
    assert defaults.hsv_h == 0.015
    assert defaults.hsv_s == 0.2
    assert defaults.hsv_v == 0.4


def test_yolo_gets_every_augmentation_parameter():
    values = yolo_augmentation(
        Augmentation(
            mosaic=0.0,
            close_mosaic=0,
            scale=0.2,
            translate=0.05,
            degrees=15,
            shear=2.0,
            perspective=0.0005,
            fliplr=0.0,
            flipud=0.5,
            hsv_h=0.0,
            hsv_s=0.0,
            hsv_v=0.0,
            mixup=0.1,
            cutmix=0.2,
            copy_paste=0.3,
        )
    )

    assert values == {
        "mosaic": 0.0,
        "close_mosaic": 0,
        "scale": 0.2,
        "translate": 0.05,
        "degrees": 15,
        "shear": 2.0,
        "perspective": 0.0005,
        "fliplr": 0.0,
        "flipud": 0.5,
        "hsv_h": 0.0,
        "hsv_s": 0.0,
        "hsv_v": 0.0,
        "mixup": 0.1,
        "cutmix": 0.2,
        "copy_paste": 0.3,
    }


def test_rfdetr_keeps_its_own_pipeline_until_custom_augmentation_is_chosen():
    """albumentations är ett valfritt extra och ska inte krävas i onödan."""
    values = rfdetr_augmentation(Augmentation(scale_jitter=False))

    assert values == {"scale_jitter": False}


def test_rfdetr_native_flip_can_be_turned_off_without_albumentations():
    """En tom aug_config stänger av rfdetr:s egen spegling (TASK-177).

    Den egna torchvision-vägen har bara RandomHorizontalFlip(p=0.5), och en tom
    aug_config hoppar över den utan att albumentations behövs.
    """
    assert rfdetr_augmentation(Augmentation(native_flip=False)) == {
        "scale_jitter": True,
        "aug_config": {},
    }
    assert "aug_config" not in rfdetr_augmentation(Augmentation())


def test_rfdetr_custom_augmentation_builds_an_albumentations_pipeline():
    values = rfdetr_augmentation(
        Augmentation(
            custom=True,
            fliplr=0.5,
            flipud=0.0,
            degrees=30,
            scale=0.5,
            translate=0.1,
            shear=0.0,
            perspective=0.0,
            hsv_h=0.015,
            hsv_s=0.2,
            hsv_v=0.4,
        )
    )

    config = values["aug_config"]
    # YOLO:s andelar skalas till albumentations enheter: grader och 0-255
    assert config["Affine"] == {
        "scale": (0.5, 1.5),
        "translate_percent": (-0.1, 0.1),
        "rotate": (-30, 30),
        "p": 1.0,
    }
    assert config["HorizontalFlip"] == {"p": 0.5}
    assert "VerticalFlip" not in config
    assert config["HueSaturationValue"] == {
        "hue_shift_limit": 3,
        "sat_shift_limit": 51,
        "val_shift_limit": 102,
        "p": 1.0,
    }


def test_rfdetr_custom_augmentation_with_every_field_at_zero_disables_it():
    """En tom pipeline är rfdetr:s sätt att stänga av augmentationen."""
    values = rfdetr_augmentation(
        Augmentation(
            custom=True,
            fliplr=0.0,
            degrees=0.0,
            scale=0.0,
            translate=0.0,
            hsv_h=0.0,
            hsv_s=0.0,
            hsv_v=0.0,
        )
    )

    assert values["aug_config"] == {}


def test_an_unreadable_augmentation_falls_back_to_the_defaults():
    assert Augmentation.from_json("inte json") == Augmentation()
    assert Augmentation.from_json("") == Augmentation()
    assert Augmentation.from_json("[1, 2]") == Augmentation()


def test_a_partial_augmentation_keeps_the_defaults_for_the_missing_fields():
    values = Augmentation.from_json('{"mosaic": 0.0, "custom": true}')

    assert values.mosaic == 0.0
    assert values.custom is True
    assert values.degrees == Augmentation().degrees


# --- Överföringen till träningsprocessen ---


def test_the_worker_passes_the_augmentation_to_the_training_process(tmp_path):
    from xray_detector.infrastructure.training.trainer import TrainingWorker

    config = TrainConfig(
        dataset_yaml=tmp_path / "d.yaml",
        weights="yolo26n.pt",
        output_dir=tmp_path / "o",
        augmentation=Augmentation(mosaic=0.0, degrees=0.0),
    )
    command = TrainingWorker(config).command()

    sent = Augmentation.from_json(command[command.index("--augmentation") + 1])
    assert sent.mosaic == 0.0
    assert sent.degrees == 0.0


def test_yolo_training_passes_the_augmentation_to_model_train(monkeypatch, tmp_path):
    calls: list[dict] = []

    class _FakeYolo:
        def __init__(self, weights):
            self.weights = weights

        def add_callback(self, name, callback):
            pass

        def train(self, **kwargs):
            calls.append(kwargs)

    fake = types.ModuleType("ultralytics")
    fake.YOLO = _FakeYolo
    monkeypatch.setitem(sys.modules, "ultralytics", fake)
    from xray_detector.infrastructure.training.progress import ProgressReporter
    from xray_detector.infrastructure.training.train_task import _train_yolo

    _train_yolo(
        _args(
            tmp_path,
            augmentation=Augmentation(mosaic=0.0, degrees=0.0, mixup=0.2, copy_paste=0.1),
        ),
        "cpu",
        ProgressReporter(emit=lambda line: None),
    )

    assert calls[0]["mosaic"] == 0.0
    assert calls[0]["degrees"] == 0.0
    assert calls[0]["mixup"] == 0.2
    assert calls[0]["copy_paste"] == 0.1


def test_rfdetr_training_passes_the_augmentation_to_train(monkeypatch, tmp_path):
    trained: list[dict] = []

    class _FakeNano:
        def __init__(self, **kwargs):
            pass

        def train(self, **kwargs):
            trained.append(kwargs)

    fake = types.ModuleType("rfdetr")
    fake.RFDETRNano = _FakeNano
    monkeypatch.setitem(sys.modules, "rfdetr", fake)
    from xray_detector.infrastructure.training.train_task import _train_rfdetr

    _train_rfdetr(
        _args(
            tmp_path,
            family="rfdetr",
            weights="rfdetr-nano",
            augmentation=Augmentation(scale_jitter=False, custom=True, fliplr=0.25),
        ),
        "cpu",
    )

    assert trained[0]["scale_jitter"] is False
    assert trained[0]["aug_config"]["HorizontalFlip"] == {"p": 0.25}


def test_train_task_rejects_custom_rfdetr_augmentation_without_albumentations(
    monkeypatch, tmp_path, capsys
):
    """CLI:t får samma tydliga fel som vyn i stället för en traceback (TASK-177)."""
    import importlib.util

    from xray_detector.infrastructure.training import train_task

    real = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *args, **kwargs: None
        if name == "albumentations"
        else real(name, *args, **kwargs),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "train_task",
            "--dataset",
            str(tmp_path / "ds"),
            "--weights",
            "rfdetr-small",
            "--output",
            str(tmp_path / "out"),
            "--family",
            "rfdetr",
            "--augmentation",
            Augmentation(custom=True).to_json(),
        ],
    )

    with pytest.raises(SystemExit) as exit_info:
        train_task.main()

    assert exit_info.value.code == 2
    assert "albumentations" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


# --- Manifestet ---


def test_the_manifest_records_the_augmentation(tmp_path):
    from xray_detector.infrastructure.training.train_task import (
        MANIFEST_NAME,
        _RunState,
        _write_manifest,
    )

    run_dir = tmp_path / "korning"
    weights = run_dir / "yolo" / "weights" / "best.pt"
    weights.parent.mkdir(parents=True)
    weights.write_bytes(b"vikter")

    _write_manifest(
        _args(run_dir, augmentation=Augmentation(mosaic=0.0, degrees=0.0)),
        run_dir,
        _RunState(status="completed"),
    )

    manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest["hyperparameters"]["mosaic"] == 0.0
    assert manifest["hyperparameters"]["degrees"] == 0.0
    assert manifest["hyperparameters"]["optimizer"] == "AdamW"


def test_the_rfdetr_manifest_records_the_augmentation(tmp_path):
    from xray_detector.infrastructure.training.train_task import (
        MANIFEST_NAME,
        _RunState,
        _write_manifest,
    )

    run_dir = tmp_path / "korning"
    weights = run_dir / "rfdetr" / "checkpoint_best_total.pth"
    weights.parent.mkdir(parents=True)
    weights.write_bytes(b"vikter")

    _write_manifest(
        _args(
            run_dir,
            family="rfdetr",
            weights="rfdetr-nano",
            augmentation=Augmentation(scale_jitter=False),
        ),
        run_dir,
        _RunState(status="completed"),
    )

    manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest["hyperparameters"]["scale_jitter"] is False
    assert "aug_config" not in manifest["hyperparameters"]


def test_the_rfdetr_manifest_records_the_native_flip(tmp_path):
    """En avstängd spegling syns som en tom aug_config i manifestet (TASK-177)."""
    from xray_detector.infrastructure.training.train_task import (
        MANIFEST_NAME,
        _RunState,
        _write_manifest,
    )

    run_dir = tmp_path / "korning"
    weights = run_dir / "rfdetr" / "checkpoint_best_total.pth"
    weights.parent.mkdir(parents=True)
    weights.write_bytes(b"vikter")

    _write_manifest(
        _args(
            run_dir,
            family="rfdetr",
            weights="rfdetr-nano",
            augmentation=Augmentation(native_flip=False),
        ),
        run_dir,
        _RunState(status="completed"),
    )

    manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest["hyperparameters"]["aug_config"] == {}


# --- Träningsvyn ---


def test_the_section_disables_the_fields_the_family_cannot_use(qapp, settings):
    """YOLO:s fält är avstängda för RF-DETR, och tvärtom (TASK-177)."""
    rfdetr = AugmentationSection(settings, "rfdetr")

    assert not rfdetr.mosaic.isEnabled()
    assert not rfdetr.close_mosaic.isEnabled()
    assert rfdetr.scale_jitter.isEnabled()
    # rfdetr:s egen väg har horisontell spegling men ingen vertikal
    assert rfdetr.native_flip.isEnabled()
    assert rfdetr.custom.isEnabled()
    # RF-DETR använder de gemensamma fälten först med egen pipeline
    assert not rfdetr.degrees.isEnabled()
    assert not rfdetr.flipud.isEnabled()

    rfdetr.custom.setChecked(True)
    assert rfdetr.degrees.isEnabled()
    assert rfdetr.flipud.isEnabled()
    # med egen pipeline tar fälten över speglingen
    assert not rfdetr.native_flip.isEnabled()

    yolo = AugmentationSection(settings, "yolo")
    assert yolo.mosaic.isEnabled()
    assert not yolo.scale_jitter.isEnabled()
    assert not yolo.native_flip.isEnabled()
    assert not yolo.custom.isEnabled()


def test_the_section_saves_the_values_for_the_run(qapp, settings):
    section = AugmentationSection(settings, "yolo")

    section.mosaic.setValue(0.0)
    section.degrees.setValue(0.0)
    section.mixup.setValue(0.2)

    saved = augmentation(settings)
    assert saved.mosaic == 0.0
    assert saved.degrees == 0.0
    assert saved.mixup == 0.2
    assert AugmentationSection(settings, "yolo").mosaic.value() == 0.0


def test_the_view_passes_the_augmentation_to_the_run(qapp, config, settings):
    service = DatasetStore(config.dataset_dir)
    service.add_samples([_sample()])
    settings.setValue(AUGMENTATION_KEY, Augmentation(mosaic=0.0, degrees=0.0).to_json())
    view = _view(config, settings)
    started = []
    view._start_direct = lambda cfg, export: started.append(cfg)

    view._on_start()

    assert started
    assert started[0].augmentation.mosaic == 0.0
    assert started[0].augmentation.degrees == 0.0


def test_the_view_rejects_custom_rfdetr_augmentation_without_albumentations(
    qapp, config, settings, monkeypatch
):
    """Den egna pipelinen kräver albumentations, så felet syns före start."""
    import importlib.util

    real = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *args, **kwargs: None
        if name == "albumentations"
        else object()
        if name == "rfdetr"
        else real(name, *args, **kwargs),
    )
    service = DatasetStore(config.dataset_dir)
    service.add_samples([_sample()])
    settings.setValue(AUGMENTATION_KEY, Augmentation(custom=True).to_json())
    view = _view(config, settings)
    view.model_combo.setCurrentIndex(view.model_combo.findData("rfdetr-small"))
    messages = []
    view.status_changed.connect(messages.append)
    started = []
    view.training_service.create_worker = lambda cfg: started.append(cfg)

    view._on_start()

    assert not started
    assert messages and "albumentations" in messages[0]
