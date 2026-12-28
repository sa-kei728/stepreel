"""Reads and checks project.toml."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from stepreel import StepreelError, media

TEMPLATE = '''\
# What the video is about. The narration uses these words as they are.
title = "Song title"
artist = ""
chart = "SP EXPERT 14"
language = "ja"            # Language of the narration and the captions: "ja" or "en"
# bpm = 150                # Set it when the estimate is wrong. Leave it out for songs that change tempo.

# The part of the screen footage to use, from the title of the song to the result.
[range]
start = "0:00"
end = "2:00"

[screen]
file = "screen.mp4"
# crop = [0, 0, 1408, 792]                               # x, y, width, height, when the file holds more than the screen
# corners = [[210, 90], [1700, 130], [180, 960], [1730, 940]]  # top left, top right, bottom left, bottom right
# blur = [[40, 20, 300, 60], [1500, 0, 420, 200]]        # x, y, width, height of names and people to hide

# The feet or the whole player. Remove this part if you have no such footage.
[player]
file = "player.mp4"
# crop = [0, 792, 1240, 288]
# blur = [[900, 800, 200, 280]]
# offset = 1.25            # Seconds to add to a time of the screen footage. Without it, the sound decides.

[voice]
engine = "voicevox"        # "voicevox", "windows" (for a preview), or "silent" (captions only)
speaker = 3                # Number of the VOICEVOX style
credit = "VOICEVOX:ずんだもん"
# url = "http://127.0.0.1:50021"

[director]
engine = "claude"          # "claude", or "offline" for a fixed plan without AI
# command = "claude"
# model = "opus"

[render]
encoder = "libx264"        # or "h264_nvenc" on an NVIDIA GPU
# font = "/path/to/font.ttc"
'''

BLOCKS = 8  # at most this many blocks along the longer side of a blurred area
BLOCK = 16  # pixels, the smallest size of a block

NOTES = """\
<!-- Write what you want to say, in any order. The narration may only claim what is here or what the footage shows. -->

