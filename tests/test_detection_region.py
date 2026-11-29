"""Detektion och fångst i en markerad del av bildytan (TASK-193, TASK-194)."""

import time

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent
from shiboken6 import isValid

from tests.conftest import synthetic_frame
from xray_detector.domain.capture import MIN_REGION_SIZE, Region, StreamFrame
from xray_detector.domain.detection import Detection
from xray_detector.infrastructure.detectors.base import BaseDetector
from xray_detector.infrastructure.video.camera_service import CameraService, StreamWorker
from xray_detector.infrastructure.video.source import FileSource
from xray_detector.ui.detection_view import DetectionView
from xray_detector.ui.settings_dialog import RegionSection, SettingsDialog
from xray_detector.ui.stream_panel import StreamPanel
from xray_detector.ui.video_settings import (
    clear_region,
    load_region,
    load_region_shared,
    save_region,
    save_region_shared,
)


def wait_for(qapp, predicate, timeout_ms=8000, step_ms=25):
    elapsed = 0
    while elapsed < timeout_ms:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(step_ms / 1000)
        elapsed += step_ms
    return False


def _mouse(event_type, x, y, button=Qt.MouseButton.LeftButton, old=Qt.MouseButton.NoButton):
    return QMouseEvent(
        event_type,
        QPointF(x, y),
        QPointF(x, y),
        button,
        old,
        Qt.KeyboardModifier.NoModifier,
    )


def _drag(display, x1, y1, x2, y2) -> None:
    display.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress, x1, y1))
    display.mouseMoveEvent(
        _mouse(
            QEvent.Type.MouseMove,
            (x1 + x2) / 2,
            (y1 + y2) / 2,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
    )
    display.mouseMoveEvent(
        _mouse(
            QEvent.Type.MouseMove,
            x2,
            y2,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
    )
    display.mouseReleaseEvent(_mouse(QEvent.Type.MouseButtonRelease, x2, y2))


class RecordingDetector(BaseDetector):
    """Detektor som minns vilken bildyta den fick och ger en fast ruta."""

    def __init__(self) -> None:
        super().__init__(name="recording", class_names=["kniv"])
        self.shapes: list[tuple[int, ...]] = []

    def _detect(self, frame: np.ndarray) -> list[Detection]:
        self.shapes.append(frame.shape)
        return [Detection(1, 1, 5, 5, "kniv", 0.9)]


def test_clamp_keeps_the_region_inside_the_frame():
    assert Region(10, 10, 40, 30).clamp(64, 48) == Region(10, 10, 40, 30)
    assert Region(-5, -5, 40, 30).clamp(64, 48) == Region(0, 0, 35, 25)
    assert Region(50, 40, 40, 30).clamp(64, 48) == Region(50, 40, 14, 8)


def test_clamp_drops_a_region_that_is_outside_the_frame():
    assert Region(100, 100, 20, 20).clamp(64, 48) is None
    assert Region(0, 0, MIN_REGION_SIZE - 1, 20).clamp(64, 48) is None


def test_crop_and_shift_move_detections_to_the_region():
    frame = np.arange(48 * 64 * 3, dtype=np.uint8).reshape(48, 64, 3)
    region = Region(16, 8, 32, 24)

    cropped = region.crop(frame)
    assert cropped.shape == (24, 32, 3)
    assert np.array_equal(cropped, frame[8:32, 16:48])

    in_frame = region.to_frame([Detection(1, 1, 5, 5, "kniv", 0.9)])
    assert (in_frame[0].x1, in_frame[0].y1, in_frame[0].x2, in_frame[0].y2) == (
        17,
        9,
        21,
        13,
    )
    assert in_frame[0].class_name == "kniv"

    in_region = region.to_region([Detection(20, 10, 30, 20, "kniv", 0.9)])
    assert (in_region[0].x1, in_region[0].y1, in_region[0].x2, in_region[0].y2) == (
        4,
        2,
        14,
        12,
    )


def test_worker_detects_only_in_the_region(qapp, video_file):
    worker = StreamWorker("left", FileSource(video_file))
    detector = RecordingDetector()
    worker.set_detector(detector)
    worker.set_region(Region(16, 8, 32, 24))
    received = []
    worker.frame_ready.connect(lambda frame: received.append(frame))
    worker.start()
    try:
        assert wait_for(qapp, lambda: any(frame.detections for frame in received))
    finally:
        worker.stop()

    assert detector.shapes, "detektorn fick ingen ram"
    assert all(shape == (24, 32, 3) for shape in detector.shapes)
    detection = next(frame for frame in received if frame.detections).detections[0]
    assert (detection.x1, detection.y1, detection.x2, detection.y2) == (17, 9, 21, 13)


def test_worker_without_region_detects_in_the_whole_frame(qapp, video_file):
    worker = StreamWorker("left", FileSource(video_file))
    detector = RecordingDetector()
    worker.set_detector(detector)
    received = []
    worker.frame_ready.connect(lambda frame: received.append(frame))
    worker.start()
    try:
        assert wait_for(qapp, lambda: any(frame.detections for frame in received))
    finally:
        worker.stop()

    assert detector.shapes
    assert all(shape == (48, 64, 3) for shape in detector.shapes)


def test_region_is_saved_and_restored_per_panel(qapp, settings):
    panel = StreamPanel("left", [], settings)
    panel.set_region(Region(10, 12, 30, 20))

    assert load_region(settings, "left") == Region(10, 12, 30, 20)
    assert load_region(settings, "right") is None

    restored = StreamPanel("left", [], settings)
    assert restored.region == Region(10, 12, 30, 20)

    restored.clear_region()
    assert restored.region is None
    assert load_region(settings, "left") is None


def test_region_roundtrip_in_settings(settings):
    save_region(settings, "right", Region(1, 2, 3, 4))
    assert load_region(settings, "right") == Region(1, 2, 3, 4)

    clear_region(settings, "right")
    assert load_region(settings, "right") is None


def test_drag_in_the_image_marks_the_region(qapp, settings):
    panel = StreamPanel("left", [], settings)
    panel.display.setFixedSize(256, 192)
    panel.show()
    qapp.processEvents()
    panel.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )
    qapp.processEvents()
    assert panel.display.image_rect() == QRect(0, 0, 256, 192)

    panel.start_region_selection()
    assert panel.display.is_selecting()
    # bilden är 64x48 i 256x192: skalan är 4, så rutan blir 16x12 bildpixlar
    _drag(panel.display, 64, 48, 128, 96)
    qapp.processEvents()

    assert panel.region == Region(16, 12, 16, 12)
    assert not panel.display.is_selecting()


def test_a_click_does_not_mark_a_region(qapp, settings):
    panel = StreamPanel("left", [], settings)
    panel.display.setFixedSize(256, 192)
    panel.show()
    qapp.processEvents()
    panel.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )
    qapp.processEvents()

    panel.start_region_selection()
    _drag(panel.display, 64, 48, 64, 48)

    assert panel.region is None


