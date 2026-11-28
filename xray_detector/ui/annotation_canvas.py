"""Annoteringscanvasen: bilden, rutorna och zoompanelen (TASK-188).

Klasserna låg tidigare i annotation_view.py, som växte sig stor. Här bor den
del som ritar och hanterar en bild: ZoomOverlay, RectItem och AnnotationCanvas.
AnnotationView kopplar ihop två canvasar med klassval, sparning och navigation.
"""

import numpy as np
from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QWidget

from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.dataset import AnnotatedImage
from xray_detector.ui.colors import TEXT_LIGHT, ZOOM_PANEL_BACKGROUND, class_color
from xray_detector.ui.image_utils import bgr_to_qimage
from xray_detector.ui.style import MAXIMIZE_BUTTON_WIDTH, button
from xray_detector.ui.tool_icons import ICON_SIZE, draw_icon, pan_icon

HANDLE_SIZE = 8
MIN_SIZE = 8
ZOOM_MIN = 0.2
ZOOM_MAX = 5.0
#: Zoomstegen för knapparna och Ctrl+hjul (TASK-163).
ZOOM_STEP_IN = 1.25
ZOOM_STEP_OUT = 0.8
#: Zoompanelens mått i bildens övre vänstra hörn (TASK-163).
ZOOM_OVERLAY_MARGIN = 8
ZOOM_OVERLAY_BUTTON_WIDTH = 28
ZOOM_LABEL_WIDTH = 56
#: Verktygen i zoompanelen: rita (standard) och panorera (TASK-168).
TOOL_DRAW = "draw"
TOOL_PAN = "pan"


class ZoomOverlay(QWidget):
    """Zoomkontrollerna i bildens övre vänstra hörn (TASK-163).

    Panelen ligger ovanpå bilden i stället för i en rad ovanför, så varje bild
    har sina egna kontroller och zoomningen syns där den görs. Bakgrunden är
    halvtransparent, så den syns mot både ljusa och mörka bilder.

    Verktygen Rita och Panorera ligger i samma panel men syns bara när bilden
    är så inzoomad att hela bilden inte ryms i ytan (TASK-168). Först i panelen
    står maximera-knappen, som fäller ihop den andra bilden (TASK-164).
    """

    def __init__(self, canvas: "AnnotationCanvas") -> None:
        super().__init__(canvas)
        self.setObjectName("zoomOverlay")
        # en vanlig QWidget målar ingen bakgrund utan den här attributen
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            "QWidget#zoomOverlay { background: "
            f"{ZOOM_PANEL_BACKGROUND}; border-radius: 6px; }}"
            f"QLabel {{ color: {TEXT_LIGHT}; }}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        # maximera-knappen står först, så den sitter på samma plats vare sig
        # verktygen syns eller inte (TASK-164)
        self.maximize_button = button("", width=MAXIMIZE_BUTTON_WIDTH)
        self.maximize_button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.maximize_button.setAccessibleName("Maximera bilden")
        layout.addWidget(self.maximize_button)
        self.zoom_out_button = button("−", width=ZOOM_OVERLAY_BUTTON_WIDTH)
        self.zoom_out_button.setToolTip("Zooma ut")
        self.zoom_out_button.clicked.connect(canvas.zoom_out)
        layout.addWidget(self.zoom_out_button)
        self.zoom_label = QLabel("100 %")
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setFixedWidth(ZOOM_LABEL_WIDTH)
        layout.addWidget(self.zoom_label)
        self.zoom_in_button = button("+", width=ZOOM_OVERLAY_BUTTON_WIDTH)
        self.zoom_in_button.setToolTip("Zooma in")
        self.zoom_in_button.clicked.connect(canvas.zoom_in)
        layout.addWidget(self.zoom_in_button)
        self.reset_button = button("100 %")
        self.reset_button.setToolTip("Återgå till 100 % och centrera bilden")
        self.reset_button.clicked.connect(canvas.reset_view)
        layout.addWidget(self.reset_button)
        self.draw_button = button("", width=ZOOM_OVERLAY_BUTTON_WIDTH)
        self.draw_button.setCheckable(True)
        self.draw_button.setIcon(draw_icon())
        self.draw_button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.draw_button.setAccessibleName("Rita")
        self.draw_button.setToolTip("Rita: klicka och dra i bilden ritar en ny annotering")
        self.draw_button.clicked.connect(lambda: canvas.set_tool(TOOL_DRAW))
        layout.addWidget(self.draw_button)
        self.pan_button = button("", width=ZOOM_OVERLAY_BUTTON_WIDTH)
        self.pan_button.setCheckable(True)
        self.pan_button.setIcon(pan_icon())
        self.pan_button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.pan_button.setAccessibleName("Panorera")
        self.pan_button.setToolTip(
            "Panorera: klicka och dra i bilden flyttar den synliga delen av den "
            "inzoomade bilden (Ctrl+drag panorerar utan att verktyget är valt)"
        )
        self.pan_button.clicked.connect(lambda: canvas.set_tool(TOOL_PAN))
        layout.addWidget(self.pan_button)
        # en exklusiv grupp, så exakt ett av verktygen är valt
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_group.addButton(self.draw_button)
        self.tool_group.addButton(self.pan_button)
        self.draw_button.setChecked(True)

    def set_zoom(self, zoom: float) -> None:
        """Visar zoomnivån i procent, avrundad till hela procent."""
        self.zoom_label.setText(f"{round(zoom * 100)} %")

    def set_tool(self, tool: str) -> None:
        """Markerar det valda verktyget (TASK-168)."""
        # gruppen är exklusiv, så det andra verktyget avmarkeras automatiskt
        selected = self.draw_button if tool == TOOL_DRAW else self.pan_button
        selected.setChecked(True)

    def set_tool_available(self, available: bool) -> None:
        """Visar verktygen först när bilden inte ryms i ytan (TASK-168)."""
        self.draw_button.setVisible(available)
        self.pan_button.setVisible(available)
        self.adjustSize()


