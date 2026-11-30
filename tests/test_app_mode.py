"""Enkelt och avancerat läge (TASK-199, TASK-201)."""

import pytest
from PySide6.QtCore import QEvent, QPoint, QSettings, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from tests.conftest import synthetic_frame
from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.config import AppConfig
from xray_detector.ui.app_mode import (
    ADVANCED_KEY,
    ADVANCED_MODE_STATUS,
    SIMPLE_MODE_STATUS,
    ModeSequence,
    load_advanced,
    save_advanced,
)
from xray_detector.ui.detection_view import DetectionView
from xray_detector.ui.main_window import MainWindow
from xray_detector.ui.stream_panel import StreamPanel

CONTROL = Qt.KeyboardModifier.ControlModifier
#: Ctrl+Alt, vägen förbi en webbläsare som tar Ctrl+T (TASK-201)
ALT_CONTROL = CONTROL | Qt.KeyboardModifier.AltModifier


@pytest.fixture(autouse=True)
def quiet_dialogs(monkeypatch):
    """Svarar Ja på frågor, så en stängning i testerna inte öppnar en dialog."""
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )


def press(sequence, key, modifiers=CONTROL, auto_repeat=False) -> None:
    """Skickar ett tangenttryck genom filtret, som Qt gör med en händelse."""
    event = QKeyEvent(QEvent.Type.KeyPress, key, modifiers, "", auto_repeat)
    # filtret ska släppa tangenten vidare, så inget annat i appen påverkas
    assert sequence.eventFilter(None, event) is False


def release(sequence, key, modifiers=CONTROL) -> None:
    sequence.eventFilter(None, QKeyEvent(QEvent.Type.KeyRelease, key, modifiers))


def release_control(sequence) -> None:
    release(sequence, Qt.Key.Key_Control)


def tap(sequence, key) -> None:
    """Trycker ner och släpper tangenten, som en riktig tangenttryckning."""
    press(sequence, key)
    release(sequence, key)


@pytest.fixture
def toggles(qapp) -> list:
    """Antalet växlingar sekvensen har signalerat."""
    return []


@pytest.fixture
def sequence(qapp, toggles) -> ModeSequence:
    found = ModeSequence()
    found.completed.connect(lambda: toggles.append(True))
    return found


def test_ctrl_t_i_c_switches_the_mode(sequence, toggles):
    for key in (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C):
        press(sequence, key)

    assert toggles == [True]


def test_the_keys_must_come_in_order(sequence, toggles):
    press(sequence, Qt.Key.Key_T)
    press(sequence, Qt.Key.Key_C)
    press(sequence, Qt.Key.Key_I)

    assert toggles == []

    for key in (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C):
        press(sequence, key)

    assert toggles == [True]


def test_a_key_without_ctrl_breaks_the_sequence(sequence, toggles):
    press(sequence, Qt.Key.Key_T)
    press(sequence, Qt.Key.Key_I, Qt.KeyboardModifier.NoModifier)
    press(sequence, Qt.Key.Key_C)

    assert toggles == []


def test_releasing_ctrl_breaks_the_sequence(sequence, toggles):
    press(sequence, Qt.Key.Key_T)
    release_control(sequence)
    press(sequence, Qt.Key.Key_I)
    press(sequence, Qt.Key.Key_C)

    assert toggles == []


def test_holding_a_key_does_not_disturb_the_sequence(sequence, toggles):
    press(sequence, Qt.Key.Key_T)
    press(sequence, Qt.Key.Key_T, auto_repeat=True)
    press(sequence, Qt.Key.Key_T, auto_repeat=True)
    press(sequence, Qt.Key.Key_I)
    press(sequence, Qt.Key.Key_C)

    assert toggles == [True]


def test_a_press_qt_delivers_once_per_widget_counts_once(sequence, toggles):
    """Samma händelse propagerar genom flera widgetar och ska räknas en gång."""
    for key in (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C):
        press(sequence, key)
        press(sequence, key)
        press(sequence, key)

    assert toggles == [True]


def test_ctrl_alt_t_i_c_switches_the_mode(sequence, toggles):
    """Ctrl+Alt är vägen förbi en webbläsare som tar Ctrl+T (TASK-201)."""
    for key in (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C):
        press(sequence, key, ALT_CONTROL)

    assert toggles == [True]


def test_the_modifiers_may_differ_between_the_keys(sequence, toggles):
    """Alt behöver inte hållas in hela sekvensen, bara Ctrl."""
    press(sequence, Qt.Key.Key_T, ALT_CONTROL)
    press(sequence, Qt.Key.Key_I)
    press(sequence, Qt.Key.Key_C)

    assert toggles == [True]


def test_ctrl_with_shift_does_not_count(sequence, toggles):
    press(sequence, Qt.Key.Key_T, CONTROL | Qt.KeyboardModifier.ShiftModifier)
    press(sequence, Qt.Key.Key_I)
    press(sequence, Qt.Key.Key_C)

    assert toggles == []


