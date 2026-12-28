"""Finds the songs in a long recording by their steady beat. It only reads the recording."""

import numpy as np

from stepreel import StepreelError, analysis, media

PIECE = 600           # s of sound in memory at a time, so that the length of a recording does not matter
SHORTEST = 20         # s, anything shorter is not taken for a song
LONGEST = 240         # s, a longer song is found in parts and joined
STEP = 2.0            # s between the places where a rough part can begin or end
PRICE = 150           # how much a part has to explain before it counts as a song
BREAK = 2.0           # s between two parts that still belong to one song
REACH = (20.0, 30.0)  # s before and after a rough part in which the song can begin and end
LOOK = 0.5            # s between two looks for a border
MATCH = 0.35          # how much of its usual beat a song has to keep up to its borders
LEVEL = 0.05          # s of sound for one value of the level
QUIET = 17            # dB under the usual level of the song that count as silence
# s without the beat of the song, s of silence at the end of it, and how much of the usual beat may still be there
LOADING = (6.0, 0.3, MATCH)  # before a song
APART = (8.0, 1.0, 0.15)     # between two songs
EARLY = 40.0          # s at the start of a part that can be the preview of the song and not the song
BLUR = (0.25, 0.5, 1, 0.5, 0.25)
# Beats per second. The other tempos are twice or half as fast, so that a multiple finds them.
TEMPOS = np.arange(70 / 60, 140 / 60, 0.001)
MULTIPLES = (1, 2, 4)


class NoSong(StepreelError):
    """The recording can be read, but no song was found in it."""


