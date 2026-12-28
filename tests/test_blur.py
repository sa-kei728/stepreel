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

    (light, color), (new_light, new_color) = planes([]), planes(settings.screen.filters())
    outside, outside_color = np.ones(light.shape, bool), np.ones(color.shape, bool)
    for x, y, width, height in SCREEN:
        outside[y:y + height, x:x + width] = False
        outside_color[:, y // 2:(y + height + 1) // 2, x // 2:(x + width + 1) // 2] = False
    assert np.array_equal(light[outside], new_light[outside])
    assert np.array_equal(color[outside_color], new_color[outside_color])


def test_nothing_changes_without_blur(patterned, tmp_path):
    settings = _project(patterned, tmp_path / "plain", "crop = [40, 20, 560, 320]")
    assert settings.screen.filters() == ["crop=560:320:40:20"]
    assert settings.player.filters() == []


@pytest.mark.parametrize("areas", [((0, 0, 640, 360),), ((639, 359, 1, 1),), ((0, 0, 640, 2),)])
def test_any_area_inside_the_picture_can_be_blurred(patterned, tmp_path, areas):
    settings = _project(patterned, tmp_path / "edge", _blur(areas))
    filters = ",".join(settings.screen.filters())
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
])
def test_wrong_blur_areas_are_explained(patterned, tmp_path, value, message):
    with pytest.raises(StepreelError, match=message):
        _project(patterned, tmp_path / "wrong", f"blur = {value}")


def test_wrong_blur_of_the_player_names_the_player(patterned, tmp_path):
    with pytest.raises(StepreelError, match=r"blur of \[player\]"):
        _project(patterned, tmp_path / "wrong", player="blur = [[0, 0, 361, 10]]")
