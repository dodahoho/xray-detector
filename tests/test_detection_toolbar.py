"""Detektionsvyns översta rad, källväljaren och modellfälten i inställningarna.

Raden och modellfälten hör till TASK-196; källväljaren flyttade in i
inställningarna i TASK-202.
"""

import pytest
from PySide6.QtWidgets import QComboBox, QFileDialog

from xray_detector.ui.main_window import MainWindow
from xray_detector.ui.settings_dialog import (
    DetectionModelSection,
    SettingsDialog,
    SourceSection,
)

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
    """Vyns översta rad, där fångsten och resursstaplarna ligger."""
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
    """Låter dialogen stängas direkt, så vyn hinner ta tillbaka sina fält."""
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: self.finished.emit(0))


def test_capture_button_sits_first_in_the_row(window):
    """Fånga bilder flyttades först i raden (TASK-196)."""
    row = _top_row(window.detection_view)

    assert row.itemAt(0).widget() is window.detection_view.capture_button


def test_model_fields_left_the_row(window):
    """Modellvalet, modellistan och tröskeln ligger inte längre i raden."""
    view = window.detection_view
    row_widgets = _row_widgets(view)

    for field in (view.model_combo, view.manage_models_button, view.conf_spin):
        assert field not in row_widgets
        assert field.parent() is view.model_card


def test_the_settings_open_with_the_model_card_first(window, monkeypatch):
    view = window.detection_view

    dialog = _open_settings(monkeypatch, view.settings_button)

    first = dialog.layout().itemAt(0).widget()
    assert isinstance(first, DetectionModelSection)
    assert first is view.model_card


def test_the_model_card_is_visible_in_the_dialog(qapp, window, monkeypatch):
    """Kortet syns i dialogen; vyn håller det gömt mellan gångerna (TASK-196).

    hide() sätter en flagga som en layout inte rensar, så dialogen måste visa
    sektionen själv. Utan det låg fälten i layouten men syntes aldrig.
    """
    view = window.detection_view
    opened: list = []
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: opened.append(self))

    view.settings_button.click()
    dialog = opened[0]
    dialog.show()
    qapp.processEvents()

    assert view.model_card.isVisible()
    assert view.model_combo.isVisible()
    assert view.manage_models_button.isVisible()
    assert view.conf_spin.isVisible()
    dialog.close()


def test_the_model_fields_come_back_to_the_view_when_the_dialog_closes(
    window, monkeypatch
):
    """Dialogen river sina barn när den stängs, så fälten måste tillbaka."""
    view = window.detection_view
    _close_on_exec(monkeypatch)

    view.settings_button.click()

    assert view.model_card.parent() is view
    assert view.model_card.isHidden()
    assert view.model_combo.parent() is view.model_card


def test_manage_models_opens_from_the_settings_dialog(qapp, window, monkeypatch):
    """Hantera modeller står i inställningarna och öppnar modelldialogen därifrån.

    Knappen låg förut i vyns rad; nu öppnas modelldialogen ovanpå vyns
    inställningar, som ska leva kvar och ha kvar sitt kort (TASK-196).
    """
    view = window.detection_view
    opened: list = []

    def exec_dialog(self):
        opened.append(self)
        if self.windowTitle() == "Hantera modeller":
            self.finished.emit(0)
            return 0
        self.show()
        qapp.processEvents()
        return 0

    monkeypatch.setattr(SettingsDialog, "exec", exec_dialog)
    view.settings_button.click()
    settings_dialog = opened[0]

    view.manage_models_button.click()

    assert [dialog.windowTitle() for dialog in opened] == [
        "Inställningar – Detektion",
        "Hantera modeller",
    ]
    assert settings_dialog.isVisible()
    assert view.model_card.isVisible()
    assert view.manage_models_button.parent() is view.model_card
    settings_dialog.close()


def test_the_settings_can_be_opened_twice_with_the_same_fields(window, monkeypatch):
    """Modellvalet och tröskeln finns kvar mellan två öppningar (TASK-196)."""
    view = window.detection_view
    view.conf_spin.setValue(0.65)
    _close_on_exec(monkeypatch)

    view.settings_button.click()
    view.settings_button.click()

    assert view.model_card.parent() is view
    assert view.conf_spin.parent() is view.model_card
    assert view.conf_spin.value() == 0.65


