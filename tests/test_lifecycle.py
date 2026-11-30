"""Livscykel, UI-synk och resursläckor (TASK-186)."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from xray_detector.domain.config import AppConfig
from xray_detector.ui.main_window import MainWindow

# testerna startar MainWindow och tar därför sekunder (TASK-154)
pytestmark = pytest.mark.slow


@pytest.fixture
def window(qapp, tmp_path) -> MainWindow:
    config = AppConfig()
    config.data_dir = tmp_path
    config.models_dir = tmp_path / "models"
    config.logs_dir = tmp_path / "logs"
    config.ensure_dirs()
    return MainWindow(config)


def test_closing_stops_the_scheduler_and_the_activity_filter(window, monkeypatch):
    """Schemaläggarens timer och det globala filtret ska inte leva vidare (TASK-186)."""
    scheduler = window.training_view.training_service.scheduler()
    assert scheduler._timer.isActive()
    shutdowns: list[bool] = []
    original = window.training_view.shutdown

    def recording(timeout_ms: int = 10000) -> None:
        shutdowns.append(True)
        original(timeout_ms)

    monkeypatch.setattr(window.training_view, "shutdown", recording)

    window.close()

    assert shutdowns == [True]
    assert not scheduler._timer.isActive()


def test_shutdown_removes_the_activity_filter(window, monkeypatch):
    """Det globala aktivitetsfiltret ska tas bort vid avslut (TASK-186)."""
    removed: list[object] = []
    monkeypatch.setattr(
        QApplication.instance(),
        "removeEventFilter",
        lambda obj: removed.append(obj),
        raising=False,
    )

    window.training_view.shutdown()

    assert removed == [window.training_view._activity_filter]


def test_stopping_the_detection_view_stops_the_resource_timer(window):
    """Resurstimern ska stoppas när vyn stängs (TASK-186).

    Mätningen hör till avancerat läge (TASK-199), så den slås på först.
    """
    window.set_advanced_mode(True)
    assert window.detection_view.resource_timer.isActive()

    window.detection_view.stop()

    assert not window.detection_view.resource_timer.isActive()


def test_the_settings_dialog_is_deleted_when_it_closes(qapp):
    """Stängda inställningsdialoger ska frigöras ur minnet (TASK-186)."""
    from xray_detector.ui.settings_dialog import SettingsDialog

    dialog = SettingsDialog("Test", [])

    assert dialog.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)


def test_a_dataset_change_refreshes_the_training_overview(window, monkeypatch):
    """En ändring i datasetvyn ska räknas om i träningsvyn (TASK-186)."""
    calls: list[bool] = []
    monkeypatch.setattr(
        window.training_view, "refresh_dataset_info", lambda: calls.append(True)
    )

    window.dataset_view.dataset_changed.emit()

    assert calls == [True]


def test_the_abort_button_is_enabled_when_the_job_is_queued(window):
    """Ett köat jobb ska gå att avbryta innan det startar (TASK-186)."""
    import numpy as np

    from xray_detector.domain.dataset import AnnotatedImage

    view = window.training_view
    view.dataset_store.add_samples(
        [
            AnnotatedImage(
                np.zeros((20, 30, 3), np.uint8),
                [{"class_name": "kniv", "bbox": [1, 1, 4, 4]}],
            )
        ]
    )
    view.refresh_dataset_info()
    view.run_combo.setCurrentIndex(view.run_combo.findData("night"))
    assert not view.abort_button.isEnabled()

    view._on_start()

    assert view.abort_button.isEnabled()
    view._on_abort()
    assert not view.abort_button.isEnabled()


def test_the_schedule_button_does_not_collide_with_the_bilder_tab(window):
    """Alt+S ska bara peka ut en sak: Schemalägg-knappen (TASK-186, TASK-203).

    Flikraden har Alt+B för Bilder, så träningsvyns Alt+S är ledig igen.
    """
    view = window.training_view
    view.run_combo.setCurrentIndex(view.run_combo.findData("night"))

    assert "&s" in view.start_button.text().lower()
    assert "&s" not in window.tabs.tabText(window.tabs.indexOf(window.dataset_view)).lower()


def test_leaving_fullscreen_restores_the_previous_state(window, monkeypatch):
    """F11 ska återställa fönstrets läge, inte alltid maximera (TASK-186)."""
    calls: list[str] = []
    monkeypatch.setattr(window, "showFullScreen", lambda: calls.append("fullscreen"))
    monkeypatch.setattr(window, "showMaximized", lambda: calls.append("maximized"))
    monkeypatch.setattr(window, "showNormal", lambda: calls.append("normal"))
    monkeypatch.setattr(window, "isFullScreen", lambda: False)
    monkeypatch.setattr(window, "isMaximized", lambda: False)

    window._toggle_fullscreen()
    monkeypatch.setattr(window, "isFullScreen", lambda: True)
    window._toggle_fullscreen()

    assert calls == ["fullscreen", "normal"]


# --- Kioskläge (TASK-189) ---


def test_closing_in_fullscreen_saves_the_kiosk_mode(window, monkeypatch):
    """Stängning i helskärm ska spara kioskläget (TASK-189)."""
    monkeypatch.setattr(window, "isFullScreen", lambda: True)
    monkeypatch.setattr(window, "isMaximized", lambda: False)

    window.close()

    assert window.settings.value("window/fullscreen", type=bool) is True


def test_the_window_opens_in_kiosk_mode_again(window, monkeypatch):
    """Nästa start ska öppna i helskärm när kioskläget var aktivt (TASK-189)."""
    window.settings.setValue("window/fullscreen", True)
    calls: list[str] = []
    monkeypatch.setattr(window, "showFullScreen", lambda: calls.append("fullscreen"))
    monkeypatch.setattr(window, "showMaximized", lambda: calls.append("maximized"))
    monkeypatch.setattr(window, "show", lambda: calls.append("normal"))

    window.show_window()

    assert calls == ["fullscreen"]


def test_leaving_fullscreen_starts_in_the_window_state(window, monkeypatch):
    """Efter F11 ska appen starta i vanligt eller maximerat läge (TASK-189)."""
    window.settings.setValue("window/fullscreen", False)
    window.settings.setValue("window/maximized", True)
    calls: list[str] = []
    monkeypatch.setattr(window, "showFullScreen", lambda: calls.append("fullscreen"))
    monkeypatch.setattr(window, "showMaximized", lambda: calls.append("maximized"))
    monkeypatch.setattr(window, "show", lambda: calls.append("normal"))

    window.show_window()

    assert calls == ["maximized"]
