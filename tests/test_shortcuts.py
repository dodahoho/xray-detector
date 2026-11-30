"""Tangentbordsgenvägar med synliga mnemonik (TASK-41, TASK-116)."""

import warnings

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton

from tests.conftest import synthetic_frame
from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.config import AppConfig
from xray_detector.domain.dataset import AnnotatedImage
from xray_detector.infrastructure.dataset_store.export import (
    group_count,
)
from xray_detector.ui.main_window import MainWindow
from xray_detector.ui.settings_dialog import SettingsDialog
from xray_detector.ui.variation_dialog import VariationDialog

# testerna startar MainWindow och tar därför sekunder (TASK-154)
pytestmark = pytest.mark.slow


@pytest.fixture(autouse=True)
def quiet_dialogs(monkeypatch):
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.No),
    )


@pytest.fixture
def window(qapp, tmp_path):
    config = AppConfig()
    config.data_dir = tmp_path
    config.ensure_dirs()
    window = MainWindow(config)
    window.show()
    window.activateWindow()
    qapp.processEvents()
    # standardmodellen laddas när vyn visas; vänta in den så statusraderna
    # från laddningen inte hamnar i testets lyssnare (TASK-180)
    window.detection_view.wait_for_background()
    qapp.processEvents()
    yield window
    window.detection_view.wait_for_background()
    window.close()


def press(window, key, modifier=Qt.KeyboardModifier.NoModifier) -> None:
    """Skickar tangenten till fönstrets fokuswidget som Qt:s aktiva fönster (TASK-170).

    Qt kör genvägar och mnemonik bara i det aktiva fönstret. activateWindow()
    går via skrivbordet, och under pytest-xdist kämpar flera processer om
    förgrunden, så fönstret kan tappa aktiveringen mitt i ett test.
    setActiveWindow() sätter Qt:s aktiva fönster direkt, utan skrivbordet.
    processEvents() först ser till att en väntande avaktivering inte hinner
    köras inne i keyClick().
    """
    QApplication.processEvents()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        QApplication.setActiveWindow(window)
    QTest.keyClick(window.focusWidget() or window, key, modifier)


def alt(qapp, window, key) -> None:
    """Alt+bokstav; en knapp aktiveras först när animateClick-timern löst ut."""
    press(window, key, Qt.KeyboardModifier.AltModifier)
    QTest.qWait(150)
    qapp.processEvents()


def mnemonic_letter(text: str) -> str | None:
    index = text.find("&")
    return text[index + 1].lower() if index >= 0 else None


def test_tab_row_shows_mnemonics(window):
    assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == [
        "&Detektera",
        "&Markera",
        "&Bilder",
        "&Träna",
    ]


def test_alt_letter_switches_tab(qapp, window):
    """Alt+T når fliken Träna först i avancerat läge (TASK-199, TASK-203)."""
    alt(qapp, window, Qt.Key.Key_T)
    assert window.tabs.currentIndex() == 0

    alt(qapp, window, Qt.Key.Key_B)
    assert window.tabs.currentIndex() == 2

    window.set_advanced_mode(True)

    alt(qapp, window, Qt.Key.Key_T)
    assert window.tabs.currentIndex() == 3


def test_disabled_tab_is_not_reached(qapp, window):
    assert not window.tabs.isTabEnabled(1)

    alt(qapp, window, Qt.Key.Key_M)

    assert window.tabs.currentIndex() == 0


