import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from xray_detector.application.background_task import BackgroundTask
from xray_detector.domain.training import (
    NIGHT_END_DEFAULT,
    NIGHT_START_DEFAULT,
    TrainConfig,
    format_clock,
    parse_clock,
)
from xray_detector.infrastructure.training.trainer import TrainingWorker


class TrainingScheduler(QObject):
    """Köar träningsjobb till nattfönster eller efter inaktivitet (TASK-7).

    Pollar var 5:e sekund och startar det köade jobbet via
    TrainingService när villkoret är uppfyllt. Aktivitet rapporteras via
    record_activity() från ett globalt eventfilter i GUI:t.
    """

    status_changed = Signal(str)
    POLL_INTERVAL_MS = 5000

    def __init__(self, service: "TrainingService", parent=None) -> None:
        super().__init__(parent)
        self.service = service
        self.mode: str | None = None
        self.config: TrainConfig | None = None
        #: datasetexporten som körs när jobbet faktiskt startar (TASK-151)
        self.export: Callable[[], Path] | None = None
        self.inactivity_minutes = 30
        self.night_start = NIGHT_START_DEFAULT
        self.night_end = NIGHT_END_DEFAULT
        self._last_activity = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(self.POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._check)
        self._timer.start()

    def queue_job(
        self,
        config: TrainConfig,
        mode: str,
        export: Callable[[], Path] | None = None,
        inactivity_minutes: int = 30,
        night_start: str = "",
        night_end: str = "",
    ) -> None:
        """Köar ett jobb; exporten sparas och körs först när jobbet startar (TASK-151)."""
        if mode not in ("night", "inactivity"):
            raise ValueError(f"Oköat schema-läge: {mode}")
        self.config = config
        self.mode = mode
        self.export = export
        self.inactivity_minutes = max(1, int(inactivity_minutes))
        self.night_start = parse_clock(night_start, self.night_start)
        self.night_end = parse_clock(night_end, self.night_end)
        self.status_changed.emit(self.queued_status())

    def queued_status(self) -> str:
        if self.mode == "night":
            fönster = f"{format_clock(self.night_start)}–{format_clock(self.night_end)}"
            return f"Träning köad till nattfönstret {fönster}"
        if self.mode == "inactivity":
            return f"Träning köad vid inaktivitet ({self.inactivity_minutes} min)"
        return "Ingen träning köad"

    def has_queued(self) -> bool:
        return self.mode is not None

    def cancel(self) -> None:
        if self.mode is not None:
            self.mode = None
            self.config = None
            self.export = None
            self.status_changed.emit("Köat träningsjobb avbokat")
        # en export som redan startat ska inte lämna efter sig en träning
        self.service.cancel()

    def stop(self) -> None:
        """Stoppar pollningstimern, så inget jobb startar efter avslut (TASK-186)."""
        self._timer.stop()

    def record_activity(self) -> None:
        self._last_activity = time.monotonic()

    def inactivity_seconds(self) -> float:
        return time.monotonic() - self._last_activity

    def night_window_active(self, now: datetime | None = None) -> bool:
        now = now or datetime.now()
        current = now.time()
        start, end = self.night_start, self.night_end
        if start <= end:
            return start <= current < end
        # fönster över midnatt, t.ex. 23:00-05:00
        return current >= start or current < end

    def condition_met(self) -> bool:
        if self.mode == "night":
            return self.night_window_active()
        if self.mode == "inactivity":
            return self.inactivity_seconds() >= self.inactivity_minutes * 60
        return False

    def _check(self) -> None:
        if self.mode is None or self.service.is_busy():
            return
        if not self.condition_met():
            return
        config = self.config
        export = self.export
        self.mode = None
        self.config = None
        self.export = None
        self.status_changed.emit("Schemalagt villkor uppfyllt – startar träning")
        self._start(config, export)

    def _start(self, config: TrainConfig, export: Callable[[], Path] | None) -> None:
        """Startar jobbet via tjänsten, som äger export-sen-träna-flödet (TASK-182).

        Exporten låg tidigare i klickögonblicket, så ett schemalagt jobb tränade
        på de annoteringar som fanns när det köades.
        """
        self.service.start(config, export)


