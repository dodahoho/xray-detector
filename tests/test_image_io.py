"""Bild-I/O med svenska tecken i sökvägen (TASK-179)."""

import numpy as np
import pytest

from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.dataset import AnnotatedImage
from xray_detector.infrastructure.dataset_store.image_io import read_image, write_image
from xray_detector.infrastructure.dataset_store.pending import (
    list_pending,
    save_pending,
)
from xray_detector.infrastructure.dataset_store.store import DatasetStore


def _frame() -> np.ndarray:
    frame = np.full((8, 8, 3), 200, dtype=np.uint8)
    frame[2:4, 2:4] = 0
    return frame


def test_a_roundtrip_under_a_swedish_path_keeps_the_pixels(tmp_path):
    path = tmp_path / "röntgen" / "å ä ö" / "bild_åäö.png"

    write_image(path, _frame())
    read = read_image(path)

    assert path.is_file()
    assert read is not None
    assert np.array_equal(read, _frame())


def test_a_missing_file_gives_none(tmp_path):
    assert read_image(tmp_path / "saknas_åäö.png") is None


def test_a_broken_file_gives_none(tmp_path):
    path = tmp_path / "trasig_åäö.png"
    path.write_bytes(b"inte en bild")

    assert read_image(path) is None


def test_a_failed_write_raises(tmp_path):
    path = tmp_path / "bild_åäö.png"
    path.mkdir()  # en katalog på filens plats går inte att skriva över

    with pytest.raises(OSError):
        write_image(path, _frame())


def test_the_store_writes_and_reads_under_a_swedish_path(tmp_path):
    store = DatasetStore(tmp_path / "röntgen_åäö")

    store.add_samples([AnnotatedImage(_frame(), [])])

    image = store.load_dataset()["images"][0]
    assert read_image(store.images_dir / image["file_name"]) is not None


def test_a_failed_image_write_raises_before_the_label_file(tmp_path, monkeypatch):
    """Metadata och label-filer får inte skrivas för en bild som saknas (TASK-179)."""
    from xray_detector.infrastructure.dataset_store import store as store_module

    store = DatasetStore(tmp_path / "röntgen_åäö")

    def broken(_path, _frame):
        raise OSError("kunde inte skriva bilden")

    monkeypatch.setattr(store_module, "write_image", broken)

    with pytest.raises(OSError):
        store.add_samples([AnnotatedImage(_frame(), [])])

    assert not list(store.labels_dir.glob("*.txt"))
    assert store.load_dataset()["images"] == []


def test_pending_roundtrips_under_a_swedish_path(tmp_path):
    data_dir = tmp_path / "röntgen_åäö"

    group_id = save_pending(
        data_dir,
        [StreamFrame(source_id="1", frame=_frame(), detections=[], source_label="kamera")],
    )
    groups = list_pending(data_dir)

    assert [group.group_id for group in groups] == [group_id]
    assert np.array_equal(groups[0].frames[0].frame, _frame())