def test_button_labels_show_underline_or_hint(window):
    detection = window.detection_view
    annotation = window.annotation_view
    training = window.training_view

    assert detection.capture_button.text() == "&Fånga bilder (Space)"
    assert detection.manage_models_button.text() == "&Hantera modeller"
    assert detection.detection_button.text() == "Detekti&on av"
    assert detection.left.retry_button.text() == "Försök i&gen"
    assert detection.right.retry_button.text() == "Försök ige&n"
    assert annotation.save_button.text() == "S&para till dataset (Enter)"
    assert annotation.cancel_button.text() == "Avbryt (Esc)"
    assert window.dataset_view.delete_button.text() == "Ta b&ort markerade (Del)"
    assert training.start_button.text() == "Sta&rta träning"
    assert training.abort_button.text() == "Avbryt (Esc)"
    assert window.dataset_view.export_coco_button.text() == "&Exportera COCO"
    assert window.dataset_view.export_yolo_button.text() == "Exportera &YOLO"
    assert window.dataset_view.variation_button.text() == "&Utöka med bildvariationer"
    assert window.dataset_view.reset_button.text() == "Åte&rställ till original"


def test_mnemonics_are_unique_per_view(window):
    """Flikraden syns alltid, så knapparna får inte krocka med dess bokstäver."""
    tab_letters = [
        mnemonic_letter(window.tabs.tabText(i)) for i in range(window.tabs.count())
    ]
    assert len(tab_letters) == len(set(tab_letters))

    views = (
        window.detection_view,
        window.annotation_view,
        window.dataset_view,
        window.training_view,
    )
    for view in views:
        letters = [
            letter
            for letter in (
                mnemonic_letter(button.text())
                for button in view.findChildren(QPushButton)
            )
            if letter
        ]
        assert len(letters) == len(set(letters)), (type(view).__name__, letters)
        assert not set(letters) & set(tab_letters), (type(view).__name__, letters)


def test_buttons_register_their_mnemonic(window):
    expected = {
        window.detection_view.capture_button: "Alt+F",
        window.detection_view.detection_button: "Alt+O",
        window.detection_view.left.retry_button: "Alt+G",
        window.detection_view.right.retry_button: "Alt+N",
        window.annotation_view.save_button: "Alt+P",
        window.dataset_view.delete_button: "Alt+O",
        window.dataset_view.export_coco_button: "Alt+E",
        window.dataset_view.export_yolo_button: "Alt+Y",
        window.dataset_view.import_button: "Alt+P",
        window.dataset_view.variation_button: "Alt+U",
        window.dataset_view.reset_button: "Alt+R",
        window.training_view.start_button: "Alt+R",
        window.detection_view.settings_button: "Alt+I",
        window.annotation_view.settings_button: "Alt+I",
        window.dataset_view.settings_button: "Alt+I",
        window.training_view.settings_button: "Alt+I",
    }

    for button, sequence in expected.items():
        assert button.shortcut().toString() == sequence, button.text()

    # Avbryt-knapparna har Esc i stället för mnemonik
    assert window.annotation_view.cancel_button.shortcut().isEmpty()
    assert window.training_view.abort_button.shortcut().isEmpty()


def test_alt_letter_toggles_detection(qapp, window):
    assert window.detection_view.detection_enabled

    alt(qapp, window, Qt.Key.Key_O)

    assert not window.detection_view.detection_enabled
    assert window.detection_view.detection_button.text() == "Detekti&on på"


def test_alt_letter_deletes_in_dataset_view(qapp, window, monkeypatch):
    window.dataset_store.add_samples([AnnotatedImage(synthetic_frame(), [])])
    view = window.dataset_view
    view.refresh()
    view.wait_for_refresh()
    view._on_thumb_clicked(view._thumbs[0])
    assert view.delete_button.isEnabled()
    asked = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(
            lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.No
        ),
    )
    window.tabs.setCurrentIndex(2)
    qapp.processEvents()

    alt(qapp, window, Qt.Key.Key_O)

    assert asked and "Ta bort" in asked[0]


def test_alt_letter_starts_training(qapp, window):
    messages = []
    window.training_view.status_changed.connect(messages.append)
    window.tabs.setCurrentIndex(3)
    qapp.processEvents()

    alt(qapp, window, Qt.Key.Key_R)

    assert messages == ["Datasetet är tomt"]


