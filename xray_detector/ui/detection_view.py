import json
import logging
import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from xray_detector.application import model_registry
from xray_detector.application.background_task import BackgroundTask
from xray_detector.domain.capture import Region, StreamFrame, VideoMode
from xray_detector.domain.config import AppConfig
from xray_detector.infrastructure.detectors.base import BaseDetector
from xray_detector.infrastructure.system.resources import ResourceMonitor, ResourceUsage
from xray_detector.infrastructure.video.camera_service import CameraService
from xray_detector.infrastructure.video.devices import list_devices
from xray_detector.infrastructure.video.source import VideoSource, build_source
from xray_detector.ui.badge import (
    badge_delays,
    badge_swap_frames,
)
from xray_detector.ui.busy_indicator import BusyIndicator
from xray_detector.ui.colors import (
    device_color,
)
from xray_detector.ui.model_combo import ModelComboBox
from xray_detector.ui.model_settings import ModelSection
from xray_detector.ui.panel_split import PanelSplit
from xray_detector.ui.settings_dialog import (
    NO_CLASSES,
    BadgeSection,
    ClassFilterSection,
    DetectionModelSection,
    RegionSection,
    SettingsDialog,
    SourceSection,
    settings_button,
)
from xray_detector.ui.shortcuts import bind_shortcut, mnemonic, with_hint
from xray_detector.ui.stream_panel import ResourceMeter, StreamPanel
from xray_detector.ui.style import button
from xray_detector.ui.theme_toggle import ThemeToggle
from xray_detector.ui.video_settings import load_region_shared, save_region_shared

DETECTION_TURN_OFF = mnemonic("Detektion av", "O")
DETECTION_TURN_ON = mnemonic("Detektion på", "O")
CLASSES_OFF_PREFIX = "detection/classes_off"
MANAGE_MODELS_TITLE = "Hantera modeller"
# luften mellan fångsten, enheten och resursstaplarna
CONTROL_GAP = 16
# tiden från att en videofil valts till att båda filerna börjar spela, så att
# båda hinner öppnas innan första ramen (TASK-171)
FILE_SYNC_LEAD_SECONDS = 0.1


def _fraction(value: int | None, total: int | None) -> float | None:
    if value is None or not total:
        return None
    return value / total


