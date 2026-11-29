"""Modelladdning vid uppstart, modellbyte och paus (TASK-180)."""

import pytest
from PySide6.QtCore import QSettings

from tests.conftest import FakeDetector, synthetic_frame
from xray_detector.application import model_registry
from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.config import AppConfig
from xray_detector.ui.detection_view import DetectionView


@pytest.fixture
def created(monkeypatch):
    """Fångar vilka modeller som laddas, utan att läsa några vikter."""
    calls = []

    def create(spec, threshold):
        calls.append(spec.key)
        return FakeDetector()

    monkeypatch.setattr(model_registry, "create_detector", create)
    return calls


def _view(qapp, tmp_path) -> DetectionView:
    config = AppConfig()
    config.data_dir = tmp_path
    config.ensure_dirs()
    return DetectionView(
        config, QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    )


def _finish(view: DetectionView, qapp) -> None:
    view.wait_for_background()
    qapp.processEvents()


def test_the_default_model_is_loaded_when_the_view_is_shown(qapp, tmp_path, created):
    """Standardmodellen ska laddas vid uppstart, inte först vid ett modellbyte."""
    view = _view(qapp, tmp_path)

    view.show()
    qapp.processEvents()
    _finish(view, qapp)

    assert created == [view.config.default_model]
    assert view.detector is not None
    view.close()


def test_a_removed_model_falls_back_to_the_first_available(qapp, tmp_path, created, monkeypatch):
    """En borttagen modell ska ersättas av en reservmodell (TASK-180)."""
    view = _view(qapp, tmp_path)
    view.restore_settings()
    _finish(view, qapp)
    removed = view.model_combo.currentData()
    created.clear()
    remaining = [
        spec
        for spec in model_registry.available_models(
            view.config.models_dir, view.config.trained_dir
        )
        if spec.key != removed
    ]
    monkeypatch.setattr(model_registry, "available_models", lambda *args: remaining)

    view._on_models_changed()
    _finish(view, qapp)

    assert view.model_combo.currentData() != removed
    assert created == [view.model_combo.currentData()]
    assert view.detector is not None


def test_a_late_model_load_is_discarded_while_paused(qapp, tmp_path, created):
    """En modell som blir klar efter pausen får inte kopplas in (TASK-180)."""
    view = _view(qapp, tmp_path)
    view.restore_settings()
    _finish(view, qapp)
    created.clear()

    view.pause_detection()
    view._on_model_changed()
    _finish(view, qapp)

    assert created, "modellen laddades inte"
    assert view.detector is None


def test_frames_are_ignored_while_paused(qapp, tmp_path, created):
    """En ram som hann iväg före pausen får inte skriva över pausmeddelandet."""
    view = _view(qapp, tmp_path)
    view.pause_detection()

    view._on_frame(StreamFrame("left", synthetic_frame(), [], "kamera", sequence=1))

    assert view.left.latest is None


def test_an_empty_model_list_detaches_the_detector(qapp, tmp_path, created, monkeypatch):
    """En tom modellista ska lämna strömmen utan detektor i stället för en borttagen (TASK-180)."""
    view = _view(qapp, tmp_path)
    view.show()
    qapp.processEvents()
    _finish(view, qapp)
    assert view.detector is not None

    monkeypatch.setattr(model_registry, "available_models", lambda *args: [])
    view._on_models_changed()

    assert view.model_combo.count() == 0
    assert view.detector is None
    assert view._loaded_key is None
