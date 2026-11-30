"""Inställningsdelar (TASK-43).

Sektionerna som bygger vyernas inställningsdialoger, dialogen och knappen som
öppnar den. Temat växlas med ThemeToggle i varje vys överkant (TASK-156), och
modellistan öppnas från detektionsvyns Hantera modeller-knapp.
"""

from datetime import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from xray_detector.domain.capture import Region
from xray_detector.domain.training import (
    NIGHT_END_DEFAULT,
    NIGHT_END_KEY,
    NIGHT_START_DEFAULT,
    NIGHT_START_KEY,
    Augmentation,
    format_clock,
    parse_clock,
)
from xray_detector.ui.badge import (
    HIDE_FRAMES_KEY,
    SHOW_FRAMES_KEY,
    SWAP_FRAMES_KEY,
    badge_delays,
    badge_swap_frames,
)
from xray_detector.ui.colors import ERROR_COLOR, GEAR_COLOR, MUTED_TEXT
from xray_detector.ui.shortcuts import mnemonic
from xray_detector.ui.style import LIST_MAX_WIDTH, FormCard, apply_metrics, button

SORT_KEY = "dataset/sort_order"
SORT_NEWEST = "newest"
SORT_OLDEST = "oldest"
SORT_ORDERS = {SORT_NEWEST: "Nyast först", SORT_OLDEST: "Äldst först"}
NO_CLASSES = "Inga klasser valda – ingen detektion körs"
TRAIN_RATIO_KEY = "training/train_ratio"
TRAIN_RATIO_DEFAULT = 80
AUGMENTATION_KEY = "training/augmentation"
CLASS_COLUMNS = 5
CLASS_LIST_MAX_HEIGHT = 420
PANEL_LABELS = {"left": "Vänster", "right": "Höger"}
REGION_FIELDS = (
    ("x", "X (px)"),
    ("y", "Y (px)"),
    ("width", "Bredd (px)"),
    ("height", "Höjd (px)"),
)
REGION_FIELD_MAX = 16384
SHARED_REGION_LABEL = "Samma yta för båda videokällorna"
S_MARK_REGION = "Markera i videokälla"
S_CLEAR_REGION = "Rensa yta"


def sort_order(settings) -> str:
    """Vald sortering i datasetvyn; nyast först när inget val sparats (TASK-56)."""
    value = settings.value(SORT_KEY, SORT_NEWEST, type=str)
    return value if value in SORT_ORDERS else SORT_NEWEST


def train_ratio(settings) -> float:
    """Andel av bildparen som hamnar i train, som 0-1 (TASK-72).

    Värdet sparas i procent så inställningen går att läsa i settings.ini, och
    kläms till 1-99 så både train och val får minst en grupp.
    """
    percent = settings.value(TRAIN_RATIO_KEY, TRAIN_RATIO_DEFAULT, type=int)
    return max(1, min(99, int(percent))) / 100.0


def augmentation(settings) -> Augmentation:
    """Bildvariationen som sparats i settings, annars default (TASK-177).

    Hela uppsättningen ligger som JSON under en nyckel, så vyn och
    träningsprocessen läser samma värden och ett nytt fält inte kräver en egen
    nyckel. Ett otydbart värde ger default i stället för ett undantag.
    """
    return Augmentation.from_json(settings.value(AUGMENTATION_KEY, ""))


