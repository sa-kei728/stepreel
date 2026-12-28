"""Areas of the footage that are blurred, so that people and names can be hidden."""

import subprocess

import numpy as np
import pytest
from PIL import Image

from stepreel import StepreelError, director, media, panels, project, render

# x, y, width, height in pixels of each file. The second ones have odd numbers.
SCREEN = ((120, 80, 160, 90), (401, 201, 101, 51))
PLAYER = ((40, 120, 120, 160), (201, 401, 99, 61))
CORNERS = ((40, 20), (600, 20), (40, 340), (600, 340))
# One segment of each kind that shows footage.
PLAN = {"video_title": "Blur", "summary": "", "segments": [
    {"kind": kind, "heading": kind, "start": start, "end": start + 1.0, "speed": speed, "focus": "screen",
     "narration": []}
    for kind, start, speed in (("play", 1.0, 1.0), ("replay", 4.0, 0.5), ("result", 8.0, 1.0))]}
TIMES = (0.5, 2.0, 3.5)  # one time of the video inside each segment


def _footage(path, size, areas):
    """A moving picture with a fine black and white pattern in each area."""
    inside = "+".join(f"between(X,{x},{x + width - 1})*between(Y,{y},{y + height - 1})"
                      for x, y, width, height in areas)
    pattern = f"geq=lum='if({inside},255*mod(floor(X/3)+floor(Y/3),2),lum(X,Y))':" \
              f"cb='if({inside},128,cb(X,Y))':cr='if({inside},128,cr(X,Y))'"
    media.run(["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration=12",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
               "-vf", f"format=yuv444p,{pattern},format=yuv420p", "-c:v", "libx264", "-preset", "ultrafast",
               "-crf", 10, "-c:a", "aac", "-y", path])


@pytest.fixture(scope="module")
def patterned(tmp_path_factory):
    folder = tmp_path_factory.mktemp("patterned")
    _footage(folder / "screen.mp4", "640x360", SCREEN)
    _footage(folder / "player.mp4", "360x640", PLAYER)
    return folder


def _project(patterned, folder, screen="", player=""):
    folder.mkdir()
    for name in ("screen.mp4", "player.mp4"):
        (folder / name).symlink_to(patterned / name)
    (folder / "project.toml").write_text(
        f'title = "Blur"\n[screen]\nfile = "screen.mp4"\n{screen}\n'
        f'[player]\nfile = "player.mp4"\noffset = 0\n{player}\n'
        '[voice]\nengine = "silent"\n[director]\nengine = "offline"\n', encoding="utf-8")
    return project.load(folder)


def _blur(areas):
    return "blur = " + str([list(area) for area in areas])


def _place(area, view, box):
    """Where an area of the file is in a picture that shows the view in the box (x, y, width, height)."""
    info = media.probe(view.file)
    left, top, width, height = 0, 0, info.width, info.height
    if view.crop:
        left, top, width, height = view.crop
    if view.corners:  # A straight rectangle here, so it is simply stretched to the whole picture.
        (left, top), (right, bottom) = view.corners[0], view.corners[3]
        width, height = right - left, bottom - top
    x, y, w, h = area
    across, down = box[2] / width, box[3] / height
    return (box[0] + (x - left) * across, box[1] + (y - top) * down,
            box[0] + (x - left + w) * across, box[1] + (y - top + h) * down)


def _difference(picture, place):
    """The difference between light and dark, a little away from the borders of the area."""
    left, top, right, bottom = place
    grey = np.asarray(picture.convert("L").crop((round(left) + 3, round(top) + 3, round(right) - 3, round(bottom) - 3)),
                      float)
    return np.percentile(grey, 98) - np.percentile(grey, 2)


def _frames(settings):
    settings.work.mkdir()
    path = render.render(settings, PLAN, {"offset": 0.0}, preview=False, report=lambda text: None)
    return [media.frame(path, time) for time in TIMES]


def _boxes(settings):
    areas = panels.layout(settings)
    return [(view, panels.contain(box, view.aspect))
            for view, box in ((settings.screen, areas.main), (settings.player, areas.sub))]


