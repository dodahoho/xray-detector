"""Regressionstester för fel funna vid granskning av TASK-178..TASK-190."""

import threading
from pathlib import Path

import numpy as np
import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent

from xray_detector.application.model_registry import ModelCatalog, is_trained
from xray_detector.application.training_history import training_runs
from xray_detector.application.training_service import TrainingService
from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.config import AppConfig
from xray_detector.domain.dataset import AnnotatedImage
from xray_detector.domain.detection import Detection
from xray_detector.domain.training import TrainConfig
from xray_detector.infrastructure.dataset_store.image_io import write_image
from xray_detector.infrastructure.dataset_store.json_io import atomic_write_json
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.infrastructure.dataset_store.yolo import write_labels
from xray_detector.infrastructure.detectors.smoothing import DetectionSmoother
from xray_detector.ui.annotation_canvas import AnnotationCanvas
from xray_detector.ui.annotation_view import AnnotationView
from xray_detector.ui.dataset_view import DatasetView
from xray_detector.ui.detection_view import DetectionView
from xray_detector.ui.main_window import MainWindow
from xray_detector.ui.settings_dialog import SettingsDialog


def _mouse(kind: QEvent.Type, pos: QPointF) -> QMouseEvent:
    button = (
        Qt.MouseButton.NoButton
        if kind == QEvent.Type.MouseMove
        else Qt.MouseButton.LeftButton
    )
    buttons = (
        Qt.MouseButton.NoButton
        if kind == QEvent.Type.MouseButtonRelease
        else Qt.MouseButton.LeftButton
    )
    return QMouseEvent(kind, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier)


def _capture(class_name: str) -> StreamFrame:
    """En bild med en detektion i den givna klassen."""
    return StreamFrame(
        source_id="left",
        frame=np.full((40, 60, 3), 120, dtype=np.uint8),
        detections=[Detection(4, 4, 24, 24, class_name, 0.9)],
        source_label="test",
    )


