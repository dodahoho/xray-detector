"""Kortbygget i datasetvyn: rubriker, tumnaglar och kortstilar (TASK-188).

Hjälparna låg tidigare i dataset_view.py, som växte sig stor. Här bor den del
som bygger ett kort av en fångst: rubriken med tid och klassmärken, tumnageln
med detektionerna inritade och stilarna som markerar valt, osparat och
syntetiskt.
"""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QWidget

from xray_detector.domain.dataset import describe
from xray_detector.infrastructure.dataset_store.import_dataset import (
    MODE_EXTEND,
    MODE_REPLACE,
    MODES,
)
from xray_detector.ui.colors import (
    TEXT_DARK,
    TEXT_LIGHT,
    class_color,
)

THUMB_HEIGHT = 170
UNKNOWN_DATE = "Okänt datum"
HEADER_OBJECT_NAME = "captureHeader"
# kortets egen marginal är 8, så 2 här ger den syntetiska ikonen 10 px luft
# både upptill och till höger (TASK-120)
HEADER_MARGINS = (6, 2, 6, 2)
TIME_BADGE_GAP = 6
# ikonen finns färdig i rätt storlek, så korten slipper skala om den (TASK-120)
SYNTHETIC_ICON_PATH = Path(__file__).parent / "assets" / "generated-20.png"

def _ordered_dates(by_date: dict[str, list], newest_first: bool) -> list[str]:
    """Datumen i visningsordning; fångster utan datum hamnar sist (TASK-42)."""
    dates = sorted((date for date in by_date if date), reverse=newest_first)
    if "" in by_date:
        dates.append("")
    return dates


def _format_timestamp(value: str | None) -> str:
    """ISO-tid till lokal 'YYYY-MM-DD HH:MM:SS'; tom sträng om den saknas."""
    if not value:
        return ""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return ""
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def _mtime_timestamp(path: Path) -> str:
    """Fallback för äldre dataset: bildfilens egen tidsstämpel."""
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        return ""


def _header_text_style(color: str) -> str:
    """Tidsetiketten: bara färgen, så raden äger ram och bakgrund (TASK-66)."""
    return f"color: {color}; background: transparent; border: none;"


def _pairs(count: int) -> str:
    """'1 syntetiskt bildpar' eller '2 syntetiska bildpar' (TASK-88)."""
    if count == 1:
        return "1 syntetiskt bildpar"
    return f"{count} syntetiska bildpar"


def _pair_text(count: int) -> str:
    """'1 bildpar' eller '3 bildpar' till importens dialog och statusrad (TASK-159)."""
    return "1 bildpar" if count == 1 else f"{count} bildpar"


def _image_text(count: int) -> str:
    """'1 bild' eller '3 bilder' till importens statusrad (TASK-159)."""
    return "1 bild" if count == 1 else f"{count} bilder"