class TrainingScheduleSection(FormCard):
    """Träningsschema: nattfönster och inaktivitetsgräns (TASK-7, flyttad hit)."""

    def __init__(self, settings, parent=None) -> None:
        super().__init__("Träningsschema", parent)
        self.settings = settings
        form = self.form
        self.night_start = QSpinBox()
        self.night_start.setRange(0, 23)
        self.night_start.setValue(
            parse_clock(settings.value(NIGHT_START_KEY), NIGHT_START_DEFAULT).hour
        )
        self.night_start.valueChanged.connect(
            lambda hour: self._save_clock(hour, is_start=True)
        )
        form.addRow(QLabel("Nattfönster börjar (timme):"), self.night_start)
        self.night_end = QSpinBox()
        self.night_end.setRange(0, 23)
        self.night_end.setValue(
            parse_clock(settings.value(NIGHT_END_KEY), NIGHT_END_DEFAULT).hour
        )
        self.night_end.valueChanged.connect(
            lambda hour: self._save_clock(hour, is_start=False)
        )
        form.addRow(QLabel("Nattfönster slutar (timme):"), self.night_end)
        self.inactivity = QSpinBox()
        self.inactivity.setRange(1, 240)
        self.inactivity.setValue(
            int(settings.value("training/inactivity_minutes", 30, type=int))
        )
        self.inactivity.valueChanged.connect(
            lambda minutes: settings.setValue("training/inactivity_minutes", minutes)
        )
        form.addRow(QLabel("Inaktivitet innan träning (min):"), self.inactivity)

    def _save_clock(self, hour: int, is_start: bool) -> None:
        key = NIGHT_START_KEY if is_start else NIGHT_END_KEY
        self.settings.setValue(key, format_clock(time(hour, 0)))


def _fraction(value: float, step: float, decimals: int, maximum: float = 1.0) -> QDoubleSpinBox:
    """Fält för en andel av bilden eller av en färgkanal."""
    widget = QDoubleSpinBox()
    widget.setDecimals(decimals)
    widget.setRange(0.0, maximum)
    widget.setSingleStep(step)
    widget.setValue(value)
    return widget


