import logging

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStatusBar,
    QTabWidget,
)

from xray_detector.domain.config import AppConfig
from xray_detector.infrastructure.dataset_store.export import group_count
from xray_detector.infrastructure.dataset_store.pending import save_pending
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.ui.annotation_view import AnnotationView
from xray_detector.ui.app_mode import (
    ADVANCED_MENU_TEXT,
    ADVANCED_MODE_STATUS,
    SIMPLE_MODE_STATUS,
    ModeSequence,
    load_advanced,
    save_advanced,
)
from xray_detector.ui.dataset_view import DatasetView
from xray_detector.ui.detection_view import DetectionView
from xray_detector.ui.shortcuts import mnemonic
from xray_detector.ui.theme import apply_theme
from xray_detector.ui.training_view import TrainingView


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.setWindowTitle("X-ray detector")
        self.config = config
        self.dataset_store = DatasetStore(config.dataset_dir)
        self.settings = QSettings(
            str(config.data_dir / "settings.ini"), QSettings.Format.IniFormat
        )
        if self.settings.contains("window/width"):
            self.setGeometry(
                int(self.settings.value("window/x", type=int)),
                int(self.settings.value("window/y", type=int)),
                int(self.settings.value("window/width", type=int)),
                int(self.settings.value("window/height", type=int)),
            )
        apply_theme(
            QApplication.instance(),
            self.settings.value("ui/theme", "system", type=str),
        )

        self.detection_view = DetectionView(config, self.settings)
        # annoteringsvyns standardklasser är vald modells klasser (TASK-61)
        self.annotation_view = AnnotationView(
            config,
            self.dataset_store,
            self.settings,
            model_classes=self.detection_view.model_class_names,
        )
        self.dataset_view = DatasetView(config, self.dataset_store, self.settings)
        self.training_view = TrainingView(config, self.dataset_store, self.settings)

        self.tabs = QTabWidget()
        # flikarna är verb, så flikraden säger vad fliken gör (TASK-203)
        self.tabs.addTab(self.detection_view, mnemonic("Detektera", "D"))
        self.tabs.addTab(self.annotation_view, mnemonic("Markera", "M"))
        self.tabs.addTab(self.dataset_view, mnemonic("Bilder", "B"))
        self.tabs.addTab(self.training_view, mnemonic("Träna", "T"))
        self.tabs.setTabEnabled(self._annotation_tab, False)
        self._tab_guard = False
        # fliken annoteringen öppnades från, dit Spara och Avbryt återgår (TASK-60)
        self._annotation_origin = 0
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)
        # enkelt läge är standard: fliken Träna och resursraderna hör till
        # avancerat läge, som växlas med Ctrl+T, I, C (TASK-199)
        self._advanced = load_advanced(self.settings)
        self._apply_mode()
        # högerklick på flikraden växlar läge med musen, så en fjärrsession
        # utan fungerande tangentkombination också kommer åt det (TASK-201)
        tab_bar = self.tabs.tabBar()
        tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tab_bar.customContextMenuRequested.connect(self._show_tab_menu)
        self.detection_view.restore_settings()
        self.annotation_view.restore_settings()
        self.training_view.restore_settings()

        self.detection_view.capture_requested.connect(self._on_capture)
        self.detection_view.error_occurred.connect(self._show_status)
        self.annotation_view.saved.connect(self._on_annotation_saved)
        self.annotation_view.cancelled.connect(self._on_annotation_cancelled)
        self.training_view.training_started.connect(self._on_training_started)
        self.training_view.training_finished.connect(self._on_training_finished)
        # utvärderingen får GPU:n för sig själv, som träningen (TASK-158)
        self.training_view.history.evaluation_started.connect(
            self._on_evaluation_started
        )
        self.training_view.history.evaluation_finished.connect(
            self._on_evaluation_finished
        )
        self.training_view.status_changed.connect(self._show_status)
        self.dataset_view.open_annotation_requested.connect(self._on_open_from_dataset)
        self.dataset_view.status_changed.connect(self._show_status)
        # en ändring i datasetvyn ska synas i träningsvyns översikt (TASK-186)
        self.dataset_view.dataset_changed.connect(self.training_view.refresh_dataset_info)
        # en ändrad modellista slår igenom i båda modellväljarna (TASK-81)
        self.detection_view.models_changed.connect(self.training_view.refresh_models)
        # en borttagen träning försvinner ur väljarna och modellistan (TASK-119)
        self.detection_view.models_changed.connect(self.training_view.history.refresh)
        self.training_view.models_changed.connect(self.detection_view.refresh_models)
        self.training_view.models_changed.connect(
            self.detection_view.model_section.refresh
        )
        # modelldialogen skyddar en pågående träning (TASK-129, TASK-156)
        self.detection_view.set_active_run_dir(self.training_view.active_run_dir)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status_label = QLabel("Klar")
        self.status.addWidget(self.status_label)

        # fönstrets läge före F11, så helskärmsavslut kan återställa det (TASK-186)
        self._was_maximized = False
        self.fullscreen_shortcut = QShortcut(QKeySequence(Qt.Key.Key_F11), self)
        self.fullscreen_shortcut.activated.connect(self._toggle_fullscreen)
        # Ctrl+T, I, C växlar läge oavsett vilken widget som har fokus, så
        # filtret sitter på applikationen (TASK-199)
        self._mode_sequence = ModeSequence(self)
        self._mode_sequence.completed.connect(self._toggle_mode)
        QApplication.instance().installEventFilter(self._mode_sequence)

        self.detection_view.check_device()
        self._log_startup()

    def _log_startup(self) -> None:
        """Loggar läget appen startar i: datasetets storlek och klasser (TASK-101)."""
        logging.getLogger("xray").info(
            "Dataset: %d bildpar, klasser=%s",
            group_count(self.dataset_store.load_dataset()["images"]),
            self.dataset_store.classes(),
        )

    def show_window(self) -> None:
        """Visar fönstret i läget det stängdes i (TASK-189).

        Kioskläget (helskärm via F11) sparas för sig, så appen startar i
        helskärm igen i stället för i ett vanligt fönster.
        """
        if self.settings.value("window/fullscreen", False, type=bool):
            self._was_maximized = self.settings.value(
                "window/maximized", True, type=bool
            )
            self.showFullScreen()
        elif self.settings.value("window/maximized", True, type=bool):
            self.showMaximized()
        else:
            self.show()

    def _toggle_fullscreen(self) -> None:
        """Växlar helskärm och återställer fönstrets tidigare läge (TASK-186)."""
        if self.isFullScreen():
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
            return
        self._was_maximized = self.isMaximized()
        self.showFullScreen()

    def _apply_mode(self) -> None:
        """Visar det som hör till läget: fliken Träna och resursraderna (TASK-199)."""
        self.tabs.setTabVisible(self.tabs.indexOf(self.training_view), self._advanced)
        self.detection_view.set_advanced_mode(self._advanced)

    def set_advanced_mode(self, advanced: bool) -> None:
        """Sätter enkelt eller avancerat läge, sparar valet och säger det i statusraden.

        Enkelt läge visar flikarna Detektera, Markera och Bilder; fliken
        Träna och detektionsvyns enhets- och resursrader hör till avancerat
        läge (TASK-199).
        """
        self._advanced = advanced
        self._apply_mode()
        save_advanced(self.settings, advanced)
        self._show_status(ADVANCED_MODE_STATUS if advanced else SIMPLE_MODE_STATUS)

    def _toggle_mode(self) -> None:
        """Ctrl+T, I, C växlar mellan enkelt och avancerat läge (TASK-199)."""
        self.set_advanced_mode(not self._advanced)

    def _tab_menu(self) -> QMenu:
        """Menyn på flikraden: kryssruta för avancerat läge (TASK-201)."""
        menu = QMenu(self)
        advanced = menu.addAction(ADVANCED_MENU_TEXT)
        advanced.setCheckable(True)
        advanced.setChecked(self._advanced)
        advanced.toggled.connect(self.set_advanced_mode)
        return menu

    def _show_tab_menu(self, position) -> None:
        """Högerklick på flikraden öppnar menyn där klicket kom (TASK-201)."""
        menu = self._tab_menu()
        menu.exec(self.tabs.tabBar().mapToGlobal(position))
        # menyn ligger annars kvar som barn till fönstret, en per högerklick
        menu.deleteLater()

    def _confirm_unsaved(self) -> str:
        """Frågar om osparade annoteringar; returnerar 'save'/'discard'/'cancel'."""
        answer = QMessageBox.question(
            self,
            "Osparade annoteringar",
            "Det finns osparade annoteringar. Spara dem?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return "save"
        if answer == QMessageBox.StandardButton.Discard:
            return "discard"
        return "cancel"

    @property
    def _annotation_tab(self) -> int:
        """Annoteringsflikens index, uppslaget så flikordningen kan ändras (TASK-127)."""
        return self.tabs.indexOf(self.annotation_view)

    def _on_tab_changed(self, index: int) -> None:
        if self._tab_guard or index == self._annotation_tab:
            return
        if self.tabs.isTabEnabled(self._annotation_tab) and not self._leave_annotation():
            # användaren ångrade sig: tillbaka till annoteringen
            self._tab_guard = True
            self.tabs.setCurrentIndex(self._annotation_tab)
            self._tab_guard = False
            return
        if index == self.tabs.indexOf(self.detection_view):
            # träningen stängde av strömmarna; fliken tänder dem igen (TASK-74)
            self.detection_view.resume_streams()

    def _leave_annotation(self) -> bool:
        """Lämnar annoteringen; False när användaren ångrar sig (TASK-112).

        Ett flikbyte beter sig som Avbryt: osparade ändringar kastas efter en
        fråga, och den osparade fångsten tas bort, så den inte ligger kvar som
        ett bildpar i datasetet.
        """
        if self.annotation_view.is_saving():
            # sparningen stänger fliken själv när den är klar
            return True
        if self.annotation_view.is_dirty():
            choice = self._confirm_unsaved()
            if choice == "cancel":
                return False
            if choice == "save":
                # sparningen tar bort pending-gruppen när den lyckas; avböjer
                # användaren spara frågan stannar vyn kvar (TASK-183)
                return self.annotation_view.save()
        self._end_annotation_session()
        return True

    def _end_annotation_session(self) -> None:
        """Stänger annoteringsfliken och kastar den osparade fångsten (TASK-112)."""
        self.tabs.setTabEnabled(self._annotation_tab, False)
        self.annotation_view.discard_pending()

    def _show_status(self, message: str) -> None:
        self.status_label.setText(message)
        logging.getLogger("xray").info("status: %s", message)

    def _on_capture(self, captures) -> None:
        # vänta in eventuell pågående sparning innan fliken öppnas, annars
        # stänger _on_annotation_saved fliken när föregående sparning blir klar
        self.annotation_view.wait_for_save()
        # TASK-12: krascsaker skrivning av fangsten direkt vid knapptryck
        pending_group_id = save_pending(self.config.data_dir, captures)
        self._annotation_origin = self.tabs.indexOf(self.detection_view)
        # vyn växlas före laddningen, så klassdialogerna hamnar i annoteringsvyn (TASK-71)
        self.tabs.setTabEnabled(self._annotation_tab, True)
        self.tabs.setCurrentIndex(self._annotation_tab)
        self.annotation_view.load_captures(captures, pending_group_id)

    def _on_open_from_dataset(self, payload) -> None:
        self.annotation_view.wait_for_save()
        # Fran datasetvyn: antingen en ramlisa (sparade bilder) eller en
        # PendingCapture (osparad fangst, TASK-12). Osp rad fangst behaller sitt
        # grupp-id sa ingen ny pending-kopia skrivs vid ateroppning.
        from_pending = hasattr(payload, "frames")
        frames = payload.frames if from_pending else payload
        pending_group_id = getattr(payload, "group_id", None)
        self._annotation_origin = self.tabs.indexOf(self.dataset_view)
        # vyn växlas före laddningen, så klassdialogerna hamnar i annoteringsvyn (TASK-71)
        self.tabs.setTabEnabled(self._annotation_tab, True)
        self.tabs.setCurrentIndex(self._annotation_tab)
        # sparade bilder blir dubbletter om de sparas utan ändring (TASK-62)
        self.annotation_view.load_captures(
            frames, pending_group_id, already_saved=not from_pending
        )

    def _on_annotation_saved(self) -> None:
        # sparningen är asynkron (TASK-40): fliken kan redan ha bytts medan den skrevs
        on_annotation_tab = self.tabs.currentIndex() == self._annotation_tab
        self.tabs.setTabEnabled(self._annotation_tab, False)
        if on_annotation_tab:
            self.tabs.setCurrentIndex(self._annotation_origin)
        self.training_view.refresh_dataset_info()
        self.dataset_view.refresh()
        self._show_status("Annoteringar sparade till dataset")

    def _on_annotation_cancelled(self) -> None:
        """Avbryt kastar fångsten, så den inte ligger kvar som osparad (TASK-112)."""
        if not self._leave_annotation():
            return
        if self.annotation_view.is_saving():
            # sparningen stänger fliken och går tillbaka själv när den är klar
            return
        self.tabs.setCurrentIndex(self._annotation_origin)

    def _on_training_started(self) -> None:
        self.detection_view.pause_detection()
        self._show_status("Träning pågår – videoströmmar och detektion avstängda")

    def _on_training_finished(self) -> None:
        self.detection_view.resume_detection()
        self.detection_view.refresh_models()
        self._show_status(
            "Träning avslutad – videoströmmar och detektion återupptagna; "
            "modellväljaren uppdaterad"
        )

    def _on_evaluation_started(self) -> None:
        """Utvärderingen får hela maskinen, som träningen (TASK-158)."""
        self.detection_view.pause_detection()
        self._show_status("Utvärdering pågår – videoströmmar och detektion avstängda")

    def _on_evaluation_finished(self) -> None:
        self.detection_view.resume_detection()
        self._show_status(
            "Utvärderingen klar – videoströmmar och detektion återupptagna"
        )

    def closeEvent(self, event) -> None:
        # markera stängningen innan något väntar in arbetstrådar: de väntningarna
        # pumpar eventloopen, och då kan en export bli klar och starta träning
        service = self.training_view.training_service
        service.begin_close()
        worker = self.training_view.active_worker()
        if worker is not None and worker.is_running():
            answer = QMessageBox.question(
                self,
                "Träning pågår",
                "En träning körs just nu. Avbryta träningen och avsluta?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                service.abort_close()
                event.ignore()
                return
            worker.cancel()
            # processen ska vara klar innan fönstret rivs (TASK-186)
            worker.wait_for_finish()
        if self.tabs.isTabEnabled(self._annotation_tab) and self.annotation_view.is_dirty():
            choice = self._confirm_unsaved()
            if choice == "cancel":
                service.abort_close()
                event.ignore()
                return
            if choice == "save":
                # frågan om negativa exempel ställs inte igen: svaret här gäller
                if not self.annotation_view.save(confirm_empty=False):
                    service.abort_close()
                    event.ignore()
                    return
            else:
                # Kasta: den osparade fångsten ska bort, inte bara markeras ren
                self.annotation_view.discard_pending()
        # först här är stängningen säker: en avbruten stängning behåller
        # filtret, och under väntningarna nedan ska sekvensen inte kunna växla
        # läge (TASK-199)
        QApplication.instance().removeEventFilter(self._mode_sequence)
        geometry = (self.normalGeometry() if self.isFullScreen() or self.isMaximized() else self.geometry())
        self.settings.setValue("window/x", geometry.x())
        self.settings.setValue("window/y", geometry.y())
        self.settings.setValue("window/width", geometry.width())
        self.settings.setValue("window/height", geometry.height())
        self.settings.setValue(
            "window/maximized",
            self._was_maximized if self.isFullScreen() else self.isMaximized(),
        )
        # kioskläget sparas för sig, så nästa start kan återgå till helskärm
        self.settings.setValue("window/fullscreen", self.isFullScreen())
        self.detection_view.save_settings()
        self.annotation_view.save_settings()
        self.training_view.save_settings()
        self.settings.sync()
        # vänta in arbetstrådarna så en pågående skrivning blir klar före avslut (TASK-40)
        self.annotation_view.wait_for_save()
        self.dataset_view.wait_for_refresh()
        self.dataset_view.wait_for_export()
        self.dataset_view.wait_for_import()
        self.dataset_view.wait_for_variations()
        self.training_view.history.wait_for_evaluation()
        self.detection_view.model_section.wait_for_download()
        # schemaläggarens timer och det globala eventfiltret ska inte leva vidare
        self.training_view.shutdown()
        self.detection_view.stop()
        super().closeEvent(event)
