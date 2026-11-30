"""Videopanel och resursmätare i detektionsvyn (TASK-31, TASK-145).

Panelerna låg tidigare i detection_view.py och flyttades hit när vyfilen
delades upp. StreamPanel äger en videoström: källväljare, upplösning, format,
bildruta, märken och återanslutning. Källväljaren ligger i detektionsvyns
inställningar (TASK-202): panelen bygger den och läser valet ur den, medan
vyns källkort äger den. ResourceMeter visar en resurs som etikett, stapel och
värde.

Panelen har också en maximera-knapp (TASK-164). Den gör inget förrän vyn
kopplar den till en PanelSplit, så panelen går att använda utan den.

Bildytan kan markeras som en rektangel (TASK-193). Detektionen körs bara i
ytan och ett bildpar fångas bara ur den; VideoDisplay ritar markeringen och
räknar om den mellan skärmpixlar och bildens pixlar. Ytan ändras bara i
markeringsläget, som panelen sätter på från inställningarna och som stängs
med Spara markering (TASK-197).
"""

from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from xray_detector.domain.capture import MIN_REGION_SIZE, Region, StreamFrame, VideoMode
from xray_detector.domain.detection import Detection
from xray_detector.infrastructure.video.devices import list_device_modes
from xray_detector.ui.badge import (
    BadgeTracker,
    badge_delays,
    badge_swap_frames,
    draw_badges,
)
from xray_detector.ui.colors import (
    ERROR_COLOR,
    MUTED_TEXT,
    SELECTED_BORDER,
    TEXT_DARK,
    class_color,
)
from xray_detector.ui.image_utils import bgr_to_qimage
from xray_detector.ui.shortcuts import mnemonic
from xray_detector.ui.style import MAXIMIZE_BUTTON_WIDTH, button
from xray_detector.ui.tool_icons import ICON_SIZE
from xray_detector.ui.video_file_dialog import remember_video_file, video_file_dir
from xray_detector.ui.video_settings import (
    clear_region,
    clear_video_mode,
    load_region,
    load_video_mode,
    save_region,
    save_video_mode,
)

NO_SOURCE = "Ingen videokälla"
OPEN_FILE = "Öppna videofil..."
UVC_PREFIX = "UVC "
MAX_AUTO_RETRIES = 2
RETRY_TIMEOUT_MS = 1500
S_LOST = "Källa tappad"
S_CONNECTING = "Ansluter  (försök {0}/{1})"
S_LOST_AFTER = "Källan tappad efter {0} försök"
S_RETRY = "Försök igen"
S_PAUSED = "Avstängt under träning"
SAVE_MARKING = "Spara markering"
AUTO_MODE = "Auto"
# etiketten på rutan ritas i källans upplösning och skalas med bilden, så
# punktstorleken är dubbelt så stor som tidigare för att synas (TASK-84)
LABEL_POINT_SIZE = 20
LABEL_GAP = 4
#: Textstorleken på beskedet som visas i stället för bilden, i pixlar (TASK-198).
MESSAGE_PIXEL_SIZE = 24
#: Minsta drag i bilden, i skärmpixlar, innan en yta markeras (TASK-193).
MIN_DRAG_PIXELS = 8
#: Ytan utanför markeringen dämpas, så den valda ytan syns (TASK-193).
REGION_DIM = QColor(0, 0, 0, 110)
REGION_BORDER = 2
#: Handtagen i ytans hörn och kanter, i skärmpixlar (TASK-195). De ritas med
#: samma storlek som i annoteringsvyn, så en yta känns igen och går att greppa.
HANDLE_SIZE = 8
HANDLE_TOLERANCE = 8
#: Vad ett drag i bilden gör (TASK-193, TASK-195).
MODE_IDLE = "idle"
MODE_DRAW = "draw"
MODE_MOVE = "move"
MODE_RESIZE = "resize"


