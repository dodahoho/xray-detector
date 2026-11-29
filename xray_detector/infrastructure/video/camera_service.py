import threading
import time

import numpy as np
from PySide6.QtCore import QThread, Signal

from xray_detector.domain.capture import Region, StreamFrame
from xray_detector.domain.detection import Detection
from xray_detector.infrastructure.detectors.base import BaseDetector
from xray_detector.infrastructure.detectors.smoothing import DetectionSmoother
from xray_detector.infrastructure.video.source import VideoSource

FPS_WINDOW_FRAMES = 30


class StreamWorker(QThread):
    frame_ready = Signal(object)
    source_lost = Signal(str)
    error_occurred = Signal(str, str)

    def __init__(self, source_id: str, source: VideoSource, parent=None) -> None:
        super().__init__(parent)
        self.source_id = source_id
        self.source = source
        self._detector: BaseDetector | None = None
        self._detections: list[Detection] = []
        # ytan detektionen körs i; None betyder hela bilden (TASK-193)
        self._region: Region | None = None
        self._smoother = DetectionSmoother()
        # GUI-tråden byter detektor medan run() läser den, så tillståndet som
        # delas mellan trådarna skyddas av ett lås (TASK-180).
        self._lock = threading.Lock()
        self._generation = 0
        self._sequence = 0
        self._last_frame_time: float | None = None
        self._fps_window_start = time.perf_counter()
        self._fps_window_count = 0
        self._fps: float | None = None

    def set_detector(self, detector: BaseDetector | None) -> None:
        """Byter detektor; anropas från GUI-tråden medan run() kör (TASK-180)."""
        with self._lock:
            self._detector = detector
            # en detektion som räknats fram med föregående detektor får inte
            # hamna i den nya detektorns spår
            self._generation += 1
            # Overlayn visar föregående frames detektioner: utan detektor finns
            # ingen föregående detektion att visa (TASK-38).
            self._detections = []
            self._smoother.reset()
            # första ramen efter ett byte saknar tidsintervall att extrapolera med
            self._last_frame_time = None

    def _next_sequence(self) -> int:
        self._sequence += 1
        return self._sequence

    def set_region(self, region: Region | None) -> None:
        """Ytan detektionen körs i; None betyder hela bilden (TASK-193).

        Ytan läses under samma lås som detektorn, så ett byte mitt i en ram
        ger antingen den gamla eller den nya ytan för hela detektionen.
        """
        with self._lock:
            self._region = region

    @property
    def region(self) -> Region | None:
        """Ytan detektionen körs i (TASK-193)."""
        with self._lock:
            return self._region

    @staticmethod
    def _detect(
        detector: BaseDetector, frame: np.ndarray, region: Region | None
    ) -> list[Detection]:
        """Kör detektorn på den valda ytan och flyttar rutorna till bilden (TASK-193).

        Modellen ser bara ytan, så detaljerna i den får hela inferensens
        upplösning. Rutorna flyttas tillbaka till bildens koordinater, så
        overlayn ritar dem på rätt plats i den visade hela bilden.
        """
        if region is None:
            return detector.detect(frame)
        area = region.clamp(frame.shape[1], frame.shape[0])
        if area is None:
            return []
        return area.to_frame(detector.detect(area.crop(frame)))

    def _measure_fps(self) -> float | None:
        """Faktisk uppspelningshastighet, uppmätt över glidande 30 ramar."""
        self._fps_window_count += 1
        if self._fps_window_count >= FPS_WINDOW_FRAMES:
            elapsed = time.perf_counter() - self._fps_window_start
            if elapsed > 0:
                self._fps = self._fps_window_count / elapsed
            self._fps_window_start = time.perf_counter()
            self._fps_window_count = 0
        return self._fps

    def run(self) -> None:
        try:
            if self.isInterruptionRequested():
                return
            self.source.open()
            if not self.source.is_open():
                self.error_occurred.emit(
                    self.source_id, f"Kunde inte öppna {self.source.info.label}"
                )
                self.source_lost.emit(self.source_id)
                return
            while not self.isInterruptionRequested():
                frame = self.source.read()
                if frame is None:
                    # Källan är slut eller borta: loopen avslutas i stället för
                    # att signalera source_lost var 500:e ms i evighet (TASK-128).
                    # Panelen begär en ny källa när den vill återansluta.
                    self._smoother.reset()
                    self._detections = []
                    self.source_lost.emit(self.source_id)
                    return
                # Ramen skickas direkt: detektionens varierande körtid får inte
                # förskjuta visningen (TASK-37). Overlayn visar därför senaste
                # ramens detektioner, alltså en ram efter bilden.
                # Tiden mellan två ramar är den tid rutan ska extrapoleras:
                # detektionen på den här ramen ritas på nästa (TASK-174).
                with self._lock:
                    now = time.perf_counter()
                    dt = (
                        0.0
                        if self._last_frame_time is None
                        else now - self._last_frame_time
                    )
                    self._last_frame_time = now
                    detector = self._detector
                    region = self._region
                    generation = self._generation
                    previous = list(self._detections)
                self.frame_ready.emit(
                    StreamFrame(
                        self.source_id,
                        frame,
                        previous,
                        self.source.info.label,
                        sequence=self._next_sequence(),
                        fps=self._measure_fps(),
                    )
                )
                if detector is not None:
                    try:
                        found = self._detect(detector, frame, region)
                    except Exception as exc:
                        self.error_occurred.emit(self.source_id, str(exc))
                        self.msleep(500)
                        found = []
                    with self._lock:
                        # detektorn kan ha bytts ut under körningen (TASK-38,
                        # TASK-180): då kastas resultatet i stället för att
                        # hamna i den nya detektorns spår
                        if self._generation == generation:
                            self._detections = self._smoother.update(found, dt)
        finally:
            # Källan stängs i den tråd som öppnade den: DSHOW-fönstret ägs av
            # tråden, och release() från en annan tråd får drivrutinen att
            # logga "Failed to destroy the window" (TASK-27/28).
            self.source.close()

    def stop(self) -> None:
        self.requestInterruption()
        if not self.wait(5000):
            self.terminate()
            self.wait(2000)
        # no-op när arbetstråden redan stängt källan; fallback efter terminate()
        self.source.close()