def _panel_row(panel):
    """Panelens översta rad, där maximera-knappen och fps-raden ligger."""
    return panel.layout().itemAt(0).layout()


def test_the_source_selector_left_the_panel_row(window):
    """Källväljaren ligger inte längre i panelens rad (TASK-202)."""
    view = window.detection_view

    for panel in (view.left, view.right):
        row = _panel_row(panel)
        widgets = [row.itemAt(index).widget() for index in range(row.count())]

        assert panel.source_combo not in widgets
        assert panel.source_combo in view.source_card.findChildren(QComboBox)
    assert view.source_card.isHidden()


def test_the_source_card_follows_the_model_card(window, monkeypatch):
    """Båda panelernas källväljare står i inställningarna, efter modellen."""
    view = window.detection_view

    dialog = _open_settings(monkeypatch, view.settings_button)

    sections = [dialog.layout().itemAt(i).widget() for i in range(dialog.layout().count())]
    card = next(section for section in sections if isinstance(section, SourceSection))
    assert sections.index(card) == sections.index(view.model_card) + 1
    for panel in (view.left, view.right):
        assert panel.source_combo.parent() is card


def test_the_source_selector_is_visible_in_the_dialog(qapp, window, monkeypatch):
    """Panelen håller väljaren gömd mellan gångerna; dialogen visar den."""
    view = window.detection_view
    opened: list = []
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: opened.append(self))

    view.settings_button.click()
    dialog = opened[0]
    dialog.show()
    qapp.processEvents()

    assert view.left.source_combo.isVisible()
    assert view.right.source_combo.isVisible()
    dialog.close()


def test_the_source_card_comes_back_to_the_view(window, monkeypatch):
    """Dialogen river sina barn när den stängs, så kortet måste tillbaka."""
    view = window.detection_view
    _close_on_exec(monkeypatch)

    view.settings_button.click()

    assert view.source_card.parent() is view
    assert view.source_card.isHidden()
    # väljarna lever vidare i kortet, så panelernas val finns kvar
    for panel in (view.left, view.right):
        assert panel.source_combo.parent() is view.source_card
        assert panel.current_source() == ("none", None)


def test_the_source_selector_keeps_working_between_two_openings(window, monkeypatch):
    """Samma väljare lånas ut varje gång, så valet finns kvar (TASK-196, TASK-202)."""
    view = window.detection_view
    view.left.source_combo.addItem("Videofil: kvar.mp4", "file:C:/media/kvar.mp4")
    view.left.source_combo.setCurrentIndex(
        view.left.source_combo.findData("file:C:/media/kvar.mp4")
    )
    _close_on_exec(monkeypatch)

    view.settings_button.click()
    view.settings_button.click()

    assert view.left.source_combo.parent() is view.source_card
    assert view.left.source_combo.currentText() == "Videofil: kvar.mp4"


def test_choosing_a_video_file_in_the_settings_starts_the_stream(
    qapp, window, monkeypatch, video_file
):
    """Ett val i inställningarna startar strömmen som förut (TASK-202)."""
    view = window.detection_view
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *args, **kwargs: (str(video_file), "")),
    )
    opened: list = []
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: opened.append(self))
    view.settings_button.click()
    dialog = opened[0]
    dialog.show()
    qapp.processEvents()

    combo = view.left.source_selector()
    combo.setCurrentIndex(combo.findData("file"))
    qapp.processEvents()

    assert view.left.current_source() == ("file", str(video_file))
    assert combo.currentText() == "Videofil: stream.mp4"
    dialog.close()


def test_the_chosen_source_is_saved_for_the_next_start(
    qapp, window, monkeypatch, video_file
):
    """Valet som görs i inställningarna sparas vid stängning, som förut (TASK-202)."""
    view = window.detection_view
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *args, **kwargs: (str(video_file), "")),
    )
    combo = view.left.source_selector()
    combo.setCurrentIndex(combo.findData("file"))
    qapp.processEvents()

    view.save_settings()

    assert view.settings.value("detection/source_left_kind", type=str) == "file"
    assert view.settings.value("detection/source_left_value") == str(video_file)