class VideoDisplay(QLabel):
    """Bildytan i en strömpanel; markerar ytan detektionen körs i (TASK-193).

    Panelen skickar in bildens storlek och den skalade bildens plats, så
    markeringen räknas om mellan skärmpixlar och bildens pixlar här. Ytan ritas
    som en ram med bilden utanför dämpad.

    Ytan ändras bara i markeringsläget (TASK-197), som panelen sätter på från
    inställningarna. Där ritar ett drag utanför ytan en ny rektangel, ett drag
    inuti ytan flyttar den och handtagen i hörn och kanter ändrar storlek, som
    för en annoteringsruta i annoteringsvyn. Utanför läget ritas ytan bara, så
    ett drag i den vanliga detektionsvyn aldrig ändrar något.
    """

    region_selected = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_rect = QRect()
        self._frame_size: tuple[int, int] | None = None
        self._region: Region | None = None
        #: ytan som ett pågående drag ger; ritas i stället för den sparade
        self._preview: Region | None = None
        self._marking = False
        self._mode = MODE_IDLE
        self._handle = ""
        self._drag_start: QPoint | None = None
        self._drag_rect: QRect | None = None
        self._move_offset = QPoint()
        # pekaren visar redan innan ett drag vad det skulle göra (TASK-195)
        self.setMouseTracking(True)

    def set_image_rect(self, rect: QRect) -> None:
        """Den skalade bildens plats i widgeten."""
        self._image_rect = QRect(rect)

    def image_rect(self) -> QRect:
        """Den skalade bildens plats i widgeten."""
        return QRect(self._image_rect)

    def set_frame_size(self, width: int, height: int) -> None:
        self._frame_size = (width, height)

    def show_message(self, text: str) -> None:
        """Visar en text i stället för bilden (TASK-144, TASK-198).

        Textfärgen sätts i widgetens palett och storleken i dess typsnitt i
        stället för i en stilmall. En stilmall låser widgetens palett, så
        bakgrunden låg ett temabyte efter resten av appen. Nu är bara
        textfärgen satt, så bakgrunden hämtas ur appens palett och byter tema
        samtidigt som vyn.
        """
        self.setText(text)
        font = QFont(self.font())
        font.setPixelSize(MESSAGE_PIXEL_SIZE)
        self.setFont(font)
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.WindowText, QColor(MUTED_TEXT))
        self.setPalette(palette)
        self.setAutoFillBackground(True)
        self.show()

    def set_region(self, region: Region | None) -> None:
        self._region = region
        self._preview = None
        self.update()

    def set_marking_mode(self, enabled: bool) -> None:
        """Sant: drag i bilden ritar, flyttar eller storleksändrar ytan."""
        self._marking = enabled
        self._mode = MODE_IDLE
        self._handle = ""
        self._drag_start = None
        self._drag_rect = None
        self._preview = None
        self.setCursor(self._hover_cursor(self.rect().center()))
        self.update()

    def is_marking(self) -> bool:
        return self._marking

    def mousePressEvent(self, event) -> None:
        point = event.position().toPoint()
        if event.button() != Qt.MouseButton.LeftButton or not self._marking:
            super().mousePressEvent(event)
            return
        if self._adjustable() and self._start_adjust(point):
            return
        if self._image_rect.contains(point):
            # utanför ytan ritar ett drag en helt ny rektangel
            self._mode = MODE_DRAW
            self._drag_start = point
            self._drag_rect = QRect(point, point)
            self.update()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        point = event.position().toPoint()
        if self._mode == MODE_DRAW:
            self._drag_rect = QRect(self._drag_start, point).normalized()
            self.update()
            return
        if self._mode in (MODE_MOVE, MODE_RESIZE) and self._adjustable():
            self._preview = self._adjusted_region(self._to_image(point))
            self.update()
            return
        self.setCursor(self._hover_cursor(point))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        point = event.position().toPoint()
        mode, self._mode = self._mode, MODE_IDLE
        self._handle = ""
        if mode == MODE_DRAW:
            rect = QRect(self._drag_start, point).normalized()
            self._drag_start = None
            self._drag_rect = None
            self.update()
            region = self._region_from(rect)
            if region is not None:
                self.region_selected.emit(region)
            return
        if mode in (MODE_MOVE, MODE_RESIZE):
            region, self._preview = self._preview, None
            self.setCursor(self._hover_cursor(point))
            self.update()
            # ett tryck utan rörelse lämnar ytan orörd och sparar inget
            if region is not None and region != self._region:
                self.region_selected.emit(region)
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._image_rect.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        region = self._preview if self._preview is not None else self._region
        if region is not None and self._frame_size is not None:
            rect = self._display_rect(region)
            self._dim_outside(painter, rect)
            painter.setPen(QPen(QColor(SELECTED_BORDER), REGION_BORDER))
            painter.drawRect(rect)
            # handtagen hör till markeringsläget; annars ritas ytan bara som
            # en fast ram (TASK-197)
            if self._marking:
                self._draw_handles(painter, rect)
        if self._drag_rect is not None:
            painter.setPen(
                QPen(QColor(SELECTED_BORDER), REGION_BORDER, Qt.PenStyle.DashLine)
            )
            painter.drawRect(self._drag_rect)
        painter.end()

    def _adjustable(self) -> bool:
        """Sant när ytan går att greppa och ändra i den visade bilden."""
        return (
            self._marking
            and self._region is not None
            and self._frame_size is not None
            and not self._image_rect.isEmpty()
        )

    def _start_adjust(self, point: QPoint) -> bool:
        """Sant när trycket grep ett handtag eller ytan, annars ritas en ny yta.

        Ett tryck på ett handtag ändrar storlek och ett tryck i ytan flyttar
        den; ett tryck utanför ytan lämnas till ritningen (TASK-197).
        """
        handle = self._hit_handle(point)
        if handle:
            self._mode = MODE_RESIZE
            self._handle = handle
            self.setCursor(self._hover_cursor(point))
            return True
        if not self._display_rect(self._region).contains(point):
            return False
        self._mode = MODE_MOVE
        # pekarens plats inuti ytan, så ytan följer musen utan att hoppa
        self._move_offset = self._to_image(point) - QPoint(
            self._region.x, self._region.y
        )
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        return True

    def _adjusted_region(self, point: QPoint) -> Region:
        """Ytan under ett pågående drag, flyttad eller storleksändrad (TASK-195)."""
        region = self._region
        width, height = self._frame_size
        if self._mode == MODE_MOVE:
            x = max(0, min(point.x() - self._move_offset.x(), width - region.width))
            y = max(0, min(point.y() - self._move_offset.y(), height - region.height))
            return Region(x, y, region.width, region.height)
        left, top = region.x, region.y
        right = region.x + region.width
        bottom = region.y + region.height
        if "left" in self._handle:
            left = max(0, min(point.x(), right - MIN_REGION_SIZE))
        if "right" in self._handle:
            right = min(width, max(point.x(), left + MIN_REGION_SIZE))
        if "top" in self._handle:
            top = max(0, min(point.y(), bottom - MIN_REGION_SIZE))
        if "bottom" in self._handle:
            bottom = min(height, max(point.y(), top + MIN_REGION_SIZE))
        return Region(left, top, right - left, bottom - top)

    def _hover_cursor(self, point: QPoint) -> Qt.CursorShape:
        """Pekaren för det ett drag på platsen skulle göra (TASK-195, TASK-197)."""
        if not self._marking:
            return Qt.CursorShape.ArrowCursor
        if self._adjustable():
            handle = self._hit_handle(point)
            if handle in {"top_left", "bottom_right"}:
                return Qt.CursorShape.SizeFDiagCursor
            if handle in {"top_right", "bottom_left"}:
                return Qt.CursorShape.SizeBDiagCursor
            if handle in {"left", "right"}:
                return Qt.CursorShape.SizeHorCursor
            if handle in {"top", "bottom"}:
                return Qt.CursorShape.SizeVerCursor
            if self._display_rect(self._region).contains(point):
                return Qt.CursorShape.SizeAllCursor
        if self._image_rect.contains(point):
            return Qt.CursorShape.CrossCursor
        return Qt.CursorShape.ArrowCursor

    def _hit_handle(self, point: QPoint) -> str:
        """Handtaget under pekaren; en liten tolerans gör dem lätta att träffa."""
        if not self._adjustable():
            return ""
        rect = self._display_rect(self._region)
        tolerance = self._handle_tolerance(rect)
        for name, center in self._handle_points(rect).items():
            if (
                abs(point.x() - center.x()) <= tolerance
                and abs(point.y() - center.y()) <= tolerance
            ):
                return name
        return ""

    @staticmethod
    def _handle_tolerance(rect: QRect) -> int:
        """Toleransen kring ett handtag, mindre ju mindre ytan är (TASK-195).

        En yta som är liten på skärmen ritas med åtta handtag som annars
        täcker hela ytan, och då går den inte att flytta. Toleransen krymper
        därför med ytan, så mitten alltid är fri att dra i.
        """
        return max(1, min(HANDLE_TOLERANCE, min(rect.width(), rect.height()) // 4))

    @staticmethod
    def _handle_points(rect: QRect) -> dict[str, QPoint]:
        """Handtagens mittpunkter i widgeten, som i annoteringsvyn (TASK-195)."""
        left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
        middle_x, middle_y = (left + right) // 2, (top + bottom) // 2
        return {
            "top_left": QPoint(left, top),
            "top": QPoint(middle_x, top),
            "top_right": QPoint(right, top),
            "right": QPoint(right, middle_y),
            "bottom_right": QPoint(right, bottom),
            "bottom": QPoint(middle_x, bottom),
            "bottom_left": QPoint(left, bottom),
            "left": QPoint(left, middle_y),
        }

    def _draw_handles(self, painter: QPainter, rect: QRect) -> None:
        """Handtagen i ytans hörn och kanter, fyllda så de syns mot bilden."""
        painter.setPen(QPen(QColor(TEXT_DARK), 1))
        painter.setBrush(QColor(SELECTED_BORDER))
        half = HANDLE_SIZE // 2
        for center in self._handle_points(rect).values():
            painter.drawRect(
                QRect(center.x() - half, center.y() - half, HANDLE_SIZE, HANDLE_SIZE)
            )
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _dim_outside(self, painter: QPainter, rect: QRect) -> None:
        """Dämpar bilden utanför ytan, så den valda ytan syns."""
        outside = QPainterPath()
        outside.addRect(QRectF(self._image_rect))
        inside = QPainterPath()
        inside.addRect(QRectF(rect))
        painter.fillPath(outside.subtracted(inside), REGION_DIM)

    def _display_rect(self, region: Region) -> QRect:
        """Ytan i widgetens koordinater.

        En yta som blir mindre än en skärmpixel ritas ändå en pixel stor, så
        den syns och går att greppa i en panel som visar hela bilden (TASK-195).
        """
        width, height = self._frame_size
        scale_x = self._image_rect.width() / width
        scale_y = self._image_rect.height() / height
        return QRect(
            self._image_rect.x() + round(region.x * scale_x),
            self._image_rect.y() + round(region.y * scale_y),
            max(1, round(region.width * scale_x)),
            max(1, round(region.height * scale_y)),
        )

    def _to_image(self, point: QPoint) -> QPoint:
        """Skärmpunkten i bildens pixlar, klippt mot bilden (TASK-195)."""
        width, height = self._frame_size
        x = round((point.x() - self._image_rect.x()) * width / self._image_rect.width())
        y = round(
            (point.y() - self._image_rect.y()) * height / self._image_rect.height()
        )
        return QPoint(max(0, min(x, width)), max(0, min(y, height)))

    def _region_from(self, rect: QRect) -> Region | None:
        """Skärmrektangeln som en yta i bildens pixlar."""
        if self._frame_size is None or self._image_rect.isEmpty():
            return None
        clipped = rect.intersected(self._image_rect)
        if clipped.width() < MIN_DRAG_PIXELS or clipped.height() < MIN_DRAG_PIXELS:
            return None
        width, height = self._frame_size
        scale_x = width / self._image_rect.width()
        scale_y = height / self._image_rect.height()
        region = Region(
            round((clipped.x() - self._image_rect.x()) * scale_x),
            round((clipped.y() - self._image_rect.y()) * scale_y),
            round(clipped.width() * scale_x),
            round(clipped.height() * scale_y),
        )
        return region.clamp(width, height)


def draw_detections(painter: QPainter, detections: list[Detection]) -> None:
    """Ritar ruta och etikett för varje detektion (TASK-76, TASK-84).

    Etiketten läggs ovanför rutan när det finns plats och strax innanför
    överkanten annars, så en detektion högt upp i bilden inte klipps.
    """
    pen = QPen()
    pen.setWidth(2)
    font = QFont()
    font.setPointSize(LABEL_POINT_SIZE)
    painter.setFont(font)
    metrics = painter.fontMetrics()
    for detection in detections:
        color = class_color(detection.class_name)
        pen.setColor(color)
        painter.setPen(pen)
        painter.drawRect(
            int(detection.x1),
            int(detection.y1),
            int(detection.width),
            int(detection.height),
        )
        baseline = int(detection.y1) - LABEL_GAP
        if baseline - metrics.ascent() < 0:
            baseline = int(detection.y1) + LABEL_GAP + metrics.ascent()
        painter.drawText(
            int(detection.x1),
            baseline,
            f"{detection.class_name} {detection.confidence * 100:.0f}%",
        )


class ResourceMeter(QWidget):
    """Etikett, stapel och värde för en resurs (TASK-31)."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.title = QLabel(title)
        self.title.setStyleSheet(f"color: {MUTED_TEXT};")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedSize(56, 10)
        self.value = QLabel("-")
        self.value.setMinimumWidth(96)
        layout.addWidget(self.title)
        layout.addWidget(self.bar)
        layout.addWidget(self.value)

    def set_usage(self, fraction: float | None, text: str) -> None:
        if fraction is None:
            self.bar.setValue(0)
            self.value.setText("n/a")
            return
        self.bar.setValue(int(max(0.0, min(1.0, fraction)) * 100))
        self.value.setText(text)


class StreamPanel(QFrame):
    source_requested = Signal(str, str, object, object)
    #: panelens id och den nya ytan, eller None när hela bilden används (TASK-193)
    region_changed = Signal(str, object)
    #: panelens id när Spara markering stänger markeringsläget (TASK-197)
    save_marking_requested = Signal(str)

    def __init__(
        self,
        source_id: str,
        devices=None,
        settings=None,
        retry_letter: str = "G",
        badge_align_right: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.source_id = source_id
        self.devices = list(devices or [])
        self.settings = settings
        self.badge_align_right = badge_align_right
        show_frames, hide_frames = badge_delays(settings)
        self.badge = BadgeTracker(show_frames, hide_frames, badge_swap_frames(settings))
        self.latest: StreamFrame | None = None
        # ytan detektionen körs i, i bildens pixlar (TASK-193)
        self.region: Region | None = (
            load_region(settings, source_id) if settings is not None else None
        )
        self._frame_size: tuple[int, int] | None = None
        self._active: tuple[str, object] = ("none", None)
        self._lost_attempts = 0
        self._last_selected_index = 0
        self._modes: list[VideoMode] = []
        # återanslutningen ligger i en egen timer så den går att avbryta vid
        # källbyte och träningspaus (TASK-180)
        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._on_retry)
        self.setMinimumSize(2, 2)
        self.setFrameShape(QFrame.Shape.Box)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        # maximera-knappen står först i raden, så den sitter på samma plats i
        # båda panelerna och oavsett vilka källkontroller som syns (TASK-164)
        self.maximize_button = button("", width=MAXIMIZE_BUTTON_WIDTH)
        self.maximize_button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.maximize_button.setAccessibleName("Maximera bilden")
        top.addWidget(self.maximize_button)
        # Spara markering syns bara i markeringsläget, så raden ser ut som
        # vanligt när videon bara visas (TASK-197)
        self.save_marking_button = button(SAVE_MARKING, primary=True)
        self.save_marking_button.setToolTip(
            "Stänger markeringsläget och går tillbaka till inställningarna"
        )
        self.save_marking_button.clicked.connect(self._on_save_marking)
        self.save_marking_button.hide()
        top.addWidget(self.save_marking_button)
        self.fps_label = QLabel()
        self.fps_label.setFont(QFont("", 12, QFont.Weight.Bold))
        # källväljaren ligger i vyns inställningar sedan TASK-202: panelen
        # bygger den och vyns källkort tar över den, så valet, signalen och
        # sparandet är desamma som förut
        self.source_combo = QComboBox()
        self.source_combo.addItem(NO_SOURCE, "none")
        for device in self.devices:
            label = f"{UVC_PREFIX}{device.index}"
            if device.name and not device.name.startswith("Video "):
                label = f"{label} · {device.name}"
            self.source_combo.addItem(label, f"uvc:{device.index}")
        self.source_combo.addItem(OPEN_FILE, "file")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        self.source_combo.setParent(self)
        self.source_combo.hide()
        self.resolution_combo = QComboBox()
        self.resolution_combo.setToolTip("Upplösning som enheten erbjuder")
        self.resolution_combo.currentIndexChanged.connect(self._on_resolution_changed)
        self.format_combo = QComboBox()
        self.format_combo.setToolTip("Pixelformat; MJPG klarar högre bildfrekvens än YUY2")
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        self._set_mode_controls_visible(False)
        top.addWidget(self.fps_label)
        top.addStretch(1)
        top.addWidget(self.resolution_combo)
        top.addWidget(self.format_combo)
        layout.addLayout(top)
        self.display = VideoDisplay()
        self.display.set_region(self.region)
        self.display.region_selected.connect(self._on_region_selected)
        layout.addWidget(self.display, 1)
        self.lost_widget = QWidget()
        lost_layout = QVBoxLayout(self.lost_widget)
        lost_layout.addStretch(1)
        self.lost_label = QLabel(S_LOST)
        self.lost_label.setStyleSheet(
            f"color: {ERROR_COLOR}; font-size: 16px; font-weight: bold;"
        )
        self.lost_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.retry_button = button(mnemonic(S_RETRY, retry_letter))
        self.retry_button.clicked.connect(self._on_retry)
        lost_layout.addWidget(self.lost_label)
        lost_layout.addWidget(self.retry_button, 0, Qt.AlignmentFlag.AlignHCenter)
        lost_layout.addStretch(1)
        self.lost_widget.hide()
        layout.addWidget(self.lost_widget, 1)
        self._show_no_source()

    def source_selector(self) -> QComboBox:
        """Källväljaren som detektionsvyns inställningar visar (TASK-202).

        Panelen bygger väljaren och läser valet ur den; vyns källkort äger den,
        så panelen håller den bara gömd tills kortet tar över den.
        """
        return self.source_combo

    def _on_source_changed(self, *_args) -> None:
        self._retry_timer.stop()
        data = self.source_combo.currentData() or "none"
        kind, _, value = data.partition(":")
        if not value:
            value = None
        elif kind == "uvc":
            value = int(value)
        if kind == "none":
            self._active = ("none", None)
            self._set_mode_controls_visible(False)
            self.source_requested.emit(self.source_id, "none", None, None)
            self._show_no_source()
        elif kind == "file" and value:
            # sparad/vald fil: starta direkt utan dialog (TASK-23)
            self._activate_file(value)
        elif kind == "file":
            pressed_index = self._last_selected_index
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Välj videofil",
                video_file_dir(self.settings),
                "Videofiler (*.mp4 *.avi *.mkv *.mov)",
            )
            if path:
                remember_video_file(self.settings, path)
                self._activate_file(path)
            else:
                # avbruten dialog: aterhall det tidigare valet utan att emitetra
                # och behåll den senaste ramen, inget källbyte har skett (TASK-180)
                self.source_combo.blockSignals(True)
                self.source_combo.setCurrentIndex(pressed_index)
                self.source_combo.blockSignals(False)
                self._last_selected_index = self.source_combo.currentIndex()
                return
            self._last_selected_index = self.source_combo.currentIndex()
            self.latest = None
            return
        elif kind == "uvc":
            self._active = ("uvc", value)
            self._populate_modes(value)
            self.source_requested.emit(self.source_id, "uvc", value, self.current_mode())

        self._last_selected_index = self.source_combo.currentIndex()
        self.latest = None

    def _populate_modes(self, device_index: int) -> None:
        """Fyller upplösnings- och formatlistorna från enhetens kapabiliteter (TASK-39)."""
        self._modes = list_device_modes(device_index)
        saved = self._saved_mode()
        # positionen sätts medan signalerna är blockerade: annars startar
        # varje setCurrentIndex en ny ström och UVC-kameran öppnas flera
        # gånger i rad vid ett enda källval (TASK-180)
        self.resolution_combo.blockSignals(True)
        self.resolution_combo.clear()
        self.resolution_combo.addItem(AUTO_MODE, "")
        for width, height in dict.fromkeys((m.width, m.height) for m in self._modes):
            self.resolution_combo.addItem(f"{width}x{height}", f"{width}x{height}")
        if saved is not None:
            position = self.resolution_combo.findData(f"{saved.width}x{saved.height}")
            if position >= 0:
                self.resolution_combo.setCurrentIndex(position)
        self.resolution_combo.blockSignals(False)
        self._populate_formats(saved.fourcc if saved else "")
        self._set_mode_controls_visible(True)

    def _populate_formats(self, preferred: str = "") -> None:
        """Formaten som den valda upplösningen erbjuder."""
        resolution = self.resolution_combo.currentData()
        formats = [
            mode.fourcc
            for mode in self._modes
            if not resolution or f"{mode.width}x{mode.height}" == resolution
        ]
        self.format_combo.blockSignals(True)
        self.format_combo.clear()
        for fourcc in dict.fromkeys(formats):
            self.format_combo.addItem(fourcc or "Auto", fourcc)
        position = self.format_combo.findData(preferred)
        if position >= 0:
            self.format_combo.setCurrentIndex(position)
        self.format_combo.blockSignals(False)
        self.format_combo.setEnabled(bool(resolution))

    def _set_mode_controls_visible(self, visible: bool) -> None:
        self.resolution_combo.setVisible(visible)
        self.format_combo.setVisible(visible)

    def current_mode(self) -> VideoMode | None:
        """Vald upplösning och format, eller None när drivrutinen får välja."""
        resolution = self.resolution_combo.currentData()
        if not resolution:
            return None
        width, _, height = resolution.partition("x")
        return VideoMode(int(width), int(height), self.format_combo.currentData() or "")

    def _saved_mode(self) -> VideoMode | None:
        if self.settings is None:
            return None
        return load_video_mode(self.settings, self.source_id)

    def _on_resolution_changed(self, *_args) -> None:
        self._populate_formats(self.format_combo.currentData() or "")
        self._on_mode_changed()

    def _on_format_changed(self, *_args) -> None:
        self._on_mode_changed()

    def _on_mode_changed(self) -> None:
        """Sparar valet och startar om strömmen med det nya formatet."""
        mode = self.current_mode()
        if self.settings is not None:
            if mode is None:
                clear_video_mode(self.settings, self.source_id)
            else:
                save_video_mode(self.settings, self.source_id, mode)
        kind, value = self._active
        if kind == "uvc":
            self.source_requested.emit(self.source_id, kind, value, mode)

    def _activate_file(self, path) -> None:
        """Aktiverar en videofilskalla utan dialog och staller in komboposten."""
        item_data = f"file:{path}"
        self.source_combo.blockSignals(True)
        for index in reversed(range(self.source_combo.count())):
            data = str(self.source_combo.itemData(index) or "")
            if data.startswith("file:") and data != item_data:
                self.source_combo.removeItem(index)
        index = self.source_combo.findData(item_data)
        if index < 0:
            name = Path(path).name
            open_index = self.source_combo.findData("file")
            self.source_combo.insertItem(open_index, f"Videofil: {name}", item_data)
            index = self.source_combo.findData(item_data)
        self.source_combo.setCurrentIndex(index)
        self.source_combo.blockSignals(False)
        self._last_selected_index = index
        self._active = ("file", path)
        self._set_mode_controls_visible(False)
        self.source_requested.emit(self.source_id, "file", Path(path), None)

    def current_source(self) -> tuple[str, object]:
        return self._active

    def restore_source(self, kind: str, value) -> None:
        if kind == "uvc" and value is not None:
            index = self.source_combo.findData(f"uvc:{int(value)}")
            if index >= 0:
                self.source_combo.setCurrentIndex(index)
        elif kind == "file" and value:
            self._activate_file(value)
        else:
            self.source_combo.setCurrentIndex(0)

    def set_region(self, region: Region | None) -> None:
        """Sätter ytan detektionen körs i och sparar valet (TASK-193)."""
        self.region = region
        if self.settings is not None:
            if region is None:
                clear_region(self.settings, self.source_id)
            else:
                save_region(self.settings, self.source_id, region)
        self.display.set_region(region)
        self.region_changed.emit(self.source_id, region)

    def clear_region(self) -> None:
        """Tillbaka till hela bildytan (TASK-193)."""
        self.set_region(None)

    def start_region_marking(self) -> None:
        """Sätter bilden i markeringsläge och visar Spara markering (TASK-197).

        I läget ritar ett drag utanför ytan en ny rektangel, ett drag inuti
        ytan flyttar den och handtagen ändrar storlek. Läget stängs med
        Spara markering eller när bilden försvinner.
        """
        self.display.set_marking_mode(True)
        self.save_marking_button.show()

    def _on_save_marking(self) -> None:
        """Spara markering stänger läget; vyn tar tillbaka dialogen (TASK-197)."""
        self.stop_region_marking()
        self.save_marking_requested.emit(self.source_id)

    def stop_region_marking(self) -> None:
        """Lämnar markeringsläget utan att ändra ytan (TASK-197)."""
        self.display.set_marking_mode(False)
        self.save_marking_button.hide()

    def is_marking_region(self) -> bool:
        return self.display.is_marking()

    def frame_size(self) -> tuple[int, int] | None:
        """Senaste bildens bredd och höjd, eller None när ingen bild visats."""
        return self._frame_size

    def _on_region_selected(self, region: Region) -> None:
        """En ritad, flyttad eller storleksändrad yta sparas (TASK-193, TASK-195).

        Ytan sparas direkt men markeringsläget ligger kvar, så flera
        justeringar kan göras innan markeringen sparas (TASK-197).
        """
        self.set_region(region)

    def _apply_frame_size(self, frame: np.ndarray) -> None:
        """Begränsar en sparad yta till bildens storlek (TASK-193).

        En yta som sparats för en annan upplösning klipps mot ramen, så den
        aldrig pekar utanför bilden. Passar den inte alls tas den bort.
        """
        height, width = frame.shape[:2]
        if self._frame_size == (width, height):
            return
        self._frame_size = (width, height)
        self.display.set_frame_size(width, height)
        if self.region is not None:
            clamped = self.region.clamp(width, height)
            if clamped != self.region:
                self.set_region(clamped)

    def _active_region(self, frame: np.ndarray) -> Region | None:
        """Den sparade ytan begränsad till ramens storlek."""
        if self.region is None:
            return None
        height, width = frame.shape[:2]
        return self.region.clamp(width, height)

    def capture_frame(self) -> StreamFrame | None:
        """Senaste ramen beskuren till den valda ytan (TASK-193).

        Detektionerna flyttas med, så de ligger i den beskurna bildens
        koordinater när annoteringsvyn ritar dem.
        """
        latest = self.latest
        if latest is None:
            return None
        region = self._active_region(latest.frame)
        if region is None:
            return latest
        return replace(
            latest,
            frame=region.crop(latest.frame),
            detections=region.to_region(latest.detections),
        )

    def _show_message(self, text: str) -> None:
        """Visar en text i stället för bilden och släpper senaste ramen."""
        # bakgrunden kommer ur paletten, så ytan följer temat (TASK-144,
        # TASK-198)
        self.display.show_message(text)
        # ingen bild bakom texten, så ingen yta ritas ut (TASK-193)
        self.display.set_image_rect(QRect())
        self.lost_widget.hide()
        self.fps_label.clear()
        self.latest = None
        # ingen bild att markera en yta i (TASK-193, TASK-197)
        self._frame_size = None
        self.stop_region_marking()

    def _show_no_source(self) -> None:
        self._show_message(NO_SOURCE)

    def show_paused(self) -> None:
        """Visar att strömmen är avstängd medan träningen körs (TASK-74)."""
        # en schemalagd återanslutning får inte tända kameran under träningen
        self._retry_timer.stop()
        self._show_message(S_PAUSED)

    def restart_source(self) -> None:
        """Startar om strömmen med samma källa som senast (TASK-74)."""
        kind, value = self._active
        if kind == "none":
            return
        self._retry_timer.stop()
        self.reset_connection_state()
        self.source_requested.emit(self.source_id, kind, value, self.current_mode())

    def show_source_lost(self) -> None:
        """Kallan tappad: rakna upp, automatiska forsok och sedan knapp (TASK-19)."""
        self._lost_attempts += 1
        self.display.hide()
        self.lost_widget.show()
        # ingen bild att markera en yta i (TASK-193, TASK-197)
        self._frame_size = None
        self.stop_region_marking()
        if self._lost_attempts <= MAX_AUTO_RETRIES:
            self.lost_label.setText(S_CONNECTING.format(self._lost_attempts, MAX_AUTO_RETRIES + 1))
            self.retry_button.hide()
            self._retry_timer.start(RETRY_TIMEOUT_MS)
        else:
            # inga fler automatiska försök: knappen tar över
            self._retry_timer.stop()
            self.lost_label.setText(S_LOST_AFTER.format(self._lost_attempts))
            self.retry_button.show()

    def _on_retry(self) -> None:
        """Aterstartar senaste kallval utan att oppna menyn."""
        self._retry_timer.stop()
        kind, value = self._active
        if kind == "none":
            self.display.hide()
            self.lost_widget.show()
            self.lost_label.setText(S_LOST)
            self.retry_button.show()
            return
        self.retry_button.hide()
        self.source_requested.emit(self.source_id, kind, value, self.current_mode())

    def reset_connection_state(self) -> None:
        self._retry_timer.stop()
        self._lost_attempts = 0
        self.lost_widget.hide()
        self.display.show()

    def show_frame(self, stream_frame: StreamFrame) -> None:
        if self._lost_attempts:
            self.reset_connection_state()
        self.latest = stream_frame
        self._apply_frame_size(stream_frame.frame)
        self.fps_label.setText(f"{stream_frame.fps:.1f} fps" if stream_frame.fps else "")
        image = self._to_qimage(stream_frame.frame)
        painter = QPainter(image)
        draw_detections(painter, stream_frame.detections)
        painter.end()
        scaled = QPixmap.fromImage(image).scaled(
            self.display.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._draw_badges(scaled, stream_frame.detections)
        self.display.setPixmap(scaled)
        self.display.set_image_rect(self._centered_rect(scaled.size()))

    def _centered_rect(self, size: QSize) -> QRect:
        """Bildens plats i widgeten; QLabel centrerar den skalade bilden."""
        return QRect(
            (self.display.width() - size.width()) // 2,
            (self.display.height() - size.height()) // 2,
            size.width(),
            size.height(),
        )

    def _draw_badges(self, pixmap: QPixmap, detections: list[Detection]) -> None:
        """Ritar klassmärkena på den skalade bilden (TASK-84).

        Ett märke per klass som syns i ramen, staplade uppifrån och ned. De
        ritas efter skalningen, så de har samma storlek oavsett källans
        upplösning och hamnar högst upp i själva videobilden.
        """
        badges = self.badge.update(detections)
        if not badges:
            return
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_badges(painter, pixmap.rect(), badges, align_right=self.badge_align_right)
        painter.end()

    def set_badge_settings(
        self, show_frames: int, hide_frames: int, swap_frames: int
    ) -> None:
        """Nya fördröjningar och ny tröghet för klassmärket, utan att rita om bilden.

        Fördröjningarna styr när märket visas och döljs (TASK-84) och
        trögheten hur ofta märkena byter plats (TASK-86).
        """
        self.badge.set_delays(show_frames, hide_frames)
        self.badge.set_swap_frames(swap_frames)

    def set_show_fps(self, show: bool) -> None:
        """Visar eller döljer strömmens bildfrekvens (TASK-199).

        Enkelt läge visar bara videokällan. Värdet skrivs ändå i etiketten, så
        det syns direkt när läget växlas tillbaka.
        """
        self.fps_label.setVisible(show)

    def clear_overlay(self) -> None:
        if self.latest is not None:
            self.latest.detections = []
            self.badge.reset()
            self.show_frame(self.latest)

    @staticmethod
    def _to_qimage(frame: np.ndarray) -> QImage:
        """BGR-ramen som QImage; kopian och konverteringen delas med vyerna (TASK-140)."""
        return bgr_to_qimage(frame)


