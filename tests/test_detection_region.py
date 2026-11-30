"""Detektion och fångst i en markerad del av bildytan (TASK-193, TASK-194, TASK-195)."""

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


def _hover(display, x, y) -> None:
    display.mouseMoveEvent(
        _mouse(QEvent.Type.MouseMove, x, y, button=Qt.MouseButton.NoButton)
    )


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

    panel.start_region_marking()
    assert panel.display.is_marking()
    # bilden är 64x48 i 256x192: skalan är 4, så rutan blir 16x12 bildpixlar
    _drag(panel.display, 64, 48, 128, 96)
    qapp.processEvents()

    assert panel.region == Region(16, 12, 16, 12)
    # markeringen ligger kvar, så ytan kan justeras innan den sparas (TASK-197)
    assert panel.display.is_marking()


def test_a_click_does_not_mark_a_region(qapp, settings):
    panel = StreamPanel("left", [], settings)
    panel.display.setFixedSize(256, 192)
    panel.show()
    qapp.processEvents()
    panel.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )
    qapp.processEvents()

    panel.start_region_marking()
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


def _panel_with_region(qapp, settings, region, fill=120, marking=True):
    """En panel som visar en 64x48-bild i 256x192, med ytan redan satt."""
    panel = StreamPanel("left", [], settings)
    panel.display.setFixedSize(256, 192)
    panel.show()
    qapp.processEvents()
    frame = synthetic_frame(fill=fill, width=64, height=48)
    panel.show_frame(StreamFrame("left", frame, [], "kamera"))
    qapp.processEvents()
    panel.set_region(region)
    qapp.processEvents()
    if marking:
        panel.start_region_marking()
        qapp.processEvents()
    return panel


def test_drag_inside_the_region_moves_it(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))

    # bilden är 64x48 i 256x192, så skalan är 4: draget blir 8x6 bildpixlar
    _drag(panel.display, 96, 72, 128, 96)
    qapp.processEvents()

    assert panel.region == Region(24, 18, 16, 12)
    assert load_region(settings, "left") == Region(24, 18, 16, 12)


def test_drag_on_an_edge_handle_resizes_the_region(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))

    # ytans högra kant ligger på 127 i widgeten; 160 blir bildpixel 40
    _drag(panel.display, 127, 71, 160, 71)

    assert panel.region == Region(16, 12, 24, 12)


def test_drag_on_a_corner_handle_resizes_both_sides(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))

    _drag(panel.display, 127, 95, 160, 128)

    assert panel.region == Region(16, 12, 24, 20)


def test_top_left_handle_keeps_the_opposite_corner(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))

    _drag(panel.display, 64, 48, 100, 60)

    assert panel.region == Region(25, 15, 7, 9)


def test_a_handle_drag_cannot_make_the_region_too_small(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))

    _drag(panel.display, 127, 95, 0, 0)

    assert panel.region == Region(16, 12, MIN_REGION_SIZE, MIN_REGION_SIZE)


def test_the_region_stays_inside_the_image(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))

    _drag(panel.display, 96, 72, 2000, 2000)
    assert panel.region == Region(48, 36, 16, 12)

    _drag(panel.display, 208, 156, 0, 0)
    assert panel.region == Region(0, 0, 16, 12)


def test_a_region_covering_the_whole_image_stays(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(0, 0, 64, 48))
    changes = []
    panel.region_changed.connect(lambda source_id, region: changes.append(region))

    _drag(panel.display, 128, 96, 150, 110)

    assert panel.region == Region(0, 0, 64, 48)
    assert changes == []


def test_a_press_without_a_drag_saves_nothing(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))
    changes = []
    panel.region_changed.connect(lambda source_id, region: changes.append(region))

    panel.display.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress, 96, 72))
    panel.display.mouseReleaseEvent(_mouse(QEvent.Type.MouseButtonRelease, 96, 72))
    qapp.processEvents()

    assert changes == []
    assert panel.region == Region(16, 12, 16, 12)


def test_the_region_follows_the_pointer_during_the_drag(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12), fill=200)
    display = panel.display

    def color(x, y):
        image = display.grab().toImage()
        ratio = image.devicePixelRatio()
        return image.pixelColor(int(x * ratio), int(y * ratio)).getRgb()[:3]

    # före draget är 70,55 inne i ytan och alltså orörd
    assert color(70, 55)[0] == 200
    display.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress, 96, 72))
    display.mouseMoveEvent(
        _mouse(
            QEvent.Type.MouseMove,
            128,
            96,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
    )

    # förhandsvisningen ligger 8x6 bildpixlar längre ned och åt höger
    assert color(70, 55)[0] < 200
    assert color(110, 80)[0] == 200

    display.mouseReleaseEvent(_mouse(QEvent.Type.MouseButtonRelease, 128, 96))
    assert panel.region == Region(24, 18, 16, 12)


def test_the_pointer_shows_what_a_drag_does(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))
    display = panel.display

    _hover(display, 96, 72)
    assert display.cursor().shape() == Qt.CursorShape.SizeAllCursor
    _hover(display, 127, 95)
    assert display.cursor().shape() == Qt.CursorShape.SizeFDiagCursor
    _hover(display, 64, 48)
    assert display.cursor().shape() == Qt.CursorShape.SizeFDiagCursor
    _hover(display, 127, 71)
    assert display.cursor().shape() == Qt.CursorShape.SizeHorCursor
    _hover(display, 95, 95)
    assert display.cursor().shape() == Qt.CursorShape.SizeVerCursor
    # utanför bilden finns inget att rita eller greppa
    _hover(display, -10, -10)
    assert display.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_the_pointer_does_nothing_in_the_normal_view(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12), marking=False)

    _hover(panel.display, 96, 72)
    assert panel.display.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_the_pointer_offers_a_new_rectangle_in_marking_mode(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))

    # utanför ytan ritar ett drag en ny rektangel
    _hover(panel.display, 10, 10)
    assert panel.display.cursor().shape() == Qt.CursorShape.CrossCursor


