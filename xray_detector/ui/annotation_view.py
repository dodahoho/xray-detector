"""Annoteringsvyn: två canvasar, klassval, sparning och navigation (TASK-60).

Canvasen med bilden, rutorna och zoompanelen ligger i annotation_canvas.py
(TASK-188). Här ligger vyn som kopplar ihop två canvasar med klasslistan,
sparningsflödet och återgången till fliken annoteringen öppnades från.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from xray_detector.application.background_task import BackgroundTask
from xray_detector.infrastructure.dataset_store.pending import (
    pending_saved_at,
    remove_pending,
)
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.ui.annotation_canvas import (
    HANDLE_SIZE,
    MIN_SIZE,
    TOOL_DRAW,
    TOOL_PAN,
    ZOOM_MAX,
    ZOOM_MIN,
    ZOOM_OVERLAY_BUTTON_WIDTH,
    ZOOM_OVERLAY_MARGIN,
    ZOOM_STEP_IN,
    ZOOM_STEP_OUT,
    AnnotationCanvas,
    RectItem,
    ZoomOverlay,
)
from xray_detector.ui.busy_indicator import BusyIndicator
from xray_detector.ui.panel_split import PanelSplit
from xray_detector.ui.settings_dialog import settings_button
from xray_detector.ui.shortcuts import (
    bind_default_action,
    bind_field_enter,
    bind_shortcut,
    mnemonic,
    with_hint,
)
from xray_detector.ui.style import ICON_BUTTON_WIDTH, button
from xray_detector.ui.theme_toggle import ThemeToggle

__all__ = [
    "HANDLE_SIZE",
    "MIN_SIZE",
    "TOOL_DRAW",
    "TOOL_PAN",
    "ZOOM_MAX",
    "ZOOM_MIN",
    "ZOOM_OVERLAY_BUTTON_WIDTH",
    "ZOOM_OVERLAY_MARGIN",
    "ZOOM_STEP_IN",
    "ZOOM_STEP_OUT",
    "AnnotationCanvas",
    "AnnotationView",
    "RectItem",
    "ZoomOverlay",
]

# luften mellan klassvalet och inställningarna, så klassgruppen syns för sig (TASK-205)
CLASS_GROUP_GAP = 24


class AnnotationView(QWidget):
    saved = Signal()
    cancelled = Signal()

    def __init__(
        self, config, dataset: DatasetStore, settings, model_classes=None, parent=None
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.dataset_store = dataset
        self.settings = settings
        # anropbar som ger vald modells klassnamn; de är bara standardvärden (TASK-61)
        self.model_classes = model_classes
        self.pending_group_id: str | None = None
        # datasetets bild-id:n när sparade bilder redigeras; då ersätts de (TASK-110)
        self.dataset_ids: list[int] = []
        # bilder som redan ligger i datasetet kräver en ändring före sparning (TASK-62)
        self._save_requires_change = False
        self._save_task: BackgroundTask | None = None
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        # spara och avbryt är vyens åtgärder och står först; klassvalet hör till
        # arbetet med bilderna och ligger till höger om en stretch (TASK-205)
        self.save_button = button(
            with_hint(mnemonic("Spara till dataset", "P"), "Enter"), primary=True
        )
        self.save_button.clicked.connect(self.save)
        bar.addWidget(self.save_button)
        self.cancel_button = button(with_hint("Avbryt", "Esc"))
        self.cancel_button.clicked.connect(self.cancelled.emit)
        bar.addWidget(self.cancel_button)
        bar.addStretch(1)
        bar.addWidget(QLabel("Klass:"))
        self.class_combo = QComboBox()
        self.class_combo.setEditable(True)
        self.class_combo.currentTextChanged.connect(self._on_class_changed)
        # Enter i klassrutans textfält sparar klassnamnet i stället för
        # annoteringen, som knappen + gör (TASK-116)
        bind_field_enter(self.class_combo, self._on_add_class)
        bind_field_enter(self.class_combo.lineEdit(), self._on_add_class)
        bar.addWidget(self.class_combo)
        self.add_class_button = button("+", width=ICON_BUTTON_WIDTH)
        self.add_class_button.setToolTip(
            "Lägg till klassen som är angiven i rutan (Ctrl++ eller Enter)"
        )
        self.add_class_button.clicked.connect(self._on_add_class)
        bar.addWidget(self.add_class_button)
        self.remove_class_button = button("−", width=ICON_BUTTON_WIDTH)
        self.remove_class_button.setToolTip("Ta bort den valda klassen ur listan (Ctrl+-)")
        self.remove_class_button.clicked.connect(self._on_remove_class)
        bar.addWidget(self.remove_class_button)
        # klassvalet är en egen grupp, med luft till inställningarna (TASK-205)
        bar.addSpacing(CLASS_GROUP_GAP)
        self.settings_button = settings_button(self, "Inställningar – Annotation")
        bar.addWidget(self.settings_button)
        self.theme_toggle = ThemeToggle(self.settings)
        bar.addWidget(self.theme_toggle)
        layout.addLayout(bar)
        # panelerna delar ytan med en justerbar ram och kan maximeras var för
        # sig, så en bild går att se stor medan den andra fälls ihop (TASK-164)
        self.panels = PanelSplit()
        self.canvases: list[AnnotationCanvas] = [AnnotationCanvas("Bild 1"), AnnotationCanvas("Bild 2")]
        for canvas in self.canvases:
            canvas.selection_changed.connect(
                lambda item, canvas=canvas: self._on_selection_changed(item, canvas)
            )
            canvas.changed.connect(self._update_save_button)
            canvas.class_label_clicked.connect(
                lambda item, canvas=canvas: self._on_class_label_clicked(canvas, item)
            )
            self.panels.add_panel(canvas, canvas.zoom_overlay.maximize_button)
        layout.addWidget(self.panels, 1)
        self.busy = BusyIndicator(self)
        bind_shortcut(self, "Esc", self.cancelled.emit)
        # Enter sparar som knappen, så annoteringen går att spara från tangentbordet (TASK-116)
        bind_default_action(self, self._on_default_action)
        bind_shortcut(self, "Ctrl++", self._on_add_class)
        bind_shortcut(self, "Ctrl+-", self._on_remove_class)
        self.refresh_classes()

    def refresh_classes(self) -> None:
        """Bygger klasslistan ur datasetet (TASK-61, TASK-71).

        Datasetet är master: listan är datasetets kategorier och inget fylls på
        automatiskt. Modellens klasser erbjuds i en fråga när vyn öppnas, så en
        nyinstallation börjar med en tom lista.
        """
        names = self.dataset_store.classes()
        current = self.class_combo.currentText()
        self.class_combo.blockSignals(True)
        self.class_combo.clear()
        self.class_combo.addItems(names)
        self.class_combo.blockSignals(False)
        index = self.class_combo.findText(current)
        if index < 0 and self.class_combo.count():
            index = 0
        self.class_combo.setCurrentIndex(index)
        self._on_class_changed(self.class_combo.currentText())

    def _model_class_names(self) -> list[str]:
        """Vald modells klassnamn; tomt när ingen modell är laddad."""
        return list(self.model_classes() if self.model_classes else [])

    def _ask_seed_classes(self) -> None:
        """Frågar om modellens klasser ska bli datasetets när listan är tom (TASK-71).

        Klasserna namnges inte i dialogen, bara antalet, eftersom en basmodell
        kan ha många klasser.
        """
        if self._class_names():
            return
        names = self._model_class_names()
        if not names:
            return
        count = len(names)
        answer = QMessageBox.question(
            self,
            "Inga objektklasser",
            "Inga objektklasser är definierade. Vill du lägga till modellens "
            f"{count} {'klass' if count == 1 else 'klasser'} i annoteringslistan?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.dataset_store.set_classes(names)
            self.refresh_classes()

    @staticmethod
    def _detected_classes(captures: list) -> list[str]:
        """Klasserna som bildparet har detekterat, utan dubbletter."""
        names: list[str] = []
        for capture in captures:
            for detection in capture.detections:
                if detection.class_name and detection.class_name not in names:
                    names.append(detection.class_name)
        return names

    def _ask_add_detected_classes(self, captures: list) -> None:
        """Frågar om klasser som bildparet innehåller men listan saknar (TASK-71)."""
        if not self._class_names():
            return
        for name in self._detected_classes(captures):
            if name in self._class_names():
                continue
            answer = QMessageBox.question(
                self,
                "Objektklass saknas",
                f'Bildparet innehåller klassen "{name}" som inte finns i '
                "annoteringslistan. Vill du lägga till den?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.dataset_store.set_classes([*self._class_names(), name])
                self.refresh_classes()

    def _class_names(self) -> list[str]:
        return [self.class_combo.itemText(i) for i in range(self.class_combo.count())]

    def restore_settings(self) -> None:
        class_name = self.settings.value("annotation/class", type=str)
        if class_name:
            index = self.class_combo.findText(class_name)
            if index >= 0:
                self.class_combo.setCurrentIndex(index)
            else:
                self.class_combo.setEditText(class_name)
                self._on_class_changed(class_name)

    def save_settings(self) -> None:
        self.settings.setValue("annotation/class", self.class_combo.currentText())

    def _on_add_class(self) -> None:
        name = self.class_combo.currentText().strip()
        if not name:
            QMessageBox.information(self, "Lägg till klass", "Skriv ett namn på klassen först.")
            return
        index = self.class_combo.findText(name)
        if index < 0:
            self.class_combo.addItem(name)
            index = self.class_combo.findText(name)
        self.class_combo.setCurrentIndex(index)
        self.dataset_store.set_classes(self._class_names())

    def _on_remove_class(self) -> None:
        name = self.class_combo.currentText().strip()
        if not name:
            return
        if self.dataset_store.class_in_use(name):
            QMessageBox.information(
                self,
                "Ta bort klass",
                f'Klassen "{name}" används av sparade annoteringar och kan inte tas bort.',
            )
            return
        answer = QMessageBox.question(
            self,
            "Ta bort klass",
            f'Ta bort klassen "{name}" ur datasetets klasslista?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        index = self.class_combo.findText(name)
        if index >= 0:
            self.class_combo.removeItem(index)
        if self.class_combo.count() == 0:
            self.class_combo.setCurrentIndex(-1)
            self._on_class_changed("")
        else:
            self.class_combo.setCurrentIndex(0)
        self.dataset_store.set_classes(self._class_names())

    def load_captures(
        self,
        captures: list,
        pending_group_id: str | None = None,
        already_saved: bool = False,
    ) -> None:
        """Laddar bilderna i vyn; already_saved kräver en ändring före sparning (TASK-62)."""
        # en pågående sparning skriver föregående bildpar: vänta in den innan
        # rutorna byts ut, annars kan den nya fångsten rensas när den blir klar
        # (TASK-183)
        self.wait_for_save()
        self._save_requires_change = already_saved
        self.refresh_classes()
        self._ask_seed_classes()
        self._ask_add_detected_classes(captures)
        self.pending_group_id = pending_group_id
        # en bild som kommer ur datasetet bär sitt id, så sparningen kan
        # ersätta den i stället för att lägga till en kopia (TASK-110)
        self.dataset_ids = [
            capture.dataset_id
            for capture in captures
            if getattr(capture, "dataset_id", None) is not None
        ]
        # ett nytt bildpar börjar med båda bilderna synliga, så en maximering
        # från förra paret inte gömmer den ena bilden (TASK-164)
        self.panels.restore()
        for canvas in self.canvases:
            canvas.set_class_name(self.class_combo.currentText())
        for canvas, capture in zip(self.canvases, captures, strict=False):
            canvas.load_frame(capture, self.class_combo.currentText())
        for canvas in self.canvases[len(captures):]:
            # en tom bild ska inte behålla zoom, verktyg eller markering från
            # förra paret (TASK-168, TASK-183)
            canvas.clear()
        self.mark_clean()

    def _on_class_changed(self, class_name: str) -> None:
        for canvas in self.canvases:
            canvas.set_class_name(class_name)

    def _on_selection_changed(
        self, item, source_canvas: AnnotationCanvas | None = None
    ) -> None:
        """Visar den valda rutans klass i väljaren utan att ändra något (TASK-183).

        Signalerna är blockerade: annars slår currentTextChanged igenom på
        _on_class_changed, som skriver över klassen på den andra canvasens
        markerade ruta och smutsar ned vyn vid ett rent klick. Samtidigt rensas
        markeringen på syskon-canvasen och canvasarnas förvalda ritklass
        synkas med väljaren.
        """
        if item is None:
            return
        if source_canvas is None:
            source_canvas = next(
                (canvas for canvas in self.canvases if canvas.selected is item),
                None,
            )
        if source_canvas is not None:
            for other in self.canvases:
                if other is not source_canvas and other.selected is not None:
                    other.selected = None
                    other.update()
        index = self.class_combo.findText(item.class_name)
        self.class_combo.blockSignals(True)
        if index >= 0:
            self.class_combo.setCurrentIndex(index)
        else:
            self.class_combo.setEditText(item.class_name)
        self.class_combo.blockSignals(False)
        for canvas in self.canvases:
            canvas.class_name = item.class_name

    def _on_class_label_clicked(self, canvas: AnnotationCanvas, item) -> None:
        """Byter objektklass via klassnamnet i bilden (TASK-71)."""
        names = self._class_names()
        if not names:
            return
        index = names.index(item.class_name) if item.class_name in names else 0
        name, accepted = QInputDialog.getItem(
            self, "Byt objektklass", "Objektklass:", names, index, False
        )
        if not accepted or not name or name == item.class_name:
            return
        canvas.set_item_class(item, name)
        self._on_selection_changed(item, canvas)

    def is_dirty(self) -> bool:
        return any(canvas.dirty for canvas in self.canvases)

    def mark_clean(self) -> None:
        for canvas in self.canvases:
            canvas.dirty = False
        self._update_save_button()

    def _update_save_button(self) -> None:
        """Spara-knappen är bara aktiv när det finns något att spara (TASK-62).

        Bilder som redan ligger i datasetet blir dubbletter om de sparas utan
        ändring, så där krävs en ändring först. En ny fångst finns inte i
        datasetet än och kan sparas direkt.
        """
        self.save_button.setEnabled(not self._save_requires_change or self.is_dirty())

    def _on_default_action(self) -> None:
        """Enter sparar annoteringen, som ett klick på Spara till dataset (TASK-116).

        Knappen är avstängd när bildparet redan ligger i datasetet utan ändring,
        och Enter ska inte göra det som knappen inte får göra (TASK-62).
        """
        if self.save_button.isEnabled():
            self.save()

    def save(self, confirm_empty: bool = True) -> bool:
        """Sparar bildparet; False när användaren avböjer (TASK-131).

        confirm_empty=False hoppar över frågan om negativa exempel. Den som
        redan svarat "spara" i stängningsdialogen ska inte få samma fråga en
        gång till, och svaret ska gälla även när annoteringarna är tomma.
        """
        if self._save_task is not None:
            return True
        samples = [canvas.result() for canvas in self.canvases if canvas.image is not None]
        samples = [sample for sample in samples if sample is not None]
        if not samples:
            return True
        if confirm_empty and not any(
            canvas.rects for canvas in self.canvases if canvas.image is not None
        ):
            answer = QMessageBox.question(
                self,
                "Negativt exempel",
                "Inga objekt är markerade. Spara bilderna som negativa exempel (tomma annoteringar)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        pending_group_id = self.pending_group_id
        dataset_ids = self.dataset_ids
        # fångsttiden finns i pending-indexet, som skrevs vid knapptrycket
        captured = (
            pending_saved_at(self.config.data_dir, pending_group_id)
            if pending_group_id
            else None
        )
        self.busy.start("Sparar annoteringar...")
        self.save_button.setEnabled(False)
        task = BackgroundTask(
            lambda: self._write(samples, captured, pending_group_id, dataset_ids)
        )
        task.succeeded.connect(self._on_saved)
        task.failed.connect(self._on_save_failed)
        task.finished.connect(self._on_save_finished)
        self._save_task = task
        task.start()
        return True

    def _write(self, samples, captured, pending_group_id, dataset_ids) -> None:
        """Skriver datasetet i arbetstråden, inklusive städning av pending (TASK-40)."""
        if dataset_ids:
            # en redigering av ett sparat bildpar ersätter paret (TASK-110)
            self.dataset_store.replace_samples(dataset_ids, samples)
        else:
            self.dataset_store.add_samples(samples, captured)
        if pending_group_id:
            remove_pending(self.config.data_dir, pending_group_id)

    def _on_saved(self) -> None:
        self.pending_group_id = None
        self.dataset_ids = []
        self._save_requires_change = False
        self.mark_clean()
        for canvas in self.canvases:
            canvas.clear()
        self.saved.emit()

    def _on_save_failed(self, message: str) -> None:
        QMessageBox.warning(
            self, "Kunde inte spara", f"Kunde inte spara annoteringarna: {message}"
        )

    def _on_save_finished(self) -> None:
        self._save_task = None
        self.busy.stop()
        self._update_save_button()

    def wait_for_save(self, timeout_ms: int = 10000) -> None:
        """Väntar in en pågående sparning (tester och stängning)."""
        if self._save_task is not None:
            self._save_task.wait(timeout_ms)

    def is_saving(self) -> bool:
        """Sant medan en sparning skriver i arbetstråden (TASK-112)."""
        return self._save_task is not None

    def discard_pending(self) -> None:
        """Kastar den osparade fångsten (TASK-112).

        Pending-gruppen skrivs vid Fånga för att en krasch inte ska tappa
        bilderna. När annoteringen lämnas utan att sparas finns det ingen
        osparad fångst kvar att återuppta, så gruppen tas bort i stället för
        att ligga kvar som ett bildpar i datasetvyn.
        """
        if self.pending_group_id:
            remove_pending(self.config.data_dir, self.pending_group_id)
        self.pending_group_id = None
        self.dataset_ids = []
        self._save_requires_change = False
        self.mark_clean()