def test_region_overlay_dims_the_image_outside_the_region(qapp, settings):
    panel = StreamPanel("left", [], settings)
    panel.display.setFixedSize(256, 192)
    panel.show()
    qapp.processEvents()
    panel.show_frame(
        StreamFrame(
            "left", synthetic_frame(fill=200, width=64, height=48), [], "kamera"
        )
    )
    qapp.processEvents()
    panel.set_region(Region(16, 12, 16, 12))
    qapp.processEvents()

    image = panel.display.grab().toImage()
    ratio = image.devicePixelRatio()

    def color(x, y):
        return image.pixelColor(int(x * ratio), int(y * ratio))

    # ytan är 64..128 x 48..96 i widgeten: inne är bilden orörd, ute dämpad
    assert color(80, 60).getRgb()[:3] == (200, 200, 200)
    assert color(10, 10).getRgb()[0] < 200


def test_saved_region_is_clipped_to_a_smaller_frame(qapp, settings):
    save_region(settings, "left", Region(40, 30, 40, 40))
    panel = StreamPanel("left", [], settings)

    panel.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )

    assert panel.region == Region(40, 30, 24, 18)
    assert load_region(settings, "left") == Region(40, 30, 24, 18)


def test_saved_region_that_does_not_fit_is_removed(qapp, settings):
    save_region(settings, "left", Region(100, 100, 40, 40))
    panel = StreamPanel("left", [], settings)

    panel.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )

    assert panel.region is None
    assert load_region(settings, "left") is None


def test_capture_frame_crops_to_the_region(qapp, settings):
    panel = StreamPanel("left", [], settings)
    panel.set_region(Region(16, 8, 32, 24))
    frame = synthetic_frame(width=64, height=48)
    panel.latest = StreamFrame(
        "left", frame, [Detection(20, 10, 30, 20, "kniv", 0.9)], "kamera"
    )

    capture = panel.capture_frame()

    assert capture.frame.shape == (24, 32, 3)
    assert np.array_equal(capture.frame, frame[8:32, 16:48])
    assert (capture.detections[0].x1, capture.detections[0].y1) == (4, 2)
    assert capture.source_id == "left"