def test_a_drag_outside_the_region_draws_a_new_one(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(40, 30, 16, 12))

    # 10,10 ligger utanför ytan (som börjar på 160,120) och ett drag där
    # ritar en ny rektangel i stället för att flytta den gamla
    _drag(panel.display, 10, 10, 60, 40)
    qapp.processEvents()

    assert panel.region == Region(2, 2, 13, 8)
    assert panel.display.is_marking()


def test_the_region_draws_handles_in_the_corners_and_edges(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))
    image = panel.display.grab().toImage()
    ratio = image.devicePixelRatio()

    def color(x, y):
        return image.pixelColor(int(x * ratio), int(y * ratio)).getRgb()[:3]

    handle = (77, 163, 255)  # SELECTED_BORDER
    assert color(64, 48) == handle
    assert color(95, 48) == handle
    assert color(127, 95) == handle
    # mitten av ytan är bild, inte handtag
    assert color(95, 71) != handle


def test_the_handles_are_only_drawn_in_marking_mode(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12), marking=False)
    handle = (77, 163, 255)  # SELECTED_BORDER

    def color():
        image = panel.display.grab().toImage()
        ratio = image.devicePixelRatio()
        # inne i handtaget på överkanten, ovanför ramen och innanför ramen
        return image.pixelColor(int(95 * ratio), int(45 * ratio)).getRgb()[:3]

    # den vanliga detektionsvyn visar bara en fast ram
    assert color() != handle
    panel.start_region_marking()
    assert color() == handle
    panel.stop_region_marking()
    assert color() != handle


def test_a_small_region_can_be_moved(qapp, settings):
    # minsta ytan är 4x4 bildpixlar, alltså 16x16 px i widgeten: handtagen
    # får inte täcka mitten, för då går ytan inte att flytta (TASK-195)
    panel = _panel_with_region(qapp, settings, Region(16, 12, MIN_REGION_SIZE, MIN_REGION_SIZE))

    _drag(panel.display, 72, 56, 88, 72)

    assert panel.region == Region(20, 16, MIN_REGION_SIZE, MIN_REGION_SIZE)


def test_a_region_smaller_than_a_screen_pixel_is_still_drawn(qapp, settings):
    panel = StreamPanel("left", [], settings)
    panel.display.setFixedSize(8, 6)
    panel.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )
    qapp.processEvents()
    panel.set_region(Region(16, 16, MIN_REGION_SIZE, MIN_REGION_SIZE))

    # 4 bildpixlar i skala 1/8 blir en halv pixel: ramen ritas ändå en pixel
    assert panel.display._display_rect(panel.region) == QRect(2, 2, 1, 1)


def test_a_panel_without_a_picture_cannot_adjust_the_region(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12))
    assert panel.save_marking_button.isVisibleTo(panel)

    panel.show_paused()
    qapp.processEvents()
    # utan bild tar markeringen slut, så ingen yta kan greppas
    assert not panel.is_marking_region()
    assert not panel.save_marking_button.isVisibleTo(panel)
    _drag(panel.display, 4, 4, 128, 96)

    assert panel.region == Region(16, 12, 16, 12)


def test_the_normal_view_does_not_change_the_region(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12), marking=False)
    changes = []
    panel.region_changed.connect(lambda source_id, region: changes.append(region))

    # utan markeringsläge ritar ett drag varken ny yta eller flyttar den gamla
    _drag(panel.display, 96, 72, 128, 96)
    _drag(panel.display, 10, 10, 60, 40)
    qapp.processEvents()

    assert panel.region == Region(16, 12, 16, 12)
    assert changes == []


def test_the_save_button_is_only_shown_in_marking_mode(qapp, settings):
    panel = _panel_with_region(qapp, settings, Region(16, 12, 16, 12), marking=False)

    assert not panel.save_marking_button.isVisibleTo(panel)
    assert panel.save_marking_button.text() == "Spara markering"

    panel.start_region_marking()
    assert panel.save_marking_button.isVisibleTo(panel)

    panel.stop_region_marking()
    assert not panel.save_marking_button.isVisibleTo(panel)