@pytest.mark.parametrize("cut", ["", "crop", "corners"])
def test_blurred_areas_cannot_be_made_out_in_the_video(patterned, tmp_path, cut):
    lines = {"": "", "crop": "crop = [40, 20, 560, 320]",
             "corners": f"corners = {[list(point) for point in CORNERS]}"}
    player_cut = "crop = [20, 40, 320, 560]" if cut == "crop" else ""
    plain = _project(patterned, tmp_path / "plain", lines[cut], player_cut)
    hidden = _project(patterned, tmp_path / "hidden", f"{lines[cut]}\n{_blur(SCREEN)}",
                      f"{player_cut}\n{_blur(PLAYER)}")
    for before, after in zip(_frames(plain), _frames(hidden), strict=True):
        outside = np.ones((after.height, after.width), bool)
        for (view, box), areas in zip(_boxes(hidden), (SCREEN, PLAYER), strict=True):
            for area in areas:
                place = _place(area, view, box)
                assert _difference(before, place) > 150
                assert _difference(after, place) <= _difference(before, place) / 10
                left, top, right, bottom = place
                outside[int(top) - 4:int(bottom) + 5, int(left) - 4:int(right) + 5] = False
        change = np.abs(np.asarray(after, int) - np.asarray(before, int))[outside]
        assert change.mean() < 1.5 and np.percentile(change, 99.9) < 20
    # The filters of the blur change the colour format on the way. The video still says what REQ-044 asks for.
    shown = subprocess.run([media.ffmpeg(), "-hide_banner", "-i", str(hidden.out / "video.mp4")], capture_output=True)
    assert b"yuv420p(tv, bt709, progressive)" in shown.stderr


def test_blurred_areas_cannot_be_made_out_in_the_pictures_for_the_ai(patterned, tmp_path):
    plain = _project(patterned, tmp_path / "plain")
    hidden = _project(patterned, tmp_path / "hidden", _blur(SCREEN), _blur(PLAYER))
    analysis = {"offset": 0.0}
    for make in (lambda settings: director.sheets(settings, analysis),
                 lambda settings: director.closer(settings, analysis, PLAN)):
        for before, after in zip(make(plain), make(hidden), strict=True):
            is_screen = "screen" in before.name
            view = hidden.screen if is_screen else hidden.player
            areas, width = (SCREEN, 480) if is_screen else (PLAYER, 240)
            height = 2 * round(width / view.aspect / 2)
            for column in range(3):  # the first panels of the first row
                for area in areas:
                    place = _place(area, view, (column * width, 0, width, height))
                    with Image.open(before) as first, Image.open(after) as second:
                        assert _difference(first, place) > 100
                        assert _difference(second, place) <= _difference(first, place) / 10