def _format_bytes(value: int | None) -> str:
    if value is None:
        return ""
    size = float(value)
    for unit in ("B", "kB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def _format_pair(value: int | None, total: int | None) -> str:
    if value is None or total is None:
        return ""
    return f"{_format_bytes(value)} / {_format_bytes(total)}"


class _CaptureKeyFilter(QObject):
    """Låter Space fånga även när ett inmatningsfält i vyn har fokus (TASK-114).

    Ett textfält som QDoubleSpinBox accepterar ShortcutOverride för Space,
    eftersom tecknet kan skrivas in i fältet, och då hinner genvägen aldrig
    utlösas. Filtret avvisar överstyrningen innan fältet ser den, så Space
    alltid betyder fånga i den här vyn. Det sitter på vyens fält i stället för
    på applikationen, så bara deras händelser går genom Python.
    """

    def eventFilter(self, obj, event) -> bool:
        if event.type() != QEvent.Type.ShortcutOverride:
            return False
        if event.key() != Qt.Key.Key_Space:
            return False
        event.ignore()
        return True


class DetectionView(QWidget):
    capture_requested = Signal(object)
    error_occurred = Signal(str)
    # en ändrad modellista slår igenom i träningsvyns väljare (TASK-81, TASK-156)
    models_changed = Signal()

    def __init__(self, config: AppConfig, settings, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self.settings = settings
        self.camera_service = CameraService()
        self.detector = None
        self.detection_enabled = True
        self._paused = False
        self._model_task: BackgroundTask | None = None
        self._device_task: BackgroundTask | None = None
        self._loading_spec = None
        self._loaded_key: str | None = None
        self._startup_loaded = False
        self._models_ready = False
        self._device_checked = False
        self._model_started: float | None = None
        # ytan som detektionen körs i uttrycks i pixlar och kan vara gemensam
        # för båda panelerna (TASK-193, TASK-194)
        self._region_shared = load_region_shared(settings)
        # modellnyckel -> modellens klassnamn, så klassfiltret kan listas även
        # när detektorn är pausad (TASK-53)
        self._model_classes: dict[str, list[str]] = {}
        # listan som förut låg i inställningsfliken; dialogen skapas först när
        # knappen används (TASK-156)
        self.model_section = ModelSection(
            config.models_dir, config.trained_dir, active_run_dir=lambda: None
        )
        self.model_section.models_changed.connect(self._on_models_changed)
        self._model_dialog: SettingsDialog | None = None
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        # fångsten står först i raden, så vyens huvudåtgärd syns först (TASK-196)
        self.capture_button = button(
            with_hint(mnemonic("Fånga bilder", "F"), "Space"), primary=True
        )
        self.capture_button.clicked.connect(self._on_capture)
        bar.addWidget(self.capture_button)
        # Space fångar som knappen, men bara när detektionsvyn är den aktiva fliken
        bind_shortcut(self, "Space", self._on_capture)
        bar.addSpacing(CONTROL_GAP)
        self.device_label = QLabel("Enhet: kontrollerar...")
        self.device_label.setStyleSheet("font-weight: bold;")
        bar.addWidget(self.device_label)
        bar.addSpacing(CONTROL_GAP)
        self.resource_monitor = ResourceMonitor()
        self.resource_meters = {
            "gpu": ResourceMeter("GPU"),
            "vram": ResourceMeter("VRAM"),
            "cpu": ResourceMeter("CPU"),
            "ram": ResourceMeter("RAM"),
        }
        for meter in self.resource_meters.values():
            bar.addWidget(meter)
        bar.addStretch(1)
        self.detection_button = button(DETECTION_TURN_OFF)
        self.detection_button.setCheckable(True)
        self.detection_button.setChecked(True)
        self.detection_button.setToolTip("Slår av och på objektdetektionen i båda strömmarna")
        self.detection_button.toggled.connect(self._on_detection_toggled)
        bar.addWidget(self.detection_button)
        self.settings_button = settings_button(
            self,
            "Inställningar – Detektion",
            self._settings_sections,
            before_open=self._stop_marking,
            after_close=self._detach_cards,
        )
        bar.addWidget(self.settings_button)
        self.theme_toggle = ThemeToggle(settings)
        bar.addWidget(self.theme_toggle)
        layout.addLayout(bar)
        # modellvalet, modellistan och tröskeln låg förut i raden och ligger nu
        # först i vyens inställningar (TASK-196)
        self.model_combo = ModelComboBox()
        self.refresh_models()
        self._select_model(config.default_model)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        self._models_ready = True
        self.manage_models_button = button(mnemonic("Hantera modeller", "H"))
        self.manage_models_button.setToolTip(
            "Lägg till, byt namn på eller ta bort modeller"
        )
        self.manage_models_button.clicked.connect(self._on_manage_models)
        self.conf_spin = QDoubleSpinBox()
        self.conf_spin.setRange(0.05, 0.95)
        self.conf_spin.setSingleStep(0.05)
        self.conf_spin.setValue(config.confidence_threshold)
        self.conf_spin.valueChanged.connect(self._on_threshold_changed)
        # kortet lånar fälten medan inställningarna är öppna; vyn äger dem
        # fortfarande, så valet och tröskeln finns kvar mellan gångerna
        self.model_card = DetectionModelSection(
            self.model_combo, self.manage_models_button, self.conf_spin, parent=self
        )
        # kortet syns bara i dialogen, aldrig i vyn
        self.model_card.hide()
        # panelerna delar ytan med en justerbar ram och kan maximeras var för
        # sig, så en ström går att se stor medan den andra fälls ihop (TASK-164)
        self.panels = PanelSplit()
        devices = list_devices()
        logging.getLogger("xray").info(
            "Kameror: %s",
            ", ".join(f"{device.index}={device.name}" for device in devices)
            or "inga hittade",
        )
        # märkena sitter mot mitten, så de två fönstren visar klasserna nära varandra
        self.left = StreamPanel(
            "left", devices, self.settings, retry_letter="G", badge_align_right=True
        )
        self.right = StreamPanel(
            "right", devices, self.settings, retry_letter="N", badge_align_right=False
        )
        for panel in (self.left, self.right):
            panel.source_requested.connect(self._on_source_requested)
            panel.region_changed.connect(self._on_region_changed)
            panel.save_marking_requested.connect(self._save_marking)
            self.panels.add_panel(panel, panel.maximize_button)
        # källväljaren låg förut i panelens rad och står nu i vyens
        # inställningar (TASK-202); kortet äger väljarna mellan gångerna, som
        # modellkortet, så valet finns kvar
        self.source_card = SourceSection(
            {panel.source_id: panel.source_selector() for panel in (self.left, self.right)},
            parent=self,
        )
        self.source_card.hide()
        # en delad yta ska vara densamma i båda panelerna redan vid start
        if self._region_shared:
            self._apply_shared_region()
        layout.addWidget(self.panels, 1)
        self.resource_timer = QTimer(self)
        self.resource_timer.setInterval(1000)
        self.resource_timer.timeout.connect(self._update_resources)
        self.resource_timer.start()
        self._update_resources()
        self.busy = BusyIndicator(self)
        # Space fångar även när ett fält i vyn har fokus (TASK-114)
        self._capture_key_filter = _CaptureKeyFilter(self)
        for field in self.findChildren(QWidget):
            if field.focusPolicy() != Qt.FocusPolicy.NoFocus:
                field.installEventFilter(self._capture_key_filter)

    def showEvent(self, event) -> None:
        """Laddar standardmodellen när vyn visas första gången (TASK-180).

        Laddningen väntar tills vyn faktiskt syns, så en vy som bara byggs upp
        (till exempel i ett test) inte startar en modell i onödan.
        """
        super().showEvent(event)
        if not self._startup_loaded:
            self._startup_loaded = True
            self._ensure_model_loaded()

    def set_advanced_mode(self, advanced: bool) -> None:
        """Visar eller döljer enheten, resursstaplarna och fps-raden (TASK-199).

        Enkelt läge visar bara videokällorna: enhetsraden, appens GPU-, VRAM-,
        CPU- och RAM-användning och strömmarnas bildfrekvens hör till avancerat
        läge. Resurserna mäts inte i enkelt läge, eftersom ingen ser staplarna.
        """
        for widget in (self.device_label, *self.resource_meters.values()):
            widget.setVisible(advanced)
        for panel in (self.left, self.right):
            panel.set_show_fps(advanced)
        if advanced:
            self._update_resources()
            self.resource_timer.start()
        else:
            self.resource_timer.stop()

    def _update_resources(self) -> None:
        """Uppdaterar resursstaplarna med ett nytt ögonblicksvärde (TASK-31)."""
        self._apply_usage(self.resource_monitor.sample())

    def _apply_usage(self, usage: ResourceUsage) -> None:
        # psutil räknar process-CPU per kärna (kan bli > 100 %): visa andel av maskinen
        cpu_share = None
        if usage.cpu_percent is not None and usage.cpu_count:
            cpu_share = usage.cpu_percent / (100.0 * usage.cpu_count)
        self.resource_meters["gpu"].set_usage(
            None if usage.gpu_percent is None else usage.gpu_percent / 100.0,
            "" if usage.gpu_percent is None else f"{usage.gpu_percent:.0f}%",
        )
        self.resource_meters["vram"].set_usage(
            _fraction(usage.vram_bytes, usage.vram_total_bytes),
            _format_pair(usage.vram_bytes, usage.vram_total_bytes),
        )
        self.resource_meters["cpu"].set_usage(
            cpu_share,
            "" if cpu_share is None else f"{cpu_share * 100:.0f}%",
        )
        self.resource_meters["ram"].set_usage(
            _fraction(usage.ram_bytes, usage.ram_total_bytes),
            _format_bytes(usage.ram_bytes),
        )

    def refresh_models(self) -> None:
        """Fyller modellväljaren med basmodeller plus egentränade modeller."""
        self.model_combo.fill(
            model_registry.available_models(
                self.config.models_dir, self.config.trained_dir
            ),
            self.model_combo.currentData(),
        )
        self._specs = self.model_combo.specs
        self._select_model(self.model_combo.currentData())
        if self._models_ready:
            # en borttagen modell lämnar väljaren på en annan post, och då ska
            # strömmen få en reservmodell i stället för att stå kvar med den
            # borttagna (TASK-180)
            self._ensure_model_loaded()

    def _select_model(self, key: str | None) -> bool:
        """Väljer modellen om den finns och är tillgänglig."""
        index = self.model_combo.findData(key) if key else -1
        if index < 0 or not self.model_combo.enabled(index):
            return False
        self.model_combo.setCurrentIndex(index)
        return True

    def restore_settings(self) -> None:
        model_key = self.settings.value("detection/model", type=str)
        if model_key:
            self._select_model(model_key)
        confidence = self.settings.value("detection/confidence", type=float)
        if confidence:
            self.conf_spin.setValue(confidence)
        for panel in (self.left, self.right):
            kind = self.settings.value(f"detection/source_{panel.source_id}_kind", type=str)
            value = self.settings.value(f"detection/source_{panel.source_id}_value")
            if kind:
                panel.restore_source(kind, value)

    def save_settings(self) -> None:
        self.settings.setValue("detection/model", self.model_combo.currentData())
        self.settings.setValue("detection/confidence", self.conf_spin.value())
        for panel in (self.left, self.right):
            kind, value = panel.current_source()
            self.settings.setValue(f"detection/source_{panel.source_id}_kind", kind)
            self.settings.setValue(f"detection/source_{panel.source_id}_value", value)

    def _settings_sections(self) -> list:
        """Detektionsvyns egna inställningar: modellen, källorna, klassfiltret, märket och ytan.

        Modellvalet, modellistan och tröskeln låg förut i vyens översta rad och
        ligger först här (TASK-196). Källväljaren låg i panelernas översta rad och
        har flyttat hit (TASK-202). Klassfiltret följer vald modell (TASK-53)
        och märkets fördröjningar styr hur snabbt en klass visas och döljs i
        videofönstren (TASK-84). Trögheten i märkenas platsbyten ställs in på
        samma ställe (TASK-86). Ytan som detektionen och fångsten begränsas
        till ställs in i pixlar (TASK-194).
        """
        return [
            self.model_card,
            self.source_card,
            ClassFilterSection(
                self.model_class_names(),
                self._disabled_classes(self.model_combo.currentData()),
                self._on_class_filter_changed,
            ),
            BadgeSection(self.settings, self._on_badge_delays_changed),
            RegionSection(
                {panel.source_id: panel.region for panel in (self.left, self.right)},
                {
                    panel.source_id: panel.frame_size()
                    for panel in (self.left, self.right)
                },
                self._region_shared,
                self._set_panel_region,
                self._set_region_shared,
                self._pick_region,
            ),
        ]

    def _detach_model_section(self) -> None:
        """Kopplar loss den återanvända modellsektionen innan dialogen rivs."""
        if self.model_section.parent() is not None:
            self.model_section.hide()
            self.model_section.setParent(None)

    def _detach_cards(self) -> None:
        """Lämnar tillbaka fälten innan inställningsdialogen rivs.

        Modellkortet och källkortet lånas av dialogen medan inställningarna är
        öppna. Dialogen har WA_DeleteOnClose, så korten måste tillbaka innan Qt
        förstör dialogens barn; annars försvinner modellvalet, tröskeln och
        källväljarna mellan två gånger (TASK-196, TASK-202).
        """
        self._detach_model_card()
        self.source_card.hide()
        self.source_card.setParent(self)

    def _detach_model_card(self) -> None:
        """Tar tillbaka modellkortet innan inställningsdialogen rivs (TASK-196).

        Kortet lånar vyns väljare, knapp och tröskelfält medan inställningarna
        är öppna. Dialogen har WA_DeleteOnClose, så fälten måste tillbaka till
        vyn innan Qt förstör dialogens barn; annars försvinner valet och
        tröskeln mellan två gånger.
        """
        self.model_card.hide()
        self.model_card.setParent(self)

    def _on_manage_models(self) -> None:
        """Öppnar modelldialogen som ersätter inställningsfliken (TASK-156)."""
        dialog = SettingsDialog(
            MANAGE_MODELS_TITLE, [self.model_section], self.window()
        )
        # dialogen har WA_DeleteOnClose, så sektionen måste kopplas loss i
        # finished innan Qt förstör dialogens barn i C++
        dialog.finished.connect(self._detach_model_section)
        # dialogen frigörs när den stängs, så referensen får inte leva kvar
        self._model_dialog = dialog
        try:
            self.model_section.refresh()
            self.model_section.show()
            dialog.exec()
        finally:
            self._model_dialog = None

    def _on_models_changed(self) -> None:
        """En ändrad modellista slår igenom i väljaren och i träningsvyn."""
        self.refresh_models()
        self.models_changed.emit()

    def _ensure_model_loaded(self) -> None:
        """Laddar vald modell när väljaren pekar på en annan modell än den laddade.

        En borttagen modell lämnar väljaren på en annan post, och då ska
        strömmen få en reservmodell i stället för att stå kvar med den
        borttagna (TASK-180).
        """
        spec = self._specs.get(self.model_combo.currentData())
        if spec is None:
            if self.detector is not None or self._loaded_key is not None:
                self.detector = None
                self._loaded_key = None
                self.camera_service.set_detector(None)
            return
        if spec.key == self._loaded_key:
            return
        self._on_model_changed()

    def set_active_run_dir(self, active_run_dir) -> None:
        """Kopplar träningsvyns pågående körning till modelldialogen (TASK-129)."""
        self.model_section.active_run_dir = active_run_dir

    def _on_badge_delays_changed(self) -> None:
        """Nya märkesinställningar slår igenom direkt på båda panelerna."""
        show_frames, hide_frames = badge_delays(self.settings)
        swap_frames = badge_swap_frames(self.settings)
        for panel in (self.left, self.right):
            panel.set_badge_settings(show_frames, hide_frames, swap_frames)

    def model_class_names(self) -> list[str]:
        """Klasserna som vald modell kan detektera (TASK-52, TASK-53, TASK-61)."""
        return list(self._model_classes.get(self.model_combo.currentData(), []))

    def _classes_key(self, model_key: str) -> str:
        return f"{CLASSES_OFF_PREFIX}/{model_key}"

    def _disabled_classes(self, model_key: str) -> set[str]:
        """Klasser användaren valt bort för modellen; tomt när inget sparats.

        Bortval sparas i stället för val, så en klass som tillkommer i en
        modell är vald från början (TASK-53).
        """
        raw = self.settings.value(self._classes_key(model_key), "", type=str)
        try:
            names = json.loads(raw) if raw else []
        except ValueError:
            return set()
        return {str(name) for name in names} if isinstance(names, list) else set()

    def _save_disabled_classes(self, model_key: str, names: set[str]) -> None:
        self.settings.setValue(self._classes_key(model_key), json.dumps(sorted(names)))

    def _enabled_classes(self) -> list[str]:
        """Modellens klasser som användaren har valt kvar (TASK-53)."""
        if self.detector is None:
            return []
        disabled = self._disabled_classes(self.model_combo.currentData())
        return [name for name in self.detector.class_names if name not in disabled]

    def _on_class_filter_changed(self, selected: list[str]) -> None:
        """Sparar valet för modellen och filtrerar detektionerna direkt (TASK-53)."""
        names = self.model_class_names()
        self._save_disabled_classes(
            self.model_combo.currentData(),
            {name for name in names if name not in selected},
        )
        self._apply_class_filter()

    def _apply_class_filter(self) -> None:
        """Ger detektorn de valda klasserna, eller kopplar bort den när inga är valda."""
        if self.detector is None:
            return
        enabled = self._enabled_classes()
        self.detector.set_enabled_classes(enabled)
        if not enabled:
            self.error_occurred.emit(NO_CLASSES)
            self.camera_service.set_detector(None)
            for panel in (self.left, self.right):
                panel.clear_overlay()
            return
        if not self._paused:
            self.camera_service.set_detector(self._active_detector())

    def _panel(self, source_id: str) -> StreamPanel:
        """Panelen som hör till strömmens id."""
        return self.left if source_id == "left" else self.right

    def _other_panel(self, source_id: str) -> StreamPanel:
        """Panelen som inte hör till strömmens id."""
        return self.right if source_id == "left" else self.left

    def _on_source_requested(
        self, source_id: str, kind: str, value: object, mode: VideoMode | None = None
    ) -> None:
        if kind == "file":
            self._start_file_sources(source_id, value)
            return
        self._start_source(source_id, build_source(kind, value, mode))

    def _start_source(self, source_id: str, source: VideoSource | None) -> None:
        # ytan sätts före källan, så den nya workern ärver den innan första
        # ramen och ingen ram hinner detekteras i hela bilden (TASK-193)
        self.camera_service.set_region(source_id, self._panel(source_id).region)
        worker = self.camera_service.set_source(source_id, source)
        if worker is not None:
            worker.frame_ready.connect(self._on_frame)
            worker.source_lost.connect(self._on_source_lost)
            worker.error_occurred.connect(self._on_error)
            worker.set_detector(self._active_detector())

    def _on_region_changed(self, source_id: str, region: Region | None) -> None:
        """Den valda ytan slår igenom i strömmen och i den andra panelen.

        En delad yta kopieras till den andra panelen, så en ändring i den ena
        videokällan gäller båda (TASK-193, TASK-194, TASK-197).
        """
        self.camera_service.set_region(source_id, region)
        if self._region_shared:
            other = self._other_panel(source_id)
            if other.region != region:
                other.set_region(region)

    def _set_panel_region(self, source_id: str, region: Region | None) -> None:
        """Sätter ytan från dialogen; den delade ytan slår igenom på båda."""
        self._panel(source_id).set_region(region)

    def _set_region_shared(self, shared: bool) -> None:
        """Kryssrutan i dialogen: samma yta för båda panelerna (TASK-194)."""
        self._region_shared = shared
        save_region_shared(self.settings, shared)
        if shared:
            self._apply_shared_region()

    def _apply_shared_region(self) -> None:
        """Ger båda panelerna samma yta, den som redan finns (TASK-194)."""
        region = self.left.region if self.left.region is not None else self.right.region
        for panel in (self.left, self.right):
            if panel.region != region:
                panel.set_region(region)

    def _pick_region(self, source_id: str) -> bool:
        """Sätter panelen i markeringsläge; False när den saknar bild (TASK-197).

        Läget ligger kvar tills Spara markering trycks, så ytan kan ritas,
        flyttas och storleksändras i flera steg innan dialogen kommer tillbaka.
        """
        panel = self._panel(source_id)
        if panel.frame_size() is None:
            return False
        # en maximerad panel gömmer den andra, och då syns inte dess
        # Spara markering; bara då behöver båda få plats igen
        if panel.isHidden():
            self.panels.restore()
        self._stop_marking()
        panel.start_region_marking()
        self.error_occurred.emit(
            "Markera detektionsytan i videokällan och tryck Spara markering när du är klar"
        )
        return True

    def _save_marking(self, source_id: str) -> None:
        """Spara markering tar tillbaka inställningarna (TASK-197).

        Panelen har redan lämnat markeringsläget när signalen kommer, så bara
        en panel i taget kan spara och vyn behöver inte id:t för att stänga.
        """
        # dialogen öppnas först när knapptryckningen har hanterats klart
        QTimer.singleShot(0, self.settings_button.click)

    def _stop_marking(self) -> None:
        """Lämnar markeringsläget i båda panelerna (TASK-197).

        Det används när inställningarna öppnas igen och innan en ny markering
        startas, så bara en panel i taget är i läget.
        """
        for panel in (self.left, self.right):
            panel.stop_region_marking()

    def _start_file_sources(self, source_id: str, path: object) -> None:
        """Startar videofilerna från början samtidigt (TASK-171).

        Filerna väljs för att visa samma förlopp från två vinklar, så den andra
        panelens fil startas om med samma starttid när en fil väljs. Bara
        filkällor påverkas: en UVC-kamera i den andra panelen rörs inte.
        """
        other = self._other_panel(source_id)
        other_kind, other_value = other.current_source()
        start_at = time.perf_counter() + FILE_SYNC_LEAD_SECONDS
        self._start_source(source_id, build_source("file", path, None, start_at))
        if other_kind == "file" and other_value:
            self._start_source(
                other.source_id, build_source("file", other_value, None, start_at)
            )

    def _on_frame(self, stream_frame: StreamFrame) -> None:
        if self._paused:
            # en ram som hann iväg innan pausen får inte skriva över
            # pausmeddelandet (TASK-180)
            return
        self._panel(stream_frame.source_id).show_frame(stream_frame)

    def _on_source_lost(self, source_id: str) -> None:
        self._panel(source_id).show_source_lost()

    def _on_error(self, source_id: str, message: str) -> None:
        self.error_occurred.emit(f"Detektorfel ({source_id}): {message}")

    def _on_threshold_changed(self) -> None:
        """Tröskeln ändras utan att modellen laddas om (TASK-36)."""
        if self.detector is not None:
            self.detector.set_confidence_threshold(self.conf_spin.value())

    def _active_detector(self) -> BaseDetector | None:
        """Detektorn som ska köra nu; ingen när detektionen eller alla klasser är av.

        Avstängd detektion (TASK-38) och ett klassfilter utan valda klasser
        (TASK-53) betyder samma sak för strömmarna: ingen detektor alls.
        """
        if not self.detection_enabled or not self._enabled_classes():
            return None
        return self.detector

    def _on_detection_toggled(self, enabled: bool) -> None:
        """Slår av/på detektionen utan att modellen laddas om (TASK-38)."""
        self.detection_enabled = enabled
        # knapptexten säger vad ett klick gör, inte vad läget är
        self.detection_button.setText(
            DETECTION_TURN_OFF if enabled else DETECTION_TURN_ON
        )
        if not enabled:
            self.camera_service.set_detector(None)
            for panel in (self.left, self.right):
                panel.clear_overlay()
        elif self.detector is None:
            self._on_model_changed()
        else:
            self.camera_service.set_detector(self._active_detector())

    def _on_model_changed(self) -> None:
        """Laddar modellen i en arbetstråd så indikatorn kan animeras (TASK-40)."""
        if self._model_task is not None:
            return
        spec = self._specs.get(self.model_combo.currentData())
        if spec is None:
            self.error_occurred.emit("Kunde inte ladda modell: okänt modellval")
            return
        threshold = self.conf_spin.value()
        self.error_occurred.emit("Laddar modell...")
        self.model_combo.setEnabled(False)
        self.busy.start(f"Laddar {spec.label}...")
        self._loading_spec = spec
        self._model_started = time.monotonic()
        logging.getLogger("xray").info(
            "Laddar modell: %s (familj %s) från %s", spec.label, spec.family, spec.weights
        )
        task = BackgroundTask(lambda: self._create_detector(spec, threshold))
        task.succeeded.connect(self._on_model_loaded)
        task.failed.connect(self._on_model_failed)
        task.finished.connect(self._on_model_task_finished)
        self._model_task = task
        task.start()

    def _create_detector(self, spec, threshold: float) -> BaseDetector:
        """Skapar detektorn i arbetstråden; modulen slås upp där så den går att byta ut."""
        return model_registry.create_detector(spec, threshold)

    def _on_model_loaded(self, detector: BaseDetector) -> None:
        spec = self._loading_spec
        if self._paused or spec.key != self.model_combo.currentData():
            # vyn är pausad för träning eller modellen har bytts ut medan den
            # laddades: detektorn kopplas aldrig in (TASK-180)
            logging.getLogger("xray").info(
                "Modell laddad men kastad: %s (pausad=%s)", spec.label, self._paused
            )
            return
        self.detector = detector
        self._loaded_key = spec.key
        self._model_classes[spec.key] = list(detector.class_names)
        self._apply_class_filter()
        device_label = getattr(detector, "device_label", "")
        # enhetskontrollen är den som äger etiketten (TASK-139): modellen får
        # bara fylla i den när kontrollen inte hunnit svara än (TASK-180)
        if device_label and not self._device_checked:
            self.device_label.setText(f"Enhet: {device_label}")
        elapsed = 0.0 if self._model_started is None else time.monotonic() - self._model_started
        logging.getLogger("xray").info(
            "Modell laddad: %s familj=%s vikter=%s enhet=%s på %.1f s",
            self._loading_spec.label,
            self._loading_spec.family,
            self._loading_spec.weights,
            device_label or "okänd",
            elapsed,
        )
        self.error_occurred.emit(f"Modell laddad: {self._loading_spec.label}")

    def _on_model_failed(self, message: str) -> None:
        self.detector = None
        self._loaded_key = None
        self.camera_service.set_detector(None)
        self.error_occurred.emit(f"Kunde inte ladda modell: {message}")

    def _on_model_task_finished(self) -> None:
        self._model_task = None
        self.busy.stop()
        self.model_combo.setEnabled(True)
        if (
            not self._paused
            and self.detection_enabled
            and self._loading_spec is not None
            and self._loading_spec.key != self.model_combo.currentData()
        ):
            self._ensure_model_loaded()

    def check_device(self) -> None:
        """Kontrollerar enheten i en arbetstråd: CUDA-initieringen tar cirka 1 s (TASK-40)."""
        self.device_label.setText("Enhet: kontrollerar...")
        task = BackgroundTask(model_registry.device_status)
        task.succeeded.connect(self._apply_device_status)
        self._device_task = task
        task.start()

    def _apply_device_status(self, text: str) -> None:
        self._device_checked = True
        self.device_label.setText(text)
        self.device_label.setStyleSheet(
            f"font-weight: bold; color: {device_color(text)};"
        )

    def wait_for_background(self, timeout_ms: int = 10000) -> None:
        """Väntar in modelladdning och enhetskontroll (tester och stängning)."""
        for task in (self._model_task, self._device_task):
            if task is not None:
                task.wait(timeout_ms)

    def _on_capture(self) -> None:
        # bara den markerade ytan fångas, med detektionerna i ytans
        # koordinater (TASK-193)
        captures: list[StreamFrame] = [
            frame
            for frame in (panel.capture_frame() for panel in (self.left, self.right))
            if frame is not None
        ]
        if not captures:
            self.error_occurred.emit("Ingen videokälla att fånga ifrån")
            return
        self.capture_requested.emit(captures)

    def pause_detection(self) -> None:
        """Stänger av strömmarna och detektionen och släpper detektorns GPU-minne.

        Träningen får hela maskinen: både videofångsten (UVC), uppspelningen av
        videofil och detektionen i strömmen stängs av (TASK-6, TASK-74).
        """
        self._paused = True
        self.camera_service.set_detector(None)
        self.camera_service.stop_all()
        self.detector = None
        self._loaded_key = None
        for panel in (self.left, self.right):
            panel.clear_overlay()
            panel.show_paused()
        try:
            # torch är tungt och valfritt, så det importeras först vid tömningen
            import torch  # noqa: PLC0415

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass

    def resume_streams(self) -> None:
        """Startar strömmarna och detektionen igen efter träningspausen (TASK-74).

        Anropas när träningen avslutas och när användaren går till fliken
        Detektera, så strömmarna tänds igen utan att träningen behöver vara klar.
        """
        if not self._paused:
            return
        self._paused = False
        for panel in (self.left, self.right):
            panel.restart_source()
        if not self.detection_enabled:
            # anvandaren har slagit av detektionen: lat den vara av efter traningen
            return
        if self.detector is None:
            # detektorn slappes vid paus for VRAM-frigoring: abygg fran modellvalet
            self._on_model_changed()
        else:
            self.camera_service.set_detector(self._active_detector())

    def resume_detection(self) -> None:
        """Återupptar strömmarna och detektionen när träningen är klar (TASK-6)."""
        self.resume_streams()

    def stop(self) -> None:
        """Stoppar strömmarna och resurstimern, så inget lever vidare efter avslut."""
        self.resource_timer.stop()
        self.camera_service.stop_all()
        self.wait_for_background()
