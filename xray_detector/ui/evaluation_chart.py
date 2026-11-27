"""Staplar för utvärderingsdialogens jämförelse (TASK-158, TASK-188).

Grafen ritas med QPainter och hämtar bakgrund, text och rutnät ur widgetens
palett, precis som träningsgrafen, så den följer appens ljusa och mörka tema.
Staplarna delar y-axel, så höjden går att jämföra både inom en serie och
mellan serierna; en egen skala per serie hade gjort en modell med små tal lika
hög som en med stora. Marginaler, titel, rutnät och legend kommer från
ChartBase, som delas med linjegrafen.
"""

from dataclasses import dataclass, field

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter

from xray_detector.ui.chart_base import (
    LEGEND_LINE,
    TICK_COUNT,
    TICK_HEIGHT,
    ChartBase,
    nice_step,
)

#: Andelen av en kategoris bredd som lämnas tom mellan grupperna.
GROUP_PADDING = 0.18
BAR_GAP = 3.0
MARGIN_BOTTOM = 64


@dataclass
class BarSeries:
    """En serie staplar: namn, färg och ett värde per kategori."""

    name: str
    color: QColor
    values: list[float] = field(default_factory=list)


class BarChart(ChartBase):
    """Grupperade staplar med axlar, rutnät och legend.

    Kategorierna är det jämförelsen delar upp sig på — modellerna eller
    konfidensintervallen — och varje serie blir en stapel per kategori.
    percent formaterar axeln som procent, vilket andelarna använder.
    """

    def __init__(
        self,
        title: str,
        value_axis: str,
        *,
        percent: bool = False,
        parent=None,
    ) -> None:
        super().__init__(title, value_axis, margin_bottom=MARGIN_BOTTOM, parent=parent)
        self.percent = percent
        self.categories: list[str] = []
        self.series: list[BarSeries] = []

    def set_data(self, categories: list[str], series: list[BarSeries]) -> None:
        """Byter ut kategorierna och serierna; tomma serier ritas inte."""
        self.categories = list(categories)
        self.series = [item for item in series if item.values]
        self.update()

    def has_data(self) -> bool:
        """Sant när det finns något att rita."""
        return bool(self.categories) and bool(self.series)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        text, grid = self._prepare(painter)
        plot = self._plot_rect()
        ticks = _ticks(self._top())
        self._draw_title(painter, text)
        self._draw_axes(painter, plot, text, grid, ticks)
        self._draw_bars(painter, plot, ticks[-1])
        self._draw_legend(
            painter,
            text,
            [(item.name, item.color) for item in self.series],
            _draw_bar_marker,
        )

    def _top(self) -> float:
        """Det högsta värdet någon serie har, alltså axelns tak."""
        values = [value for item in self.series for value in item.values]
        return max(values) if values else 0.0

    def _draw_axes(
        self,
        painter: QPainter,
        plot: QRectF,
        text: QColor,
        grid: QColor,
        ticks: list[float],
    ) -> None:
        self._draw_axes_frame(painter, plot, text)
        top = ticks[-1]
        for value in ticks:
            y = plot.bottom() - (value / top if top else 0.0) * plot.height()
            self._draw_grid_line(painter, plot, y, text, grid, self._tick_text(value))
        self._draw_value_axis_title(painter, plot)
        self._draw_categories(painter, plot, text)

    def _draw_categories(self, painter: QPainter, plot: QRectF, text: QColor) -> None:
        """Kategorierna under axeln, avkortade så de ryms i sin egen spalt."""
        if not self.categories:
            return
        metrics = QFontMetrics(painter.font())
        slot = plot.width() / len(self.categories)
        for index, name in enumerate(self.categories):
            label = metrics.elidedText(name, Qt.TextElideMode.ElideRight, int(slot) - 4)
            painter.setPen(text)
            painter.drawText(
                QRectF(plot.left() + index * slot, plot.bottom() + 4, slot, TICK_HEIGHT),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                label,
            )

    def _draw_bars(self, painter: QPainter, plot: QRectF, top: float) -> None:
        if not self.categories or not self.series or top <= 0:
            return
        slot = plot.width() / len(self.categories)
        group = slot * (1 - GROUP_PADDING)
        width = group / len(self.series)
        painter.setPen(Qt.PenStyle.NoPen)
        for category, _name in enumerate(self.categories):
            left = plot.left() + category * slot + (slot - group) / 2
            for position, item in enumerate(self.series):
                if category >= len(item.values):
                    continue
                height = (item.values[category] / top) * plot.height()
                if height <= 0:
                    continue
                painter.setBrush(item.color)
                painter.drawRect(
                    QRectF(
                        left + position * width,
                        plot.bottom() - height,
                        max(1.0, width - BAR_GAP),
                        height,
                    )
                )

    def _tick_text(self, value: float) -> str:
        if self.percent:
            return f"{value:.0%}"
        return f"{value:.0f}" if float(value).is_integer() else f"{value:.2f}"


def _draw_bar_marker(painter: QPainter, x: float, y: float, color: QColor) -> None:
    """Legendmarkören för en stapelserie: en liten fylld ruta."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(x, y - LEGEND_LINE / 2, LEGEND_LINE, LEGEND_LINE / 2))


def _ticks(maximum: float) -> list[float]:
    """Runda tal från noll upp till taket, så etiketterna blir läsbara."""
    if maximum <= 0:
        return [0.0, 1.0]
    step = nice_step(maximum / TICK_COUNT)
    ticks = []
    value = 0.0
    while value <= maximum + step * 1e-9:
        ticks.append(round(value, 10))
        value += step
    if ticks[-1] < maximum:
        ticks.append(round(ticks[-1] + step, 10))
    return ticks

