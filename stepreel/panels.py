"""Divides the canvas, and draws the background, the texts, and the captions."""

import re
from dataclasses import dataclass

from PIL import Image, ImageDraw

from stepreel import fonts

CANVAS = (1920, 1080)
INK, PAPER, ACCENT, MUTED = (16, 20, 33), (245, 247, 250), (255, 196, 61), (150, 163, 190)
FORBIDDEN_START = "、。,.!?!?)」』】ーっゃゅょァィゥェォッャュョ々…"


@dataclass(frozen=True)
class Layout:
    """Areas as x, y, width, height. They never overlap, so nothing covers the arrows or the judgement."""
    main: tuple
    info: tuple
    caption: tuple
    sub: tuple | None = None

    def scaled(self, factor):
        def area(box):
            return box and tuple(2 * round(value * factor / 2) for value in box)
        return Layout(area(self.main), area(self.info), area(self.caption), area(self.sub))


SOLO = Layout((200, 0, 1520, 856), (0, 856, 1920, 60), (0, 916, 1920, 164))
SIDE = Layout((0, 0, 1344, 756), (0, 756, 1344, 64), (0, 820, 1344, 260), (1344, 0, 576, 1080))
BELOW = Layout((0, 0, 1408, 792), (1408, 0, 512, 792), (864, 792, 1056, 288), (0, 792, 864, 288))


def layout(project):
    if project.player is None:
        return SOLO
    return BELOW if project.player.aspect >= 1.2 else SIDE


def contain(box, aspect):
    """The largest area with this aspect in the middle of the box."""
    x, y, width, height = box
    if width / height > aspect:
        inner = (2 * round(height * aspect / 2), height)
    else:
        inner = (width, 2 * round(width / aspect / 2))
    return x + (width - inner[0]) // 2, y + (height - inner[1]) // 2, *inner


def wrap(text, font, width):
    """Break lines at spaces for Latin words, and between characters for Japanese."""
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for piece in re.findall(r"[!-~]+ ?|.", paragraph):
            if line and font.getlength((line + piece).rstrip()) > width and piece not in FORBIDDEN_START:
                lines.append(line.rstrip())
                line = piece.lstrip()
            else:
                line += piece
        lines.append(line.rstrip())
    return lines


def write(draw, box, text, project, largest, smallest=16, fill=PAPER, center=False, outline=0):
    """Write text into a box with the largest size that fits. Returns the height that it used."""
    x, y, width, height = box
    if not text:
        return 0
    for size in range(largest, smallest - 1, -2):
        font = fonts.load(size, project)
        lines = wrap(text, font, width)
        step = round(size * 1.35)
        if len(lines) * step <= height and all(font.getlength(line) <= width for line in lines):
            break
    top = y + (height - len(lines) * step) // 2 if center else y
    for number, line in enumerate(lines):
        left = x + (width - font.getlength(line)) / 2 if center else x
        draw.text((left, top + number * step), line, font=font, fill=fill,
                  stroke_width=outline, stroke_fill=INK)
    return len(lines) * step


def _background():
    image = Image.new("RGB", CANVAS)
    draw = ImageDraw.Draw(image)
    for y in range(CANVAS[1]):
        part = y / CANVAS[1]
        draw.line((0, y, CANVAS[0], y), fill=tuple(round(a + (b - a) * part) for a, b in
                                                   zip(INK, (34, 40, 66), strict=True)))
    return image


def background(project, plan, segment):
    """The picture behind the footage of one segment, with its heading and the facts about the song."""
    image = _background()
    draw = ImageDraw.Draw(image)
    if segment["kind"] == "card":
        draw.rectangle((160, 300, 172, 700), fill=ACCENT)
        used = write(draw, (220, 300, 1500, 240), segment["heading"], project, 104, 40)
        write(draw, (220, 320 + used, 1500, 380 - used), segment["body"], project, 56, 28, fill=MUTED)
        return image
    areas = layout(project)
    x, y, width, height = areas.info
    song = " / ".join(part for part in (project.title, project.artist, project.chart) if part)
    if width > height * 3:
        draw.rectangle((x + 24, y + 14, x + 32, y + height - 14), fill=ACCENT)
        write(draw, (x + 48, y + 8, width // 2 - 60, height - 12), segment["heading"], project, 34, 16)
        write(draw, (x + width // 2, y + 12, width // 2 - 24, height - 16), song, project, 28, 14, fill=MUTED)
        return image
    top = y + 40
    draw.rectangle((x + 32, top, x + 40, top + 120), fill=ACCENT)
    write(draw, (x + 60, top, width - 90, 120), segment["heading"], project, 48, 22)
    top += 160
    for text, size, color in ((project.title, 38, PAPER), (project.artist, 28, MUTED), (project.chart, 30, ACCENT)):
        top += write(draw, (x + 32, top, width - 64, 110), text, project, size, 18, fill=color) + 8
    top += 24
    for point in plan["points"]:
        draw.ellipse((x + 34, top + 14, x + 46, top + 26), fill=ACCENT)
        top += write(draw, (x + 62, top, width - 92, 90), point, project, 30, 18) + 14
    return image


def caption(project, segment, text):
    """Return (picture with transparency, box) for one narration."""
    box = SOLO.caption if segment["kind"] == "card" else layout(project).caption
    image = Image.new("RGBA", box[2:], (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    write(draw, (32, 12, box[2] - 64, box[3] - 24), text, project, 50, 24, fill=(*PAPER, 255), center=True, outline=4)
    return image, box