def _listen(path, duration):
    """Return the new sound of each 10 ms of the whole file, the level of each LEVEL in dB, and if there is sound."""
    size = round(LEVEL * analysis.RATE)
    pieces, levels, heard = [np.zeros(0, np.float32)], [np.zeros(0)], False  # A recording can be shorter than 5 ms.
    for first in range(0, int(np.ceil(duration)), PIECE):
        samples = media.audio(path, first, min(PIECE, duration - first), analysis.RATE, 1)[:, 0]
        heard = heard or bool(np.abs(samples).max(initial=0) > 0.003)
        pieces.append(analysis.blur(analysis.onsets(samples), BLUR).astype(np.float32))
        blocks = samples[:len(samples) // size * size].reshape(-1, size)
        levels.append(10 * np.log10((blocks ** 2).mean(1) + 1e-9))
    return np.concatenate(pieces), np.concatenate(levels), heard


def _even(envelope):
    """Return the new sound with the same strength everywhere, so that a loud voice does not hide a quiet song."""
    size = round(8 / analysis.FRAME)
    if len(envelope) < size:
        return np.zeros(len(envelope))
    around = np.ones(size) / size
    mean = np.convolve(envelope, around, "same")
    spread = np.sqrt(np.maximum(np.convolve(envelope.astype(float) ** 2, around, "same") - mean ** 2, 0))
    return np.clip((envelope - mean) / (spread + 0.3 * np.median(spread) + 1e-9), -3, 3)


def _turn(beat, time):
    """Return the factor that adds up new sound at the same place of each beat."""
    return np.exp(-2j * np.pi * beat * time)


def _explained(beats):
    """Return for each end and each length, in STEPs, how much one tempo explains, and the beats per second of it.

    New sound at the same place of each beat adds up. Speech, noise, and another song cancel out in the long run.
    """
    size = round(STEP / analysis.FRAME)
    count, longest = len(beats) // size, round(LONGEST / STEP)
    best = np.full((count + 1, longest + 1), -np.inf)
    tempo = np.zeros((count + 1, longest + 1))
    blocks = beats[:count * size].reshape(count, size)
    inside, starts = np.arange(size) * analysis.FRAME, np.arange(count) * STEP
    for tempos in np.array_split(TEMPOS, 12):  # In parts, to need less memory.
        sums = []
        for multiple in MULTIPLES:
            turned = blocks @ _turn(multiple * tempos, inside[:, None]) * _turn(multiple * tempos, starts[:, None])
            sums.append(np.concatenate([np.zeros((1, len(tempos))), np.cumsum(turned, 0)]).astype(np.complex64))
        for length in range(round(SHORTEST / STEP) - 1, min(longest, count) + 1):
            power = sum(np.abs(total[length:] - total[:-length]) ** 2 for total in sums) / (length * size)
            at = power.argmax(1)
            value = power[np.arange(len(at)), at]
            better = value > best[length:, length]
            best[length:, length][better] = value[better]
            tempo[length:, length][better] = tempos[at[better]]
    return best, tempo


def _rough(beats):
    """Return (start, end, beats per second) of the parts that together explain the most, each for its PRICE."""
    best, tempo = _explained(beats)
    total, chosen = np.zeros(len(best)), np.zeros(len(best), int)
    for end in range(1, len(best)):
        total[end] = total[end - 1]
        lengths = np.arange(1, min(end, best.shape[1] - 1) + 1)
        values = total[end - lengths] + best[end, lengths] - PRICE
        if values.max() > total[end]:
            total[end], chosen[end] = values.max(), lengths[values.argmax()]
    parts, end = [], len(best) - 1
    while end > 0:
        length = chosen[end]
        if length:
            parts.append(((end - length) * STEP, end * STEP, tempo[end, length]))
        end -= max(1, length)
    return parts[::-1]


def _match(beats, tempo, first, last, start, end):
    """Return for each 10 ms from `first` to `last` how well it fits the beat of the song from `start` to `end`."""
    def cut(low, high):
        low = round(low / analysis.FRAME)
        part = beats[low:round(high / analysis.FRAME)]
        return part, (low + np.arange(len(part))) * analysis.FRAME

    (song, inside), (sound, time) = cut(start, end), cut(first, last)
    return sum((np.conj((song * _turn(multiple * tempo, inside)).mean()) * sound * _turn(multiple * tempo, time)).real
               for multiple in MULTIPLES)


def _borders(beats, start, end, tempo, first, last):
    """Return the start and end between `first` and `last` of what fits the beat of a rough part, and its tempo."""
    first, last = max(first, start - REACH[0]), min(last, end + REACH[1])
    # A small error in the tempo adds up over a whole song.
    finer = tempo + np.arange(-10, 11) * 0.0001
    tempo = finer[np.argmax([_match(beats, value, start, end, start, end).mean() for value in finer])]
    size = round(LOOK / analysis.FRAME)
    for _ in range(3):
        fit = _match(beats, tempo, first, last, start, end)
        fit = fit[:len(fit) // size * size].reshape(-1, size).mean(1)
        time = first + np.arange(len(fit)) * LOOK
        fit = fit - MATCH * fit[(time >= start) & (time < end)].mean()
        # The part with the largest sum: a weak place inside a song costs less than the rest of the song brings.
        total = np.concatenate([[0], np.cumsum(fit)])
        lowest = np.minimum.accumulate(total)
        stop = int(np.argmax(total - lowest))
        begin = int(np.argmin(total[:stop + 1]))
        start, end = first + begin * LOOK, first + stop * LOOK
    return start, end, tempo


def _returns(beats, levels, song, first, last, pause, silence, match):
    """Return where from `first` to `last` the sound comes back after silence, with no beat of the song in the pause."""
    start, end, tempo = song
    begin = max(0.0, first - pause)
    # The end of the part is the song for sure, the start of it can be the preview.
    fit = _match(beats, tempo, begin, end, start + 0.2 * (end - start), end)
    usual = fit[round(max(0.0, start - begin) / analysis.FRAME):].mean()
    quiet = levels < np.median(levels[round(start / LEVEL):round(end / LEVEL)]) - QUIET
    change = np.diff(np.concatenate([[0], quiet, [0]]).astype(int))
    result = []
    for fall, rise in zip(np.flatnonzero(change == 1), np.flatnonzero(change == -1), strict=True):
        time = float(rise * LEVEL)
        if first <= time <= last and (rise - fall) * LEVEL > silence - 1e-6:
            at = round((time - begin) / analysis.FRAME)
            before = fit[max(0, at - round(pause / analysis.FRAME)):at]
            if not len(before) or before.mean() < match * usual:
                result.append(time)
    return result


def _split(beats, levels, parts):
    """Return the parts, cut where two songs have the same tempo and by chance the same place of the beat."""
    result = []
    for start, end, tempo in parts:
        for time in _returns(beats, levels, (start, end, tempo), start + SHORTEST, end - SHORTEST, *APART):
            if time - start >= SHORTEST:
                result.append((start, time, tempo))
                start = time
        result.append((start, end, tempo))
    return result


def _loaded(beats, levels, song, first):
    """Return where the song begins after the game has loaded it, or its start when that cannot be heard.

    Before a song, the game can play a preview of it with the same beat. Then it shows the title, and is silent for a
    moment. A quiet start of the song without a beat follows that silence too.
    """
    start, end, _ = song
    near = start + 1
    times = _returns(beats, levels, song, max(first, start - REACH[0]),
                     max(near, min(start + EARLY, end - 1.5 * SHORTEST)), *LOADING)
    return ([time for time in times if time > near] or times or [start])[-1]


def find(path):
    """Return (start, end) in seconds of every song in the recording, or raise why there is none."""
    info = media.probe(path)
    if not info.has_audio:
        raise NoSong("No song was found, because the recording has no sound.")
    envelope, levels, heard = _listen(path, info.duration)
    if not heard:
        raise NoSong("No song was found, because the sound of the recording is silent.")
    beats = _even(envelope)
    rough, songs = _split(beats, levels, _rough(beats)), []
    for number, (start, end, tempo) in enumerate(rough):
        # A song cannot begin before the one before it has ended.
        first = songs[-1][1] if songs else 0.0
        last = rough[number + 1][0] if number + 1 < len(rough) else len(beats) * analysis.FRAME
        start, end, tempo = _borders(beats, max(start, first), end, tempo, first, last)
        start = _loaded(beats, levels, (start, end, tempo), first)
        if songs and start - first <= BREAK:
            songs[-1] = (songs[-1][0], end)  # The tempo of the song has changed.
        else:
            songs.append((start, end))
    songs = [(start, min(info.duration, end)) for start, end in songs if end - start >= SHORTEST]
    if not songs:
        raise NoSong(f"No song was found, because no part of {SHORTEST} s or longer has a steady beat.")
    return songs