def _ask_import_mode(parent: QWidget, pairs: int) -> str | None:
    """Frågar vad importen ska göra med de befintliga bilderna (TASK-159).

    Returnerar MODE_REPLACE, MODE_EXTEND eller None när användaren avbryter.
    """
    box = QMessageBox(parent)
    box.setWindowTitle("Importera dataset")
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(
        f"Datasetet innehåller redan {_pair_text(pairs)}. "
        "Vad ska importen göra med dem?"
    )
    replace = box.addButton(MODES[MODE_REPLACE], QMessageBox.ButtonRole.DestructiveRole)
    extend = box.addButton(MODES[MODE_EXTEND], QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Avbryt", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(extend)
    box.exec()
    clicked = box.clickedButton()
    if clicked is replace:
        return MODE_REPLACE
    if clicked is extend:
        return MODE_EXTEND
    return None


def _header_style(color: str, background: str | None = None) -> str:
    """Rubrikens stil; bara färgerna skiljer så rubriken behåller sin storlek (TASK-63).

    Selektorn pekar på rubrikradens objectName, inte på QFrame: QLabel ärver
    QFrame och skulle annars också få ram och bakgrund.
    """
    fill = f"background: {background}; " if background else ""
    return (
        f"#{HEADER_OBJECT_NAME} {{ font-weight: bold; color: {color}; "
        f"{fill}border-radius: 3px; }}"
    )


def _card_style(color: str, dashed: bool = False) -> str:
    """Kortets ram; samma bredd i alla lägen så kortet inte byter storlek (TASK-63).

    Selektorn pekar på CaptureCard, inte på QFrame: rubrikraden och tidsetiketten
    ärver annars kortets ram, eftersom QLabel ärver QFrame.
    """
    line = "dashed" if dashed else "solid"
    return f"CaptureCard {{ border: 1px {line} {color}; border-radius: 8px; }}"


def _badge(name: str, parent: QWidget) -> QLabel:
    """Klassmärke i rubrikraden, färgat med klassens färg (TASK-66)."""
    color = class_color(name)
    text_color = TEXT_DARK if color.lightness() > 140 else TEXT_LIGHT
    badge = QLabel(name, parent)
    badge.setStyleSheet(
        f"QLabel {{ background: {color.name()}; color: {text_color}; "
        "border-radius: 6px; padding: 1px 6px; font-weight: bold; }"
    )
    return badge


def _synthetic_icon(variation: dict | list, parent: QWidget) -> QLabel:
    """Ikon som visar att bildparet är syntetiskt genererat (TASK-88, TASK-120).

    Tooltipen anger vilka variationer som skapade paret, så en rotation går att
    skilja från en spegling utan att öppna datasetets metadata. En bild kan bära
    flera variationer samtidigt (TASK-106).
    """
    icon = QLabel(parent)
    icon.setPixmap(QPixmap(str(SYNTHETIC_ICON_PATH)))
    icon.setToolTip(f"Syntetisk variation: {describe(variation)}")
    return icon


def _capture_header(
    text: str,
    color: str,
    parent: QWidget,
    classes: tuple[str, ...] = (),
    synthetic: dict | list | None = None,
) -> tuple[QWidget, QLabel]:
    """Rubrikrad med tid, klassmärken och den syntetiska ikonen (TASK-66, TASK-68, TASK-88).

    Raden bär färgen och bakgrunden, så markeringen täcker både tiden och
    märkena. Texten är densamma i alla lägen, så märkena hamnar strax efter
    tidsangivelsen och kortet behåller sin storlek när fångsten markeras.
    Märkena får extra luft mot tiden men sitter tätt ihop inbördes. Den
    syntetiska ikonen ligger sist i raden, alltså i kortets övre högra hörn
    (TASK-120).
    """
    row = QFrame(parent)
    row.setObjectName(HEADER_OBJECT_NAME)
    row.setStyleSheet(_header_style(color))
    row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    row.ensurePolished()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(*HEADER_MARGINS)
    layout.setSpacing(4)
    label = QLabel(text, row)
    label.setStyleSheet(_header_text_style(color))
    layout.addWidget(label)
    if classes:
        layout.addSpacing(TIME_BADGE_GAP)
    for name in classes:
        layout.addWidget(_badge(name, row))
    layout.addStretch(1)
    if synthetic is not None:
        layout.addWidget(_synthetic_icon(synthetic, row))
    return row, label


def _thumbnail_pixmap(
    thumb: QImage | None,
    annotations: list[dict],
    source_height: int,
) -> QPixmap:
    """Tumnageln med bildens detektioner inritade (TASK-64, TASK-149).

    Bilden är redan nedskalad i arbetstråden. Ritas efter nedskalningen, så
    ramen blir lika tunn på alla bilder. Skalan är tumnagelns höjd delad med
    originalbildens, vilket gäller båda axlarna eftersom skalningen behåller
    bildförhållandet. En bild som saknas eller inte gick att läsa ger en tom
    tumnagel i stället för ett KeyError (TASK-184).
    """
    if thumb is None:
        return QPixmap()
    pixmap = QPixmap.fromImage(thumb)
    if not annotations or source_height <= 0:
        return pixmap
    scale = pixmap.height() / source_height
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen()
    pen.setWidth(2)
    for annotation in annotations:
        x, y, width, height = annotation["bbox"]
        pen.setColor(class_color(annotation["class_name"]))
        painter.setPen(pen)
        painter.drawRect(QRectF(x * scale, y * scale, width * scale, height * scale))
    painter.end()
    return pixmap