class AugmentationSection(FormCard):
    """Bildvariationen under träningen, per modellfamilj (TASK-177).

    Fälten är familjeneutrala, men ramverken kan olika mycket: YOLO har mosaic
    och bildblandning, RF-DETR har i stället egen omskalning och en
    albumentations-pipeline. Fält som vald familj inte kan använda stängs av i
    stället för att döljas, så värdena finns kvar när familjen byts tillbaka.
    Ändringar sparas direkt, som träningsschemat.
    """

    def __init__(self, settings, family: str, parent=None) -> None:
        super().__init__("Augmentation", parent)
        self.settings = settings
        self.family = family
        form = self.form
        values = augmentation(settings)
        self.fliplr = _fraction(values.fliplr, 0.05, 2)
        self.flipud = _fraction(values.flipud, 0.05, 2)
        self.degrees = _fraction(values.degrees, 5.0, 0, maximum=180.0)
        self.scale = _fraction(values.scale, 0.05, 2)
        self.translate = _fraction(values.translate, 0.05, 2)
        self.shear = _fraction(values.shear, 0.5, 1, maximum=10.0)
        self.perspective = _fraction(values.perspective, 0.0001, 4, maximum=0.001)
        self.hsv_h = _fraction(values.hsv_h, 0.005, 3)
        self.hsv_s = _fraction(values.hsv_s, 0.05, 2)
        self.hsv_v = _fraction(values.hsv_v, 0.05, 2)
        self.mosaic = _fraction(values.mosaic, 0.05, 2)
        self.mixup = _fraction(values.mixup, 0.05, 2)
        self.cutmix = _fraction(values.cutmix, 0.05, 2)
        self.copy_paste = _fraction(values.copy_paste, 0.05, 2)
        self.close_mosaic = QSpinBox()
        self.close_mosaic.setRange(0, 1000)
        self.close_mosaic.setValue(values.close_mosaic)
        self.scale_jitter = QCheckBox("Skala om träningsbeskäringen (scale_jitter)")
        self.scale_jitter.setChecked(values.scale_jitter)
        self.native_flip = QCheckBox("Horisontell spegling (p=0.5)")
        self.native_flip.setChecked(values.native_flip)
        self.custom = QCheckBox("Bygg egen pipeline (albumentations)")
        self.custom.setChecked(values.custom)
        # fälten delas upp efter vilken familj som kan använda dem
        self._shared_fields = (
            self.fliplr,
            self.flipud,
            self.degrees,
            self.scale,
            self.translate,
            self.shear,
            self.perspective,
            self.hsv_h,
            self.hsv_s,
            self.hsv_v,
        )
        self._yolo_fields = (
            self.mosaic,
            self.close_mosaic,
            self.mixup,
            self.cutmix,
            self.copy_paste,
        )
        form.addRow("Horisontell spegling:", self.fliplr)
        form.addRow("Vertikal spegling:", self.flipud)
        form.addRow("Rotation (grader):", self.degrees)
        form.addRow("Omskalning:", self.scale)
        form.addRow("Förskjutning:", self.translate)
        form.addRow("Skevning (grader):", self.shear)
        form.addRow("Perspektiv:", self.perspective)
        form.addRow("Nyans:", self.hsv_h)
        form.addRow("Mättnad:", self.hsv_s)
        form.addRow("Ljushet:", self.hsv_v)
        form.addRow("Mosaic:", self.mosaic)
        form.addRow("Stäng av mosaic vid epok:", self.close_mosaic)
        form.addRow("Mixup:", self.mixup)
        form.addRow("Cutmix:", self.cutmix)
        form.addRow("Copy-paste:", self.copy_paste)
        # kryssrutorna bär sin egen text, så raden inte upprepar den
        form.addRow(self.scale_jitter)
        form.addRow(self.native_flip)
        form.addRow(self.custom)
        hint = QLabel(
            "YOLO och RF-DETR kan olika mycket. Mosaic och bildblandning finns "
            "bara i YOLO. RF-DETR:s egen väg har bara omskalning och horisontell "
            "spegling med fast sannolikhet 0.5: vertikal spegling, rotation och "
            "exakta sannolikheter kräver den egna pipelinen, som bygger en "
            "albumentations-pipeline och därför kräver paketet albumentations "
            "(uv sync --extra rfdetr). Fälten som vald familj inte kan använda "
            "är avstängda."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED_TEXT};")
        form.addRow(hint)
        for widget in (*self._shared_fields, *self._yolo_fields):
            widget.valueChanged.connect(self._save)
        self.scale_jitter.toggled.connect(self._save)
        self.native_flip.toggled.connect(self._save)
        self.custom.toggled.connect(self._save)
        self.custom.toggled.connect(self._refresh_enabled)
        self._refresh_enabled()

    def value(self) -> Augmentation:
        """Fälten som en Augmentation."""
        return Augmentation(
            fliplr=self.fliplr.value(),
            flipud=self.flipud.value(),
            degrees=self.degrees.value(),
            scale=self.scale.value(),
            translate=self.translate.value(),
            shear=self.shear.value(),
            perspective=self.perspective.value(),
            hsv_h=self.hsv_h.value(),
            hsv_s=self.hsv_s.value(),
            hsv_v=self.hsv_v.value(),
            mosaic=self.mosaic.value(),
            close_mosaic=self.close_mosaic.value(),
            mixup=self.mixup.value(),
            cutmix=self.cutmix.value(),
            copy_paste=self.copy_paste.value(),
            scale_jitter=self.scale_jitter.isChecked(),
            native_flip=self.native_flip.isChecked(),
            custom=self.custom.isChecked(),
        )

    def _save(self, *_args) -> None:
        """Sparar hela uppsättningen, så vyn och träningen läser samma värden."""
        self.settings.setValue(AUGMENTATION_KEY, self.value().to_json())

    def _refresh_enabled(self, *_args) -> None:
        """Stänger av de fält vald familj inte kan använda (TASK-177).

        RF-DETR använder de gemensamma fälten först när den egna pipelinen är
        vald, eftersom paketet annars kör sin egen torchvision-väg. Den vägen
        har bara omskalning och horisontell spegling, så de två kryssrutorna
        gäller i stället för fälten när pipelinen är av.
        """
        yolo = self.family == "yolo"
        custom = self.custom.isChecked()
        for widget in self._yolo_fields:
            self._set_row_enabled(widget, yolo)
        for widget in self._shared_fields:
            self._set_row_enabled(widget, yolo or custom)
        self._set_row_enabled(self.scale_jitter, not yolo)
        self._set_row_enabled(self.native_flip, not yolo and not custom)
        self._set_row_enabled(self.custom, not yolo)

    def _set_row_enabled(self, widget: QWidget, enabled: bool) -> None:
        """Stänger av fältet och dess etikett tillsammans."""
        widget.setEnabled(enabled)
        label = self.form.labelForField(widget)
        if label is not None:
            label.setEnabled(enabled)


