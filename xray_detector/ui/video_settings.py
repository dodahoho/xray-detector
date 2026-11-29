"""Sparad inspelningsmodalitet och detektionsyta per videofönster (TASK-39, TASK-193).

Nycklarna ligger under detection/mode_<source_id>_* och
detection/region_<source_id>_*, så varje strömpanel minns sitt eget val på
samma sätt som detection/source_<id>_kind. Flaggan i detection/region_shared
säger om båda panelerna använder exakt samma yta (TASK-194).
"""

from xray_detector.domain.capture import Region, VideoMode

MODE_PREFIX = "detection/mode"
REGION_PREFIX = "detection/region"
REGION_SHARED_KEY = "detection/region_shared"


def _key(prefix: str, source_id: str, field: str) -> str:
    return f"{prefix}_{source_id}_{field}"


def load_video_mode(settings, source_id: str) -> VideoMode | None:
    """Panelens sparade modalitet, eller None när drivrutinen får välja."""
    width = settings.value(_key(MODE_PREFIX, source_id, "width"), type=int)
    height = settings.value(_key(MODE_PREFIX, source_id, "height"), type=int)
    if not width or not height:
        return None
    return VideoMode(
        width, height, settings.value(_key(MODE_PREFIX, source_id, "fourcc"), "", type=str)
    )


def save_video_mode(settings, source_id: str, mode: VideoMode) -> None:
    settings.setValue(_key(MODE_PREFIX, source_id, "width"), mode.width)
    settings.setValue(_key(MODE_PREFIX, source_id, "height"), mode.height)
    settings.setValue(_key(MODE_PREFIX, source_id, "fourcc"), mode.fourcc)


def clear_video_mode(settings, source_id: str) -> None:
    """Tillbaka till drivrutinens eget val."""
    for field in ("width", "height", "fourcc"):
        settings.remove(_key(MODE_PREFIX, source_id, field))


def load_region(settings, source_id: str) -> Region | None:
    """Panelens sparade detektionsyta, eller None när hela bilden används."""
    x = settings.value(_key(REGION_PREFIX, source_id, "x"), type=int)
    y = settings.value(_key(REGION_PREFIX, source_id, "y"), type=int)
    width = settings.value(_key(REGION_PREFIX, source_id, "width"), type=int)
    height = settings.value(_key(REGION_PREFIX, source_id, "height"), type=int)
    if x is None or y is None or not width or not height:
        return None
    return Region(x, y, width, height)


def save_region(settings, source_id: str, region: Region) -> None:
    settings.setValue(_key(REGION_PREFIX, source_id, "x"), region.x)
    settings.setValue(_key(REGION_PREFIX, source_id, "y"), region.y)
    settings.setValue(_key(REGION_PREFIX, source_id, "width"), region.width)
    settings.setValue(_key(REGION_PREFIX, source_id, "height"), region.height)


def clear_region(settings, source_id: str) -> None:
    """Tillbaka till hela bildytan."""
    for field in ("x", "y", "width", "height"):
        settings.remove(_key(REGION_PREFIX, source_id, field))


def load_region_shared(settings) -> bool:
    """Om båda panelerna använder exakt samma detektionsyta (TASK-194)."""
    return bool(settings.value(REGION_SHARED_KEY, False, type=bool))


def save_region_shared(settings, shared: bool) -> None:
    settings.setValue(REGION_SHARED_KEY, shared)