def test_alt_letter_belongs_to_manage_models_in_the_settings(window):
    """Alt+H hör till Hantera modeller, som står i vyns inställningar (TASK-196).

    Knappen flyttades in i inställningarna, så mnemoniken gäller där i stället
    för i den övre raden. Genvägen följer etiketten och är kvar oförändrad.
    """
    view = window.detection_view

    assert view.manage_models_button.shortcut().toString() == "Alt+H"
    assert view.manage_models_button.parent() is view.model_card


def test_alt_letter_opens_the_view_settings(qapp, window, monkeypatch):
    """Alt+I hör till vyns inställningsknapp, inte till fliken (TASK-54)."""
    opened: list = []
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: opened.append(self))
    window.tabs.setCurrentIndex(3)
    qapp.processEvents()

    alt(qapp, window, Qt.Key.Key_I)

    assert [dialog.windowTitle() for dialog in opened] == ["Inställningar – Träning"]
    assert window.tabs.currentIndex() == 3


def test_shortcut_on_inactive_tab_does_not_fire(qapp, window):
    messages = []
    window.detection_view.error_occurred.connect(messages.append)
    window.tabs.setCurrentIndex(2)
    qapp.processEvents()

    alt(qapp, window, Qt.Key.Key_F)

    assert messages == []

    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    alt(qapp, window, Qt.Key.Key_F)

    assert messages == ["Ingen videokälla att fånga ifrån"]


def test_space_captures_like_the_button(qapp, window):
    """Space hör till Fånga bilder-knappen (TASK-114)."""
    messages = []
    window.detection_view.error_occurred.connect(messages.append)
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()

    press(window, Qt.Key.Key_Space)
    qapp.processEvents()

    assert messages == ["Ingen videokälla att fånga ifrån"]


def test_space_does_not_fire_on_inactive_tab(qapp, window):
    messages = []
    window.detection_view.error_occurred.connect(messages.append)
    window.tabs.setCurrentIndex(2)
    qapp.processEvents()

    press(window, Qt.Key.Key_Space)
    qapp.processEvents()

    assert messages == []


def test_space_captures_while_a_dropdown_has_focus(qapp, window):
    """Space fångar även när ett inmatningsfält har fokus (TASK-114, TASK-202).

    Tröskelfältet och källväljaren flyttade till vyns inställningar, så fältet
    som prövas är upplösningsväljaren. Den hör till en UVC-källa och är därför
    dold tills en sådan väljs, och den öppnar sin lista med Space om genvägen
    inte vinner.
    """
    messages = []
    window.detection_view.error_occurred.connect(messages.append)
    window.tabs.setCurrentIndex(0)
    combo = window.detection_view.left.resolution_combo
    combo.show()
    combo.setFocus()
    qapp.processEvents()

    press(window, Qt.Key.Key_Space)
    qapp.processEvents()

    assert messages == ["Ingen videokälla att fånga ifrån"]


def test_space_captures_while_a_button_has_focus(qapp, window):
    """Space hör till fångsten, inte till knappen som råkar ha fokus (TASK-114)."""
    messages = []
    window.detection_view.error_occurred.connect(messages.append)
    window.tabs.setCurrentIndex(0)
    window.detection_view.detection_button.setFocus()
    qapp.processEvents()

    press(window, Qt.Key.Key_Space)
    qapp.processEvents()

    assert messages == ["Ingen videokälla att fånga ifrån"]
    assert window.detection_view.detection_enabled, "knappen aktiverades inte"


def test_escape_cancels_annotation_view(qapp, window):
    cancelled = []
    window.annotation_view.cancelled.connect(lambda: cancelled.append(True))
    window.tabs.setTabEnabled(1, True)
    window.tabs.setCurrentIndex(1)
    qapp.processEvents()

    press(window, Qt.Key.Key_Escape)
    qapp.processEvents()

    assert cancelled == [True]


def test_escape_does_not_fire_on_inactive_tab(qapp, window):
    cancelled = []
    window.annotation_view.cancelled.connect(lambda: cancelled.append(True))
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()

    press(window, Qt.Key.Key_Escape)
    qapp.processEvents()

    assert cancelled == []