class CameraService:
    def __init__(self) -> None:
        self._workers: dict[str, StreamWorker] = {}
        self._detector: BaseDetector | None = None
        # ytan per ström, så en ny worker ärver den innan första ramen (TASK-193)
        self._regions: dict[str, Region | None] = {}

    def set_source(self, source_id: str, source: VideoSource | None) -> StreamWorker | None:
        self.stop_source(source_id)
        if source is None:
            return None
        worker = StreamWorker(source_id, source)
        # en ny worker ärver den detektor som är vald just nu, annars tappar
        # strömmen detektionen när källan byts (TASK-180)
        worker.set_detector(self._detector)
        # ytan sätts före start, så ingen ram hinner detekteras i hela bilden
        worker.set_region(self._regions.get(source_id))
        self._workers[source_id] = worker
        worker.start()
        return worker

    def set_detector(self, detector: BaseDetector | None) -> None:
        self._detector = detector
        for worker in self._workers.values():
            worker.set_detector(detector)

    def set_region(self, source_id: str, region: Region | None) -> None:
        """Ytan detektionen körs i för en ström (TASK-193)."""
        self._regions[source_id] = region
        worker = self._workers.get(source_id)
        if worker is not None:
            worker.set_region(region)

    def worker(self, source_id: str) -> StreamWorker | None:
        return self._workers.get(source_id)

    def stop_source(self, source_id: str) -> None:
        worker = self._workers.pop(source_id, None)
        if worker is not None:
            worker.stop()

    def stop_all(self) -> None:
        for source_id in list(self._workers):
            self.stop_source(source_id)