def test_closing_manage_models_dialog_keeps_model_section_alive(
    qapp, tmp_path, settings, monkeypatch
):
    """WA_DeleteOnClose på SettingsDialog får inte radera DetectionView.model_section."""
    cfg = AppConfig(
        data_dir=tmp_path / "data",
        models_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    cfg.ensure_dirs()
    view = DetectionView(cfg, settings)
    opened: list = []

    def open_and_close(dialog) -> None:
        dialog.show()
        opened.append(dialog)
        # sektionen kopplades loss när förra dialogen stängdes, så den måste
        # visas igen när dialogen öppnas på nytt
        assert view.model_section.isVisible(), "modellsektionen syns inte i dialogen"
        dialog.reject()

    monkeypatch.setattr(SettingsDialog, "exec", open_and_close)

    for _ in range(2):
        view._on_manage_models()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert shiboken6.isValid(view.model_section)
        view.model_section.refresh()

    assert len(opened) == 2
    view.stop()


def test_dataset_view_opens_saved_image_under_swedish_path(qapp, tmp_path, settings):
    """Dubbelklick i DatasetView ska öppna sparad bild även med å/ä/ö i sökvägen."""
    data_dir = tmp_path / "röntgen_åäö"
    cfg = AppConfig(
        data_dir=data_dir,
        models_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    cfg.ensure_dirs()
    store = DatasetStore(cfg.dataset_dir)
    store.add_samples(
        [
            AnnotatedImage(
                np.full((32, 48, 3), 120, dtype=np.uint8),
                [{"class_name": "kniv", "bbox": [4, 4, 12, 12]}],
            )
        ]
    )
    view = DatasetView(cfg, store, settings)
    view.refresh()
    view.wait_for_refresh()
    opened: list = []
    view.open_annotation_requested.connect(opened.append)

    assert view._thumbs
    view._on_thumb_double_clicked(view._thumbs[0])

    assert len(opened) == 1
    assert len(opened[0]) == 1
    assert opened[0][0].frame.shape == (32, 48, 3)


def test_free_image_name_avoids_overwriting_existing_label_stem(tmp_path):
    """En importerad img_000001.jpg får inte få sin labels/img_000001.txt överskriven."""
    store = DatasetStore(tmp_path / "ds")
    write_image(store.images_dir / "img_000001.jpg", np.zeros((20, 20, 3), np.uint8))
    write_labels(store.labels_dir / "img_000001.txt", [(0, 0.5, 0.5, 0.2, 0.2)])
    original_label = (store.labels_dir / "img_000001.txt").read_text(encoding="utf-8")

    store.add_samples(
        [
            AnnotatedImage(
                np.zeros((20, 20, 3), np.uint8),
                [{"class_name": "kniv", "bbox": [1, 1, 5, 5]}],
            )
        ]
    )

    assert (store.labels_dir / "img_000001.txt").read_text(encoding="utf-8") == original_label
    assert (store.images_dir / "img_000002.png").is_file()


def test_smoother_has_no_velocity_spike_after_missed_frames():
    """Konstant rörelse med 2 missade ramar ska ge samma hastighet, ingen 3x-spik."""
    smoother = DetectionSmoother(min_hits=1, max_missed=3)
    dt = 1 / 30
    vx = 120.0  # 4 px per frame

    def det(frame_idx: int) -> list[Detection]:
        x = 20.0 + vx * dt * frame_idx
        return [Detection(x, 10.0, x + 40.0, 50.0, "kniv", 0.9)]

    for i in range(15):
        smoother.update(det(i), dt)
    # 2 missade ramar (15 och 16)
    smoother.update([], dt)
    smoother.update([], dt)
    # återfunnen på ram 17
    shown = smoother.update(det(17), dt)

    assert len(shown) == 1
    assert abs(smoother._tracks[0].velocity[0] - vx) < 1.0


def test_model_catalog_never_collides_with_trained_prefix_on_duplicate_trained_label(tmp_path):
    """Två egna modeller med etiketten 'trained' får inte bli 'trained-2'."""
    catalog = ModelCatalog(tmp_path / "models")
    f1 = tmp_path / "a.pt"
    f2 = tmp_path / "b.pt"
    f1.write_bytes(b"1")
    f2.write_bytes(b"2")

    s1 = catalog.add_local(f1, label="trained")
    s2 = catalog.add_local(f2, label="trained")

    assert not is_trained(s1)
    assert not is_trained(s2)
    assert not s2.key.startswith("trained-")


def test_training_runs_tolerates_corrupt_field_types_in_manifest(tmp_path):
    """Felaktiga fälttyper i manifest ska inte krascha sortering eller textegenskaper."""
    trained_dir = tmp_path / "trained"
    good = trained_dir / "run_good"
    bad = trained_dir / "run_bad"
    for d in (good, bad):
        d.mkdir(parents=True)
        (d / "best.pt").write_bytes(b"w")

    atomic_write_json(
        good / "training_manifest.json",
        {
            "family": "yolo",
            "weights_relative": "best.pt",
            "started": "2026-11-28T10:00:00+00:00",
            "metrics": {"map50_95": 0.5},
        },
    )
    atomic_write_json(
        bad / "training_manifest.json",
        {
            "family": "yolo",
            "weights_relative": "best.pt",
            "started": 12345,
            "stop_reason": ["unhashable"],
            "duration_seconds": True,
            "metrics": {"map50_95": "trasig", "map50": float("inf")},
        },
    )

    runs = training_runs(trained_dir)
    assert len(runs) == 2
    for run in runs:
        _ = run.status_label
        _ = run.map50_95_text
        _ = run.duration_text
        _ = run.started_text


def test_annotation_canvas_resize_stays_within_image_bounds_and_ignores_letterbox(qapp):
    """Resize ska inte ge width+1 och drag i letterbox-kanten ska inte skapa 0x0-ruta."""
    canvas = AnnotationCanvas("Bild 1")
    canvas.resize(200, 200)
    frame = StreamFrame(
        source_id="left",
        frame=np.zeros((40, 60, 3), dtype=np.uint8),
        detections=[Detection(10, 10, 30, 30, "kniv", 1.0)],
        source_label="test",
    )
    canvas.load_frame(frame, "kniv")
    canvas.selected = canvas.rects[0]

    # Resize höger+botten långt utanför bilden
    handle = canvas._handle_points(canvas.selected.rect)["bottom_right"]
    canvas.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress, QPointF(handle)))
    canvas.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, QPointF(500, 500)))
    canvas.mouseReleaseEvent(_mouse(QEvent.Type.MouseButtonRelease, QPointF(500, 500)))

    rect = canvas.selected.rect
    assert rect.x() >= 0
    assert rect.y() >= 0
    assert rect.x() + rect.width() <= canvas.image.width()
    assert rect.y() + rect.height() <= canvas.image.height()

    # Drag enbart i den svarta letterbox-marginalen ovanför bilden (y=0..10)
    before = len(canvas.rects)
    canvas.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress, QPointF(10, 2)))
    canvas.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, QPointF(50, 10)))
    canvas.mouseReleaseEvent(_mouse(QEvent.Type.MouseButtonRelease, QPointF(50, 10)))
    assert len(canvas.rects) == before