class DatasetActionSection(FormCard):
    """Datasetets egna åtgärder i datasetvyns inställningar (TASK-200).

    Knapparna låg förut i vyens översta rad. Vyn skapar och äger dem, eftersom
    den slår av och på dem medan ett export-, import- eller variationsjobb
    kör; kortet lånar dem medan dialogen är öppen, och vyn tar tillbaka dem när
    den stängs. Raderna anger vilka knappar som hör ihop.
    """

    def __init__(self, rows: tuple[tuple, ...], parent=None) -> None:
        super().__init__("Datasetåtgärder", parent)
        # knappraderna behöver mer plats än ett ensamt formulärfält (TASK-200)
        self.setMaximumWidth(LIST_MAX_WIDTH)
        for widgets in rows:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            for widget in widgets:
                row.addWidget(widget)
            row.addStretch(1)
            self.form.addRow(row)
        hint = QLabel(
            "Knapparna rör hela datasetet: bildvariationer, export och import "
            "samt datasetets klasslista. Två jobb som rör datasetet kör aldrig "
            "samtidigt, och en pågående export står i statusraden."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED_TEXT};")
        self.form.addRow(hint)


class BadgeSection(FormCard):
    """Fördröjningen för klassmärket i videofönstren (TASK-84).

    Märket kräver ett antal ramar i följd med klassen innan det visas och
    lika många utan innan det döljs, så en detektion nära tröskelvärdet inte
    får märket att flimra. Trögheten i platsbyten ställs in här också: den
    säkraste klassen ligger överst, men tar bara över platsen när den varit
    säkrast ett antal ramar i följd (TASK-86). Ändringar sparas direkt och
    slår igenom på båda panelerna utan att dialogen stängs.
    """

    def __init__(self, settings, on_changed, parent=None) -> None:
        super().__init__("Klassmärke", parent)
        self.settings = settings
        self.on_changed = on_changed
        form = self.form
        show_frames, hide_frames = badge_delays(settings)
        self.show_frames = QSpinBox()
        self.show_frames.setRange(1, 60)
        self.show_frames.setSuffix(" bildrutor")
        self.show_frames.setValue(show_frames)
        self.show_frames.valueChanged.connect(self._on_show_changed)
        form.addRow(QLabel("Visa efter:"), self.show_frames)
        self.hide_frames = QSpinBox()
        self.hide_frames.setRange(1, 120)
        self.hide_frames.setSuffix(" bildrutor")
        self.hide_frames.setValue(hide_frames)
        self.hide_frames.valueChanged.connect(self._on_hide_changed)
        form.addRow(QLabel("Dölj efter:"), self.hide_frames)
        self.swap_frames = QSpinBox()
        self.swap_frames.setRange(1, 120)
        self.swap_frames.setSuffix(" bildrutor")
        self.swap_frames.setValue(badge_swap_frames(settings))
        self.swap_frames.valueChanged.connect(self._on_swap_changed)
        form.addRow(QLabel("Byt plats efter:"), self.swap_frames)
        hint = QLabel(
            "Antal bildrutor i följd som klassen måste detekteras i innan märket "
            "visas, respektive saknas i innan det döljs. Platsbytet kräver "
            "lika många bildrutor i följd där en annan klass är säkrare, så två "
            "klasser med nästan samma sannolikhet inte byter plats ofta."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED_TEXT};")
        form.addRow(hint)

    def _on_show_changed(self, frames: int) -> None:
        self.settings.setValue(SHOW_FRAMES_KEY, frames)
        self.on_changed()

    def _on_hide_changed(self, frames: int) -> None:
        self.settings.setValue(HIDE_FRAMES_KEY, frames)
        self.on_changed()

    def _on_swap_changed(self, frames: int) -> None:
        self.settings.setValue(SWAP_FRAMES_KEY, frames)
        self.on_changed()


