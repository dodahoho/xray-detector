"""Bildläsning och bildskrivning som klarar svenska tecken i sökvägen (TASK-179).

OpenCV:s ``cv2.imread`` och ``cv2.imwrite`` skickar sökvägen vidare som en smal
sträng, och på Windows tappas då tecken utanför ASCII (``å``, ``ä``, ``ö``).
Här går filen i stället genom Python:s egen filhantering, som klarar alla
sökvägar, och bilden kodas eller avkodas med OpenCV.
"""

from pathlib import Path

import cv2
import numpy as np


def read_image(path: Path | str) -> np.ndarray | None:
    """Bilden i filen, eller None när den saknas eller inte går att läsa."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if not data:
        return None
    return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)


def write_image(path: Path | str, frame: np.ndarray) -> None:
    """Skriver bilden och höjer ett fel när filen inte kunde skrivas.

    Formatet tas från filändelsen, så en PNG skrivs som PNG. Ett misslyckat
    skrivfel får aldrig gå tyst förbi: då skulle metadata och label-filer
    beskriva en bild som inte finns (TASK-179).
    """
    path = Path(path)
    ok, encoded = cv2.imencode(path.suffix or ".png", frame)
    if not ok:
        raise OSError(f"Kunde inte koda bilden {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded.tobytes())
