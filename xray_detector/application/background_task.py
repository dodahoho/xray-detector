"""Kör tidskrävande arbete utanför GUI-tråden (TASK-40).

En indikator som animeras kräver att GUI-tråden är ledig. Den här modulen ger
den lilla byggsten som vyerna använder för att flytta arbetet till trådpoolen
och få tillbaka resultatet i GUI-tråden.
"""

import time
from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QObject, QRunnable, QThreadPool, QTimer, Signal

POLL_INTERVAL_S = 0.005
DEFAULT_TIMEOUT_MS = 10000

#: Uppgifter som GUI-tråden ännu inte har kvitterat. Referensen håller
#: QObject-instansen vid liv tills finished-signalen har levererats, så den
#: aldrig destrueras från en tråd i trådpoolen (TASK-182).
_pending: set["BackgroundTask"] = set()


class BackgroundTask(QObject):
    """Kör en funktion i trådpoolen och levererar resultatet till GUI-tråden.

    Signalerna levereras med köad anslutning till den tråd som äger mottagaren,
    så en vy får alltid resultatet i GUI-tråden. Ett undantag i arbetet blir ett
    felmeddelande i stället för en krasch i arbetstråden.

    Uppgiften har ingen förälder: en vy som rivs medan arbetet pågår får sina
    anslutningar bortkopplade av Qt, och trådpoolen väntar in arbetet vid avslut.
    """

    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, work: Callable[[], object]) -> None:
        super().__init__()
        self._work = work
        self._done = False
        self.finished.connect(self._release)

    def start(self) -> None:
        _pending.add(self)
        QThreadPool.globalInstance().start(_TaskRunnable(self))

    def is_done(self) -> bool:
        return self._done

    def wait(self, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> bool:
        """Väntar tills arbetet är klart och låter resultatet nå GUI-tråden.

        finished-signalen emitteras före _done sätts, så den som väntar in
        uppgiften har alltid fått finished innan wait() returnerar (TASK-182).
        """
        deadline = time.monotonic() + timeout_ms / 1000
        while not self._done and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            time.sleep(POLL_INTERVAL_S)
        QCoreApplication.processEvents()
        return self._done

    def _run(self) -> None:
        try:
            result = self._work()
        except Exception as exc:  # felet ska bli ett meddelande
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)
        finally:
            self.finished.emit()
            self._done = True

    def _release(self) -> None:
        """Kvitterar uppgiften på GUI-tråden, där instansen får destrueras."""
        QTimer.singleShot(0, self._forget)

    def _forget(self) -> None:
        _pending.discard(self)


def wait_for_pending(timeout_ms: int = DEFAULT_TIMEOUT_MS) -> None:
    """Väntar in alla uppgifter som GUI-tråden ännu inte har kvitterat (TASK-182).

    Används vid avslut och i testerna, så ingen uppgift hinner skriva till ett
    Qt-objekt som redan rivits.
    """
    deadline = time.monotonic() + timeout_ms / 1000
    while _pending and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(POLL_INTERVAL_S)
    QCoreApplication.processEvents()


class _TaskRunnable(QRunnable):
    """Trådpoolens del: kör arbetet och rapporterar på uppgiftens signaler."""

    def __init__(self, task: BackgroundTask) -> None:
        super().__init__()
        self._task = task

    def run(self) -> None:
        self._task._run()
