"""Datumsektioner och kort som radbryts i datasetvyn (TASK-42)."""

import json

import numpy as np
import pytest
from PySide6.QtCore import QRect, QSize
from PySide6.QtWidgets import QWidget

from tests.conftest import synthetic_frame
from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.dataset import AnnotatedImage
from xray_detector.infrastructure.dataset_store.pending import save_pending
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.ui.capture_card import Thumbnail
from xray_detector.ui.dataset_view import UNKNOWN_DATE, DatasetView
from xray_detector.ui.flow_layout import FlowLayout
from xray_detector.ui.settings_dialog import SORT_KEY, SORT_OLDEST


def _sample(fill: int = 60) -> AnnotatedImage:
    return AnnotatedImage(
        synthetic_frame(fill), [{"class_name": "kniv", "bbox": [2, 2, 8, 8]}]
    )


@pytest.fixture
def service(tmp_path) -> DatasetStore:
    return DatasetStore(tmp_path / "datasets")




def _built(config, service, settings) -> DatasetView:
    view = DatasetView(config, service, settings)
    view.refresh()
    view.wait_for_refresh()
    return view


def _cards(view, title: str) -> list:
    flow = view._section_cards[title].layout()
    return [flow.itemAt(index).widget() for index in range(flow.count())]


def _images_per_row(view, title: str, width: int) -> int:
    """Lägger korten på given bredd och räknar bilderna på den fullaste raden."""
    flow = view._section_cards[title].layout()
    flow.setGeometry(QRect(0, 0, width, flow.heightForWidth(width)))
    rows: dict[int, int] = {}
    for index in range(flow.count()):
        card = flow.itemAt(index).widget()
        rows[card.y()] = rows.get(card.y(), 0) + 1
    return max(rows.values()) * 2  # varje kort har fångstens två bilder


def _card_geometry(view, title: str, width: int = 1920) -> list[tuple[QRect, QSize]]:
    """Kortens läge och storlek när sektionen lagts ut på given bredd."""
    flow = view._section_cards[title].layout()
    flow.setGeometry(QRect(0, 0, width, flow.heightForWidth(width)))
    return [(card.geometry(), card.sizeHint()) for card in _cards(view, title)]


def test_captures_are_grouped_by_capture_date(qapp, config, service, settings):
    service.add_samples([_sample()], captured="2026-11-10T09:00:00")
    service.add_samples([_sample()], captured="2026-11-10T15:00:00")
    service.add_samples([_sample()], captured="2026-11-09T09:00:00")

    view = _built(config, service, settings)

    assert list(view._section_headings) == ["2026-11-10", "2026-11-09"]
    assert len(_cards(view, "2026-11-10")) == 2
    assert len(_cards(view, "2026-11-09")) == 1


def test_each_capture_is_one_card_with_its_pair(qapp, config, service, settings):
    service.add_samples([_sample(60), _sample(120)], captured="2026-11-10T09:56:38")

    view = _built(config, service, settings)

    cards = _cards(view, "2026-11-10")
    assert len(cards) == 1
    assert len(cards[0].findChildren(Thumbnail)) == 2
    header, _frame = view._group_headers[1]
    assert header.text().startswith("09:56:38")


def test_cards_wrap_and_fit_at_least_four_images_per_row(qapp, config, service, settings):
    for hour in range(4):
        service.add_samples(
            [_sample(60), _sample(120)], captured=f"2026-11-10T0{hour}:00:00"
        )

    view = _built(config, service, settings)

    assert _images_per_row(view, "2026-11-10", 1920) >= 4


def test_wide_images_still_fit_four_per_row(qapp, config, service, settings):
    """16:9-bilder ger bredare kort; fyra bilder ska rymmas även då."""
    wide = np.full((180, 320, 3), 60, np.uint8)
    for hour in range(4):
        service.add_samples(
            [
                AnnotatedImage(wide, [{"class_name": "kniv", "bbox": [2, 2, 8, 8]}]),
                AnnotatedImage(wide, [{"class_name": "kniv", "bbox": [2, 2, 8, 8]}]),
            ],
            captured=f"2026-11-10T0{hour}:00:00",
        )

    view = _built(config, service, settings)

    assert _images_per_row(view, "2026-11-10", 1920) >= 4


def test_pending_captures_get_their_own_section(qapp, config, tmp_path, settings):
    service = DatasetStore(tmp_path / "datasets")
    service.add_samples([_sample()], captured="2026-11-10T09:00:00")
    save_pending(tmp_path, [StreamFrame("left", synthetic_frame(), [], "kamera-vanster")])

    view = _built(config, service, settings)

    assert next(iter(view._section_headings)) == "Osparade fångster"
    assert "2026-11-10" in view._section_headings
    assert len(_cards(view, "Osparade fångster")) == 1
    assert len(_cards(view, "2026-11-10")) == 1