def test_filters_leave_every_pixel_outside_as_it_was(patterned, tmp_path):
    """Before the video is compressed, and also for areas that start and end at odd pixels."""
    settings = _project(patterned, tmp_path / "hidden", _blur(SCREEN))

    def planes(filters):
        data = media.run(["-i", settings.screen.file, "-vf", ",".join(["format=yuv420p", *filters]), "-frames:v", 1,
                          "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"])
        values = np.frombuffer(data, np.uint8).astype(int)
        return values[:640 * 360].reshape(360, 640), values[640 * 360:].reshape(2, 180, 320)

    (light, color), (new_light, new_color) = planes([]), planes(settings.screen.filters(0.0))
    outside, outside_color = np.ones(light.shape, bool), np.ones(color.shape, bool)
    for x, y, width, height in SCREEN:
        outside[y:y + height, x:x + width] = False
        outside_color[:, y // 2:(y + height + 1) // 2, x // 2:(x + width + 1) // 2] = False
    assert np.array_equal(light[outside], new_light[outside])
    assert np.array_equal(color[outside_color], new_color[outside_color])


def _hidden_frames(path, place, reference):
    """For each frame of a file, whether the pattern at the place cannot be made out."""
    left, top, right, bottom = (round(value) for value in place)
    width, height = right - left - 6, bottom - top - 6
    data = media.run(["-i", path, "-an", "-vf", f"crop={width}:{height}:{left + 3}:{top + 3}:exact=1,format=gray",
                      "-f", "rawvideo", "-"])
    frames = np.frombuffer(data, np.uint8).reshape(-1, height * width).astype(float)
    contrast = np.percentile(frames, 98, axis=1) - np.percentile(frames, 2, axis=1)
    hidden = contrast <= reference / 10
    assert (hidden | (contrast > reference / 2)).all()  # Nothing in between.
    return hidden


@pytest.mark.parametrize("limits, first, last", [
    ('start = "0:04.5", end = "0:04.8"', 4.5, 4.8), ("start = 4.5", 4.5, 12), ("end = 4.5", 0, 4.5)])
@pytest.mark.parametrize("begin", [0.0, 4.0, 4.6])
def test_time_limits_hold_for_exactly_their_frames(patterned, tmp_path, limits, first, last, begin):
    """Also when ffmpeg starts to read in the middle of the file."""
    x, y, width, height = SCREEN[0]
    settings = _project(patterned, tmp_path / "timed", f"blur = [{{ area = {list(SCREEN[0])}, {limits} }}]")
    target = tmp_path / "part.mkv"
    media.run(["-ss", begin, "-i", settings.screen.file, "-an", "-vf", ",".join(settings.screen.filters(begin)),
               "-c:v", "ffv1", target])
    hidden = _hidden_frames(target, (x, y, x + width, y + height), 250)
    times = np.arange(round(begin * 30), 360) / 30
    assert np.array_equal(hidden, (times > first - 0.001) & (times < last + 0.001))


def test_time_limits_follow_the_footage_in_the_video(patterned, tmp_path):
    """In slow motion, and for a player file whose times are half a second later."""
    plain = _project(patterned, tmp_path / "plain")
    timed = _project(patterned, tmp_path / "timed",
                     f"blur = [{{ area = {list(SCREEN[0])}, start = 4.4, end = 4.7 }}, {list(SCREEN[1])}]",
                     f"blur = [{{ area = {list(PLAYER[0])}, start = 4.9, end = 5.2 }}]")
    for settings in (plain, timed):
        settings.work.mkdir()
        render.render(settings, PLAN, {"offset": 0.5}, preview=True, report=lambda text: None)
    before = media.frame(plain.out / "preview.mp4", 1.5)
    # The replay shows the seconds 4 to 5 at half speed, from 1.0 to 3.0 s of the video.
    seen = {"timed": (1.8, 2.4), "always": (0.0, 4.0)}
    for (view, box), areas, spans in zip(_boxes(timed), (SCREEN, PLAYER[:1]), (("timed", "always"), ("timed",)),
                                         strict=True):
        for area, span in zip(areas, spans, strict=True):
            place = _place(area, view, [value / 2 for value in box])
            hidden = _hidden_frames(timed.out / "preview.mp4", place, _difference(before, place))
            times = np.arange(len(hidden)) / 30
            first, last = seen[span]
            near = 0.1  # The video has more frames than the slow footage, so a border can be one of its frames away.
            assert len(hidden) == 120
            assert hidden[(times > first + near) & (times < last - near)].all()
            assert not hidden[(times < first - near) | (times > last + near)].any()


def test_time_limits_hold_in_the_pictures_for_the_ai(patterned, tmp_path):
    analysis = {"offset": 0.5}
    plain = _project(patterned, tmp_path / "plain")
    timed = _project(patterned, tmp_path / "timed",
                     f"blur = [{{ area = {list(SCREEN[0])}, start = 4.4, end = 7.2 }}]",
                     f"blur = [{{ area = {list(PLAYER[0])}, start = 4.9, end = 7.7 }}]")
    # The panels of the whole range are at 1, 3, 5 ... s, and those of the feet at 2, 6, 10 s of the screen footage.
    # The panels of the replay cover the seconds 4 to 5 evenly.
    close = [4 + (number + 0.5) / director.CLOSE for number in range(director.CLOSE)]
    wide = {"screen": [1, 3, 5, 7, 9, 11], "player": [2, 6, 10]}
    for make, times in ((lambda settings: director.sheets(settings, analysis), wide),
                        (lambda settings: director.closer(settings, analysis, PLAN),
                         {"screen": close, "player": close})):
        for before, after in zip(make(plain), make(timed), strict=True):
            name = "screen" if "screen" in before.name else "player"
            view, area = (timed.screen, SCREEN[0]) if name == "screen" else (timed.player, PLAYER[0])
            columns, width = (3, 480) if name == "screen" else (6, 240)
            height = 2 * round(width / view.aspect / 2)
            for number, time in enumerate(times[name]):
                place = _place(area, view, (number % columns * width, number // columns * height, width, height))
                with Image.open(before) as first, Image.open(after) as second:
                    reference = _difference(first, place)
                    assert reference > 100
                    assert (_difference(second, place) <= reference / 10) == (4.4 <= time <= 7.2)


def test_nothing_changes_without_blur(patterned, tmp_path):
    settings = _project(patterned, tmp_path / "plain", "crop = [40, 20, 560, 320]")
    assert settings.screen.filters(0.0) == ["crop=560:320:40:20"]
    assert settings.player.filters(0.0) == []


@pytest.mark.parametrize("areas", [((0, 0, 640, 360),), ((639, 359, 1, 1),), ((0, 0, 640, 2),)])
def test_any_area_inside_the_picture_can_be_blurred(patterned, tmp_path, areas):
    settings = _project(patterned, tmp_path / "edge", _blur(areas))
    filters = ",".join(settings.screen.filters(0.0))
    media.run(["-i", settings.screen.file, "-vf", filters, "-frames:v", 1, "-y", tmp_path / "one.png"])
    assert Image.open(tmp_path / "one.png").size == (640, 360)


@pytest.mark.parametrize("value, message", [
    ("[[0, 0, 10, 10], [600, 0, 41, 10]]", r"area 2 in blur of \[screen\] goes outside the picture of 640x360"),
    ("[[0, 351, 10, 10]]", r"area 1 in blur of \[screen\] goes outside"),
    ("[[-1, 0, 10, 10]]", "goes outside"),
    ("[[0, 0, 0, 10]]", "width and a height above 0"),
    ("[[0, 0, 10, -5]]", "width and a height above 0"),
    ("[[0, 0, 10]]", "four whole numbers"),
    ("[[0, 0, 10, 10, 1]]", "four whole numbers"),
    ("[0, 0, 10, 10]", "four whole numbers"),
    ('[["0", 0, 10, 10]]', "four whole numbers"),
    ("5", "list of areas"),
    ("[{ start = 1 }]", "area 1 in blur .* four whole numbers"),
    ("[{ area = [0, 0, 10], start = 1 }]", "four whole numbers"),
    ("[[0, 0, 10, 10], { area = [0, 0, 10, 10], start = 5, end = 5 }]", "area 2 in blur .* end after its start"),
    ('[{ area = [0, 0, 10, 10], start = "0:05", end = "0:04" }]', "end after its start"),
    ('[{ area = [0, 0, 10, 10], start = "nan" }]', "end after its start"),
    ('[{ area = [0, 0, 10, 10], end = "soon" }]', 'area 1 in blur .*"soon" is not a time'),
    ("[{ area = [0, 0, 10, 10], start = -1 }]", "area 1 in blur .*negative"),
    ("[{ area = [0, 0, 10, 10], start = 12.5 }]", "starts after the end of the file, which has 12 s"),
    ("[{ area = [0, 0, 10, 10], begin = 1 }]", "unknown entry: begin"),
])
def test_wrong_blur_areas_are_explained(patterned, tmp_path, value, message):
    with pytest.raises(StepreelError, match=message):
        _project(patterned, tmp_path / "wrong", f"blur = {value}")


def test_wrong_blur_of_the_player_names_the_player(patterned, tmp_path):
    with pytest.raises(StepreelError, match=r"blur of \[player\]"):
        _project(patterned, tmp_path / "wrong", player="blur = [[0, 0, 361, 10]]")