class TrainingService(QObject):
    """Skapar och bevakar träningsjobb; äger schemaläggaren och exporten."""

    worker_created = Signal(object)
    status_changed = Signal(str)
    export_finished = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.active_worker: TrainingWorker | None = None
        self._scheduler: TrainingScheduler | None = None
        self._export_task: BackgroundTask | None = None
        self._export_cancelled = False
        self._closing = False

    def scheduler(self) -> TrainingScheduler:
        if self._scheduler is None:
            self._scheduler = TrainingScheduler(self, parent=self)
        return self._scheduler

    def is_busy(self) -> bool:
        """Sant när en export pågår eller en worker kör (TASK-182)."""
        worker = self.active_worker
        return self._export_task is not None or (
            worker is not None and worker.is_running()
        )

    def start(
        self, config: TrainConfig, export: Callable[[], Path] | None = None
    ) -> bool:
        """Exporterar datasetet och startar sedan träningen (TASK-151, TASK-182).

        Flödet låg tidigare i träningsvyn och duplicerades i schemaläggaren.
        Returnerar False när ett jobb redan pågår, så en ny worker aldrig
        startas ovanpå en som kör, och när fönstret stänger, så schemaläggaren
        inte hinner starta ett jobb under stängningen.
        """
        if self._closing:
            return False
        if self.is_busy():
            self.status_changed.emit("Ett träningsjobb kör redan")
            return False
        if export is None:
            return self.create_worker(config) is not None
        self.status_changed.emit("Exporterar datasetet...")
        self._export_cancelled = False
        task = BackgroundTask(export)
        task.succeeded.connect(lambda path: self._on_exported(config, path))
        task.failed.connect(
            lambda message: self.status_changed.emit(
                f"Kunde inte exportera datasetet: {message}"
            )
        )
        task.finished.connect(self._on_export_finished)
        self._export_task = task
        task.start()
        return True

    def _on_exported(self, config: TrainConfig, path) -> None:
        if self._export_cancelled or self._closing:
            return
        config.dataset_yaml = Path(path)
        self.create_worker(config)

    def _on_export_finished(self) -> None:
        self._export_task = None
        self._export_cancelled = False
        self.export_finished.emit()

    def create_worker(self, config: TrainConfig) -> TrainingWorker | None:
        """Skapar en worker; None när en annan redan kör eller fönstret stänger (TASK-182)."""
        if self._closing:
            return None
        worker = self.active_worker
        if worker is not None and worker.is_running():
            self.status_changed.emit("Ett träningsjobb kör redan")
            return None
        self.active_worker = TrainingWorker(config)
        self.worker_created.emit(self.active_worker)
        return self.active_worker

    def begin_close(self) -> None:
        """Markerar att fönstret stänger, så ingen ny träning startas (TASK-186).

        Sätts innan stängningen väntar in arbetstrådarna: de väntningarna pumpar
        eventloopen, och då hinner en pågående export bli klar och starta en
        träningsprocess som ingen längre väntar in.
        """
        self._closing = True

    def abort_close(self) -> None:
        """Ångrar begin_close när användaren avbryter stängningen."""
        self._closing = False

    def cancel(self) -> None:
        """Avbryter en pågående träning och kastar en pågående exports resultat (TASK-182).

        Exporten kör i en arbetstråd och går inte att stoppa mitt i, men
        ``_export_cancelled`` gör att den inte startar någon träning när den
        blir klar.
        """
        self._export_cancelled = True
        if self.active_worker is not None:
            self.active_worker.cancel()

    def wait_for_export(self, timeout_ms: int = 10000) -> None:
        """Väntar in en pågående datasetexport (tester och stängning)."""
        if self._export_task is not None:
            self._export_task.wait(timeout_ms)
