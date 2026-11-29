from dataclasses import dataclass, replace

import numpy as np

from xray_detector.domain.detection import Detection

#: Minsta yta som går att markera, i bildens pixlar (TASK-193).
MIN_REGION_SIZE = 4


@dataclass(frozen=True)
class Region:
    """En rektangulär del av bildytan, i bildens pixlar (TASK-193).

    Ytan är den del av videokällans bild som detektionen körs i och som
    bildparet fångas ur. Den hålls i bildens egna pixlar, så panelen kan rita
    den över den skalade bilden och workern beskär ramen utan att räkna om
    något.
    """

    x: int
    y: int
    width: int
    height: int

    def clamp(self, frame_width: int, frame_height: int) -> "Region | None":
        """Ytan begränsad till bilden; None när inget användbart är kvar.

        En sparad yta kan vara större än bilden efter ett upplösningsbyte, så
        den klipps mot ramen innan den används.
        """
        x1 = max(0, min(self.x, frame_width))
        y1 = max(0, min(self.y, frame_height))
        x2 = max(0, min(self.x + self.width, frame_width))
        y2 = max(0, min(self.y + self.height, frame_height))
        if x2 - x1 < MIN_REGION_SIZE or y2 - y1 < MIN_REGION_SIZE:
            return None
        return Region(x1, y1, x2 - x1, y2 - y1)

    def crop(self, frame: np.ndarray) -> np.ndarray:
        """Bilden beskuren till ytan; ytan ska vara begränsad med clamp först."""
        return frame[self.y : self.y + self.height, self.x : self.x + self.width]

    def to_frame(self, detections: list[Detection]) -> list[Detection]:
        """Detektionerna i bildens koordinater; de kommer ur ytans beskurna bild."""
        return [
            replace(
                detection,
                x1=detection.x1 + self.x,
                y1=detection.y1 + self.y,
                x2=detection.x2 + self.x,
                y2=detection.y2 + self.y,
            )
            for detection in detections
        ]

    def to_region(self, detections: list[Detection]) -> list[Detection]:
        """Detektionerna i ytans koordinater; de kommer ur hela bilden."""
        return [
            replace(
                detection,
                x1=detection.x1 - self.x,
                y1=detection.y1 - self.y,
                x2=detection.x2 - self.x,
                y2=detection.y2 - self.y,
            )
            for detection in detections
        ]


@dataclass
class StreamFrame:
    source_id: str
    frame: np.ndarray
    detections: list[Detection]
    source_label: str
    sequence: int = 0
    fps: float | None = None
    #: datasetets bild-id när ramen är en sparad bild som redigeras (TASK-110)
    dataset_id: int | None = None


@dataclass(frozen=True)
class VideoMode:
    """En upplösning och ett pixelformat som en UVC-enhet erbjuder (TASK-39)."""

    width: int
    height: int
    fourcc: str = ""

    @property
    def label(self) -> str:
        return f"{self.width}x{self.height} {self.fourcc}".strip()