class RegionSection(FormCard):
    """Detektionsytan per videokälla, i bildens pixlar (TASK-194, TASK-197).

    Fälten anger ytans övre vänstra hörn och storlek. Kryssrutan ger båda
    videokällorna exakt samma värden; utan den ställs varje videokälla in för
    sig. Markera i videokälla stänger dialogen och sätter panelen i
    markeringsläge, där ytan ritas, flyttas och storleksändras; Spara
    markering i videofönstret stänger läget och vyn öppnar dialogen igen, så
    fälten visar den markerade ytan. Ändringar sparas direkt, som klassmärket.
    """

    def __init__(
        self,
        regions: dict,
        frame_sizes: dict,
        shared: bool,
        on_region,
        on_shared,
        on_pick,
        parent=None,
    ) -> None:
        super().__init__("Detektionsyta", parent)
        self.regions = dict(regions)
        self.frame_sizes = dict(frame_sizes)
        self.shared = shared
        self.on_region = on_region
        self.on_shared = on_shared
        self.on_pick = on_pick
        self.fields: dict[str, dict[str, QSpinBox]] = {}
        self.groups: dict[str, QWidget] = {}
        self.titles: dict[str, QLabel] = {}
        self.pick_buttons: dict[str, QPushButton] = {}
        self.clear_buttons: dict[str, QPushButton] = {}
        self.hints: dict[str, QLabel] = {}
        # kryssrutan ligger överst, så den gäller båda raderna nedanför
        self.shared_box = QCheckBox(SHARED_REGION_LABEL)
        self.shared_box.setChecked(shared)
        self.shared_box.toggled.connect(self._on_shared_toggled)
        self.form.addRow(self.shared_box)
        for source_id in ("left", "right"):
            self._add_group(source_id)
        self.refresh()

    def refresh(self) -> None:
        """Fyller fälten och anpassar raderna efter kryssrutan."""
        for source_id in ("left", "right"):
            visible = not self.shared or source_id == "left"
            self.groups[source_id].setVisible(visible)
            if not visible:
                continue
            size = self._frame_size(source_id)
            region = self._shown_region(source_id)
            title = "Båda källorna" if self.shared else PANEL_LABELS[source_id]
            self.titles[source_id].setText(f"<b>{title}</b>")
            for name, field in self.fields[source_id].items():
                if region is None:
                    value = 0 if name in ("x", "y") else 1
                else:
                    value = getattr(region, name)
                field.blockSignals(True)
                field.setValue(value)
                field.setEnabled(size is not None)
                field.blockSignals(False)
            self._set_hint(source_id, size)
            self.pick_buttons[source_id].setEnabled(self._pick_target(source_id) is not None)
            self.clear_buttons[source_id].setEnabled(
                self._stored_region(source_id) is not None
            )

    def _add_group(self, source_id: str) -> None:
        """Etikett, fyra fält och knapparna för en videokälla."""
        group = QWidget()
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel()
        title.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(title)
        grid = QGridLayout()
        fields: dict[str, QSpinBox] = {}
        for column, (name, label) in enumerate(REGION_FIELDS):
            grid.addWidget(QLabel(label), 0, column)
            field = QSpinBox()
            field.setRange(1 if name in ("width", "height") else 0, REGION_FIELD_MAX)
            field.setSuffix(" px")
            # värdet ska gälla när fältet är klart, inte för varje tecken
            field.setKeyboardTracking(False)
            field.valueChanged.connect(
                lambda _value, sid=source_id: self._on_value_changed(sid)
            )
            grid.addWidget(field, 1, column)
            fields[name] = field
        layout.addLayout(grid)
        row = QHBoxLayout()
        pick = button(S_MARK_REGION)
        pick.setToolTip(
            "Stänger dialogen och sätter videokällan i markeringsläge: dra för "
            "att rita en ny rektangel, flytta den med ett drag inuti den och "
            "storleksändra med handtagen. Spara markering tar dig tillbaka hit."
        )
        pick.clicked.connect(lambda: self._on_pick(source_id))
        clear = button(S_CLEAR_REGION)
        clear.clicked.connect(lambda: self._on_clear(source_id))
        hint = QLabel()
        hint.setStyleSheet(f"color: {MUTED_TEXT};")
        row.addWidget(pick)
        row.addWidget(clear)
        row.addWidget(hint, 1)
        layout.addLayout(row)
        self.form.addRow(group)
        self.fields[source_id] = fields
        self.groups[source_id] = group
        self.titles[source_id] = title
        self.pick_buttons[source_id] = pick
        self.clear_buttons[source_id] = clear
        self.hints[source_id] = hint

    def _stored_region(self, source_id: str) -> Region | None:
        """Den sparade ytan; vid delad yta den som finns."""
        if not self.shared:
            return self.regions.get(source_id)
        region = self.regions.get("left")
        return region if region is not None else self.regions.get("right")

    def _shown_region(self, source_id: str) -> Region | None:
        """Ytan fälten visar: den sparade ytan, annars hela bilden."""
        region = self._stored_region(source_id)
        if region is not None:
            return region
        size = self._frame_size(source_id)
        if size is None:
            return None
        return Region(0, 0, *size)

    def _frame_size(self, source_id: str) -> tuple[int, int] | None:
        """Bildens storlek; vid delad yta den panel som har en bild."""
        if not self.shared:
            return self.frame_sizes.get(source_id)
        return self.frame_sizes.get("left") or self.frame_sizes.get("right")

    def _pick_target(self, source_id: str) -> str | None:
        """Panelen knappen markerar i; None när panelen saknar bild."""
        if not self.shared:
            return source_id if self.frame_sizes.get(source_id) else None
        if self.frame_sizes.get("left"):
            return "left"
        if self.frame_sizes.get("right"):
            return "right"
        return None

    def _region_from_fields(self, source_id: str) -> Region:
        """Fälten som en yta, klippt så den alltid ryms i bilden."""
        fields = self.fields[source_id]
        x = fields["x"].value()
        y = fields["y"].value()
        width = fields["width"].value()
        height = fields["height"].value()
        size = self._frame_size(source_id)
        if size is not None:
            frame_width, frame_height = size
            x = min(x, frame_width - 1)
            y = min(y, frame_height - 1)
            width = min(width, frame_width - x)
            height = min(height, frame_height - y)
        return Region(x, y, width, height)

    def _show_fields(self, source_id: str, region: Region) -> None:
        """Skriver tillbaka de klippta värdena, så fälten och ytan stämmer."""
        for name, field in self.fields[source_id].items():
            value = getattr(region, name)
            if field.value() == value:
                continue
            field.blockSignals(True)
            field.setValue(value)
            field.blockSignals(False)

    def _set_hint(self, source_id: str, size: tuple[int, int] | None) -> None:
        if size is None:
            self.hints[source_id].setText("Ingen videokälla vald")
        else:
            self.hints[source_id].setText(f"Bilden är {size[0]}×{size[1]} px")

    def _on_value_changed(self, source_id: str) -> None:
        target = self._pick_target(source_id) or source_id
        region = self._region_from_fields(source_id)
        self._show_fields(source_id, region)
        if self.shared:
            self.regions["left"] = region
            self.regions["right"] = region
        else:
            self.regions[target] = region
        self.on_region(target, region)

    def _on_shared_toggled(self, shared: bool) -> None:
        self.shared = shared
        self.on_shared(shared)
        self.refresh()

    def _on_clear(self, source_id: str) -> None:
        target = self._pick_target(source_id) or source_id
        if self.shared:
            self.regions["left"] = None
            self.regions["right"] = None
        else:
            self.regions[target] = None
        self.on_region(target, None)
        self.refresh()

    def _on_pick(self, source_id: str) -> None:
        """Stänger dialogen och sätter panelen i markeringsläge (TASK-197)."""
        target = self._pick_target(source_id)
        if target is None:
            return
        if self.on_pick(target):
            # videokällan måste synas när ytan markeras, så dialogen stängs;
            # vyn öppnar den igen när markeringen sparas
            dialog = self.window()
            if isinstance(dialog, QDialog):
                dialog.reject()