class _FakeScheduler:
    def __init__(self, calls: list) -> None:
        self.calls = calls

    def has_queued(self) -> bool:
        return True

    def cancel(self) -> None:
        self.calls.append("scheduler")

    def stop(self) -> None:
        pass


class _FakeTrainingService:
    def __init__(self, calls: list) -> None:
        self.calls = calls

    def scheduler(self) -> _FakeScheduler:
        return _FakeScheduler(self.calls)

    def cancel(self) -> None:
        self.calls.append("worker")

    def begin_close(self) -> None:
        pass

    def abort_close(self) -> None:
        pass

    def is_busy(self) -> bool:
        return False

    def wait_for_export(self, timeout_ms: int = 10000) -> None:
        pass


def test_escape_aborts_training(qapp, window, monkeypatch):
    calls: list = []
    monkeypatch.setattr(
        window.training_view, "training_service", _FakeTrainingService(calls)
    )
    window.tabs.setCurrentIndex(3)
    qapp.processEvents()

    press(window, Qt.Key.Key_Escape)
    qapp.processEvents()

    assert calls == ["scheduler"]


def test_class_list_shortcuts(qapp, window, monkeypatch):
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    window.tabs.setTabEnabled(1, True)
    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    combo = window.annotation_view.class_combo
    combo.setEditText("ny_klass")

    press(window, Qt.Key.Key_Plus, Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()

    assert combo.findText("ny_klass") >= 0

    combo.setCurrentIndex(combo.findText("ny_klass"))
    press(window, Qt.Key.Key_Minus, Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()

    assert combo.findText("ny_klass") < 0


def test_shortcuts_do_not_collide_with_the_canvas(window):
    sequences = {shortcut.key().toString() for shortcut in window.findChildren(QShortcut)}

    assert sequences == {
        "F11",
        "Esc",
        "Ctrl++",
        "Ctrl+-",
        "Space",
        "Return",
        "Enter",
        "Del",
        "Backspace",
    }


def test_enter_saves_the_annotation(qapp, window, monkeypatch):
    """Enter sparar annoteringen som Spara till dataset-knappen (TASK-116)."""
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    window.detection_view.capture_requested.emit(
        [StreamFrame("left", synthetic_frame(), [], "kamera")]
    )
    qapp.processEvents()
    assert window.tabs.currentIndex() == 1

    press(window, Qt.Key.Key_Return)
    window.annotation_view.wait_for_save()
    qapp.processEvents()

    assert group_count(window.dataset_store.load_dataset()["images"]) == 1
    assert window.tabs.currentIndex() == 0


def test_enter_in_the_class_field_saves_the_class_name(qapp, window):
    """Enter i klassrutans textfält sparar klassnamnet, inte annoteringen (TASK-116)."""
    window.detection_view.capture_requested.emit(
        [StreamFrame("left", synthetic_frame(), [], "kamera")]
    )
    qapp.processEvents()
    combo = window.annotation_view.class_combo
    combo.setEditText("ny_klass")
    combo.lineEdit().setFocus()
    qapp.processEvents()

    press(window, Qt.Key.Key_Return)
    qapp.processEvents()

    assert combo.findText("ny_klass") >= 0
    assert window.dataset_store.classes() == ["ny_klass"]
    assert group_count(window.dataset_store.load_dataset()["images"]) == 0
    assert window.tabs.currentIndex() == 1


def test_enter_does_not_save_a_pair_that_is_already_in_the_dataset(qapp, window):
    """Enter följer knappens läge, så ett sparat bildpar sparas inte om (TASK-116)."""
    window.dataset_store.add_samples([AnnotatedImage(synthetic_frame(), [])])
    view = window.dataset_view
    view.refresh()
    view.wait_for_refresh()
    view._on_thumb_double_clicked(view._thumbs[0])
    qapp.processEvents()
    assert not window.annotation_view.save_button.isEnabled()

    press(window, Qt.Key.Key_Return)
    qapp.processEvents()

    assert group_count(window.dataset_store.load_dataset()["images"]) == 1


def test_enter_opens_the_selected_pair(qapp, window):
    """Enter öppnar det markerade bildparet för annotering (TASK-116)."""
    window.dataset_store.add_samples([AnnotatedImage(synthetic_frame(), [])])
    view = window.dataset_view
    view.refresh()
    view.wait_for_refresh()
    view._on_thumb_clicked(view._thumbs[0])
    window.tabs.setCurrentIndex(2)
    qapp.processEvents()

    press(window, Qt.Key.Key_Return)
    qapp.processEvents()

    assert window.tabs.currentIndex() == 1
    assert window.annotation_view.canvases[0].image is not None


def test_enter_without_a_selection_opens_nothing(qapp, window):
    window.dataset_store.add_samples([AnnotatedImage(synthetic_frame(), [])])
    view = window.dataset_view
    view.refresh()
    view.wait_for_refresh()
    window.tabs.setCurrentIndex(2)
    qapp.processEvents()

    press(window, Qt.Key.Key_Return)
    qapp.processEvents()

    assert window.tabs.currentIndex() == 2


@pytest.mark.parametrize("key", [Qt.Key.Key_Delete, Qt.Key.Key_Backspace])
def test_delete_key_removes_the_selected_pairs(qapp, window, monkeypatch, key):
    """Del och Backspace tar bort markerade bildpar som knappen (TASK-116)."""
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    window.dataset_store.add_samples([AnnotatedImage(synthetic_frame(), [])])
    view = window.dataset_view
    view.refresh()
    view.wait_for_refresh()
    view._on_thumb_clicked(view._thumbs[0])
    window.tabs.setCurrentIndex(2)
    qapp.processEvents()

    press(window, key)
    view.wait_for_refresh()
    qapp.processEvents()

    assert group_count(window.dataset_store.load_dataset()["images"]) == 0


def test_enter_in_a_field_confirms_the_field(qapp, window):
    """Enter i ett fält bekräftar fältet; träningsvyn har ingen Enter-genväg (TASK-116).

    Bara annoterings- och datasetvyn har en standardåtgärd för Enter. I de andra
    vyerna ska Enter fortsätta att bekräfta fältet man skriver i, så ett
    epokfält inte startar en träning.
    """
    messages = []
    window.training_view.status_changed.connect(messages.append)
    window.tabs.setCurrentIndex(3)
    window.training_view.epochs_spin.setFocus()
    qapp.processEvents()

    press(window, Qt.Key.Key_Return)
    qapp.processEvents()

    assert messages == []


def test_enter_closes_the_settings_dialog(qapp):
    """Enter väljer dialogens standardknapp, Stäng (TASK-116)."""
    dialog = SettingsDialog("Inställningar – Test", [])
    closed: list = []
    dialog.finished.connect(lambda _result: closed.append(True))
    dialog.show()
    qapp.processEvents()

    press(dialog, Qt.Key.Key_Return)
    qapp.processEvents()

    # dialogen frigörs när den stängs (TASK-186), så finished är kvittot
    assert closed == [True]


def test_enter_extends_in_the_variation_dialog(qapp):
    """Enter väljer Utöka, som är dialogens standardknapp (TASK-116)."""
    dialog = VariationDialog(3)
    dialog.rotation.setChecked(True)
    dialog.show()
    qapp.processEvents()

    press(dialog, Qt.Key.Key_Return)
    qapp.processEvents()

    assert dialog.result() == QDialog.DialogCode.Accepted


def test_escape_cancels_the_variation_dialog(qapp):
    dialog = VariationDialog(3)
    dialog.rotation.setChecked(True)
    dialog.show()
    qapp.processEvents()

    press(dialog, Qt.Key.Key_Escape)
    qapp.processEvents()

    assert dialog.result() == QDialog.DialogCode.Rejected
