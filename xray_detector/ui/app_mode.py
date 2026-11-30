"""Enkelt och avancerat läge för hela applikationen (TASK-199).

Enkelt läge är standard och visar det som används vid vanlig övervakning:
flikarna Detektion, Annotation och Dataset, och i detektionsvyn varken
enhetsraden, resursstaplarna eller videokällornas bildfrekvens. Avancerat läge
visar allt innehåll.

Läget växlas genom att hålla Ctrl intryckt och trycka T, I och C i följd, som
att skriva TIC med Ctrl nedtryckt, eller med ett högerklick på flikraden. Ctrl
får också vara nedtryckt tillsammans med Alt: en fjärrstyrd dator som visas i en
webbläsare tar Ctrl+T innan sessionen ser tangenten, men Ctrl+Alt+T når fram.

Sekvensen fångas av ett händelsefilter på applikationen i stället för av en
QShortcut: en genväg med tre tangenter utlöses inte när fokus ligger i ett fält
som tar över Ctrl+C, som ett text- eller sifferfält, och filtret ser tangenterna
oavsett vilken widget som har fokus.
"""

from PySide6.QtCore import QEvent, QObject, Qt, Signal

#: nyckeln i settings.ini; enkelt läge är standard, så flaggan heter avancerat
ADVANCED_KEY = "ui/advanced"
#: tangenterna som växlar läget, i den ordning de trycks med Ctrl nere
SEQUENCE = (Qt.Key.Key_T, Qt.Key.Key_I, Qt.Key.Key_C)
#: statusradens text när läget växlas
SIMPLE_MODE_STATUS = "Enkelt läge – enheten, resursanvändningen och fps är dolda"
ADVANCED_MODE_STATUS = "Avancerat läge – enheten, resursanvändningen och fps visas"
#: högerklickets kryssruta i menyn på flikraden
ADVANCED_MENU_TEXT = "&Avancerat läge"


def load_advanced(settings) -> bool:
    """Om avancerat läge är valt; enkelt läge gäller när inget sparats."""
    return bool(settings.value(ADVANCED_KEY, False, type=bool))


def save_advanced(settings, advanced: bool) -> None:
    """Sparar läget till nästa start."""
    settings.setValue(ADVANCED_KEY, advanced)


def _mode_modifiers(modifiers) -> bool:
    """Ctrl, eller Ctrl+Alt för en fjärrsession; Shift och Meta hör inte hit."""
    if not modifiers & Qt.KeyboardModifier.ControlModifier:
        return False
    return not modifiers & (
        Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.MetaModifier
    )


class ModeSequence(QObject):
    """Fångar Ctrl+T, Ctrl+I, Ctrl+C i följd och signalerar när de kommit.

    Ctrl får hållas tillsammans med Alt, så sekvensen även går att skriva i en
    fjärrsession där webbläsaren tar Ctrl+T. Filtret svarar alltid False, så
    tangenterna går vidare till widgeten som har fokus och inget annat i appen
    påverkas. Sekvensen börjar om när en tangent kommer i fel ordning eller Ctrl
    släpps, så ett halvt kommando aldrig ligger kvar och växlar läget senare.
    """

    completed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._position = 0
        self._last_press = None

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.KeyPress:
            self._on_pressed(event)
        elif event.type() == QEvent.Type.KeyRelease:
            # Qt levererar samma tryck en gång per widget som händelsen
            # propagerar genom; minnet nollas först när tangenten släpps, så en
            # ny tryckning av samma tangent räknas som ett nytt tryck
            self._last_press = None
            if event.key() == Qt.Key.Key_Control:
                # Ctrl släppt: sekvensen börjar om
                self._position = 0
        return False

    def _on_pressed(self, event) -> None:
        # samma tryck en gång per widget, och en nedhållen tangent upprepar
        # sig utan släpp: ett tryck i följd räknas därför bara en gång
        press = (event.key(), event.modifiers())
        if press == self._last_press:
            return
        self._last_press = press
        key = event.key()
        if not _mode_modifiers(event.modifiers()):
            # en vanlig tangent, som en bokstav i ett fält, avbryter sekvensen
            self._position = 0
            return
        if key == SEQUENCE[self._position]:
            self._position += 1
        elif key == SEQUENCE[0]:
            # Ctrl+T börjar om, så ett nytt försök räknas från början
            self._position = 1
        else:
            self._position = 0
            return
        if self._position == len(SEQUENCE):
            self._position = 0
            self.completed.emit()