class DetectionModelSection(FormCard):
    """Modellvalet, modellistan och tröskeln i detektionsvyns inställningar (TASK-196).

    Kortet bygger inga egna fält: vyn skapar väljaren, Hantera
    modeller-knappen och tröskelfältet och lånar ut dem medan dialogen är
    öppen. Vyn läser valet när en modell laddas och sparar det när appen
    stängs, så fälten måste vara samma instanser mellan gångerna; vyn tar
    tillbaka dem när dialogen stängs.
    """

    def __init__(self, model_combo, manage_button, threshold, parent=None) -> None:
        super().__init__("Modell", parent)
        form = self.form
        form.addRow("Modell:", model_combo)
        form.addRow(manage_button)
        form.addRow("Tröskel:", threshold)
        hint = QLabel(
            "Modellen körs i båda videokällorna. Tröskeln avgör hur säker en "
            "detektion måste vara för att visas, och gäller direkt utan att "
            "modellen laddas om."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED_TEXT};")
        form.addRow(hint)


class SourceSection(FormCard):
    """Videokällan per panel i detektionsvyns inställningar (TASK-202).

    Kortet bygger inga egna fält: panelen skapar sin källväljare och kortet äger
    den sedan, som modellkortet (TASK-196). Ett annat val startar strömmen
    direkt, och väljaren syns bara här.
    """

    def __init__(self, selectors: dict, parent=None) -> None:
        super().__init__("Videokälla", parent)
        for source_id in ("left", "right"):
            selector = selectors[source_id]
            self.form.addRow(f"{PANEL_LABELS[source_id]}:", selector)
            # panelen håller väljaren gömd mellan gångerna, och hide() sätter en
            # flagga som en layout inte rensar: kortet måste visa den själv
            selector.show()
        hint = QLabel(
            "Källan startas direkt när ett annat val görs. Upplösning och "
            "pixelformat ställs in i raden ovanför bilden, när en UVC-kamera är "
            "vald."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED_TEXT};")
        self.form.addRow(hint)


