"""Everything that reads media files through ffmpeg."""

import io
import json
import re
import subprocess
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from stepreel import StepreelError


@cache
def ffmpeg():
    return imageio_ffmpeg.get_ffmpeg_exe()


def run(args, stdin=None):
    """Run ffmpeg and return its standard output. Its last messages become the error."""
    done = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-v", "error", *map(str, args)],
                          input=stdin, capture_output=True)
    if done.returncode:
        message = done.stderr.decode("utf-8", "replace").strip()[-1500:]
        raise StepreelError(f"ffmpeg failed: {message}")
    return done.stdout


@dataclass(frozen=True)
class Info:
    duration: float
    width: int
    height: int
    has_audio: bool
    hdr: bool


@cache
def probe(path):
    path = Path(path)
    if not path.is_file():
        raise StepreelError(f"The file does not exist: {path}")
    done = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", str(path)], capture_output=True)
    text = done.stderr.decode("utf-8", "replace")
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    if not duration or "Video:" not in text:
        raise StepreelError(f"This is not a video that ffmpeg can read: {path}")
    hours, minutes, seconds = duration.groups()
    # A decoded frame has the size after the rotation that phones store beside the picture.
    size = frame(path, 0).size
    return Info(int(hours) * 3600 + int(minutes) * 60 + float(seconds), *size, "Audio:" in text,
                "arib-std-b67" in text or "smpte2084" in text)


def frame(path, time):
    data = run(["-ss", f"{time:.3f}", "-i", path, "-frames:v", 1, "-f", "image2pipe", "-c:v", "png", "-"])
    if not data:
        raise StepreelError(f"There is no picture at {time:.1f} s in {path}")
    return Image.open(io.BytesIO(data)).convert("RGB")


def audio(path, start, duration, rate=48000, channels=2, tempo=1.0):
    """Return samples as float32 with the shape (n, channels). Silence fills what the file does not have."""
    count = round(duration / tempo * rate)
    filters = []
    while tempo < 0.5:
        filters.append("atempo=0.5")
        tempo /= 0.5
    if tempo != 1.0:
        filters.append(f"atempo={tempo}")
    lead = max(0.0, -start)
    data = run(["-ss", f"{max(0.0, start):.6f}", "-t", f"{duration - lead:.6f}", "-i", path, "-vn",
                *(["-af", ",".join(filters)] if filters else []),
                "-ac", channels, "-ar", rate, "-f", "f32le", "-"])
    samples = np.frombuffer(data, np.float32).reshape(-1, channels)
    result = np.zeros((count, channels), np.float32)
    first = round(lead * rate)
    samples = samples[: max(0, count - first)]
    result[first:first + len(samples)] = samples
    return result


def loudness(path, start=0.0, duration=None, filters=None):
    """Return the integrated loudness in LUFS. Silence has minus infinity."""
    chain = [*([filters] if filters else []), "loudnorm=print_format=json"]
    part = ["-ss", f"{start:.6f}", *(["-t", f"{duration:.6f}"] if duration else [])]
    done = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", *part, "-i", str(path), "-vn",
                           "-af", ",".join(chain), "-f", "null", "-"], capture_output=True)
    found = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", done.stderr.decode("utf-8", "replace"))
    if not found:
        raise StepreelError("The loudness of the sound could not be measured")
    return float(json.loads(found.group())["input_i"])


def gray_frames(path, start, duration, filters, size, fps):
    """Return small grey pictures as an array with the shape (n, height, width)."""
    width, height = size
    chain = ",".join([f"fps={fps}", *filters, f"scale={width}:{height}", "format=gray"])
    data = run(["-ss", f"{max(0.0, start):.3f}", "-t", f"{duration:.3f}", "-i", path, "-an",
                "-vf", chain, "-f", "rawvideo", "-"])
    return np.frombuffer(data, np.uint8).reshape(-1, height, width)