def test_selecting_a_rect_in_one_canvas_clears_the_other(qapp, tmp_path):
    """Bara en ruta är markerad, och ritklassen följer den valda rutan (TASK-183)."""
    cfg = AppConfig(
        data_dir=tmp_path / "data",
        models_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    cfg.ensure_dirs()
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    view = AnnotationView(cfg, DatasetStore(cfg.dataset_dir), settings)
    view.load_captures([_capture("kniv"), _capture("pistol")])
    left, right = view.canvases
    left.selected = left.rects[0]
    right.selected = right.rects[0]
    right.dirty = False

    view._on_selection_changed(left.rects[0], left)

    assert right.selected is None
    assert right.rects[0].class_name == "pistol"
    assert not right.dirty
    assert view.class_combo.currentText() == "kniv"
    assert left.class_name == "kniv"
    assert right.class_name == "kniv"


def test_a_cancelled_close_lets_the_export_start_training(qapp, tmp_path):
    """En avbruten stängning får inte lämna tjänsten i stängt läge."""
    service = TrainingService()
    created: list = []
    service.create_worker = lambda config: created.append(config)
    config = TrainConfig(
        dataset_yaml=tmp_path / "data.yaml",
        weights="yolo26m.pt",
        output_dir=tmp_path / "out",
    )

    service.begin_close()
    service._on_exported(config, tmp_path / "data.yaml")
    assert created == []

    service.abort_close()
    service._on_exported(config, tmp_path / "data.yaml")
    assert created == [config]


def test_closing_window_during_export_cancels_instead_of_starting_training(
    qapp, tmp_path, monkeypatch
):
    """Stängning under pågående datasetexport får inte starta en ny träningsprocess."""
    cfg = AppConfig(
        data_dir=tmp_path / "data",
        models_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    cfg.ensure_dirs()
    win = MainWindow(cfg)
    gate = threading.Event()
    started_workers: list = []
    monkeypatch.setattr(
        win.training_view.training_service,
        "create_worker",
        lambda config: started_workers.append(config),
    )

    def slow_export() -> Path:
        gate.wait(timeout=2.0)
        return tmp_path / "data.yaml"

    train_cfg = TrainConfig(
        dataset_yaml=tmp_path / "data.yaml",
        weights="yolo26m.pt",
        output_dir=tmp_path / "out",
    )
    win.training_view._start_direct(train_cfg, slow_export)
    assert win.training_view.abort_button.isEnabled()

    gate.set()
    win.close()

    assert started_workers == []


def test_kiosk_mode_preserves_maximized_state_across_restart(qapp, tmp_path, monkeypatch):
    """Maximerat -> F11 -> stäng -> omstart i helskärm -> F11 ska återgå till maximerat."""
    cfg = AppConfig(
        data_dir=tmp_path / "data",
        models_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    cfg.ensure_dirs()
    win1 = MainWindow(cfg)
    monkeypatch.setattr(win1, "isMaximized", lambda: True)
    monkeypatch.setattr(win1, "isFullScreen", lambda: False)
    monkeypatch.setattr(win1, "showFullScreen", lambda: None)
    win1._toggle_fullscreen()
    monkeypatch.setattr(win1, "isFullScreen", lambda: True)
    monkeypatch.setattr(win1, "isMaximized", lambda: False)
    win1.close()

    win2 = MainWindow(cfg)
    calls: list[str] = []
    monkeypatch.setattr(win2, "showFullScreen", lambda: calls.append("fullscreen"))
    monkeypatch.setattr(win2, "showMaximized", lambda: calls.append("maximized"))
    monkeypatch.setattr(win2, "showNormal", lambda: calls.append("normal"))
    win2.show_window()
    monkeypatch.setattr(win2, "isFullScreen", lambda: True)
    win2._toggle_fullscreen()
    win2.close()

    assert calls == ["fullscreen", "maximized"]