def test_shared_marking_is_copied_to_the_other_source(qapp, config, settings):
    view = _view_with_two_panels(qapp, config, settings)
    view._set_region_shared(True)
    view.left.set_region(Region(16, 12, 16, 12))
    view.left.start_region_marking()

    _drag(view.left.display, 96, 72, 128, 96)
    qapp.processEvents()

    assert view.left.region == Region(24, 18, 16, 12)
    assert view.right.region == Region(24, 18, 16, 12)


def test_unshared_marking_changes_only_that_source(qapp, config, settings):
    view = _view_with_two_panels(qapp, config, settings)
    view._set_region_shared(False)
    view.left.set_region(Region(16, 12, 16, 12))
    view.right.set_region(Region(1, 1, 10, 10))
    view.left.start_region_marking()

    _drag(view.left.display, 96, 72, 128, 96)
    qapp.processEvents()

    assert view.left.region == Region(24, 18, 16, 12)
    assert view.right.region == Region(1, 1, 10, 10)


def _view_with_two_panels(qapp, config, settings):
    """Detektionsvy med en 64x48-bild i båda panelerna, i 256x192."""
    view = DetectionView(config, settings)
    for panel in (view.left, view.right):
        panel.display.setFixedSize(256, 192)
        panel.show_frame(
            StreamFrame(panel.source_id, synthetic_frame(width=64, height=48), [], "kamera")
        )
    qapp.processEvents()
    return view


def test_a_moved_region_is_saved_and_reaches_both_panels(qapp, config, settings):
    view = DetectionView(config, settings)
    view._set_region_shared(True)
    view.left.display.setFixedSize(256, 192)
    view.left.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )
    qapp.processEvents()
    view.left.set_region(Region(16, 12, 16, 12))
    qapp.processEvents()
    view.left.start_region_marking()
    calls = []
    view.camera_service.set_region = lambda source_id, region: calls.append(
        (source_id, region)
    )

    _drag(view.left.display, 96, 72, 128, 96)
    qapp.processEvents()

    assert view.left.region == Region(24, 18, 16, 12)
    assert view.right.region == Region(24, 18, 16, 12)
    assert load_region(settings, "left") == Region(24, 18, 16, 12)
    assert load_region(settings, "right") == Region(24, 18, 16, 12)
    # den delade ytan slår igenom i båda strömmarna, den egna först
    assert calls == [
        ("left", Region(24, 18, 16, 12)),
        ("right", Region(24, 18, 16, 12)),
    ]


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


def test_region_section_uses_the_video_source_wording(qapp):
    section, _calls = _section(qapp)

    assert section.pick_buttons["left"].text() == "Markera i videokälla"
    assert section.shared_box.text() == "Samma yta för båda videokällorna"
    assert section.titles["left"].text() == "<b>Vänster</b>"
    assert section.titles["right"].text() == "<b>Höger</b>"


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
    assert section.titles["left"].text() == "<b>Båda källorna</b>"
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


def test_save_marking_returns_to_the_settings_dialog(qapp, config, settings, monkeypatch):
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
    assert view.left.is_marking_region()
    assert messages == [
        "Markera detektionsytan i videokällan och tryck Spara markering när du är klar"
    ]

    _drag(view.left.display, 64, 48, 128, 96)
    qapp.processEvents()

    # ytan sparas på en gång men läget ligger kvar tills markeringen sparas
    assert view.left.region == Region(16, 12, 16, 12)
    assert view.left.is_marking_region()
    assert reopened == []

    view.left.save_marking_button.click()
    qapp.processEvents()

    assert not view.left.is_marking_region()
    assert reopened == [True]


def test_marking_a_hidden_video_source_shows_both_again(qapp, config, settings):
    view = _view_with_two_panels(qapp, config, settings)
    view.show()
    qapp.processEvents()
    view.panels.maximize(0)
    qapp.processEvents()
    assert not view.right.isVisible()

    assert view._pick_region("right")
    qapp.processEvents()

    # Spara markering sitter i panelens rad, så båda källorna måste synas
    assert view.panels.maximized() is None
    assert view.right.isVisible()
    assert view.right.is_marking_region()
    assert view.right.save_marking_button.isVisible()
    view.close()


def test_marking_a_maximized_video_source_keeps_it_maximized(qapp, config, settings):
    view = _view_with_two_panels(qapp, config, settings)
    view.show()
    qapp.processEvents()
    view.panels.maximize(0)
    qapp.processEvents()

    assert view._pick_region("left")
    qapp.processEvents()

    # källan syns redan, så layouten ska vara kvar som den var
    assert view.panels.maximized() == 0
    assert view.left.save_marking_button.isVisible()
    view.close()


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
    assert section.hints["left"].text() == "Ingen videokälla vald"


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


def test_opening_the_settings_leaves_the_marking_mode(qapp, config, settings):
    view = DetectionView(config, settings)
    view.left.show_frame(
        StreamFrame("left", synthetic_frame(width=64, height=48), [], "kamera")
    )

    assert view._pick_region("left")
    assert view.left.is_marking_region()

    view._stop_marking()

    assert not view.left.is_marking_region()
    assert not view.left.save_marking_button.isVisibleTo(view.left)
