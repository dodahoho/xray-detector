"""Bakgrundsjobb i datasetvyn (TASK-188).

Export, import och bildvariationer rör alla datasetet och får aldrig köra
samtidigt. JobRunner håller reda på jobbet som kör, så vyn bara behöver fråga
om ett nytt får startas i stället för att hålla tre egna task-fält i takt.
"""

from collections.abc import Callable

from xray_detector.application.background_task import BackgroundTask


class JobRunner:
    """Ett datasetjobb i taget, med namnet på det som kör."""

    def __init__(self) -> None:
        self._task: BackgroundTask | None = None
        self._name = ""

    def is_busy(self) -> bool:
        """Sant när ett jobb kör."""
        return self._task is not None

    def name(self) -> str:
        """Namnet på jobbet som kör, tomt när inget kör."""
        return self._name

    def start(
        self,
        name: str,
        work: Callable[[], object],
        on_done: Callable[[object], None],
        on_failed: Callable[[str], None],
        on_finished: Callable[[], None],
    ) -> bool:
        """Startar jobbet; False när ett annat redan kör."""
        if self._task is not None:
            return False
        task = BackgroundTask(work)
        task.succeeded.connect(on_done)
        task.failed.connect(on_failed)
        # taget släpps före on_finished, så vyn ser ett ledigt läge där
        task.finished.connect(self._release)
        task.finished.connect(on_finished)
        self._task = task
        self._name = name
        task.start()
        return True

    def _release(self) -> None:
        self._task = None
        self._name = ""

    def wait(self, timeout_ms: int = 10000) -> None:
        """Väntar in jobbet som kör (tester och stängning)."""
        if self._task is not None:
            self._task.wait(timeout_ms)
