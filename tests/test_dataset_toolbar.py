"""Datasetvyns översta rad och datasetåtgärderna i dess inställningar (TASK-200).

Raden ovanför bilderna var två: en med knapparna och en med filtren. Nu är det
en rad med filtren och sorteringen till vänster och Ta bort markerade,
Inställningar och temaknappen till höger. De övriga knapparna rör hela
datasetet och ligger i vyens inställningar.
"""

import pytest
from PySide6.QtWidgets import QLabel

from xray_detector.ui.main_window import MainWindow
from xray_detector.ui.settings_dialog import DatasetActionSection, SettingsDialog

# testerna startar MainWindow och tar därför sekunder (TASK-154)
pytestmark = pytest.mark.slow


@pytest.fixture
def window(qapp, config):
    window = MainWindow(config)
    yield window
    window.detection_view.wait_for_background()
    window.dataset_view.wait_for_refresh()
    window.close()


def _top_row(view):
    """Vyns översta rad, där filtren, sorteringen och knapparna ligger."""
    return view.layout().itemAt(0).layout()


def _row_widgets(view) -> list:
    row = _top_row(view)
    return [row.itemAt(index).widget() for index in range(row.count())]


def _open_settings(monkeypatch, button) -> SettingsDialog:
    """Klickar på knappen och fångar dialogen i stället för att öppna den modalt."""
    opened: list = []
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: opened.append(self))
    button.click()
    assert len(opened) == 1
    return opened[0]


def _close_on_exec(monkeypatch) -> None:
    """Låter dialogen stängas direkt, så vyn hinner ta tillbaka sina knappar."""
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: self.finished.emit(0))


def test_the_view_has_one_row_and_then_the_images(window):
    """De två raderna ligger nu på samma rad (TASK-200)."""
    view = window.dataset_view

    assert view.layout().count() == 2
    assert _top_row(view) is not None
    assert view.layout().itemAt(1).widget() is view.scroll


def test_the_row_starts_with_the_filters_and_ends_with_the_buttons(window):
    """Filtren och sorteringen till vänster, knapparna till höger (TASK-200)."""
    view = window.dataset_view
    widgets = _row_widgets(view)
    labels = [widget.text() for widget in widgets if isinstance(widget, QLabel)]

    assert labels == ["Klass:", "Bildtyp:", "till", "Sortering:"]
    assert widgets.index(view.class_combo) == 1
    # sorteringen står efter datumintervallets sista fält
    assert widgets.index(view.date_to) < widgets.index(view.sort_combo)
    # raden bryts med en stretch, så knapparna ligger till höger
    sort_index = widgets.index(view.sort_combo)
    assert widgets[sort_index + 1] is None
    assert widgets[sort_index + 2] is view.delete_button
    assert widgets[-3:] == [view.delete_button, view.settings_button, view.theme_toggle]


def test_the_dataset_actions_left_the_row(window):
    """Utöka, återställ, exporter, import och klassrensning ligger inte kvar."""
    view = window.dataset_view
    row_widgets = _row_widgets(view)

    for widget in (
        view.variation_button,
        view.reset_button,
        view.export_coco_button,
        view.export_yolo_button,
        view.import_button,
        view.unused_classes_button,
    ):
        assert widget not in row_widgets, widget.text()
        assert widget.parent() is view.action_card, widget.text()


def test_the_settings_open_with_the_action_card(window, monkeypatch):
    """Inställningarna visar datasetets åtgärder; sorteringen ligger i raden."""
    view = window.dataset_view

    dialog = _open_settings(monkeypatch, view.settings_button)

    assert dialog.windowTitle() == "Inställningar – Dataset"
    assert dialog.layout().itemAt(0).widget() is view.action_card
    assert isinstance(view.action_card, DatasetActionSection)
    assert view.action_card.title() == "Datasetåtgärder"


def test_the_action_card_is_visible_in_the_dialog(qapp, window, monkeypatch):
    """Kortet syns i dialogen; vyn håller det gömt mellan gångerna (TASK-200)."""
    view = window.dataset_view
    opened: list = []
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: opened.append(self))

    view.settings_button.click()
    dialog = opened[0]
    dialog.show()
    qapp.processEvents()

    assert view.action_card.isVisible()
    assert view.variation_button.isVisible()
    assert view.export_coco_button.isVisible()
    dialog.close()


def test_the_action_card_comes_back_to_the_view_when_the_dialog_closes(
    window, monkeypatch
):
    """Dialogen river sina barn när den stängs, så knapparna måste tillbaka."""
    view = window.dataset_view
    _close_on_exec(monkeypatch)

    view.settings_button.click()

    assert view.action_card.parent() is view
    assert view.action_card.isHidden()
    assert view.variation_button.parent() is view.action_card


def test_the_actions_work_after_the_dialog_has_closed(qapp, window, monkeypatch):
    """Knapparna är kvar i vyn och gör samma sak som förut (TASK-200)."""
    view = window.dataset_view
    messages: list[str] = []
    view.status_changed.connect(messages.append)
    _close_on_exec(monkeypatch)

    view.settings_button.click()
    view.unused_classes_button.click()

    assert messages == ["Alla klasser i datasetet används"]
