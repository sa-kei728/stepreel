"""Draws footage of an invented dance game, for tests, for the guide, and to try the tool without own footage."""

import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from stepreel import StepreelError, media

BPM = 150
FIRST = 4.0      # time of the first arrow
SONG = 28.0      # length of the part with arrows
RESULT = 5.0
LEAD = 1.37      # the player footage starts this much earlier
BUSY = (18.0, 24.0)  # arrows on every eighth note
COLORS = ((255, 105, 97), (97, 168, 255), (119, 221, 119), (255, 214, 92))
ROTATION = (90, 180, 0, 270)


def steps():
    """Return (time, column) for each arrow."""
    beat = 60 / BPM
    random = np.random.default_rng(7)
    result, time, before = [], FIRST, 0
    while time < FIRST + SONG:
        column = int((before + random.integers(1, 4)) % 4)
        result.append((round(time, 4), column))
        before = column
        time += beat / 2 if BUSY[0] <= time < BUSY[1] else beat
    return result


def sound(length, bpm=BPM, seed=1, song=SONG):
    """Return the music of the invented game (48 kHz, mono). The beat goes on for `song` seconds from FIRST."""
    rate = 48000
    time = np.arange(round(length * rate)) / rate
    result = np.zeros_like(time)
    random = np.random.default_rng(seed)
    beat = 60 / bpm
    notes = (220.0, 261.6, 329.6, 293.7, 392.0, 349.2, 440.0)
    for number in range(int(song / beat) + 1):
        first = round((FIRST + number * beat) * rate)
        part = np.arange(min(round(0.3 * rate), len(time) - first)) / rate
        kick = np.sin(2 * np.pi * (50 * part + 8 * (1 - np.exp(-30 * part)))) * np.exp(-14 * part)
        tone = np.sin(2 * np.pi * notes[random.integers(len(notes))] * part) * np.exp(-8 * part)
        result[first:first + len(part)] += 0.5 * kick + 0.2 * tone
        half = first + round(beat / 2 * rate)
        hat = np.arange(min(round(0.05 * rate), max(0, len(time) - half))) / rate
        result[half:half + len(hat)] += 0.12 * random.standard_normal(len(hat)) * np.exp(-80 * hat)
    return result.astype(np.float32)


def _arrow(size, column, color, fill=True):
    big = size * 4
    image = Image.new("RGBA", (big, big))
    shape = [(0.5, 0.06), (0.94, 0.5), (0.68, 0.5), (0.68, 0.92), (0.32, 0.92), (0.32, 0.5), (0.06, 0.5)]
    ImageDraw.Draw(image).polygon([(x * big, y * big) for x, y in shape],
                                  fill=(*color, 255) if fill else None, outline=(*color, 255), width=big // 16)
    return image.rotate(ROTATION[column]).resize((size, size))


def _write(path, size, fps, count, draw, sound):
    wav = path.with_suffix(".f32")
    wav.write_bytes(sound.astype(np.float32).tobytes())
    process = subprocess.Popen(
        [media.ffmpeg(), "-hide_banner", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-", "-f", "f32le", "-ar", "48000", "-ac", "1",
         "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-y", str(path)], stdin=subprocess.PIPE)
    for number in range(count):
        process.stdin.write(draw(number / fps).tobytes())
    process.stdin.close()
    failed = process.wait()
    wav.unlink()
    if failed:
        raise StepreelError(f"The demo footage could not be written: {path}")


def make(folder, scale=1.0):
    """Write screen.mp4 (landscape, 60 fps) and player.mp4 (portrait, 30 fps, other start, noisy sound)."""
    folder.mkdir(parents=True, exist_ok=True)
    length = FIRST + SONG + RESULT
    chart = steps()
    width, height = (2 * round(value * scale / 2) for value in (1280, 720))
    arrow = round(96 * scale)
    lane = [round(width / 2 + (column - 2) * arrow * 1.1) for column in range(4)]
    line = round(60 * scale)
    filled = [_arrow(arrow, column, color) for column, color in enumerate(COLORS)]
    empty = [_arrow(arrow, column, (130, 140, 165), False) for column in range(4)]
    font, small = ImageFont.load_default(round(80 * scale)), ImageFont.load_default(round(34 * scale))
    base = Image.new("RGB", (width, height), (24, 26, 44))
    ImageDraw.Draw(base).rectangle((lane[0] - arrow // 4, 0, lane[3] + arrow * 5 // 4, height), fill=(8, 9, 16))

    def text(image, value, y, used=font, color=(255, 255, 255)):
        ImageDraw.Draw(image).text((width / 2, y * height), value, font=used, fill=color, anchor="mm")

    def screen(time):
        image = base.copy()
        if time < 2:
            text(image, "DEMO SONG", 0.45)
            text(image, "an invented game", 0.6, small)
        elif time >= FIRST + SONG:
            image.paste((40, 70, 120), (0, 0, width, height))
            text(image, "RESULT", 0.25)
            text(image, f"CLEARED   STEPS {len(chart)}", 0.55, small, (255, 214, 92))
        else:
            for column in range(4):
                image.paste(empty[column], (lane[column], line), empty[column])
            for when, column in chart:
                y = line + round((when - time) * 620 * scale)
                if when > time and y < height:
                    image.paste(filled[column], (lane[column], y), filled[column])
            combo = sum(when <= time for when, _ in chart)
            if combo:
                text(image, "GREAT", 0.45, small, (119, 221, 119))
                text(image, f"{combo} COMBO", 0.53, small)
        return image

    wide, tall = (2 * round(value * scale / 2) for value in (540, 960))
    spots = [(0.22, 0.72), (0.5, 0.84), (0.5, 0.6), (0.78, 0.72)]

    def player(time):
        now = time - LEAD
        image = Image.new("RGB", (wide, tall), (52, 44, 40))
        draw = ImageDraw.Draw(image)
        half = wide * 0.13
        past = [step for step in chart if step[0] <= now]
        for column, (x, y) in enumerate(spots):
            lit = past and past[-1][1] == column and now - past[-1][0] < 0.12
            draw.rectangle((x * wide - half, y * tall - half, x * wide + half, y * tall + half),
                           fill=COLORS[column] if lit else (92, 86, 84), outline=(20, 20, 20), width=3)
        feet = [(0.42, 0.72), (0.58, 0.72)]
        for back in (2, 1):
            if len(past) >= back:
                feet[(len(past) - back) % 2] = spots[past[-back][1]]
        for x, y in feet:
            draw.line((0.5 * wide, 0.3 * tall, x * wide, y * tall), fill=(60, 80, 130), width=round(46 * scale))
            draw.ellipse((x * wide - half * 0.7, y * tall - half * 0.5, x * wide + half * 0.7, y * tall + half * 0.5),
                         fill=(235, 235, 235))
        draw.rectangle((0.36 * wide, 0.05 * tall, 0.64 * wide, 0.34 * tall), fill=(200, 90, 80))
        return image

    music = sound(length)
    _write(folder / "screen.mp4", (width, height), 60, round(length * 60), screen, music)
    room = np.convolve(music, np.ones(24) / 24, "same") * 0.5
    room = np.concatenate([np.zeros(round(LEAD * 48000), np.float32), room])
    room = room + 0.02 * np.random.default_rng(3).standard_normal(len(room))
    _write(folder / "player.mp4", (wide, tall), 30, round((length + LEAD) * 30), player, room)
    return length