def test_capture_frame_without_region_keeps_the_whole_frame(qapp, settings):
    panel = StreamPanel("left", [], settings)
    frame = synthetic_frame(width=64, height=48)
    panel.latest = StreamFrame("left", frame, [], "kamera")

    capture = panel.capture_frame()

    assert capture.frame is frame


def test_detection_view_captures_only_the_region(qapp, config, settings):
    view = DetectionView(config, settings)
    view.left.set_region(Region(16, 8, 32, 24))
    view.left.latest = StreamFrame(
        "left", synthetic_frame(width=64, height=48), [], "kamera"
    )
    view.right.latest = StreamFrame(
        "right", synthetic_frame(width=64, height=48), [], "kamera"
    )
    captured = []
    view.capture_requested.connect(captured.append)

    view._on_capture()

    assert [frame.frame.shape for frame in captured[0]] == [(24, 32, 3), (48, 64, 3)]


def test_region_change_reaches_the_worker(qapp, config, settings):
    view = DetectionView(config, settings)
    calls = []
    view.camera_service.set_region = lambda source_id, region: calls.append(
        (source_id, region)
    )

    view.left.set_region(Region(4, 4, 20, 20))

    assert calls == [("left", Region(4, 4, 20, 20))]


def test_new_stream_inherits_the_region(qapp, tmp_path):
    service = CameraService()
    service.set_region("left", Region(4, 4, 20, 20))

    worker = service.set_source("left", FileSource(tmp_path / "saknas.mp4"))
    try:
        assert worker.region == Region(4, 4, 20, 20)
    finally:
        service.stop_all()


def test_new_stream_gets_the_panel_region(qapp, config, settings, monkeypatch, tmp_path):
    view = DetectionView(config, settings)
    view.left.set_region(Region(4, 4, 20, 20))
    calls = []
    monkeypatch.setattr(
        view.camera_service,
        "set_region",
        lambda source_id, region: calls.append((source_id, region)),
    )
    worker = StreamWorker("left", FileSource(tmp_path / "saknas.mp4"))
    monkeypatch.setattr(view.camera_service, "set_source", lambda *args: worker)

    view._on_source_requested("left", "file", tmp_path / "saknas.mp4")

    assert calls == [("left", Region(4, 4, 20, 20))]


def _section(qapp, regions=None, frame_sizes=None, shared=False):
    calls = {"region": [], "shared": [], "pick": []}
    section = RegionSection(
        regions or {"left": None, "right": None},
        frame_sizes or {"left": (64, 48), "right": (64, 48)},
        shared,
        lambda source_id, region: calls["region"].append((source_id, region)),
        lambda shared: calls["shared"].append(shared),
        lambda source_id: calls["pick"].append(source_id) or True,
    )
    return section, calls


def _region_values(section, source_id):
    fields = section.fields[source_id]
    return tuple(fields[name].value() for name in ("x", "y", "width", "height"))


def test_region_section_shows_the_whole_frame_when_no_region_is_set(qapp):
    section, _calls = _section(qapp)

    assert _region_values(section, "left") == (0, 0, 64, 48)
    assert section.pick_buttons["left"].isEnabled()
    assert not section.clear_buttons["left"].isEnabled()


def test_region_section_shows_the_saved_region(qapp):
    section, _calls = _section(
        qapp, regions={"left": Region(4, 6, 20, 10), "right": Region(1, 2, 3, 4)}
    )

    assert _region_values(section, "left") == (4, 6, 20, 10)
    assert _region_values(section, "right") == (1, 2, 3, 4)
    assert section.clear_buttons["right"].isEnabled()


def test_region_field_change_applies_the_region(qapp):
    section, calls = _section(qapp)

    section.fields["left"]["x"].setValue(8)
    section.fields["left"]["y"].setValue(6)
    section.fields["left"]["width"].setValue(20)
    section.fields["left"]["height"].setValue(10)

    assert calls["region"][-1] == ("left", Region(8, 6, 20, 10))


