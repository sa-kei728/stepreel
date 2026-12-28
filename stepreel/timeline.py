"""Decides when each narration is heard, and mixes the sound."""

import math
from dataclasses import dataclass, field

import numpy as np

from stepreel import StepreelError, media

RATE = 48000
GAP = 0.25
TAIL = 0.5
DUCK = 10 ** (-11 / 20)
REPLAY = 10 ** (-6 / 20)
VOICE = -20.0  # LUFS of the voices that level() returns


@dataclass
class Line:
    text: str
    start: float  # seconds from the start of the segment in the finished video
    end: float
    samples: np.ndarray


@dataclass
class Clip:
    segment: dict
    frames: int
    fps: int
    begin: float = 0.0  # seconds from the start of the video
    lines: list = field(default_factory=list)

    @property
    def duration(self):
        return self.frames / self.fps


def place(segment, voices, fps):
    """Place the voices in one segment. The play never gets longer; other segments wait for the voice."""
    speed = segment["speed"]
    natural = (segment["end"] - segment["start"]) / speed
    starts, free = [], 0.0
    lengths = [len(voice) / RATE for voice in voices]
    for line, length in zip(segment["narration"], lengths, strict=True):
        start = max((line["at"] - segment["start"]) / speed, free)
        starts.append(start)
        free = start + length + GAP
    if starts and segment["kind"] == "play":
        limit = natural
        for i in reversed(range(len(starts))):
            starts[i] = min(starts[i], limit - lengths[i])
            limit = starts[i] - GAP
        if starts[0] < 0:
            raise StepreelError("The narration of the play is longer than the play. Shorten it in work/plan.json.")
    lines = [Line(line["text"], start, start + length, voice)
             for line, start, length, voice in zip(segment["narration"], starts, lengths, voices, strict=True)]
    needed = natural
    if lines and segment["kind"] != "play":
        needed = max(natural, lines[-1].end + TAIL)
    return Clip(segment, math.ceil(round(needed * fps, 3)), fps, lines=lines)


def build(plan, voices, fps):
    clips, begin, used = [], 0.0, 0
    for segment in plan["segments"]:
        count = len(segment["narration"])
        clip = place(segment, voices[used:used + count], fps)
        clip.begin = begin
        clips.append(clip)
        begin += clip.duration
        used += count
    return clips


def duck(count, intervals):
    """Return the volume of the game for each sample: lower while somebody speaks, with soft borders."""
    points = [(0.0, 1.0)]
    merged = []
    for start, end in intervals:
        if merged and start - merged[-1][1] < 0.6:
            merged[-1][1] = end
        else:
            merged.append([start, end])
    for start, end in merged:
        points += [(start - 0.15, 1.0), (start, DUCK), (end, DUCK), (end + 0.35, 1.0)]
    times, values = zip(*points, strict=True)
    return np.interp(np.arange(count) / RATE, times, values).astype(np.float32)


def level(samples, target=0.1):
    """Bring a voice to a fixed loudness, so that engines and the game do not differ too much."""
    loud = samples[np.abs(samples) > 0.01]
    if not len(loud):
        return samples
    return samples * min(target / float(np.sqrt(np.mean(loud ** 2))), 0.95 / float(np.abs(samples).max()))


def game_gain(project, clips):
    """Return the factor that makes the song as loud as the voices. Footage is often much quieter than they are."""
    plays = [clip.segment for clip in clips if clip.segment["kind"] == "play"]
    if not plays:
        return 1.0
    start = max(0.0, min(play["start"] for play in plays))
    song = media.loudness(project.screen.file, start, max(play["end"] for play in plays) - start)
    return 10 ** (min(30.0, VOICE - song) / 20)


def mix(project, clips):
    """Return the sound of the whole video as (n, 2) samples. One frame is a whole number of samples."""
    gain = game_gain(project, clips)
    parts = []
    for clip in clips:
        count = clip.frames * RATE // clip.fps
        game = np.zeros((count, 2), np.float32)
        segment = clip.segment
        if segment["kind"] != "card":
            sound = media.audio(project.screen.file, segment["start"], segment["end"] - segment["start"],
                                tempo=segment["speed"])[:count]
            if segment["kind"] == "replay":
                sound = sound * REPLAY
            fade = min(1440, len(sound) // 2)  # 30 ms, against clicks at the borders
            ramp = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
            sound = sound * gain
            sound[:fade] *= ramp
            sound[-fade:] *= ramp[::-1]
            game[:len(sound)] = sound
        game *= duck(count, [(line.start, line.end) for line in clip.lines])[:, None]
        for line in clip.lines:
            first = round(line.start * RATE)
            voice = level(line.samples)[: count - first]
            game[first:first + len(voice)] += voice[:, None]
        parts.append(game)
    return np.concatenate(parts)
