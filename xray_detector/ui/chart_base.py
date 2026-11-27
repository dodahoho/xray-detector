"""Delad grafikplumbing för staplar och linjer (TASK-188).

Stapelgrafen i utvärderingsdialogen och linjegrafen i träningsvyn ritade
tidigare marginaler, titel, rutnät, axlar och legend var för sig. Här ligger
den delen på ett ställe, så de två graferna bara skiljer sig i det som
faktiskt är olika: staplar respektive polylinjer.
"""

from math import floor, log10

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen
from PySide6.QtWidgets import QWidget

MARGIN_LEFT = 56
MARGIN_RIGHT = 12
MARGIN_TOP = 28
TICK_COUNT = 4
NICE_STEPS = (1.0, 2.0, 2.5, 5.0, 10.0)
TICK_HEIGHT = 14
TICK_WIDTH = 60
GRID_ALPHA = 60
LEGEND_HEIGHT = 18
LEGEND_LINE = 14
LEGEND_GAP = 6
MIN_FONT_SIZE = 7.0
MIN_HEIGHT = 160
MAX_HEIGHT = 360


def nice_step(raw: float) -> float:
    """Ett runt steg som rymmer raw, så axelns etiketter blir läsbara."""
    magnitude = 10 ** floor(log10(raw))
    return next(
        (
            candidate * magnitude
            for candidate in NICE_STEPS
            if candidate * magnitude >= raw
        ),
        NICE_STEPS[-1] * magnitude,
    )


class ChartBase(QWidget):
    """Gemensam bas för graferna: marginaler, titel, rutnät, axlar och legend."""

    def __init__(
        self,
        title: str,
        value_axis: str,
        *,
        margin_bottom: int,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.value_axis = value_axis
        self.margin_bottom = margin_bottom
        self.setMinimumHeight(MIN_HEIGHT)
        self.setMaximumHeight(MAX_HEIGHT)

    def _plot_rect(self) -> QRectF:
        """Ytan grafen ritas på, innanför marginalerna."""
        return QRectF(
            MARGIN_LEFT,
            MARGIN_TOP,
            max(1.0, self.width() - MARGIN_LEFT - MARGIN_RIGHT),
            max(1.0, self.height() - MARGIN_TOP - self.margin_bottom),
        )

    def _prepare(self, painter: QPainter) -> tuple[QColor, QColor]:
        """Fyller bakgrunden och ger (textfärg, rutnätsfärg) ur paletten."""
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        text = palette.color(QPalette.ColorRole.WindowText)
        grid = QColor(text)
        grid.setAlpha(GRID_ALPHA)
        painter.fillRect(self.rect(), palette.color(QPalette.ColorRole.Base))
        return text, grid

    def _draw_title(self, painter: QPainter, text: QColor) -> None:
        font = QFont(self.font())
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(text)
        painter.drawText(
            QRectF(0, 0, self.width(), MARGIN_TOP),
            Qt.AlignmentFlag.AlignCenter,
            self.title,
        )

    def _draw_axes_frame(self, painter: QPainter, plot: QRectF, text: QColor) -> None:
        """De två axelstrecken; rutnätet ritas per graf."""
        painter.setFont(self._small_font())
        painter.setPen(QPen(text, 1))
        painter.drawLine(plot.topLeft(), plot.bottomLeft())
        painter.drawLine(plot.bottomLeft(), plot.bottomRight())

    def _draw_grid_line(
        self,
        painter: QPainter,
        plot: QRectF,
        y: float,
        text: QColor,
        grid: QColor,
        label: str,
    ) -> None:
        """En vågrät linje med sin etikett till vänster."""
        painter.setPen(QPen(grid, 1))
        painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        painter.setPen(text)
        painter.drawText(
            QRectF(0, y - TICK_HEIGHT / 2, MARGIN_LEFT - 6, TICK_HEIGHT),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            label,
        )

    def _draw_value_axis_title(self, painter: QPainter, plot: QRectF) -> None:
        """Axelns titel, roterad längs vänsterkanten."""
        painter.save()
        painter.translate(MARGIN_LEFT / 2 - 6, plot.center().y())
        painter.rotate(-90)
        painter.drawText(
            QRectF(-plot.height() / 2, -TICK_HEIGHT / 2, plot.height(), TICK_HEIGHT),
            Qt.AlignmentFlag.AlignCenter,
            self.value_axis,
        )
        painter.restore()

    def _draw_legend(
        self,
        painter: QPainter,
        text: QColor,
        entries: list[tuple[str, QColor]],
        draw_marker,
    ) -> None:
        """Teckenförklaringen, centrerad längst ned.

        draw_marker ritar seriens markör, så staplar och linjer kan se olika ut
        utan att resten av legenden dupliceras.
        """
        if not entries:
            return
        font = self._small_font()
        painter.setFont(font)
        metrics = QFontMetrics(font)
        widths = [
            metrics.horizontalAdvance(name) + LEGEND_LINE + LEGEND_GAP
            for name, _color in entries
        ]
        x = (self.width() - (sum(widths) - LEGEND_GAP)) / 2
        y = self.height() - LEGEND_HEIGHT / 2
        for (name, color), width in zip(entries, widths, strict=True):
            draw_marker(painter, x, y, color)
            painter.setPen(text)
            painter.drawText(
                QPointF(x + LEGEND_LINE + LEGEND_GAP, y + metrics.ascent() / 2 - 1),
                name,
            )
            x += width

    def _small_font(self) -> QFont:
        font = QFont(self.font())
        size = font.pointSizeF()
        if size > 0:
            font.setPointSizeF(max(MIN_FONT_SIZE, size - 1))
        return font