class RectItem:
    def __init__(self, x1: float, y1: float, x2: float, y2: float, class_name: str) -> None:
        self.rect = QRect(
            int(min(x1, x2)),
            int(min(y1, y2)),
            int(abs(x2 - x1)),
            int(abs(y2 - y1)),
        )
        self.class_name = class_name


class AnnotationCanvas(QWidget):
    selection_changed = Signal(object)
    changed = Signal()
    class_label_clicked = Signal(object)

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.title = title
        self.setMinimumSize(2, 2)
        self.image: QImage | None = None
        # originalramen i BGR, så en sparning slipper konvertera fram och tillbaka (TASK-150)
        self.frame: np.ndarray | None = None
        self.rects: list[RectItem] = []
        self.selected: RectItem | None = None
        self._drag_start = QPoint()
        self._drag_rect: QRect | None = None
        self._mode = "idle"
        self._handle = ""
        self._move_offset = QPoint()
        # sant först när ett drag faktiskt flyttat eller ändrat rutan (TASK-183)
        self._drag_changed = False
        self.class_name = ""
        self._zoom = 1.0
        self._pan = QPoint(0, 0)
        self._pan_start = QPoint()
        # rita är standard; panorera väljs i zoompanelen när bilden inte ryms (TASK-168)
        self._tool = TOOL_DRAW
        self.dirty = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        # zoomkontrollerna ligger ovanpå bilden, i dess övre vänstra hörn (TASK-163)
        self.zoom_overlay = ZoomOverlay(self)
        self.zoom_overlay.set_zoom(self._zoom)
        self.zoom_overlay.setVisible(False)
        self._update_tool_availability()

    def set_class_name(self, class_name: str) -> None:
        self.class_name = class_name
        if self.selected is not None:
            self.selected.class_name = class_name
            self._mark_dirty()
            self.update()

    def load_frame(self, stream_frame: StreamFrame, default_class: str) -> None:
        self.frame = stream_frame.frame
        self.image = bgr_to_qimage(stream_frame.frame)
        self.rects = [
            RectItem(
                d.x1, d.y1, d.x2, d.y2, d.class_name or default_class
            )
            for d in stream_frame.detections
        ]
        self.selected = None
        self.dirty = False
        self._zoom = 1.0
        self._pan = QPoint(0, 0)
        self.zoom_overlay.set_zoom(self._zoom)
        self.zoom_overlay.setVisible(True)
        self._update_tool_availability()
        self.selection_changed.emit(None)
        self.update()

    def result(self) -> AnnotatedImage | None:
        """Bildens originalram plus de rutor användaren ritat (TASK-150).

        Ramen lämnas orörd: en redigering ändrar bara rektanglar och klasser,
        så bilden behöver aldrig konverteras BGR -> QImage -> BGR igen.
        """
        if self.frame is None:
            return None
        annotations = [
            {
                "class_name": rect.class_name,
                "bbox": [rect.rect.x(), rect.rect.y(), rect.rect.width(), rect.rect.height()],
            }
            for rect in self.rects
        ]
        return AnnotatedImage(frame=self.frame, annotations=annotations)

    def _base_scale(self) -> float:
        if self.image is None:
            return 1.0
        return min(
            self.width() / self.image.width(),
            self.height() / self.image.height(),
        )

    def _scale(self) -> float:
        return self._base_scale() * self._zoom

    def _fits(self) -> bool:
        """Sant när hela bilden ryms i ytan på den aktuella zoomnivån (TASK-168)."""
        if self.image is None:
            return True
        scale = self._scale()
        return (
            int(self.image.width() * scale) <= self.width()
            and int(self.image.height() * scale) <= self.height()
        )

    def _tool_cursor(self) -> Qt.CursorShape:
        """Pekaren visar att ett drag panorerar i panorera-läget (TASK-168)."""
        if self._tool == TOOL_PAN:
            return Qt.CursorShape.OpenHandCursor
        return Qt.CursorShape.ArrowCursor

    def set_tool(self, tool: str) -> None:
        """Väljer om ett drag ritar eller panorerar bilden (TASK-168).

        Panorera är bara meningsfullt när bilden inte ryms i ytan, så valet
        faller tillbaka på rita när hela bilden syns.
        """
        if tool == TOOL_PAN and self._fits():
            tool = TOOL_DRAW
        self._tool = tool
        self.zoom_overlay.set_tool(tool)
        self.setCursor(self._tool_cursor())

    def _update_tool_availability(self) -> None:
        """Visar verktygsvalet först när bilden inte ryms i ytan (TASK-168)."""
        available = not self._fits()
        self.zoom_overlay.set_tool_available(available)
        if not available and self._tool == TOOL_PAN:
            self.set_tool(TOOL_DRAW)

    def zoom_at(self, pos: QPoint, factor: float) -> None:
        """Zoomar kring muspositionen; bildpunkten under pekaren blir kvar."""
        if self.image is None:
            return
        image_point = self._to_image(pos - self._image_origin())
        new_zoom = max(ZOOM_MIN, min(ZOOM_MAX, self._zoom * factor))
        self._zoom = new_zoom
        scale = self._scale()
        desired_origin = pos - QPoint(int(image_point.x() * scale), int(image_point.y() * scale))
        self._pan = desired_origin - self._base_origin()
        self.zoom_overlay.set_zoom(self._zoom)
        self._update_tool_availability()
        # utan ompritning här syns den nya nivån först vid nästa händelse i vyn (TASK-166)
        self.update()

    def zoom_in(self) -> None:
        """Zoomar in kring bildens mitt, som knappen i zoompanelen (TASK-163)."""
        self.zoom_at(self.rect().center(), ZOOM_STEP_IN)

    def zoom_out(self) -> None:
        """Zoomar ut kring bildens mitt, som knappen i zoompanelen (TASK-163)."""
        self.zoom_at(self.rect().center(), ZOOM_STEP_OUT)

    def clear(self) -> None:
        """Tömmer canvasen: ingen bild, inga rutor och ingen zoomkontroll (TASK-183)."""
        self.image = None
        self.frame = None
        self.rects = []
        self.selected = None
        self.dirty = False
        self.reset_view()
        self.zoom_overlay.setVisible(False)
        self.update()

    def _clamp_to_image(self, point: QPoint) -> QPoint:
        """Punkten innanför bilden, så en ruta aldrig hamnar utanför (TASK-183)."""
        if self.image is None:
            return point
        return QPoint(
            max(0, min(point.x(), self.image.width())),
            max(0, min(point.y(), self.image.height())),
        )

    def reset_view(self) -> None:
        """Återgår till 100 % och centrerad bild, som 100 %-knappen (TASK-163)."""
        self._zoom = 1.0
        self._pan = QPoint(0, 0)
        self.zoom_overlay.set_zoom(self._zoom)
        self._update_tool_availability()
        self.update()

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = ZOOM_STEP_IN if event.angleDelta().y() > 0 else ZOOM_STEP_OUT
            self.zoom_at(event.position().toPoint(), factor)
            event.accept()
            return
        super().wheelEvent(event)

    def resizeEvent(self, event) -> None:
        """Håller zoompanelen i bildens övre vänstra hörn (TASK-163)."""
        super().resizeEvent(event)
        self._update_tool_availability()
        self.zoom_overlay.adjustSize()
        self.zoom_overlay.move(ZOOM_OVERLAY_MARGIN, ZOOM_OVERLAY_MARGIN)

    def _to_widget(self, point: QPoint) -> QPoint:
        scale = self._scale()
        return QPoint(int(point.x() * scale), int(point.y() * scale))

    def _to_image(self, point: QPoint) -> QPoint:
        scale = self._scale()
        return QPoint(int(point.x() / scale), int(point.y() / scale))

    def _base_origin(self) -> QPoint:
        if self.image is None:
            return QPoint(0, 0)
        scale = self._base_scale()
        x = (self.width() - int(self.image.width() * scale)) // 2
        y = (self.height() - int(self.image.height() * scale)) // 2
        return QPoint(x, y)

    def _image_origin(self) -> QPoint:
        return self._base_origin() + self._pan

    def _handle_points(self, rect: QRect) -> dict[str, QPoint]:
        top_left = self._to_widget(QPoint(rect.x(), rect.y())) + self._image_origin()
        bottom_right = self._to_widget(
            QPoint(rect.x() + rect.width(), rect.y() + rect.height())
        ) + self._image_origin()
        center = QPoint((top_left.x() + bottom_right.x()) // 2, (top_left.y() + bottom_right.y()) // 2)
        return {
            "top_left": top_left,
            "top_right": QPoint(bottom_right.x(), top_left.y()),
            "bottom_left": QPoint(top_left.x(), bottom_right.y()),
            "bottom_right": bottom_right,
            "top": QPoint((top_left.x() + bottom_right.x()) // 2, top_left.y()),
            "bottom": QPoint((top_left.x() + bottom_right.x()) // 2, bottom_right.y()),
            "left": QPoint(top_left.x(), (top_left.y() + bottom_right.y()) // 2),
            "right": QPoint(bottom_right.x(), (top_left.y() + bottom_right.y()) // 2),
            "_center": center,
        }

    def _hit_handle(self, pos: QPoint) -> str:
        if self.selected is None:
            return ""
        for name, point in self._handle_points(self.selected.rect).items():
            if name == "_center":
                continue
            if abs(pos.x() - point.x()) <= HANDLE_SIZE and abs(pos.y() - point.y()) <= HANDLE_SIZE:
                return name
        return ""

    def _hit_rect(self, pos: QPoint) -> RectItem | None:
        image_pos = self._to_image(pos - self._image_origin())
        for rect in reversed(self.rects):
            if rect.rect.contains(image_pos):
                return rect
        return None

    def _label_font(self) -> QFont:
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        return font

    def _label_origin(self, item: RectItem) -> QPoint:
        """Nedre vänstra hörnet för klassnamnet ovanför annoteringen."""
        top_left = self._to_widget(QPoint(item.rect.x(), item.rect.y())) + self._image_origin()
        return QPoint(top_left.x(), max(22, top_left.y() - 8))

    def _label_rect(self, item: RectItem) -> QRect:
        """Rektangeln som klassnamnet täcker, så texten kan klickas (TASK-71)."""
        origin = self._label_origin(item)
        metrics = QFontMetrics(self._label_font())
        return QRect(
            origin.x(),
            origin.y() - metrics.ascent(),
            metrics.horizontalAdvance(item.class_name),
            metrics.height(),
        )

    def _hit_label(self, pos: QPoint) -> RectItem | None:
        for item in reversed(self.rects):
            if self._label_rect(item).contains(pos):
                return item
        return None

    def set_item_class(self, item: RectItem, class_name: str) -> None:
        """Byter objektklass på en annotering (TASK-71)."""
        item.class_name = class_name
        self._mark_dirty()
        self.update()

    def _hover_cursor(
        self,
        pos: QPoint,
        modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
    ) -> Qt.CursorShape:
        # Ctrl panorerar så länge tangenten hålls intryckt, oavsett valt verktyg (TASK-169)
        if self._tool == TOOL_PAN or modifiers & Qt.KeyboardModifier.ControlModifier:
            return Qt.CursorShape.OpenHandCursor
        if self._hit_label(pos) is not None:
            return Qt.CursorShape.PointingHandCursor
        handle = self._hit_handle(pos)
        if handle in {"top_left", "bottom_right"}:
            return Qt.CursorShape.SizeFDiagCursor
        if handle in {"top_right", "bottom_left"}:
            return Qt.CursorShape.SizeBDiagCursor
        if handle in {"left", "right"}:
            return Qt.CursorShape.SizeHorCursor
        if handle in {"top", "bottom"}:
            return Qt.CursorShape.SizeVerCursor
        if self._hit_rect(pos) is not None:
            return Qt.CursorShape.SizeAllCursor
        return Qt.CursorShape.ArrowCursor

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(30, 30, 30))
        if self.image is None:
            painter.setPen(QColor(150, 150, 150))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Ingen bild")
            return
        origin = self._image_origin()
        scale = self._scale()
        size = self.image.size() * scale
        painter.drawImage(QRect(origin, size), self.image)
        pen = QPen()
        pen.setWidth(4)
        painter.setFont(self._label_font())
        for item in self.rects:
            pen.setColor(
                class_color(item.class_name) if item is not self.selected else QColor(255, 120, 0)
            )
            painter.setPen(pen)
            top_left = self._to_widget(QPoint(item.rect.x(), item.rect.y())) + origin
            bottom_right = self._to_widget(
                QPoint(
                    item.rect.x() + item.rect.width(),
                    item.rect.y() + item.rect.height(),
                )
            ) + origin
            painter.drawRect(QRect(top_left, bottom_right))
            label = self._label_origin(item)
            painter.drawText(label.x(), label.y(), item.class_name)
            if item is self.selected:
                brush_pen = QPen(QColor(255, 120, 0))
                brush_pen.setWidth(2)
                painter.setPen(brush_pen)
                for point in self._handle_points(item.rect).values():
                    painter.drawRect(
                        int(point.x()) - HANDLE_SIZE // 2,
                        int(point.y()) - HANDLE_SIZE // 2,
                        HANDLE_SIZE,
                        HANDLE_SIZE,
                    )
        if self._drag_rect is not None and self._mode == "draw":
            preview_pen = QPen(QColor(255, 200, 60))
            preview_pen.setWidth(4)
            painter.setPen(preview_pen)
            painter.drawRect(self._drag_rect)

    def keyPressEvent(self, event) -> None:
        if (
            event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)
            and self.selected is not None
        ):
            self.delete_selected()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.image is None:
            return
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.MiddleButton:
            self._mode = "pan"
            self._pan_start = pos
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        # i panorera-läget, och så länge Ctrl hålls intryckt, flyttar ett
        # vänsterdrag bilden i stället för att rita (TASK-168, TASK-169)
        if event.button() == Qt.MouseButton.LeftButton and (
            self._tool == TOOL_PAN
            or event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self._mode = "pan"
            self._pan_start = pos
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            return
        label_item = self._hit_label(pos) if event.button() == Qt.MouseButton.LeftButton else None
        if label_item is not None:
            self.selected = label_item
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.selection_changed.emit(label_item)
            self.class_label_clicked.emit(label_item)
            self.update()
            return
        handle = self._hit_handle(pos)
        if handle:
            self._mode = "resize"
            self._handle = handle
            self._drag_changed = False
            self._drag_start = pos
            self.setCursor(self._hover_cursor(pos, event.modifiers()))
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            return
        hit = self._hit_rect(pos)
        if hit is not None:
            self.selected = hit
            self._mode = "move"
            self._drag_changed = False
            self.setCursor(self._hover_cursor(pos, event.modifiers()))
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            image_pos = self._to_image(pos - self._image_origin())
            self._move_offset = image_pos - QPoint(hit.rect.x(), hit.rect.y())
            self.selection_changed.emit(hit)
            self.update()
            return
        self.selected = None
        self.selection_changed.emit(None)
        if event.button() == Qt.MouseButton.LeftButton:
            self._mode = "draw"
            self._drag_start = pos
            self._drag_rect = QRect(pos, pos)
            self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.image is None:
            return
        pos = event.position().toPoint()
        if self._mode == "pan":
            self._pan += pos - self._pan_start
            self._pan_start = pos
            self.update()
            return
        if self._mode == "idle":
            self.setCursor(self._hover_cursor(pos, event.modifiers()))
            return
        if self._mode == "draw":
            self._drag_rect = QRect(self._drag_start, pos).normalized()
            self.update()
        elif self._mode == "move" and self.selected is not None:
            image_pos = self._to_image(pos - self._image_origin())
            new_top_left = image_pos - self._move_offset
            new_top_left.setX(max(0, min(new_top_left.x(), self.image.width() - self.selected.rect.width())))
            new_top_left.setY(max(0, min(new_top_left.y(), self.image.height() - self.selected.rect.height())))
            if new_top_left != self.selected.rect.topLeft():
                self.selected.rect.moveTo(new_top_left)
                self._drag_changed = True
            self.update()
        elif self._mode == "resize" and self.selected is not None:
            image_pos = self._clamp_to_image(self._to_image(pos - self._image_origin()))
            rect = self.selected.rect
            before = QRect(rect)
            max_x = max(0, self.image.width() - 1)
            max_y = max(0, self.image.height() - 1)
            if "left" in self._handle:
                rect.setLeft(max(0, min(image_pos.x(), rect.right() - MIN_SIZE)))
            if "right" in self._handle:
                rect.setRight(min(max_x, max(image_pos.x(), rect.left() + MIN_SIZE)))
            if "top" in self._handle:
                rect.setTop(max(0, min(image_pos.y(), rect.bottom() - MIN_SIZE)))
            if "bottom" in self._handle:
                rect.setBottom(min(max_y, max(image_pos.y(), rect.top() + MIN_SIZE)))
            if rect != before:
                self._drag_changed = True
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            self._mode == "draw"
            and self._drag_rect is not None
            and self.image is not None
            and self._drag_rect.width() >= 4
            and self._drag_rect.height() >= 4
        ):
            top_left = self._clamp_to_image(
                self._to_image(self._drag_rect.topLeft() - self._image_origin())
            )
            bottom_right = self._clamp_to_image(
                self._to_image(self._drag_rect.bottomRight() - self._image_origin())
            )
            if bottom_right.x() > top_left.x() and bottom_right.y() > top_left.y():
                item = RectItem(
                    top_left.x(),
                    top_left.y(),
                    bottom_right.x(),
                    bottom_right.y(),
                    self.class_name or "objekt",
                )
                self.rects.append(item)
                self.selected = item
                self._mark_dirty()
                self.selection_changed.emit(item)
        if (
            self._mode in ("move", "resize")
            and self.selected is not None
            and self._drag_changed
        ):
            self._mark_dirty()
        if self._mode == "pan":
            self._mode = "idle"
            # pekaren följer Ctrl även efter draget, så handen syns så länge tangenten hålls (TASK-169)
            self.setCursor(
                self._hover_cursor(event.position().toPoint(), event.modifiers())
            )
            self.update()
            return
        self._mode = "idle"
        self._drag_rect = None
        self._drag_changed = False
        self.setCursor(self._hover_cursor(event.position().toPoint(), event.modifiers()))
        self.update()

    def _mark_dirty(self) -> None:
        if not self.dirty:
            self.dirty = True
            self.changed.emit()

    def delete_selected(self) -> None:
        if self.selected is not None:
            self.rects.remove(self.selected)
            self.selected = None
            self._mark_dirty()
            self.selection_changed.emit(None)
            self.update()
