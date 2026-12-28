"""Finds a font that has Japanese characters."""

from pathlib import Path

from PIL import ImageFont

from stepreel import StepreelError

CANDIDATES = (
    "/mnt/c/Windows/Fonts/BIZ-UDGothicB.ttc",
    "/mnt/c/Windows/Fonts/meiryob.ttc",
    "C:/Windows/Fonts/BIZ-UDGothicB.ttc",
    "C:/Windows/Fonts/meiryob.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
)


def find(project):
    chosen = project.render.get("font")
    if chosen:
        if not Path(chosen).is_file():
            raise StepreelError(f"The font does not exist: {chosen}")
        return chosen
    return next((path for path in CANDIDATES if Path(path).is_file()), None)


def load(size, project):
    path = find(project)
    if path:
        return ImageFont.truetype(path, size)
    if project.language == "ja":
        raise StepreelError("No Japanese font was found. Install fonts-noto-cjk, or set font in [render].")
    return ImageFont.load_default(size)
