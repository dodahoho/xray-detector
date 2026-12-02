from pathlib import Path

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from xray_detector.application.background_task import BackgroundTask
from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.config import AppConfig
from xray_detector.domain.dataset import capture_group
from xray_detector.domain.detection import Detection
from xray_detector.infrastructure.dataset_store.export import export_coco, export_yolo
from xray_detector.infrastructure.dataset_store.image_io import read_image
from xray_detector.infrastructure.dataset_store.import_dataset import (
    MODE_REPLACE,
    import_yolo,
)
from xray_detector.infrastructure.dataset_store.pending import (
    list_pending,
    remove_pending,
)
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.ui.busy_indicator import BusyIndicator
from xray_detector.ui.capture_card import CaptureCard, Thumbnail
from xray_detector.ui.colors import (
    BORDER,
    CARD_BORDER,
    HEADER_BACKGROUND,
    MUTED_TEXT,
    PENDING_COLOR,
    SELECTED_BORDER,
    SUBTLE_TEXT,
)
from xray_detector.ui.dataset_cards import (
    HEADER_MARGINS,
    HEADER_OBJECT_NAME,
    SYNTHETIC_ICON_PATH,
    THUMB_HEIGHT,
    TIME_BADGE_GAP,
    UNKNOWN_DATE,
    _ask_import_mode,
    _capture_header,
    _card_style,
    _format_timestamp,
    _header_style,
    _header_text_style,
    _image_text,
    _mtime_timestamp,
    _ordered_dates,
    _pair_text,
    _pairs,
    _thumbnail_pixmap,
)
from xray_detector.ui.dataset_jobs import JobRunner
from xray_detector.ui.flow_layout import FlowLayout
from xray_detector.ui.image_utils import bgr_to_qimage
from xray_detector.ui.settings_dialog import (
    SORT_KEY,
    SORT_NEWEST,
    SORT_ORDERS,
    DatasetActionSection,
    settings_button,
    sort_order,
    train_ratio,
)
from xray_detector.ui.shortcuts import (
    bind_default_action,
    bind_delete,
    mnemonic,
    with_hint,
)
from xray_detector.ui.style import button
from xray_detector.ui.theme_toggle import ThemeToggle
from xray_detector.ui.variation_dialog import VariationDialog

ALL_CLASSES = "Alla klasser"
NO_MATCHES = "Inga bilder matchar filtret."
DATE_FORMAT = "yyyy-MM-dd"
ALL_IMAGES = "Alla bilder"
ORIGINALS_ONLY = "Endast original"
SYNTHETIC_ONLY = "Endast syntetiska"
IMAGE_TYPES = (
    (None, ALL_IMAGES),
    ("original", ORIGINALS_ONLY),
    ("synthetic", SYNTHETIC_ONLY),
)

__all__ = [
    "HEADER_MARGINS",
    "HEADER_OBJECT_NAME",
    "SYNTHETIC_ICON_PATH",
    "THUMB_HEIGHT",
    "TIME_BADGE_GAP",
    "UNKNOWN_DATE",
    "DatasetView",
]


