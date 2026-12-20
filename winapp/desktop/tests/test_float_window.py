"""Desktop float: geometry and window moves (fake Win32, no real window)."""

from __future__ import annotations

import time

from amadeus_desktop.float_window import FloatWindow, bounds, keep_inside, resize_rect, shape_polygon

PHONE = {"x": 100, "y": 200, "w": 50, "h": 80, "r": [0, 0, 10, 10]}


class _FakeApi:
    def __init__(self) -> None:
        self.pos = (-8, -8)
        self.size = (1600, 900)
        self.framed = True
        self.region: list | None = None
        self.topmost = False
        self.mouse = (0, 0)
        self.down = True
        self.mica = 2

    def window_rect(self, _h):
        return (*self.pos, self.pos[0] + self.size[0], self.pos[1] + self.size[1])

    def client_origin(self, _h):
        return (self.pos[0] + 8, self.pos[1] + 30) if self.framed else self.pos

    def client_size(self, _h):
        return (self.size[0] - 16, self.size[1] - 38) if self.framed else self.size

    def set_rect(self, _h, rect, _flags=0):
        self.pos, self.size = rect[:2], (rect[2] - rect[0], rect[3] - rect[1])

    def remove_frame(self, h, rect):
        self.framed = False
        self.set_rect(h, rect)
        return "frame"

    def restore_frame(self, h, saved, rect):
        assert saved == "frame"
        self.framed = True
        self.set_rect(h, rect)

    def unminimize(self, _h):
        pass

    def cover(self, _rect):
        self.covered = True
        return lambda: setattr(self, "covered", False)

    def move(self, _h, x, y):
        self.pos = (x, y)

    def set_topmost(self, _h, on):
        self.topmost = on

    def set_region(self, _h, polygons):
        self.region = polygons

    def backdrop(self, _h):
        return self.mica

    def set_backdrop(self, _h, kind):
        self.mica = kind

    def is_shown(self, _h):
        return True

    def cursor(self):
        return self.mouse

    def button_down(self):
        return self.down

    def work_area(self, _box):
        return 0, 0, 1600, 900


def _wait(cond) -> bool:
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.005)
    return False


def test_shape_polygon_scales_and_rounds() -> None:
    poly = shape_polygon(PHONE, 2.0)
    assert bounds([poly]) == (200, 400, 300, 560)
    assert (200, 400) in poly  # square top corner
    assert (200, 560) not in poly  # round bottom corner
    assert shape_polygon({"x": 0, "y": 0, "w": 0, "h": 5}, 1.0) == []


def test_keep_inside() -> None:
    area = (0, 0, 100, 100)
    assert keep_inside((10, 10, 20, 20), area) == (0, 0)
    assert keep_inside((-5, 95, 5, 105), area) == (5, -5)
    assert keep_inside((0, -50, 10, 80), area) == (0, 50)


def test_float_follows_cursor_and_comes_back() -> None:
    api = _FakeApi()
    fw = FloatWindow(lambda: 42, api=api, speed=0)
    api.mouse = (700, 400)
    assert fw.start({"shapes": [PHONE], "gx": 120, "gy": 240, "dpr": 1.0})
    assert fw.active and api.topmost and api.region
    assert api.mica == 1  # Mica ignores the region: it must be off
    api.mica = 2  # Windows theme change
    fw.refresh()
    assert api.mica == 1
    # the grabbed page point (client offset 8, 30) is under the cursor
    assert _wait(lambda: api.pos == (700 - 128, 400 - 270))
    api.mouse = (720, 410)
    assert _wait(lambda: api.pos == (592, 140))

    # released past the left edge: the phone is pulled back onto the screen
    api.mouse = (5, 410)
    assert _wait(lambda: api.pos[0] == 5 - 128)
    api.down = False
    assert _wait(lambda: api.pos[0] == -108)  # phone left edge is at window x 108

    # lid opens upwards past the top edge: moved down
    fw.update({"shapes": [{**PHONE, "y": 20, "h": 260}], "dpr": 1.0})
    assert api.pos[1] + 30 + 20 >= 0

    assert fw.end(topmost=False)
    assert api.pos == (-8, -8) and api.region is None and not api.topmost and not fw.active
    assert api.mica == 2
    assert fw.end(topmost=False) is False


def test_float_needs_a_window_and_a_phone() -> None:
    api = _FakeApi()
    assert FloatWindow(lambda: 0, api=api, speed=0).start({"shapes": [PHONE], "gx": 0, "gy": 0}) is False
    fw = FloatWindow(lambda: 42, api=api, speed=0)
    assert fw.start({"shapes": [], "gx": 0, "gy": 0}) is False
    assert not fw.active and api.region is None


STAGE = {"rect": {"x": 400, "y": 0, "w": 600, "h": 800}, "dpr": 1.0}


def test_resize_rect() -> None:
    r = (100, 100, 500, 500)
    assert resize_rect(r, "move", 5, -5, 200, 200) == (105, 95, 505, 495)
    assert resize_rect(r, "se", 10, 20, 200, 200) == (100, 100, 510, 520)
    assert resize_rect(r, "nw", 999, 999, 200, 150) == (300, 350, 500, 500)  # minimum size, far corner stays


def test_stage_window_keeps_its_place_and_comes_back() -> None:
    api = _FakeApi()
    win = FloatWindow(lambda: 42, api=api, speed=0)
    assert win.start_solo(STAGE)
    assert api.window_rect(0) == (400, 22, 1000, 822)  # where the stage was on the screen
    assert not api.framed and api.region is None and api.mica == 1
    assert api.covered
    win.reveal()
    assert not api.covered
    assert win.start({"shapes": [PHONE]}) is False  # the page has to leave the stage window first

    api.mouse = (1000, 822)
    win.drag_solo({"edge": "se", "dpr": 1.0})
    api.mouse = (900, 700)
    assert _wait(lambda: api.size == (500, 678))
    api.down = False
    assert _wait(lambda: not win._busy)

    assert win.end_solo()
    assert api.covered and bounds(api.region) == (0, 0, 1, 1)  # until the page has drawn
    win.reveal()
    assert not api.covered
    assert api.window_rect(0) == (-8, -8, 1592, 892)
    assert api.framed and api.region is None and api.mica == 2 and not win.solo


def test_stage_window_to_phone_shows_nothing_in_between() -> None:
    api = _FakeApi()
    win = FloatWindow(lambda: 42, api=api, speed=0)
    assert win.start_solo(STAGE) and win.end_solo(hide=True)
    assert bounds(api.region) == (0, 0, 1, 1) and api.mica == 1
    assert win.start({"shapes": [PHONE], "wipe": True})
    assert bounds(api.region) == (108, 230, 158, 310)
    assert win.end(topmost=False, wipe=True)
    assert api.region is None and api.mica == 2