- Result:
- Where it is difficult, and how you step it:
- What you want viewers to try:
"""


def _hide(area, label):
    """Filters that replace an area by the means of a few large blocks, with soft borders between them.

    Nothing smaller than a block is left, and it cannot be calculated back.
    """
    x, y, width, height = area
    block = max(BLOCK, max(width, height) / BLOCKS)
    across, down = (max(1, int(side / block)) for side in (width, height))
    return (f"split[{label}-all][{label}-cut];"
            f"[{label}-cut]crop={width}:{height}:{x}:{y}:exact=1,"
            f"scale={across}:{down}:flags=area,scale={width}:{height}:flags=bilinear[{label}-soft];"
            f"[{label}-all][{label}-soft]overlay={x}:{y}:format=yuv444")


@dataclass(frozen=True)
class View:
    file: Path
    crop: tuple | None = None
    corners: tuple | None = None
    offset: float | None = None
    blur: tuple = ()

    @property
    def aspect(self):
        if self.corners:
            return 16 / 9
        if self.crop:
            return self.crop[2] / self.crop[3]
        info = media.probe(self.file)
        return info.width / info.height

    def filters(self, label="blur"):
        """The ffmpeg filters that hide the blurred areas and leave only this view in the picture.

        Two views in one filter graph need different labels.
        """
        # The areas are in pixels of the file, so they are hidden before anything moves the pixels.
        hidden = [_hide(area, f"{label}-{number}") for number, area in enumerate(self.blur)]
        if hidden:
            # With colour at full resolution, an area can start and end at any pixel. This way there and back
            # leaves every pixel outside of the areas as it was.
            hidden = ["scale=flags=neighbor", "format=yuv444p", *hidden, "scale=flags=area", "format=yuv420p"]
        if self.corners:
            points = ":".join(f"{x}:{y}" for x, y in self.corners)
            return [*hidden, f"perspective={points}:interpolation=cubic:sense=source"]
        if self.crop:
            x, y, width, height = self.crop
            return [*hidden, f"crop={width}:{height}:{x}:{y}"]
        return hidden


@dataclass(frozen=True)
class Project:
    folder: Path
    title: str
    artist: str
    chart: str
    language: str
    bpm: float | None
    start: float
    end: float
    screen: View
    player: View | None
    voice: dict = field(default_factory=dict)
    director: dict = field(default_factory=dict)
    render: dict = field(default_factory=dict)
    notes: str = ""

    @property
    def work(self):
        return self.folder / "work"

    @property
    def out(self):
        return self.folder / "out"


def seconds(value):
    """Read 75, "75.5", "1:15", or "1:02:03"."""
    try:
        total = 0.0
        for part in str(value).split(":"):
            total = total * 60 + float(part)
    except ValueError:
        raise StepreelError(f'"{value}" is not a time. Write it like "1:15".') from None
    if total < 0:
        raise StepreelError(f"A time cannot be negative: {value}")
    return total


def _keys(table, allowed, where):
    unknown = sorted(set(table) - set(allowed))
    if unknown:
        raise StepreelError(f"project.toml: {where} has an unknown entry: {', '.join(unknown)}")


def _areas(value, info, where):
    """Check the areas to blur, and return them as tuples."""
    if not isinstance(value, list):
        raise StepreelError(f"project.toml: blur of {where} is a list of areas, such as [[0, 0, 200, 50]]")
    for number, area in enumerate(value, 1):
        name = f"project.toml: area {number} in blur of {where}"
        if not isinstance(area, list) or len(area) != 4 or any(type(part) is not int for part in area):
            raise StepreelError(f"{name} needs four whole numbers: x, y, width, height")
        x, y, width, height = area
        if width <= 0 or height <= 0:
            raise StepreelError(f"{name} needs a width and a height above 0")
        if x < 0 or y < 0 or x + width > info.width or y + height > info.height:
            raise StepreelError(f"{name} goes outside the picture of {info.width}x{info.height}")
    return tuple(tuple(area) for area in value)


def _view(folder, table, where):
    _keys(table, {"file", "crop", "corners", "offset", "blur"}, where)
    if "file" not in table:
        raise StepreelError(f"project.toml: {where} needs a file")
    if "crop" in table and "corners" in table:
        raise StepreelError(f"project.toml: {where} can have a crop or corners, not both")
    path = (folder / table["file"]).resolve()
    info = media.probe(path)
    crop, corners = table.get("crop"), table.get("corners")
    if crop is not None:
        if len(crop) != 4 or min(crop) < 0 or crop[2] < 16 or crop[3] < 16 \
                or crop[0] + crop[2] > info.width or crop[1] + crop[3] > info.height:
            raise StepreelError(f"project.toml: the crop of {where} does not fit in {info.width}x{info.height}")
        crop = tuple(crop)
    if corners is not None:
        if len(corners) != 4 or any(len(point) != 2 for point in corners):
            raise StepreelError(f"project.toml: {where} needs four corners, each with x and y")
        corners = tuple(tuple(point) for point in corners)
    return View(path, crop, corners, table.get("offset"), _areas(table.get("blur", []), info, where))


def load(folder):
    folder = Path(folder).resolve()
    path = folder / "project.toml"
    if not path.is_file():
        raise StepreelError(f"There is no project.toml in {folder}. Create one with: stepreel new {folder}")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise StepreelError(f"project.toml cannot be read: {error}") from None
    _keys(data, {"title", "artist", "chart", "language", "bpm", "range", "screen", "player",
                 "voice", "director", "render"}, "the top level")
    if not data.get("title"):
        raise StepreelError("project.toml: write the title of the song")
    language = data.get("language", "ja")
    if language not in ("ja", "en"):
        raise StepreelError('project.toml: language is "ja" or "en"')
    voice, director, render = (dict(data.get(name, {})) for name in ("voice", "director", "render"))
    _keys(voice, {"engine", "speaker", "credit", "url", "speed"}, "[voice]")
    _keys(director, {"engine", "command", "model"}, "[director]")
    _keys(render, {"encoder", "font"}, "[render]")
    if voice.setdefault("engine", "voicevox") not in ("voicevox", "windows", "silent"):
        raise StepreelError('project.toml: the voice engine is "voicevox", "windows", or "silent"')
    if director.setdefault("engine", "claude") not in ("claude", "offline"):
        raise StepreelError('project.toml: the director engine is "claude" or "offline"')
    if voice["engine"] == "voicevox" and not voice.get("credit"):
        raise StepreelError("project.toml: VOICEVOX needs a credit, such as VOICEVOX:ずんだもん")

    if "screen" not in data:
        raise StepreelError("project.toml: [screen] is missing")
    screen = _view(folder, data["screen"], "[screen]")
    player = _view(folder, data["player"], "[player]") if "player" in data else None
    info = media.probe(screen.file)
    if not info.has_audio:
        raise StepreelError("The screen footage has no sound. The beat and the sync need it.")
    limits = data.get("range", {})
    _keys(limits, {"start", "end"}, "[range]")
    start = seconds(limits.get("start", 0))
    end = min(seconds(limits.get("end", info.duration)), info.duration)
    if end - start < 10:
        raise StepreelError(f"project.toml: the range must be 10 s or longer. The footage has {info.duration:.0f} s.")
    if end - start > 600:
        raise StepreelError("project.toml: the range is longer than 10 minutes. Choose one song.")
    notes = folder / "notes.md"
    return Project(folder, data["title"], data.get("artist", ""), data.get("chart", ""), language,
                   data.get("bpm"), start, end, screen, player, voice, director, render,
                   notes.read_text(encoding="utf-8") if notes.is_file() else "")
