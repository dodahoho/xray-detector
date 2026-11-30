"""Annoteringsvyns översta rad: åtgärderna först och klassvalet till höger (TASK-205).

Raden hade förut klassvalet till vänster och Spara till dataset med Avbryt till
höger. Nu står vyens åtgärder först, och klassvalet ligger till höger i en egen
grupp med luft till Inställningar.
"""

import pytest
from PySide6.QtWidgets import QLabel

from xray_detector.infrastructure.dataset_store.store import DatasetStore
from xray_detector.ui.annotation_view import CLASS_GROUP_GAP, AnnotationView

# vyn bygger canvasar och tar därför sekunder (TASK-154)
pytestmark = pytest.mark.slow


@pytest.fixture
def view(qapp, config, settings):
    view = AnnotationView(config, DatasetStore(config.dataset_dir), settings)
    yield view
    view.wait_for_save()
    view.close()


def _row(view):
    """Vyns översta rad, där åtgärderna och klassvalet ligger."""
    return view.layout().itemAt(0).layout()


def _row_items(view) -> list:
    row = _row(view)
    return [row.itemAt(index) for index in range(row.count())]


def _spacer_width(item) -> int:
    """Bredden på ett mellanrum; 0 för en stretch, som bara tar överbliven yta."""
    spacer = item.spacerItem()
    return 0 if spacer is None else spacer.sizeHint().width()


def _stretch_index(items: list) -> int:
    return next(
        index
        for index, item in enumerate(items)
        if item.spacerItem() is not None and _spacer_width(item) == 0
    )


def test_the_row_starts_with_save_and_cancel(view):
    """Spara till dataset och Avbryt står först i raden (TASK-205)."""
    row = _row(view)

    assert row.itemAt(0).widget() is view.save_button
    assert row.itemAt(1).widget() is view.cancel_button


def test_the_class_group_follows_the_stretch(view):
    """Klassvalet ligger till höger om en stretch (TASK-205)."""
    items = _row_items(view)
    start = _stretch_index(items) + 1

    assert items[start].widget().text() == "Klass:"
    assert isinstance(items[start].widget(), QLabel)
    assert [item.widget() for item in items[start + 1 : start + 4]] == [
        view.class_combo,
        view.add_class_button,
        view.remove_class_button,
    ]


def test_the_class_group_has_its_own_gap_to_the_settings(view):
    """Klassgruppen skiljs från Inställningar med lite luft (TASK-205)."""
    items = _row_items(view)
    settings_index = next(
        index
        for index, item in enumerate(items)
        if item.widget() is view.settings_button
    )

    assert items[settings_index - 1].widget() is None
    assert _spacer_width(items[settings_index - 1]) == CLASS_GROUP_GAP
    assert items[settings_index - 2].widget() is view.remove_class_button
    # temaknappen hör till inställningarna och står kvar sist
    assert items[settings_index + 1].widget() is view.theme_toggle


def test_the_shown_row_keeps_the_actions_left_and_the_class_group_right(qapp, view):
    """Mätt i den renderade raden: åtgärderna till vänster, klassvalet till höger."""
    view.resize(1200, 320)
    view.show()
    qapp.processEvents()
    items = _row_items(view)

    # den fria ytan hamnar mellan åtgärderna och klassvalet
    assert items[_stretch_index(items)].geometry().width() > 0
    assert view.save_button.x() < view.class_combo.x()
    assert view.cancel_button.x() < view.class_combo.x()
    assert view.settings_button.x() > view.remove_class_button.x()
    # luften till inställningarna är större än mellanrummet mellan + och −
    button_gap = view.remove_class_button.x() - (
        view.add_class_button.x() + view.add_class_button.width()
    )
    settings_gap = view.settings_button.x() - (
        view.remove_class_button.x() + view.remove_class_button.width()
    )
    assert settings_gap > button_gap