def test_ctrl_alt_with_shift_does_not_count(sequence, toggles):
    press(
        sequence,
        Qt.Key.Key_T,
        ALT_CONTROL | Qt.KeyboardModifier.ShiftModifier,
    )
    press(sequence, Qt.Key.Key_I, ALT_CONTROL)
    press(sequence, Qt.Key.Key_C, ALT_CONTROL)

    assert toggles == []


def test_ctrl_with_meta_does_not_count(sequence, toggles):
    press(sequence, Qt.Key.Key_T, CONTROL | Qt.KeyboardModifier.MetaModifier)
    press(sequence, Qt.Key.Key_I)
    press(sequence, Qt.Key.Key_C)

    assert toggles == []


def test_a_repeated_key_in_the_wrong_place_starts_over(sequence, toggles):
    """Ett extra I är fel ordning och börjar om, fast tangenten nyss tryckts."""
    tap(sequence, Qt.Key.Key_T)
    tap(sequence, Qt.Key.Key_I)
    tap(sequence, Qt.Key.Key_I)
    tap(sequence, Qt.Key.Key_C)

    assert toggles == []

    for key in (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C):
        tap(sequence, key)

    assert toggles == [True]


def test_the_mode_is_saved_and_read_back(settings):
    assert load_advanced(settings) is False

    save_advanced(settings, True)

    assert load_advanced(settings) is True
    assert settings.value(ADVANCED_KEY, False, type=bool) is True


@pytest.fixture
def view(qapp, tmp_path) -> DetectionView:
    config = AppConfig()
    config.data_dir = tmp_path
    config.ensure_dirs()
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    return DetectionView(config, settings)


def test_simple_mode_hides_the_device_the_metres_and_the_fps(view):
    view.set_advanced_mode(False)

    assert view.device_label.isHidden()
    assert all(meter.isHidden() for meter in view.resource_meters.values())
    assert view.left.fps_label.isHidden()
    assert view.right.fps_label.isHidden()
    # staplarna syns inte, så resurserna behöver inte mätas
    assert not view.resource_timer.isActive()


def test_advanced_mode_shows_the_device_the_metres_and_the_fps(view):
    view.set_advanced_mode(False)

    view.set_advanced_mode(True)

    assert not view.device_label.isHidden()
    assert not any(meter.isHidden() for meter in view.resource_meters.values())
    assert not view.left.fps_label.isHidden()
    assert not view.right.fps_label.isHidden()
    assert view.resource_timer.isActive()


def test_the_panel_hides_and_shows_its_fps(qapp):
    panel = StreamPanel("left")

    panel.set_show_fps(False)

    assert panel.fps_label.isHidden()

    panel.set_show_fps(True)

    assert not panel.fps_label.isHidden()


@pytest.fixture
def config(tmp_path) -> AppConfig:
    config = AppConfig()
    config.data_dir = tmp_path
    config.models_dir = tmp_path / "models"
    config.logs_dir = tmp_path / "logs"
    config.ensure_dirs()
    return config


@pytest.fixture
def window(qapp, config) -> MainWindow:
    window = MainWindow(config)
    window.show()
    window.activateWindow()
    qapp.processEvents()
    # standardmodellen laddas när vyn visas; vänta in den (TASK-180)
    window.detection_view.wait_for_background()
    qapp.processEvents()
    yield window
    window.detection_view.wait_for_background()
    window.close()


def send_ctrl(window, key, modifiers=CONTROL) -> None:
    """Skickar tangenten till widgeten med fokus, som Qt gör när Ctrl hålls nere.

    Händelsen propagerar sedan uppåt genom widgetens föräldrar, precis som en
    riktig tangenttryckning, så filtret ser den flera gånger.
    """
    widget = window.focusWidget() or window
    QApplication.sendEvent(widget, QKeyEvent(QEvent.Type.KeyPress, key, modifiers))
    QApplication.processEvents()


def switch_mode(window) -> None:
    for key in (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C):
        send_ctrl(window, key)
    QApplication.processEvents()


@pytest.mark.slow
def test_the_window_starts_in_simple_mode(window):
    assert window._advanced is False
    assert [window.tabs.isTabVisible(index) for index in range(4)] == [
        True,
        True,
        True,
        False,
    ]
    assert window.detection_view.device_label.isHidden()
    assert window.detection_view.right.fps_label.isHidden()


@pytest.mark.slow
def test_ctrl_t_i_c_switches_to_advanced_mode(window):
    switch_mode(window)

    assert window._advanced is True
    assert window.tabs.isTabVisible(3)
    assert not window.detection_view.device_label.isHidden()
    assert not window.detection_view.left.fps_label.isHidden()
    assert window.status_label.text() == ADVANCED_MODE_STATUS

    switch_mode(window)

    assert window._advanced is False
    assert not window.tabs.isTabVisible(3)
    assert window.detection_view.device_label.isHidden()
    assert window.status_label.text() == SIMPLE_MODE_STATUS


