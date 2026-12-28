"""Builds the guide: copies site/, and makes its sample video and pictures from the invented game.

Usage: python scripts/build_site.py OUTPUT
"""

import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from stepreel import analysis, cli, demo, media, plan, project, render

SITE = Path(__file__).parent.parent / "site"
# Name of the picture, and the moment of the finished video that it shows.
PICTURES = {"play": 16.5, "feet": 36.0, "arrows": 45.0}
GENERATED = ["sample.mp4", *(f"{name}.jpg" for name in PICTURES)]


def sample(footage, length, language, target):
    """Make the sample video in one language from its handwritten plan."""
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        for file in ("screen.mp4", "player.mp4"):
            shutil.copy(footage / file, folder)
        (folder / "project.toml").write_text(cli.DEMO.format(language=language, length=length), encoding="utf-8")
        settings = project.load(folder)
        studied = analysis.analyze(settings)
        edit = json.loads((SITE / f"demo-plan.{language}.json").read_text(encoding="utf-8"))
        edit = plan.normalize(edit, studied)
        plan.require_valid(edit, studied, language, True)
        shutil.copy(render.render(settings, edit, studied), target / "sample.mp4")
    for picture, time in PICTURES.items():
        media.frame(target / "sample.mp4", time).resize((1280, 720)).save(target / f"{picture}.jpg", quality=85)


def build(target):
    shutil.copytree(SITE, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.json"))
    with tempfile.TemporaryDirectory() as name, ThreadPoolExecutor(2) as pool:
        footage = Path(name)
        length = demo.make(footage)
        for job in [pool.submit(sample, footage, length, language, target / language) for language in ("ja", "en")]:
            job.result()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(Path(sys.argv[1]))
