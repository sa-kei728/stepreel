"""The command line."""

import argparse
import math
import shutil
import sys
from pathlib import Path

from stepreel import StepreelError, analysis, demo, director, fonts, media, project, render, songs, voice
from stepreel import plan as plans

DEMO = """\
title = "Demo Song"
artist = "stepreel"
chart = "SINGLE 7"
language = "{language}"

[range]
start = "0:00"
end = "{length:.0f}"

[screen]
file = "screen.mp4"

[player]
file = "player.mp4"

[voice]
engine = "silent"

[director]
engine = "offline"
"""


def new(folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "project.toml"
    if path.exists():
        raise StepreelError(f"{path} exists already")
    path.write_text(project.TEMPLATE, encoding="utf-8")
    notes = folder / "notes.md"
    if not notes.exists():
        notes.write_text(project.NOTES, encoding="utf-8")
    print(f"Write the facts into {path} and what you want to say into {notes}.")
    print(f"Then run: stepreel plan {folder}")


def make_demo(folder, language):
    if (folder / "project.toml").exists():
        raise StepreelError(f"{folder / 'project.toml'} exists already")
    length = demo.make(folder)
    (folder / "project.toml").write_text(DEMO.format(language=language, length=length), encoding="utf-8")
    print(f"Wrote the footage of an invented game. Try: stepreel make {folder}")


def save_frame(file, time, target):
    """Save one picture with a grid, to read the numbers for crop and corners."""
    from PIL import ImageDraw, ImageFont

    image = media.frame(file, project.seconds(time))
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(20)
    for x in range(0, image.width, 100):
        draw.line((x, 0, x, image.height), fill=(255, 0, 255), width=1)
        draw.text((x + 3, 2), str(x), font=font, fill="yellow", stroke_width=2, stroke_fill="black")
    for y in range(100, image.height, 100):
        draw.line((0, y, image.width, y), fill=(255, 0, 255), width=1)
        draw.text((3, y + 2), str(y), font=font, fill="yellow", stroke_width=2, stroke_fill="black")
    image.save(target)
    print(f"Wrote {target} ({image.width}x{image.height}). The lines are 100 pixels apart.")


def _clock(seconds):
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def find_songs(file):
    """Print the times of the songs of a long recording, ready for [range]. Nothing is written."""
    try:
        found = songs.find(file)
    except songs.NoSong as error:
        raise StepreelError(
            f"{error} Write the times into project.toml by hand: play the recording in a video player, and put "
            'the times where the song begins and ends under [range], such as start = "12:34" and '
            'end = "14:50".') from None
    print(f"{len(found)} song(s) in {file}")
    for number, (start, end) in enumerate(found, 1):
        # To the outside, so that rounding cuts nothing off.
        first, last = math.floor(start), math.ceil(end)
        print(f'\n# Song {number}, {last - first} s\n[range]\nstart = "{_clock(first)}"\nend = "{_clock(last)}"')
        if last - first > 600:
            print("# Longer than 10 minutes, so it may be several songs. A range can be 10 minutes at most.")
    print("\nCopy the [range] of one song into project.toml, and use this recording as the file of [screen].")
    print("The times are where the beat is heard. Move them to take in the title and the result, and check a moment "
          f"with: stepreel frame {file} {_clock(math.ceil(found[0][1]))} picture.png")


def analyze(settings):
    for name, view in (("screen", settings.screen), ("player", settings.player)):
        if view and media.probe(view.file).hdr:
            print(f"Warning: the {name} footage is HDR. Its colors will look pale. Record in SDR, or convert it first.")
    result = analysis.analyze(settings)
    parts = result["tempos"]
    placed = ""
    if settings.beat is not None:
        placed = (f" The beat of project.toml at {settings.beat:.2f} s was moved to "
                  f"{analysis.nearest_beat(result, settings.beat):.2f} s.")
        if not settings.bpm:
            placed += " If the song has another tempo, such as half of this, write bpm in project.toml, too."
    if not settings.director["slow"] and settings.beat is None:
        # Only the borders of slow motion are moved to the beat, so the rest would only confuse.
        tempo = f"{result['bpm']:g} BPM" if result["steady"] and not parts else "no single steady tempo found"
        print(f"Beat: {tempo}. Only slow motion needs it, and slow is not set in [director].")
    elif parts and result["one_grid"]:
        half = ", ".join(f"from {part['from']:.1f} to {part['to']:.1f} s"
                         for part in parts if part["bpm"] < result["bpm"])
        print(f"Beat: {result['bpm']:g} BPM. The bass drum plays at half of it {half}, "
              "so replays there start and end on every other beat." + placed)
    elif parts:
        print("Beat: the tempo changes. " + ", ".join(
            f"{part['bpm']:g} BPM from {part['from']:.1f} to {part['to']:.1f} s" for part in parts)
            + ". Outside of these times, nothing is moved to the beat.")
    elif result["steady"]:
        print(f"Beat: {result['bpm']:g} BPM" + (placed and "." + placed))
    elif settings.beat is not None and not settings.bpm and result["bpm"]:
        print(f"Beat: the song does not seem to keep {result['bpm']:g} BPM, so nothing is moved to the beat. If its "
              "tempo never changes, write bpm in project.toml, too. If it does change, leave beat out.")
    else:
        print("Beat: no steady tempo found, so nothing is moved to the beat. If the song keeps one tempo, "
              "write the time of one of its beats in project.toml, such as beat = \"1:23.4\".")
    if settings.player:
        print(f"Player footage: {result['offset']:+.3f} s from the screen footage")
        if not result["player_covers_all"]:
            print("Warning: the player footage does not cover the whole range. "
                  "Its first or last picture will stand still.")
    return result


def make_plan(settings):
    result = director.direct(settings, analyze(settings))
    print(f"\n{result['video_title']}")
    for segment in result["segments"]:
        print(f"\n[{segment['kind']}] {segment['heading']}  {segment['start']:.1f}-{segment['end']:.1f} s"
              + (f"  x{segment['speed']}" if segment["speed"] != 1 else ""))
        for line in segment["narration"]:
            print(f"  {line['at']:7.1f}  ({line['basis']}) {line['text']}")
    print(f"\nCheck every sentence, and correct it in {settings.work / 'plan.json'}.")
    return result


def make_video(settings, preview):
    result = analysis.read(settings.work / "analysis.json", "plan")
    if (result["start"], result["end"]) != (settings.start, settings.end):
        raise StepreelError("The range in project.toml has changed. Run again: stepreel plan")
    plan = analysis.read(settings.work / "plan.json", "plan")
    plans.require_valid(plan, result, settings.language, settings.player is not None)
    path = render.render(settings, plans.normalize(plan, result), result, preview)
    print(f"Wrote {path}")
    if not preview:
        print(f"Wrote {settings.out / 'captions.srt'} and {settings.out / 'description.txt'}")


def doctor():
    """Say what is there and what is missing. Only ffmpeg and a font are always needed."""
    print(f"ok       ffmpeg: {media.ffmpeg()}")
    font = next((path for path in fonts.CANDIDATES if Path(path).is_file()), None)
    print(f"ok       Japanese font: {font}" if font else "missing  Japanese font: install fonts-noto-cjk")
    claude = shutil.which("claude")
    print(f"ok       Claude Code: {claude}" if claude else "missing  Claude Code: https://code.claude.com/docs")
    try:
        with voice.CONNECTION.open(f"{voice.URL}/version", timeout=2) as answer:
            print(f"ok       VOICEVOX: {answer.read().decode().strip()}")
    except OSError:
        print(f"missing  VOICEVOX: it does not answer at {voice.URL}")
    print(f"{'ok      ' if shutil.which('powershell.exe') else 'missing '} Windows voice, for a preview")


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="stepreel", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, text, *folders):
        command = commands.add_parser(name, help=text, description=text)
        for folder in folders:
            command.add_argument(folder, type=Path)
        return command

    add("new", "Create project.toml and notes.md in a folder", "folder")
    add("demo", "Create a project with footage of an invented game", "folder") \
        .add_argument("--language", choices=("ja", "en"), default="ja")
    add("songs", "Find the songs in a long recording, and show their times for [range]", "file")
    one = add("frame", "Save one picture with a grid, to read the numbers for crop and corners", "file")
    one.add_argument("time")
    one.add_argument("target", type=Path)
    add("plan", "Study the footage and write the edit plan, work/plan.json", "folder")
    add("render", "Make the video from the edit plan", "folder") \
        .add_argument("--preview", action="store_true", help="small and fast, as out/preview.mp4")
    add("make", "Run plan and render without a stop in between", "folder") \
        .add_argument("--preview", action="store_true", help="small and fast, as out/preview.mp4")
    add("doctor", "Show which programs were found")
    given = parser.parse_args(arguments)
    try:
        if given.command == "new":
            new(given.folder)
        elif given.command == "demo":
            make_demo(given.folder, given.language)
        elif given.command == "songs":
            find_songs(given.file)
        elif given.command == "frame":
            save_frame(given.file, given.time, given.target)
        elif given.command == "doctor":
            doctor()
        else:
            settings = project.load(given.folder)
            if given.command != "render":
                make_plan(settings)
            if given.command != "plan":
                make_video(settings, given.preview)
    except (StepreelError, OSError) as error:  # OSError: a full disk, or a folder without the right to write
        print(f"stepreel: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
