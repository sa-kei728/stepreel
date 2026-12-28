"""Finds the songs in a long recording by their steady beat. It only reads the recording."""

import numpy as np

from stepreel import StepreelError, analysis, media

PIECE = 600      # s of sound in memory at a time, so that the length of a recording does not matter
WINDOW = 8.0     # s around a moment in which the beat has to repeat
HOP = 0.5        # s between two looks
REPEATS = 0.35   # how much of the new sound has to come back after one beat and after two
BREAK = 2.0      # s without a beat that do not end a song
SHORTEST = 20    # s, anything shorter is not taken for a song
REACH = 8.0      # s around a rough border in which the first or last beat is looked for
BLUR = (0.25, 0.5, 1, 0.5, 0.25)


class NoSong(StepreelError):
    """The recording can be read, but no song was found in it."""


def _envelope(path, duration):
    """Return the new sound of each 10 ms of the whole file, and whether there is any sound at all."""
    pieces, heard = [np.zeros(0, np.float32)], False  # A recording can be shorter than 5 ms.
    for first in range(0, int(np.ceil(duration)), PIECE):
        samples = media.audio(path, first, min(PIECE, duration - first), analysis.RATE, 1)[:, 0]
        heard = heard or bool(np.abs(samples).max(initial=0) > 0.003)
        pieces.append(analysis.blur(analysis.onsets(samples), BLUR).astype(np.float32))
    return np.concatenate(pieces), heard


def _repetition(envelope):
    """Return for every HOP how strongly the sound around it repeats at the tempo of a song, about 0 to 1."""
    window, hop = round(WINDOW / analysis.FRAME), round(HOP / analysis.FRAME)
    lags = np.arange(int(60 / 240 / analysis.FRAME), int(60 / 70 / analysis.FRAME) + 1)
    longest = 2 * lags[-1] + 3
    padded = np.pad(envelope, (window // 2, window))
    result = []
    for center in range(0, len(envelope), hop):
        part = padded[center:center + window]
        part = part - part.mean()
        correlation = np.fft.irfft(np.abs(np.fft.rfft(part, 2 * window)) ** 2)[:longest]
        if correlation[0] < 1e-6:
            result.append(0.0)
            continue
        correlation *= window / (window - np.arange(longest)) / correlation[0]
        # Both after one beat and after two: talk can repeat once by chance, but seldom twice.
        near = np.maximum.reduce([correlation[lags - 1], correlation[lags], correlation[lags + 1]])
        far = np.maximum.reduce([correlation[2 * lags + step] for step in (-2, -1, 0, 1, 2)])
        result.append(float(np.minimum(near, far).max()))
    return np.array(result)


def _rough(score):
    """Return (start, end) in seconds of the parts with a beat."""
    parts = []
    for index in np.flatnonzero(score >= REPEATS):
        time = float(index) * HOP
        if parts and time - parts[-1][1] <= BREAK:
            parts[-1][1] = time
        else:
            parts.append([time, time])
    return [(start, end) for start, end in parts if end - start >= SHORTEST - WINDOW / 2]


def _border(path, envelope, start, end, last):
    """Return the exact start of a rough part, or its end with `last`.

    The tempo of the 20 s next to the border gives the places of its beats. From outside, the first place where
    7 of 8 beats sound is the border. Speech and noise do not hit that many by chance.
    """
    length = min(20.0, end - start - 4)
    inside = end - 2 - length if last else start + 2
    found = analysis.beat(media.audio(path, inside, length, analysis.RATE, 1)[:, 0])
    rough = end if last else start
    if not found["bpm"]:
        return rough
    period, origin = 60 / found["bpm"], inside + found["phase"]

    def strength(time):
        at = round(time / analysis.FRAME)
        return float(envelope[max(0, at - 3):max(0, at + 4)].max(initial=0))

    usual = np.median([strength(time) for time in np.arange(origin, inside + length, period)])
    numbers = np.arange(np.ceil((rough - REACH - origin) / period), np.floor((rough + REACH - origin) / period) + 1)
    if last:
        numbers = numbers[::-1]
    step = -period if last else period
    for number in numbers:
        time = origin + number * period
        beats = [strength(time + step * count) > 0.35 * usual for count in range(8)]
        if beats[0] and sum(beats) >= 7:
            # The last beat of a song still sounds until the next one would come.
            return float(time + period if last else time)
    return rough


def find(path):
    """Return (start, end) in seconds of every song in the recording, or raise why there is none."""
    info = media.probe(path)
    if not info.has_audio:
        raise NoSong("No song was found, because the recording has no sound.")
    envelope, heard = _envelope(path, info.duration)
    if not heard:
        raise NoSong("No song was found, because the sound of the recording is silent.")
    songs = []
    for start, end in _rough(_repetition(envelope)):
        # A song cannot begin before the one before it has ended.
        first = max(songs[-1][1] if songs else 0.0, _border(path, envelope, start, end, False))
        stop = min(info.duration, _border(path, envelope, start, end, True))
        if stop - first >= SHORTEST:
            songs.append((first, stop))
    if not songs:
        raise NoSong(f"No song was found, because no part of {SHORTEST} s or longer has a steady beat.")
    return songs