def test_date_sections_follow_the_sort_order(qapp, config, service, settings):
    service.add_samples([_sample()], captured="2026-11-09T09:00:00")
    service.add_samples([_sample()], captured="2026-11-10T09:00:00")

    view = _built(config, service, settings)
    assert list(view._section_headings) == ["2026-11-10", "2026-11-09"]

    settings.setValue(SORT_KEY, SORT_OLDEST)
    view.refresh()
    view.wait_for_refresh()

    assert list(view._section_headings) == ["2026-11-09", "2026-11-10"]


def test_captures_without_a_date_are_listed_last(
    qapp, config, service, settings, monkeypatch
):
    service.add_samples([_sample()], captured="2026-11-10T09:00:00")
    service.add_samples([_sample()])
    path = service.root / "dataset.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    for image in metadata["images"]:
        if image["group"] == 2:
            image.pop("captured", None)
    path.write_text(json.dumps(metadata), encoding="utf-8")
    monkeypatch.setattr("xray_detector.ui.dataset_view._mtime_timestamp", lambda path: "")

    view = _built(config, service, settings)

    assert list(view._section_headings) == ["2026-11-10", UNKNOWN_DATE]


def test_flow_layout_wraps_when_the_row_is_full(qapp):
    container = QWidget()
    flow = FlowLayout(container, spacing=10)
    boxes = []
    for _ in range(5):
        box = QWidget()
        box.setFixedSize(100, 40)
        flow.addWidget(box)
        boxes.append(box)

    width = 330
    flow.setGeometry(QRect(0, 0, width, flow.heightForWidth(width)))

    assert [box.x() for box in boxes] == [0, 110, 220, 0, 110]
    assert [box.y() for box in boxes] == [0, 0, 0, 50, 50]
    assert flow.heightForWidth(width) == 90


def test_selection_keeps_the_card_size_and_position(qapp, config, service, settings):
    """Markering får inte ändra kortets storlek eller flytta korten intill (TASK-63)."""
    for hour in range(4):
        service.add_samples(
            [_sample(60), _sample(120)], captured=f"2026-11-10T0{hour}:00:00"
        )

    view = _built(config, service, settings)
    before = _card_geometry(view, "2026-11-10")

    view._on_thumb_clicked(view._thumbs[0])

    assert _card_geometry(view, "2026-11-10") == before


def test_selection_keeps_the_pending_card_size(qapp, config, tmp_path, settings):
    """Osparade fångster behåller också kortets storlek vid markering (TASK-63)."""
    service = DatasetStore(tmp_path / "datasets")
    save_pending(tmp_path, [
        StreamFrame("left", synthetic_frame(), [], "kamera-vanster"),
        StreamFrame("right", synthetic_frame(), [], "kamera-hoger"),
    ])

    view = _built(config, service, settings)
    before = _card_geometry(view, "Osparade fångster")

    view._on_thumb_clicked(view._thumbs[0])

    assert _card_geometry(view, "Osparade fångster") == before


# --- Saknade bilder och samtidiga jobb (TASK-184) ---


def test_a_missing_image_file_does_not_crash_the_list(qapp, config, service, settings):
    """En bildfil som saknas ska ge en tom tumnagel, inte ett KeyError (TASK-184)."""
    service.add_samples([_sample()])
    (service.images_dir / "img_000001.png").unlink()

    view = _built(config, service, settings)

    assert view._thumbs, "kortet försvann när bilden saknades"


def test_mutating_actions_are_blocked_while_a_job_runs(qapp, config, service, settings):
    """Radering och klassrensning väntar tills exporten/importen är klar (TASK-184)."""

    service.add_samples([_sample()])
    view = _built(config, service, settings)
    messages: list[str] = []
    view.status_changed.connect(messages.append)
    view._jobs.start("export", lambda: None, lambda _out: None, lambda _msg: None, lambda: None)

    view._on_delete()
    view._on_remove_unused_classes()
    view._on_reset_synthetic()

    assert messages == ["Ett bakgrundsjobb kör; vänta tills det är klart"] * 3
    assert len(service.load_dataset()["images"]) == 1


def test_the_job_runner_allows_only_one_job_at_a_time(qapp):
    """Export, import och variationer får aldrig köra samtidigt (TASK-188)."""
    import threading

    from xray_detector.ui.dataset_jobs import JobRunner

    runner = JobRunner()
    release = threading.Event()
    done: list = []

    assert runner.start(
        "första", lambda: release.wait(5), done.append, lambda _m: None, lambda: None
    )
    assert runner.is_busy()
    assert runner.name() == "första"
    assert not runner.start(
        "andra", lambda: None, done.append, lambda _m: None, lambda: None
    )

    release.set()
    runner.wait()
    qapp.processEvents()

    assert not runner.is_busy()
    assert runner.name() == ""