class DatasetView(QWidget):
    open_annotation_requested = Signal(object)
    status_changed = Signal(str)
    #: datasetet ändrades, så träningsvyns översikt ska räknas om (TASK-186)
    dataset_changed = Signal()

    def __init__(self, config: AppConfig, dataset: DatasetStore, settings, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self.dataset_store = dataset
        self.settings = settings
        # nedskalade tumnaglar per (bild-id, mtime), så en omladdning bara
        # avkodar bilder som är nya eller ändrade (TASK-149)
        self._thumb_cache: dict[tuple[int, int], QImage] = {}
        self._thumbs: list[Thumbnail] = []
        self._groups: dict[int, list[Thumbnail]] = {}
        self._group_headers: dict = {}
        self._section_headings: dict[str, QLabel] = {}
        self._section_cards: dict[str, QWidget] = {}
        self._dataset: dict | None = None
        self._pending_by_group: dict[str, object] = {}
        self._refresh_task: BackgroundTask | None = None
        self._refresh_pending = False
        # export, import och variationer delar en runner, så två jobb som rör
        # datasetet aldrig kan köra samtidigt (TASK-188)
        self._jobs = JobRunner()
        self._export_label = ""
        self._data: dict | None = None
        self._date_bounds_ready = False

        layout = QVBoxLayout(self)
        # datasetets åtgärder ligger i vyens inställningar, men knapparna ägs av
        # vyn som slår av och på dem medan ett jobb kör (TASK-200)
        self.variation_button = button(mnemonic("Utöka med bildvariationer", "U"))
        self.variation_button.clicked.connect(self._on_add_variations)
        self.reset_button = button(mnemonic("Återställ till original", "R"))
        self.reset_button.clicked.connect(self._on_reset_synthetic)
        self.export_coco_button = button(mnemonic("Exportera COCO", "E"))
        self.export_coco_button.clicked.connect(self._on_export_coco)
        self.export_yolo_button = button(mnemonic("Exportera YOLO", "Y"))
        self.export_yolo_button.clicked.connect(self._on_export_yolo)
        # importen hör till samma rad som exporter: datasetet in och ut (TASK-159)
        self.import_button = button(mnemonic("Importera", "p"))
        self.import_button.clicked.connect(self._on_import)
        # klasslistan är datasetets egen, så rensningen står för sig själv (TASK-109)
        self.unused_classes_button = button(mnemonic("Ta bort oanvända klasser", "k"))
        self.unused_classes_button.clicked.connect(self._on_remove_unused_classes)
        self.action_card = DatasetActionSection(
            (
                (self.variation_button, self.reset_button),
                (self.export_coco_button, self.export_yolo_button, self.import_button),
                (self.unused_classes_button,),
            ),
            parent=self,
        )
        # kortet syns bara i dialogen, aldrig i vyn
        self.action_card.hide()

        # en rad ovanför bilderna: filtren och sorteringen till vänster,
        # åtgärderna till höger (TASK-200)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Klass:"))
        self.class_combo = QComboBox()
        self.class_combo.addItem(ALL_CLASSES, None)
        self.class_combo.currentIndexChanged.connect(self._on_filter_changed)
        bar.addWidget(self.class_combo)
        bar.addSpacing(12)
        bar.addWidget(QLabel("Bildtyp:"))
        self.type_combo = QComboBox()
        for key, label in IMAGE_TYPES:
            self.type_combo.addItem(label, key)
        self.type_combo.currentIndexChanged.connect(self._on_filter_changed)
        bar.addWidget(self.type_combo)
        bar.addSpacing(12)
        self.date_filter = QCheckBox("Datumintervall")
        self.date_filter.toggled.connect(self._on_date_filter_toggled)
        bar.addWidget(self.date_filter)
        self.date_from = QDateEdit()
        self.date_to = QDateEdit()
        for widget in (self.date_from, self.date_to):
            widget.setCalendarPopup(True)
            widget.setDisplayFormat(DATE_FORMAT)
            widget.setEnabled(False)
            widget.dateChanged.connect(self._on_filter_changed)
            bar.addWidget(widget)
            if widget is self.date_from:
                bar.addWidget(QLabel("till"))
        bar.addSpacing(12)
        # sorteringen låg förut i inställningarna och står nu efter filtren (TASK-200)
        bar.addWidget(QLabel("Sortering:"))
        self.sort_combo = QComboBox()
        for key, label in SORT_ORDERS.items():
            self.sort_combo.addItem(label, key)
        index = self.sort_combo.findData(sort_order(self.settings))
        if index >= 0:
            self.sort_combo.setCurrentIndex(index)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        bar.addWidget(self.sort_combo)
        bar.addStretch(1)
        self.delete_button = button(mnemonic("Ta bort markerade", "o"))
        self.delete_button.clicked.connect(self._on_delete)
        bar.addWidget(self.delete_button)
        self.settings_button = settings_button(
            self,
            "Inställningar – Dataset",
            self._settings_sections,
            after_close=self._detach_action_card,
        )
        bar.addWidget(self.settings_button)
        self.theme_toggle = ThemeToggle(self.settings)
        bar.addWidget(self.theme_toggle)
        layout.addLayout(bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(4, 4, 4, 4)
        self.content_layout.addStretch(1)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)

        self.busy = BusyIndicator(self)
        # Enter öppnar det markerade bildparet och Del tar bort det (TASK-116)
        bind_default_action(self, self._on_open_selected)
        bind_delete(self, self._on_delete)
        self.refresh()

    def _settings_sections(self) -> list:
        """Vyns egna inställningar: datasetets åtgärder (TASK-200).

        Sorteringen låg här förut och står nu i raden ovanför bilderna.
        """
        return [self.action_card]

    def _detach_action_card(self) -> None:
        """Tar tillbaka åtgärdskortet innan inställningsdialogen rivs (TASK-200).

        Kortet lånar vyns knappar medan inställningarna är öppna. Dialogen har
        WA_DeleteOnClose, så knapparna måste tillbaka till vyn innan Qt förstör
        dialogens barn; annars försvinner de mellan två gånger.
        """
        self.action_card.hide()
        self.action_card.setParent(self)

    def refresh(self) -> None:
        """Bygger om bildlistan; bilderna dekodas i en arbetstråd (TASK-40)."""
        if self._refresh_task is not None:
            # en omladdning pågår: kör en ny när den är klar så sista läget vinner
            self._refresh_pending = True
            return
        if not self.busy.is_busy():
            # en pågående export äger indikatorn och sin egen text
            self.busy.start("Bygger bildlistan...")
        task = BackgroundTask(self._load)
        task.succeeded.connect(self._build)
        task.failed.connect(self._on_load_failed)
        task.finished.connect(self._on_refresh_finished)
        self._refresh_task = task
        task.start()

    def _load(self) -> dict:
        """Läser datasetet och dekoder tumnaglarna utan att röra widgets (TASK-40, TASK-149).

        Bildavkodningen är den dyra delen: mätt 826 av 870 ms för 200 bilder.
        Bilderna skalas ner till tumnagelhöjd redan här, så minnet räcker till
        hela datasetet i stället för att varje bild ligger i full upplösning
        till en 170 px tumnagel. Cachen nycklas på (bild-id, mtime), så en
        omladdning efter en sparad annotering bara avkodar nya och ändrade
        bilder. QImage får skapas utanför GUI-tråden, QPixmap får det inte.
        """
        pending = list_pending(self.config.data_dir)
        dataset = self.dataset_store.load_dataset()
        images_dir = self.dataset_store.images_dir
        decoded: dict[int, QImage] = {}
        cache: dict[tuple[int, int], QImage] = {}
        for image in dataset["images"]:
            path = images_dir / image["file_name"]
            try:
                mtime = path.stat().st_mtime_ns
            except OSError:
                mtime = 0
            key = (image["id"], mtime)
            thumb = self._thumb_cache.get(key)
            if thumb is None:
                full = QImage(str(path))
                if full.isNull():
                    continue
                thumb = full.scaledToHeight(
                    THUMB_HEIGHT, Qt.TransformationMode.SmoothTransformation
                )
            cache[key] = thumb
            decoded[image["id"]] = thumb
        # bara bilder som finns kvar i datasetet behåller sin tumnagel
        self._thumb_cache = cache
        return {"dataset": dataset, "images": decoded, "pending": pending}

    def _on_load_failed(self, message: str) -> None:
        self.status_changed.emit(f"Kunde inte läsa datasetet: {message}")

    def _on_refresh_finished(self) -> None:
        self._refresh_task = None
        self._update_busy()
        if self._refresh_pending:
            self._refresh_pending = False
            self.refresh()

    def _update_busy(self) -> None:
        """Stänger indikatorn först när ingen omladdning, export, import eller utökning pågår."""
        if self._refresh_task is None and not self._jobs.is_busy():
            self.busy.stop()

    def wait_for_refresh(self, timeout_ms: int = 10000) -> None:
        """Väntar in en pågående omladdning (tester och stängning)."""
        while self._refresh_task is not None:
            if not self._refresh_task.wait(timeout_ms):
                return

    def _on_export_coco(self) -> None:
        self._start_export(
            "COCO", lambda export_root: export_coco(self.dataset_store, export_root)
        )

    def _on_export_yolo(self) -> None:
        """YOLO-exporten delar train/val med träningsvyns andel (TASK-72)."""
        ratio = train_ratio(self.settings)
        self._start_export(
            "YOLO",
            lambda export_root: export_yolo(self.dataset_store, export_root, ratio),
        )

    def _start_export(self, label: str, export) -> None:
        """Exporterar i en arbetstråd medan indikatorn visas (TASK-40)."""
        if self._jobs.is_busy():
            return
        self._export_label = label
        self.busy.start(f"Exporterar {label}...")
        self._set_export_enabled(False)
        self._jobs.start(
            f"export {label}",
            lambda: export(self.config.export_dir),
            self._on_export_done,
            self._on_export_failed,
            self._on_export_finished,
        )

    def _set_export_enabled(self, enabled: bool) -> None:
        self.export_coco_button.setEnabled(enabled)
        self.export_yolo_button.setEnabled(enabled)

    def _on_export_done(self, out) -> None:
        self.status_changed.emit(f"Exporterade {self._export_label} till {out}")

    def _on_export_failed(self, message: str) -> None:
        self.status_changed.emit(f"Export av {self._export_label} misslyckades: {message}")

    def _on_export_finished(self) -> None:
        self._update_busy()
        self._set_export_enabled(True)

    def wait_for_export(self, timeout_ms: int = 10000) -> None:
        """Väntar in ett pågående datasetjobb (tester och stängning)."""
        self._jobs.wait(timeout_ms)

    def _on_import(self) -> None:
        """Importerar ett YOLO-dataset från disk (TASK-159).

        Filväljaren öppnas i exportkatalogen, eftersom den vanligaste importen
        är att återställa en tidigare export. Finns det redan bilder i
        datasetet får användaren välja att ersätta, utöka eller avbryta.
        """
        if self._jobs.is_busy():
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importera YOLO-dataset",
            str(self.config.export_dir),
            "YOLO-dataset (data.yaml)",
        )
        if not path:
            return
        mode = MODE_REPLACE
        pairs = self._existing_pairs()
        if pairs:
            mode = _ask_import_mode(self, pairs)
            if mode is None:
                self.status_changed.emit("Importen avbröts")
                return
        self.busy.start("Importerar dataset...")
        self._set_import_enabled(False)
        self._jobs.start(
            "import",
            lambda: import_yolo(self.dataset_store, Path(path), mode),
            self._on_import_done,
            self._on_import_failed,
            self._on_import_finished,
        )

    def _existing_pairs(self) -> int:
        """Antal bildpar i datasetet just nu (TASK-159)."""
        images = self.dataset_store.metadata_document()["images"]
        return len({capture_group(image) for image in images})

    def _set_import_enabled(self, enabled: bool) -> None:
        self.import_button.setEnabled(enabled)

    def _on_import_done(self, result) -> None:
        message = f"Importerade {_image_text(result.images)} i {_pair_text(result.pairs)}"
        if result.skipped:
            message += f" ({result.skipped} filer gick inte att läsa)"
        self.status_changed.emit(message)
        self.dataset_changed.emit()
        self.refresh()

    def _on_import_failed(self, message: str) -> None:
        self.status_changed.emit(f"Import misslyckades: {message}")

    def _on_import_finished(self) -> None:
        self._update_busy()
        self._set_import_enabled(True)

    def wait_for_import(self, timeout_ms: int = 10000) -> None:
        """Väntar in ett pågående datasetjobb (tester och stängning)."""
        self._jobs.wait(timeout_ms)

    def _on_add_variations(self) -> None:
        """Utökar datasetet med de variationer dialogen valt (TASK-88).

        Dialogen räknar ut antalet bildpar innan den genomförs, och själva
        bildarbetet ligger i en arbetstråd eftersom varje variation skrivs som
        en egen bildfil.
        """
        if self._jobs.is_busy():
            return
        pairs = self._original_pairs()
        if not pairs:
            self.status_changed.emit("Det finns inga originalbilder att variera")
            return
        dialog = VariationDialog(pairs, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        settings = dialog.settings()
        if settings.total == 0:
            return
        self.busy.start("Skapar bildvariationer...")
        self._set_variation_enabled(False)
        self._jobs.start(
            "variationer",
            lambda: self.dataset_store.add_variations(settings),
            self._on_variations_done,
            self._on_variations_failed,
            self._on_variations_finished,
        )

    def _on_variations_done(self, added: int) -> None:
        self.status_changed.emit(f"Lade till {_pairs(added)} i datasetet")
        self.dataset_changed.emit()
        self.refresh()

    def _on_variations_failed(self, message: str) -> None:
        self.status_changed.emit(f"Kunde inte skapa bildvariationer: {message}")

    def _on_variations_finished(self) -> None:
        self._update_busy()
        self._set_variation_enabled(True)

    def wait_for_variations(self, timeout_ms: int = 10000) -> None:
        """Väntar in ett pågående datasetjobb (tester och stängning)."""
        self._jobs.wait(timeout_ms)

    def _set_variation_enabled(self, enabled: bool) -> None:
        self.variation_button.setEnabled(enabled)
        self.reset_button.setEnabled(enabled)

    def _on_reset_synthetic(self) -> None:
        """Raderar alla syntetiska bilder så bara originalen är kvar (TASK-88)."""
        if self._refuse_while_busy():
            return
        pairs = self._synthetic_pairs()
        if not pairs:
            self.status_changed.emit("Det finns inga syntetiska bilder att ta bort")
            return
        answer = QMessageBox.question(
            self,
            "Återställ till original",
            f"Ta bort {_pairs(pairs)}? Originalbilderna ligger kvar.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.dataset_store.delete_synthetic()
        self.status_changed.emit(f"Tog bort {_pairs(pairs)} från datasetet")
        self.dataset_changed.emit()
        self.refresh()

    def _original_pairs(self) -> int:
        """Antal bildpar som bara innehåller originalbilder (TASK-88)."""
        return self._pair_count(synthetic=False)

    def _synthetic_pairs(self) -> int:
        """Antal bildpar som är syntetiskt genererade (TASK-88)."""
        return self._pair_count(synthetic=True)

    def _pair_count(self, synthetic: bool) -> int:
        """Antalet fångstgrupper av den ena eller andra typen i det lästa datasetet."""
        if self._dataset is None:
            return 0
        return len(
            {
                capture_group(image)
                for image in self._dataset["images"]
                if bool(image.get("synthetic")) is synthetic
            }
        )

    def _build(self, data: dict) -> None:
        """Ritar listan i GUI-tråden från det arbetstråden läste (TASK-40)."""
        self._data = data
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._thumbs = []
        self._groups = {}
        self._group_headers = {}
        self._section_headings = {}
        self._section_cards = {}
        self._pending_by_group = {}

        newest_first = sort_order(self.settings) == SORT_NEWEST
        dataset = data["dataset"]
        self._dataset = dataset
        self.variation_button.setEnabled(self._original_pairs() > 0)
        self.reset_button.setEnabled(self._synthetic_pairs() > 0)
        annotations_by_image: dict[int, list[dict]] = {
            image["id"]: image["annotations"] for image in dataset["images"]
        }

        groups: dict[int, list[dict]] = {}
        for image in dataset["images"]:
            key = image.get("group") or image["id"]
            groups.setdefault(key, []).append(image)

        selected_type = self.type_combo.currentData()
        by_date: dict[str, list] = {}
        for key in sorted(groups, reverse=newest_first):
            images = sorted(groups[key], key=lambda img: img["id"])
            if not self._matches_type(images, selected_type):
                continue
            stamp = _format_timestamp(images[0].get("captured")) or _mtime_timestamp(
                self.dataset_store.images_dir / images[0]["file_name"]
            )
            by_date.setdefault(stamp[:10], []).append((key, images, stamp))

        self._sync_filters(
            self._filter_classes(dataset, data["pending"]),
            self._capture_days(data, by_date),
        )
        if selected_type != "synthetic":
            # osparade fångster är alltid original, så de göms med syntetiska
            self._add_pending_section(data["pending"], newest_first)
        if not dataset["images"]:
            if not self._thumbs:
                self.content_layout.addWidget(QLabel("Inga bilder sparade än."))
            self.content_layout.addStretch(1)
            self._update_delete_button()
            return

        selected_class = self.class_combo.currentData()
        date_range = self._selected_date_range()
        visible: dict[str, list] = {}
        for date in _ordered_dates(by_date, newest_first):
            for key, images, stamp in by_date[date]:
                classes = {
                    ann["class_name"]
                    for image in images
                    for ann in annotations_by_image.get(image["id"], [])
                }
                if self._matches(classes, stamp, selected_class, date_range):
                    visible.setdefault(date, []).append((key, images, stamp))

        for date, entries in visible.items():
            cards = self._add_section(date or UNKNOWN_DATE)
            for key, images, stamp in entries:
                self._add_capture_card(
                    cards,
                    key,
                    images,
                    stamp,
                    annotations_by_image,
                    data["images"],
                )
        if not self._thumbs:
            self.content_layout.addWidget(QLabel(NO_MATCHES))
        self.content_layout.addStretch(1)
        self._update_delete_button()

    def _capture_days(self, data: dict, by_date: dict[str, list]) -> list[str]:
        """Alla datum som finns i listan, för datumfiltrets gränser (TASK-67)."""
        days = [date for date in by_date if date]
        for capture in data["pending"]:
            stamp = _format_timestamp(capture.saved_at) or _mtime_timestamp(
                capture.directory
            )
            if stamp:
                days.append(stamp[:10])
        return days

    def _filter_classes(self, dataset: dict, pending) -> list[str]:
        """Klasserna som går att filtrera på: datasetets och de osparades (TASK-67)."""
        names = list(dataset["classes"])
        detected = {
            detection.class_name
            for capture in pending
            for stream_frame in capture.frames
            for detection in stream_frame.detections
        }
        return names + sorted(detected - set(names))

    def _sync_filters(self, class_names: list[str], days: list[str]) -> None:
        """Fyller klasslistan och datumgränserna från datasetet (TASK-67).

        Användarens val behålls: klassvalet matchas på namn och datumgränserna
        sätts bara första gången det finns datum att sätta dem från.
        """
        current = self.class_combo.currentData()
        self.class_combo.blockSignals(True)
        self.class_combo.clear()
        self.class_combo.addItem(ALL_CLASSES, None)
        for name in class_names:
            self.class_combo.addItem(name, name)
        self.class_combo.setCurrentIndex(max(self.class_combo.findData(current), 0))
        self.class_combo.blockSignals(False)
        if self._date_bounds_ready or not days:
            return
        for widget, value in ((self.date_from, min(days)), (self.date_to, max(days))):
            widget.blockSignals(True)
            widget.setDate(QDate.fromString(value, DATE_FORMAT))
            widget.blockSignals(False)
        self._date_bounds_ready = True

    def _selected_date_range(self) -> tuple[str, str] | None:
        """Valt datumintervall som ISO-datum, eller None när filtret är av."""
        if not self.date_filter.isChecked():
            return None
        return (
            self.date_from.date().toString(DATE_FORMAT),
            self.date_to.date().toString(DATE_FORMAT),
        )

    def _matches(
        self,
        classes: set[str],
        stamp: str,
        selected_class: str | None,
        date_range: tuple[str, str] | None,
    ) -> bool:
        """Om en fångst passerar klass- och datumfiltret (TASK-67)."""
        if selected_class is not None and selected_class not in classes:
            return False
        if date_range is not None:
            day = stamp[:10]
            if not day or not date_range[0] <= day <= date_range[1]:
                return False
        return True

    @staticmethod
    def _matches_type(images: list[dict], selected: str | None) -> bool:
        """Om fångsten är syntetisk eller ett original (TASK-88).

        Ett bildpar är syntetiskt när bilderna i det är det, så filtret gäller
        hela paret och korten delas aldrig upp.
        """
        if selected is None:
            return True
        synthetic = any(image.get("synthetic") for image in images)
        return synthetic if selected == "synthetic" else not synthetic

    def _on_filter_changed(self, *_args) -> None:
        """Bygger om listan med de nya filtren; datan läses inte om (TASK-67)."""
        if self._data is not None:
            self._build(self._data)

    def _on_sort_changed(self) -> None:
        """Sparar sorteringsvalet och bygger om listan med det (TASK-56, TASK-200).

        Ordningen räknas om ur det lästa datasetet, som filtren, så en ändrad
        sortering inte läser om några bilder från disk.
        """
        self.settings.setValue(SORT_KEY, self.sort_combo.currentData())
        self._on_filter_changed()

    def _on_date_filter_toggled(self, checked: bool) -> None:
        """Slår på eller av datumintervallet och bygger om listan (TASK-67)."""
        self.date_from.setEnabled(checked)
        self.date_to.setEnabled(checked)
        self._on_filter_changed()

    def _add_section(self, title: str, *, pending: bool = False) -> FlowLayout:
        """Sektion med rubrik och en rad kort som radbryts (TASK-42)."""
        section = QWidget()
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        heading = QLabel(title)
        color = PENDING_COLOR if pending else SUBTLE_TEXT
        heading.setStyleSheet(
            f"font-weight: bold; color: {color}; "
            f"border-bottom: 1px solid {BORDER}; padding-bottom: 2px;"
        )
        layout.addWidget(heading)
        cards = QWidget()
        flow = FlowLayout(cards, spacing=8)
        layout.addWidget(cards)
        self.content_layout.addWidget(section)
        self._section_headings[title] = heading
        self._section_cards[title] = cards
        return flow

    def _add_capture_card(
        self,
        cards: FlowLayout,
        key,
        images: list[dict],
        stamp: str,
        annotations_by_image: dict[int, list[dict]],
        decoded: dict,
    ) -> None:
        """Ett kort per bildpar: tid, klassmärken och bildparet (TASK-42, TASK-66)."""
        classes = tuple(
            sorted(
                {
                    ann["class_name"]
                    for img in images
                    for ann in annotations_by_image.get(img["id"], [])
                }
            )
        )
        variation = next(
            (img.get("variation") or {} for img in images if img.get("synthetic")),
            None,
        )
        time_label = stamp[11:] if stamp else f"Bildpar {key}"
        card = CaptureCard(key)
        card.setFrameShape(QFrame.Shape.Box)
        card.setStyleSheet(_card_style(CARD_BORDER))
        card.clicked.connect(self._on_card_clicked)
        header, header_label = _capture_header(
            time_label, MUTED_TEXT, card, classes, variation
        )
        self._group_headers[key] = (header_label, card)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(8, 8, 8, 8)
        inner.setSpacing(4)
        inner.addWidget(header)
        row = QHBoxLayout()
        row.setSpacing(4)
        for image in images:
            annotations = annotations_by_image.get(image["id"], [])
            pixmap = _thumbnail_pixmap(
                decoded.get(image["id"]), annotations, int(image.get("height") or 0)
            )
            thumb = Thumbnail(image["id"], key, pixmap)
            thumb.clicked.connect(self._on_thumb_clicked)
            thumb.double_clicked.connect(self._on_thumb_double_clicked)
            row.addWidget(thumb)
            self._thumbs.append(thumb)
            self._groups.setdefault(key, []).append(thumb)
        inner.addLayout(row)
        cards.addWidget(card)

    def _add_pending_section(self, captures, newest_first: bool = True) -> None:
        """Osparade bildpar i en egen sektion överst (TASK-12, TASK-42)."""
        if not captures:
            return
        selected_class = self.class_combo.currentData()
        date_range = self._selected_date_range()
        visible = []
        for capture in captures:
            stamp = _format_timestamp(capture.saved_at) or _mtime_timestamp(
                capture.directory
            )
            classes = {
                detection.class_name
                for stream_frame in capture.frames
                for detection in stream_frame.detections
            }
            if self._matches(classes, stamp, selected_class, date_range):
                visible.append((capture, stamp))
        if not visible:
            return
        if not newest_first:
            visible.reverse()
        cards = self._add_section("Osparade bildpar", pending=True)
        for capture, stamp in visible:
            self._pending_by_group[capture.group_id] = capture
            title = f"Osparat · {stamp}" if stamp else f"Osparat bildpar {capture.group_id}"
            classes = tuple(
                sorted(
                    {
                        detection.class_name
                        for stream_frame in capture.frames
                        for detection in stream_frame.detections
                    }
                )
            )
            card = CaptureCard(capture.group_id)
            card.setFrameShape(QFrame.Shape.Box)
            card.setStyleSheet(_card_style(PENDING_COLOR, dashed=True))
            card.clicked.connect(self._on_card_clicked)
            header, header_label = _capture_header(title, PENDING_COLOR, card, classes)
            self._group_headers[capture.group_id] = (header_label, card)
            inner = QVBoxLayout(card)
            inner.setContentsMargins(8, 8, 8, 8)
            inner.setSpacing(4)
            inner.addWidget(header)
            row = QHBoxLayout()
            row.setSpacing(4)
            for stream_frame in capture.frames:
                image = bgr_to_qimage(stream_frame.frame).scaledToHeight(
                    THUMB_HEIGHT, Qt.TransformationMode.SmoothTransformation
                )
                pixmap = QPixmap.fromImage(image)
                count = len(stream_frame.detections)
                thumb = Thumbnail(
                    capture.group_id,
                    capture.group_id,
                    pixmap,
                    pending=True,
                    tooltip=f"{stream_frame.source_label} · {count} detektion(er)",
                )
                thumb.clicked.connect(self._on_thumb_clicked)
                thumb.double_clicked.connect(self._on_thumb_double_clicked)
                row.addWidget(thumb)
                self._thumbs.append(thumb)
            inner.addLayout(row)
            cards.addWidget(card)

    def _on_thumb_clicked(self, thumb: Thumbnail) -> None:
        """Markerar hela fångsten - bilderna hanteras alltid som ett par (TASK-25)."""
        self._toggle_group(thumb.group_id)

    def _on_card_clicked(self, card: CaptureCard) -> None:
        """Samma växling när klicket hamnar utanför bilderna (TASK-65)."""
        self._toggle_group(card.group_id)

    def _toggle_group(self, group_id) -> None:
        """Växlar markeringen för fångstens alla bilder."""
        selected = not any(thumb.selected for thumb in self._thumbs_for_group(group_id))
        for member in self._thumbs_for_group(group_id):
            member.set_selected(selected)
        self._update_group_header(group_id)
        self._update_delete_button()

    def _thumbs_for_group(self, group_id) -> list[Thumbnail]:
        """Alla bilder som hör till samma fångst."""
        return [thumb for thumb in self._thumbs if thumb.group_id == group_id]

    def _update_group_header(self, group_id) -> None:
        """Färgar fångstens rubrikrad efter markeringen (TASK-29, TASK-68).

        Bara färgerna växlar; texten står still och ramens bredd är fast, så
        kortet behåller sin storlek och vyn inte hoppar (TASK-63).
        """
        entry = self._group_headers.get(group_id)
        if entry is None:
            return
        header, frame = entry
        row = header.parentWidget()
        members = self._thumbs_for_group(group_id)
        selected = any(thumb.selected for thumb in members)
        pending = any(thumb.pending for thumb in members)
        if selected:
            row.setStyleSheet(_header_style(HEADER_BACKGROUND, SELECTED_BORDER))
            header.setStyleSheet(_header_text_style(HEADER_BACKGROUND))
            frame.setStyleSheet(_card_style(SELECTED_BORDER))
        elif pending:
            row.setStyleSheet(_header_style(PENDING_COLOR))
            header.setStyleSheet(_header_text_style(PENDING_COLOR))
            frame.setStyleSheet(_card_style(PENDING_COLOR, dashed=True))
        else:
            row.setStyleSheet(_header_style(MUTED_TEXT))
            header.setStyleSheet(_header_text_style(MUTED_TEXT))
            frame.setStyleSheet(_card_style(CARD_BORDER))

    def _selected_groups(self) -> list:
        """Fångstgrupperna som har minst en markerad bild, i listordning (TASK-73)."""
        return list(
            dict.fromkeys(thumb.group_id for thumb in self._thumbs if thumb.selected)
        )

    def _update_delete_button(self) -> None:
        """Antalet markerade bildpar; bilderna hanteras alltid i par (TASK-73)."""
        count = len(self._selected_groups())
        label = f"Ta bort markerade ({count})" if count else "Ta bort markerade"
        self.delete_button.setText(with_hint(mnemonic(label, "o"), "Del"))
        self.delete_button.setEnabled(count > 0)

    def _on_open_selected(self) -> None:
        """Enter öppnar det markerade bildparet för annotering (TASK-116).

        Samma väg som dubbelklicket. Bara ett markerat bildpar öppnas: Enter ska
        inte välja bland flera, och utan markering finns inget att öppna.
        """
        groups = self._selected_groups()
        if len(groups) != 1:
            return
        thumb = next(thumb for thumb in self._thumbs if thumb.group_id == groups[0])
        self._on_thumb_double_clicked(thumb)

    def _on_thumb_double_clicked(self, thumb: Thumbnail) -> None:
        if thumb.pending:
            capture = self._pending_by_group.get(thumb.group_id)
            if capture is None:
                return
            self.open_annotation_requested.emit(capture)
            return
        group = self._groups.get(thumb.group_id, [thumb])
        frames: list[StreamFrame] = []
        for member in group:
            entry = next(
                img for img in self._dataset["images"] if img["id"] == member.image_id
            )
            frame = read_image(self.dataset_store.images_dir / entry["file_name"])
            if frame is None:
                continue
            detections = []
            for annotation in entry["annotations"]:
                x, y, w, h = annotation["bbox"]
                detections.append(
                    Detection(x1=float(x), y1=float(y), x2=float(x + w), y2=float(y + h),
                             class_name=annotation["class_name"], confidence=1.0)
                )
            frames.append(
                StreamFrame(source_id=f"img{entry['id']}", frame=frame,
                             detections=detections, source_label=entry["file_name"],
                             dataset_id=entry["id"])
            )
        if frames:
            self.open_annotation_requested.emit(frames)

    def _busy_with_job(self) -> bool:
        """Sant när ett export-, import- eller variationsjobb äger datasetet (TASK-184)."""
        return self._jobs.is_busy()

    def _refuse_while_busy(self) -> bool:
        """Säger till och returnerar True när ett bakgrundsjobb kör (TASK-184)."""
        if not self._busy_with_job():
            return False
        self.status_changed.emit("Ett bakgrundsjobb kör; vänta tills det är klart")
        return True

    def _on_delete(self) -> None:
        if self._refuse_while_busy():
            return
        selected = [thumb for thumb in self._thumbs if thumb.selected]
        pending_ids = list(dict.fromkeys(t.group_id for t in selected if t.pending))
        ids = [t.image_id for t in selected if not t.pending]
        if not ids and not pending_ids:
            self.status_changed.emit("Markera bilder att ta bort först")
            return
        # bilderna tas alltid bort i par, så antalet är fångstgrupper (TASK-73)
        count = len(self._selected_groups())
        answer = QMessageBox.question(
            self,
            "Ta bort bildpar",
            f"Ta bort {count} bildpar med tillhörande annoteringar? Det går inte att ångra.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if ids:
            self.dataset_store.delete_images(ids)
        for group_id in pending_ids:
            remove_pending(self.config.data_dir, group_id)
        self.status_changed.emit(f"Tog bort {count} bildpar från datasetet")
        self.dataset_changed.emit()
        self.refresh()

    def _on_remove_unused_classes(self) -> None:
        """Rensar klasslistan till de klasser som finns annoterade (TASK-109)."""
        if self._refuse_while_busy():
            return
        unused = self.dataset_store.unused_classes()
        if not unused:
            self.status_changed.emit("Alla klasser i datasetet används")
            return
        answer = QMessageBox.question(
            self,
            "Ta bort oanvända klasser",
            f"Ta bort {len(unused)} oanvända klasser ur datasetets klasslista?\n\n"
            + ", ".join(unused),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        removed = self.dataset_store.remove_unused_classes()
        self.status_changed.emit(f"Tog bort {len(removed)} oanvända klasser")
        self.dataset_changed.emit()
        self.refresh()