class ClassFilterSection(QGroupBox):
    """Klasserna som vald modell ska detektera (TASK-53).

    Klasslistan följer modellen, så sektionen byggs om varje gång dialogen
    öppnas. Bortvalda klasser sparas av vyn, inte här. En modell kan ha
    hundratals klasser (COCO-80), så rutorna ligger i ett rutnät i en
    rullista i stället för en enda lång kolumn (TASK-75). Knappen ovanför
    listan växlar mellan alla och inga klasser (TASK-77).
    """

    def __init__(self, class_names, disabled, on_changed, parent=None) -> None:
        super().__init__("Klasser", parent)
        self.on_changed = on_changed
        self.checkboxes: dict[str, QCheckBox] = {}
        layout = QVBoxLayout(self)
        if not class_names:
            layout.addWidget(QLabel("Klasserna läses när modellen har laddats."))
            return
        self.toggle_button = button(mnemonic("Markera alla", "M"))
        self.toggle_button.clicked.connect(self._toggle_all)
        row = QHBoxLayout()
        row.addWidget(self.toggle_button)
        row.addStretch(1)
        layout.addLayout(row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMaximumHeight(CLASS_LIST_MAX_HEIGHT)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 0, 0)
        for index, name in enumerate(class_names):
            box = QCheckBox(name)
            box.setChecked(name not in disabled)
            box.toggled.connect(self._on_toggled)
            grid.addWidget(box, index // CLASS_COLUMNS, index % CLASS_COLUMNS)
            self.checkboxes[name] = box
        self.scroll.setWidget(content)
        # rullistan är så bred att alla kolumner syns även när höjden rullar
        self.scroll.setMinimumWidth(
            content.sizeHint().width()
            + self.scroll.verticalScrollBar().sizeHint().width()
            + 2 * self.scroll.frameWidth()
        )
        layout.addWidget(self.scroll)
        self.warning = QLabel(NO_CLASSES)
        self.warning.setStyleSheet(f"color: {ERROR_COLOR};")
        layout.addWidget(self.warning)
        self._update_toggle_text()
        self._update_warning()

    def selected(self) -> list[str]:
        return [name for name, box in self.checkboxes.items() if box.isChecked()]

    def _toggle_all(self) -> None:
        """Markerar alla klasser, eller avmarkerar alla när alla redan är valda.

        Kryssrutornas signaler blockeras under omslaget, så vyn får ett enda
        besked och detektionen startas om en gång i stället för en gång per
        klass (TASK-77).
        """
        target = len(self.selected()) < len(self.checkboxes)
        for box in self.checkboxes.values():
            box.blockSignals(True)
            box.setChecked(target)
            box.blockSignals(False)
        self._update_toggle_text()
        self._update_warning()
        self.on_changed(self.selected())

    def _on_toggled(self, *_args) -> None:
        self._update_toggle_text()
        self._update_warning()
        self.on_changed(self.selected())

    def _update_toggle_text(self) -> None:
        """Etiketten visar vad nästa klick gör."""
        label = "Avmarkera alla" if len(self.selected()) == len(self.checkboxes) else "Markera alla"
        self.toggle_button.setText(mnemonic(label, "M"))

    def _update_warning(self) -> None:
        self.warning.setVisible(not self.selected())


class SettingsDialog(QDialog):
    """Vyens inställningar; ändringar sparas direkt och Stäng lämnar dem orörda.

    Dialogen visar de sektioner den får. En sektion som vyn håller gömd mellan
    gångerna, som modellkortet, visas här: hide() sätter en flagga som en layout
    inte rensar, så utan show() skulle sektionen aldrig synas (TASK-196).
    """

    def __init__(self, title: str, sections: list[QWidget], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        # stängda dialoger ska frigöras ur minnet (TASK-186)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = QVBoxLayout(self)
        for section in sections:
            layout.addWidget(section)
            section.show()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close = buttons.button(QDialogButtonBox.StandardButton.Close)
        close.setText("Stäng")
        apply_metrics(close)
        # Stäng är dialogens standardknapp, så Enter stänger den (TASK-116). Utan
        # detta blir sektionernas första knapp standardknapp och Enter utför då
        # dess åtgärd i stället, som att markera alla klasser.
        close.setDefault(True)
        for widget in self.findChildren(QPushButton):
            if widget is not close:
                widget.setAutoDefault(False)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


def gear_icon(size: int = 16) -> QIcon:
    """Kugghjul framför texten i inställningsknappen (TASK-43).

    Grå nyansen syns på både ljus och mörk palett; Qt tonar den själv när
    knappen är avstängd.
    """
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(GEAR_COLOR))
    center = size / 2
    painter.drawEllipse(QPointF(center, center), size * 0.30, size * 0.30)
    for index in range(8):
        painter.save()
        painter.translate(center, center)
        painter.rotate(index * 45)
        painter.drawRoundedRect(
            QRectF(-size * 0.09, -size * 0.48, size * 0.18, size * 0.26),
            size * 0.05,
            size * 0.05,
        )
        painter.restore()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    painter.drawEllipse(QPointF(center, center), size * 0.12, size * 0.12)
    painter.end()
    return QIcon(pixmap)


def settings_button(
    parent: QWidget,
    title: str,
    sections=None,
    before_open=None,
    after_close=None,
) -> QPushButton:
    """Knapp som öppnar vyens inställningar (Alt+I, TASK-54).

    En vy utan egna inställningar får en avstängd knapp på samma plats, så
    placeringen är densamma oavsett vilken flik som är öppen. before_open
    körs innan dialogen öppnas, så vyn kan avbryta det som dialogen ersätter.
    after_close körs när dialogen stängs, innan Qt river den, så en sektion
    som lånar vyns fält hinner lämna tillbaka dem (TASK-196).
    """
    widget = button(mnemonic("Inställningar", "I"), parent=parent)
    widget.setIcon(gear_icon())
    if sections is None:
        widget.setEnabled(False)
        widget.setToolTip("Vyn har inga egna inställningar")
        return widget

    def open_dialog() -> None:
        if before_open is not None:
            before_open()
        dialog = SettingsDialog(title, sections(), parent.window())
        if after_close is not None:
            dialog.finished.connect(after_close)
        dialog.exec()

    widget.clicked.connect(open_dialog)
    return widget