def test_region_fields_are_clipped_to_the_frame(qapp):
    section, calls = _section(qapp)

    section.fields["left"]["x"].setValue(60)
    section.fields["left"]["width"].setValue(64)

    assert calls["region"][-1] == ("left", Region(60, 0, 4, 48))
    assert section.fields["left"]["width"].value() == 4


def test_region_section_shared_uses_one_row(qapp):
    section, _calls = _section(
        qapp,
        regions={"left": Region(4, 6, 20, 10), "right": Region(1, 2, 3, 4)},
        shared=True,
    )

    assert section.groups["left"].isVisibleTo(section)
    assert not section.groups["right"].isVisibleTo(section)
    assert section.titles["left"].text() == "<b>Båda bilderna</b>"
    assert _region_values(section, "left") == (4, 6, 20, 10)


def test_shared_checkbox_is_reported(qapp):
    section, calls = _section(qapp)

    section.shared_box.setChecked(True)

    assert calls["shared"] == [True]
    assert not section.groups["right"].isVisibleTo(section)


def test_region_section_reports_the_pick(qapp):
    section, calls = _section(qapp)
    section.pick_buttons["left"].click()

    assert calls["pick"] == ["left"]


def test_region_section_clear_button_removes_the_region(qapp):
    section, calls = _section(
        qapp, regions={"left": Region(4, 6, 20, 10), "right": None}
    )

    section.clear_buttons["left"].click()

    assert calls["region"] == [("left", None)]
    assert _region_values(section, "left") == (0, 0, 64, 48)
    assert not section.clear_buttons["left"].isEnabled()


def test_pick_region_opens_the_dialog_again_when_drawn(qapp, config, settings, monkeypatch):
    view = DetectionView(config, settings)
    view.left.display.setFixedSize(256, 192)
    view.left.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )
    qapp.processEvents()
    reopened = []
    monkeypatch.setattr(view.settings_button, "click", lambda: reopened.append(True))
    messages = []
    view.error_occurred.connect(messages.append)

    assert view._pick_region("left")
    assert view.left.is_selecting_region()
    assert messages == ["Dra i bilden för att markera detektionsytan"]

    _drag(view.left.display, 64, 48, 128, 96)
    qapp.processEvents()

    assert view.left.region == Region(16, 12, 16, 12)
    assert not view.left.is_selecting_region()
    assert view._pending_pick is None
    assert reopened == [True]


def test_shared_region_applies_to_both_panels(qapp, config, settings):
    view = DetectionView(config, settings)

    view._set_region_shared(True)
    view.left.set_region(Region(4, 4, 20, 20))

    assert view.right.region == Region(4, 4, 20, 20)
    assert load_region(settings, "right") == Region(4, 4, 20, 20)
    assert load_region_shared(settings) is True


def test_unshared_regions_stay_separate(qapp, config, settings):
    view = DetectionView(config, settings)

    view._set_region_shared(False)
    view.left.set_region(Region(4, 4, 20, 20))
    view.right.set_region(Region(1, 1, 10, 10))

    assert view.left.region == Region(4, 4, 20, 20)
    assert view.right.region == Region(1, 1, 10, 10)
    assert load_region_shared(settings) is False


def test_shared_region_roundtrip(settings):
    assert load_region_shared(settings) is False
    save_region_shared(settings, True)
    assert load_region_shared(settings) is True


def test_region_section_without_a_frame_disables_the_fields(qapp):
    section, _calls = _section(qapp, frame_sizes={"left": None, "right": None})

    assert not section.fields["left"]["x"].isEnabled()
    assert not section.pick_buttons["left"].isEnabled()
    assert section.hints["left"].text() == "Ingen bildkälla vald"


def test_pick_button_closes_the_dialog(qapp):
    calls = []
    section = RegionSection(
        {"left": None, "right": None},
        {"left": (64, 48), "right": None},
        False,
        lambda source_id, region: None,
        lambda shared: None,
        lambda source_id: calls.append(source_id) or True,
    )
    dialog = SettingsDialog("Test", [section])
    dialog.show()
    qapp.processEvents()

    section.pick_buttons["left"].click()
    qapp.processEvents()

    assert calls == ["left"]
    # WA_DeleteOnClose river dialogen när den stängs
    assert not isValid(dialog)


def test_opening_settings_cancels_a_pending_pick(qapp, config, settings):
    view = DetectionView(config, settings)
    view.left.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )

    assert view._pick_region("left")
    assert view.left.is_selecting_region()

    view._cancel_region_pick()

    assert not view.left.is_selecting_region()
    assert view._pending_pick is None
