"""Ateranslutningsknapp perstrompanel (TASK-19)."""

import pytest

from xray_detector.ui.stream_panel import StreamPanel


@pytest.fixture
def panel(qapp):
    panel = StreamPanel("left")
    panel.show()
    qapp.processEvents()
    return panel


def set_active(panel, kind, value):
    panel._active = (kind, value)


def test_first_loss_auto_retries_without_button(panel):
    emitted = []
    panel.source_requested.connect(lambda sid, kind, value, mode=None: emitted.append((kind, value)))
    set_active(panel, "uvc", 0)
    panel.show_source_lost()
    assert panel.lost_widget.isVisible()
    assert not panel.retry_button.isVisible()
    assert "f\u00f6rs\u00f6k 1/3" in panel.lost_label.text()
    assert panel._retry_timer.isActive(), "automatiskt aterforsok schemalades inte"
    panel._on_retry()  # utlos timern
    assert emitted == [("uvc", 0)], "aterforsoket emitterar senaste kallval"


def test_after_max_retries_button_appears(panel):
    emitted = []
    panel.source_requested.connect(lambda sid, kind, value, mode=None: emitted.append((kind, value)))
    set_active(panel, "uvc", 1)
    panel.show_source_lost()  # forsok 1 (auto)
    assert panel._retry_timer.isActive()
    panel.show_source_lost()  # forsok 2 (auto)
    panel.show_source_lost()  # forsok 3 -> knapp
    assert panel.retry_button.isVisible()
    assert "3" in panel.lost_label.text()
    assert not panel._retry_timer.isActive(), "ingen ateranslutning schemalaggs efter sista forsoket"
    panel.retry_button.click()
    assert emitted[-1] == ("uvc", 1)


def test_a_new_source_cancels_the_scheduled_retry(panel):
    """Ett källbyte ska avbryta en schemalagd återanslutning (TASK-180)."""
    set_active(panel, "uvc", 0)
    panel.show_source_lost()
    assert panel._retry_timer.isActive()

    panel.source_combo.setCurrentIndex(0)  # "Ingen videokälla"
    panel._on_source_changed()

    assert not panel._retry_timer.isActive()


def test_pause_cancels_the_scheduled_retry(panel):
    """En träningspaus får inte tända kameran igen (TASK-180)."""
    set_active(panel, "uvc", 0)
    panel.show_source_lost()
    assert panel._retry_timer.isActive()

    panel.show_paused()

    assert not panel._retry_timer.isActive()


def test_incoming_frame_resets_connection_state(panel):
    from tests.conftest import synthetic_frame
    from xray_detector.domain.capture import StreamFrame

    set_active(panel, "uvc", 0)
    panel.show_source_lost()
    panel.show_frame(StreamFrame("left", synthetic_frame(), [], "kamera", sequence=1))
    assert panel._lost_attempts == 0
    assert panel.display.isVisible()
    assert not panel.lost_widget.isVisible()


def test_retry_without_source_keeps_message(panel):
    set_active(panel, "none", None)
    panel.show_source_lost()
    panel.show_source_lost()
    panel.show_source_lost()
    panel.retry_button.click()
    # ingen kalla aktiv: meddelandet stannar, inget anrop emitteras
    assert panel.lost_widget.isVisible()


def test_detection_view_routes_source_lost_to_panel(qapp):
    import tempfile
    from pathlib import Path

    from PySide6.QtCore import QSettings

    from xray_detector.domain.config import AppConfig
    from xray_detector.ui.detection_view import DetectionView

    tmp = Path(tempfile.mkdtemp())
    config = AppConfig()
    config.data_dir = tmp
    config.ensure_dirs()
    view = DetectionView(config, QSettings(str(tmp / "s.ini"), QSettings.Format.IniFormat))
    view._on_source_lost("left")
    assert view.left._lost_attempts == 1