@pytest.mark.slow
def test_ctrl_alt_t_i_c_switches_the_mode_in_the_window(window):
    """Samma sekvens med Ctrl+Alt når fram där webbläsaren tar Ctrl+T (TASK-201)."""
    for key in (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C):
        send_ctrl(window, key, ALT_CONTROL)

    assert window._advanced is True
    assert window.tabs.isTabVisible(3)


@pytest.mark.slow
def test_a_plain_t_does_not_switch_the_mode(window):
    QApplication.sendEvent(
        window.focusWidget() or window,
        QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_T, Qt.KeyboardModifier.NoModifier),
    )
    for key in (Qt.Key.Key_I, Qt.Key.Key_C):
        send_ctrl(window, key)

    assert window._advanced is False


@pytest.mark.slow
def test_ctrl_t_i_c_works_while_a_number_field_has_focus(window):
    """Sekvensen ska nås även där Ctrl+C betyder kopiera (TASK-199).

    En genväg med tre tangenter hade tappat sista tangenten i ett fält som tar
    över Ctrl+C; filtret ser den oavsett var fokus ligger.
    """
    window.set_advanced_mode(True)
    window.tabs.setCurrentIndex(3)
    window.training_view.epochs_spin.setFocus()
    QApplication.processEvents()
    assert window.focusWidget() is window.training_view.epochs_spin

    switch_mode(window)

    assert window._advanced is False


@pytest.mark.slow
def test_the_saved_mode_is_used_at_the_next_start(qapp, config):
    first = MainWindow(config)
    try:
        first.set_advanced_mode(True)
        first.settings.sync()
    finally:
        first.close()

    second = MainWindow(config)
    try:
        assert second._advanced is True
        assert second.tabs.isTabVisible(3)
    finally:
        second.close()


@pytest.mark.slow
def test_closing_removes_the_mode_sequence(qapp, window, monkeypatch):
    """Sekvensen får inte växla läge i ett stängt fönster (TASK-199)."""
    removed: list[object] = []
    monkeypatch.setattr(
        QApplication.instance(),
        "removeEventFilter",
        lambda obj: removed.append(obj),
        raising=False,
    )

    window.close()

    assert window._mode_sequence in removed


@pytest.mark.slow
def test_cancelling_the_close_keeps_the_mode_sequence(window, monkeypatch):
    """En avbruten stängning ska lämna kvar sekvensen, så läget går att växla.

    Frågan om osparade annoteringar avbryts, och då får filtret inte ha tagits
    bort (TASK-199).
    """
    window.detection_view.capture_requested.emit(
        [StreamFrame("left", synthetic_frame(), [], "kamera")]
    )
    window.annotation_view.canvases[0]._mark_dirty()
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Cancel),
    )

    assert window.close() is False

    switch_mode(window)

    assert window._advanced is True


class _FakeMenu:
    """Stubbe för menyn, så testet ser var den öppnas utan ett riktigt fönster."""

    def __init__(self) -> None:
        self.shown_at: list = []
        self.deleted = False

    def exec(self, position) -> None:
        self.shown_at.append(position)

    def deleteLater(self) -> None:
        self.deleted = True


@pytest.mark.slow
def test_right_click_on_the_tab_bar_opens_the_mode_menu(window, monkeypatch):
    """Högerklick på flikraden ska öppna menyn vid klicket (TASK-201).

    Fönstret flyttas först, så den lokala punkten och skärmpunkten skiljer sig
    och testet ser att klicket räknas om innan menyn öppnas.
    """
    window.move(300, 200)
    QApplication.processEvents()
    tab_bar = window.tabs.tabBar()
    assert tab_bar.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
    menu = _FakeMenu()
    monkeypatch.setattr(window, "_tab_menu", lambda: menu)
    position = QPoint(24, 12)

    tab_bar.customContextMenuRequested.emit(position)

    assert menu.shown_at == [tab_bar.mapToGlobal(position)]
    assert menu.shown_at != [position]
    # menyn får inte ligga kvar i fönstret efter varje högerklick
    assert menu.deleted is True


@pytest.mark.slow
def test_the_tab_menu_toggles_the_mode(window):
    menu = window._tab_menu()
    action = menu.actions()[0]

    assert action.text() == "&Avancerat läge"
    assert action.isCheckable()
    assert action.isChecked() is False

    action.setChecked(True)

    assert window._advanced is True
    assert window.tabs.isTabVisible(3)
    # menyn visar gällande läge nästa gång den öppnas
    assert window._tab_menu().actions()[0].isChecked() is True

    window._tab_menu().actions()[0].setChecked(False)

    assert window._advanced is False
    assert not window.tabs.isTabVisible(3)
