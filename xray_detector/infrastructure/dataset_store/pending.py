"""Kraschsäker pending-kö på disk vid bildfångst (TASK-12).

Så fort användaren trycker Fånga sparas råbilderna och detektionerna på
disk under datakatalogens pending/ innan annoteringsvyn öppnas. Kraschar
appen under annoteringen går fångsten inte förlorad: pending-gruppen
listas i datasetvyn vid nästa start och kan annoteras klart eller
raderas. Först när annoteringen sparats (commit till datasetet) tas
pending-gruppen bort.
"""

import json
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.detection import Detection
from xray_detector.infrastructure.dataset_store.image_io import (
    read_image,
    write_image,
)
from xray_detector.infrastructure.dataset_store.json_io import atomic_write_json

PENDING_INDEX = "pending.json"


@dataclass
class PendingCapture:
    group_id: str
    directory: Path
    frames: list[StreamFrame]
    saved_at: str = ""


def pending_root(data_dir: Path) -> Path:
    return Path(data_dir) / "pending"


def _next_group_id(root: Path) -> str:
    """Ett ledigt grupp-id, så två fångster i samma millisekund inte krockar (TASK-184)."""
    stamp = int(time.time() * 1000)
    while True:
        group_id = f"{stamp:013d}"
        if not (root / group_id).exists():
            return group_id
        stamp += 1


def save_pending(data_dir: Path, frames: list[StreamFrame]) -> str:
    """Sparar fångstens ramar och detektioner atomärt; returnerar grupp-id."""
    root = pending_root(data_dir)
    group_id = _next_group_id(root)
    group_dir = root / group_id
    group_dir.mkdir(parents=True, exist_ok=True)
    payload = []
    for index, stream_frame in enumerate(frames, start=1):
        if stream_frame.frame is None:
            continue
        file_name = f"frame_{index:02d}.png"
        write_image(group_dir / file_name, stream_frame.frame)
        payload.append(
            {
                "file": file_name,
                "source_id": stream_frame.source_id,
                "source_label": stream_frame.source_label,
                "detections": [
                    detection.to_dict() for detection in stream_frame.detections
                ],
            }
        )
    atomic_write_json(
        group_dir / PENDING_INDEX,
        {
            "group": group_id,
            "saved_at": datetime.now(UTC).isoformat(),
            "frames": payload,
        },
    )
    return group_id


def _load_group(group_dir: Path) -> PendingCapture | None:
    index_path = group_dir / PENDING_INDEX
    if not index_path.exists():
        return None
    try:
        with open(index_path, encoding="utf-8") as file:
            index = json.load(file)
        frames = []
        for entry in index.get("frames", []):
            frame = read_image(group_dir / entry["file"])
            if frame is None:
                continue
            detections = [
                Detection.from_dict(d) for d in entry.get("detections", [])
            ]
            frames.append(
                StreamFrame(
                    source_id=str(entry.get("source_id", "")),
                    frame=frame,
                    detections=detections,
                    source_label=str(entry.get("source_label", "")),
                )
            )
        if not frames:
            return None
        return PendingCapture(
            group_id=str(index.get("group", group_dir.name)),
            directory=group_dir,
            frames=frames,
            saved_at=str(index.get("saved_at", "")),
        )
    except (OSError, ValueError, KeyError):
        return None


def list_pending(data_dir: Path) -> list[PendingCapture]:
    """Alla osparkade fångster, nyaste först."""
    root = pending_root(data_dir)
    if not root.exists():
        return []
    captures = []
    for group_dir in root.iterdir():
        if group_dir.is_dir():
            capture = _load_group(group_dir)
            if capture is not None:
                captures.append(capture)
    captures.sort(key=lambda capture: capture.group_id, reverse=True)
    return captures


def pending_saved_at(data_dir: Path, group_id: str) -> str:
    """Tidpunkten då en osparad fångst skrevs, utan att dekoda bilderna."""
    index_path = pending_root(data_dir) / group_id / PENDING_INDEX
    try:
        with open(index_path, encoding="utf-8") as file:
            return str(json.load(file).get("saved_at", ""))
    except (OSError, ValueError):
        return ""


def remove_pending(data_dir: Path, group_id: str) -> None:
    """Tar bort en pending-grupp (efter sparad annotering eller radering)."""
    group_dir = pending_root(data_dir) / group_id
    if group_dir.exists():
        shutil.rmtree(group_dir, ignore_errors=True)
