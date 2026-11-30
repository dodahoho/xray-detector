"""Sortering av fångsterna i datasetvyn (TASK-56, TASK-200)."""

import time as time_module
from types import SimpleNamespace

import pytest

from tests.conftest import synthetic_frame
from xray_detector.domain.capture import StreamFrame
from xray_detector.domain.dataset import AnnotatedImage
from xray_detector.infrastructure.dataset_store import pending as pending_module
from xray_detector.infrastructure.dataset_store.pending import save_pending
from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.ui.dataset_view import DatasetView
from xray_detector.ui.settings_dialog import SORT_KEY, SORT_NEWEST, SORT_OLDEST


def _sample(fill: int = 60) -> AnnotatedImage:
    return AnnotatedImage(
        synthetic_frame(fill), [{"class_name": "kniv", "bbox": [2, 2, 8, 8]}]
    )


@pytest.fixture
def service(tmp_path) -> DatasetStore:
    return DatasetStore(tmp_path / "datasets")




def _three_captures(service) -> None:
    """Tre fångster i tidsordning: grupp 1 är äldst och grupp 3 nyast."""
    for day in (1, 2, 3):
        service.add_samples([_sample()], captured=f"2026-11-0{day}T09:00:00")


def _built(config, service, settings) -> DatasetView:
    view = DatasetView(config, service, settings)
    view.refresh()
    view.wait_for_refresh()
    return view


def _save_pending_at(tmp_path, monkeypatch, stamp: float) -> str:
    """Sparar en osparad fångst med given tid, så grupp-id:na blir åtskilda."""
    clock = SimpleNamespace(time=lambda: stamp, strftime=time_module.strftime)
    monkeypatch.setattr(pending_module, "time", clock)
    return save_pending(
        tmp_path, [StreamFrame("left", synthetic_frame(), [], "kamera-vanster")]
    )


def test_newest_capture_is_listed_first_by_default(qapp, config, service, settings):
    _three_captures(service)

    view = _built(config, service, settings)

    assert list(view._group_headers) == [3, 2, 1]


def test_oldest_first_setting_reverses_the_list(qapp, config, service, settings):
    _three_captures(service)
    settings.setValue(SORT_KEY, SORT_OLDEST)

    view = _built(config, service, settings)

    assert list(view._group_headers) == [1, 2, 3]


def test_the_sort_combo_rebuilds_the_list_and_saves_the_choice(
    qapp, config, service, settings
):
    """Sorteringen ligger i raden och bygger om listan när valet ändras (TASK-200)."""
    _three_captures(service)
    view = _built(config, service, settings)
    assert list(view._group_headers) == [3, 2, 1]

    view.sort_combo.setCurrentIndex(view.sort_combo.findData(SORT_OLDEST))

    assert settings.value(SORT_KEY) == SORT_OLDEST
    assert list(view._group_headers) == [1, 2, 3]


def test_the_sort_combo_lists_the_two_orders(qapp, config, service, settings):
    view = _built(config, service, settings)

    labels = [view.sort_combo.itemText(index) for index in range(view.sort_combo.count())]

    assert labels == ["Nyast först", "Äldst först"]
    assert view.sort_combo.currentData() == SORT_NEWEST


def test_sorting_reuses_the_loaded_dataset(qapp, config, service, settings, monkeypatch):
    """Ombyggnaden ska inte läsa om datasetet från disk (TASK-67)."""
    _three_captures(service)
    view = _built(config, service, settings)

    def fail() -> dict:
        raise AssertionError("datasetet lästes om")

    monkeypatch.setattr(service, "load_dataset", fail)

    view.sort_combo.setCurrentIndex(view.sort_combo.findData(SORT_OLDEST))

    assert list(view._group_headers) == [1, 2, 3]


def test_pending_captures_follow_the_same_order(qapp, config, tmp_path, monkeypatch, settings):
    service = DatasetStore(tmp_path / "datasets")
    older = _save_pending_at(tmp_path, monkeypatch, 1_700_000_000.0)
    newer = _save_pending_at(tmp_path, monkeypatch, 1_700_000_100.0)

    view = _built(config, service, settings)
    assert list(view._group_headers) == [newer, older]

    settings.setValue(SORT_KEY, SORT_OLDEST)
    view.refresh()
    view.wait_for_refresh()

    assert list(view._group_headers) == [older, newer]
