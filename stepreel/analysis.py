"""Finds the beat, the delay between two cameras, and how much the player moves."""

import json
import math

import numpy as np

from stepreel import StepreelError, media

RATE = 16000
HOP = 160  # 10 ms
FRAME = HOP / RATE
MOTION_FPS = 15
SYNC_RATE = 8000


def blur(values, kernel):
    """Like np.convolve with "same" and an odd kernel, but as long as `values` also when the kernel is longer."""
    if not len(values):
        return values
    first = len(kernel) // 2
    return np.convolve(values, kernel)[first:first + len(values)]


def onsets(samples, window=1024, top=6200):
    """Return how much new sound up to `top` Hz starts in each 10 ms, as an array without its slow changes."""
    bins = max(2, round(top * window / RATE))
    padded = np.pad(samples, (window // 2, window))
    count = len(samples) // HOP
    strength = np.zeros(count, np.float32)
    shape = np.hanning(window).astype(np.float32)
    before = None
    for first in range(0, count, 4096):
        starts = np.arange(first, min(count, first + 4096)) * HOP
        frames = padded[starts[:, None] + np.arange(window)] * shape
        spectrum = np.log1p(100 * np.abs(np.fft.rfft(frames, axis=1))[:, 1:bins + 1]).astype(np.float32)
        previous = np.vstack([spectrum[:1] if before is None else before, spectrum[:-1]])
        strength[first:first + len(starts)] = np.maximum(0, spectrum - previous).mean(axis=1)
        before = spectrum[-1:]
    smooth = blur(strength, np.ones(41) / 41)
    return np.maximum(0, strength - smooth)


def _grid(envelope, bpm):
    """Return the best phase in seconds for this tempo, and the mean strength on its beats."""
    period = 60 / bpm / FRAME
    phases = np.arange(0, period, 1.0)
    beats = np.arange(int((len(envelope) - period) / period))
    positions = np.rint(phases[:, None] + beats * period).astype(int)
    scores = envelope[np.minimum(positions, len(envelope) - 1)].mean(axis=1)
    best = int(scores.argmax())
    return best * FRAME, float(scores[best])


def beat(samples, bpm=None):
    """Return {"bpm", "phase", "steady"}. A song that changes tempo is not steady."""
    given = bpm is not None
    envelope = onsets(samples)
    blurred = np.convolve(envelope, [0.25, 0.5, 1, 0.5, 0.25], "same")
    if not blurred.any():
        return {"bpm": bpm or 0.0, "phase": 0.0, "steady": False}
    if not given:
        size = 2 ** math.ceil(math.log2(len(blurred) * 2))
        spectrum = np.fft.rfft(blurred - blurred.mean(), size)
        correlation = np.fft.irfft(np.abs(spectrum) ** 2)[: len(blurred)]
        lags = np.arange(int(60 / 240 / FRAME), int(60 / 70 / FRAME) + 1)
        # Half and double of a tempo fit almost as well. Prefer the usual range of dance games.
        prior = np.exp(-0.5 * (np.log2(60 / (lags * FRAME) / 150) / 0.6) ** 2)
        rough = 60 / (lags[(correlation[lags] * prior).argmax()] * FRAME)
        for width, step in ((0.04, 0.1), (0.001, 0.01)):
            candidates = np.arange(rough * (1 - width), rough * (1 + width) + step, step)
            rough = max(candidates, key=lambda value: _grid(blurred, value)[1])
        bpm = round(float(rough), 2)
        if abs(bpm - round(bpm)) <= 0.05:
            bpm = float(round(bpm))
    # Cymbals are often between the beats, and the bass drum is on them. So the bass decides where the beat is.
    bass = np.convolve(onsets(samples, 512, 160), [0.25, 0.5, 1, 0.5, 0.25], "same")
    if not bass.any():
        bass = blurred
    if not given and bpm <= 120 and _grid(bass, bpm * 2)[1] > 0.8 * _grid(bass, bpm)[1]:
        bpm *= 2  # The bass drum is just as strong halfway, so this was half of the tempo.
    _, strength = _grid(blurred, bpm)
    period = 60 / bpm
    phase, _ = _grid(bass, bpm)
    # In a song with one tempo, every 15 s have their beats at the same place.
    part = int(15 / FRAME)
    shifts = []
    for first in range(0, len(blurred) - part + 1, part):
        piece = bass[first:first + part]
        local, strong = _grid(piece, bpm)
        shift = (local + first * FRAME - phase) / period
        # With another tempo, the best place is an accident, and no place is much better than the mean.
        shifts.append(abs(shift - round(shift)) if strong > 2 * piece.mean() else 0.5)
    agreeing = np.mean([shift < 0.12 for shift in shifts]) if shifts else 1.0
    steady = bool(strength > 2 * blurred.mean() and agreeing >= 0.7)
    return {"bpm": float(bpm), "phase": round(phase, 3), "steady": steady}


def _match(part, other):
    """Return the lag in samples at which `part` fits best into `other`. Every pitch counts the same (GCC-PHAT)."""
    size = 2 ** math.ceil(math.log2(len(part) + len(other)))
    spectrum = np.fft.rfft(other, size) * np.conj(np.fft.rfft(part, size))
    frequency = np.fft.rfftfreq(size, 1 / SYNC_RATE)
    strength = np.abs(spectrum)
    spectrum *= ((frequency > 80) & (frequency < 3500)) / (strength + 1e-3 * strength.mean() + 1e-12)
    correlation = np.abs(np.fft.irfft(spectrum, size))
    # Rooms and clocks blur the peak a little.
    blurred = np.convolve(correlation, np.ones(9), "same")
    lag = int(blurred.argmax())
    return lag if lag < len(other) else lag - size


def delay(reference, other):
    """Return (seconds, clear): where the sound of `reference` starts in `other`. Both at SYNC_RATE.

    Music repeats itself, so one good match proves little. Three parts are matched on their own,
    and the result is clear only when at least two of them agree.
    """
    length = min(len(reference), 20 * SYNC_RATE)
    starts = np.linspace(0, len(reference) - length, 3).astype(int)
    found = sorted((_match(reference[start:start + length], other) - start) / SYNC_RATE for start in starts)
    pairs = [(found[1] - found[0], found[0], found[1]), (found[2] - found[1], found[1], found[2])]
    distance, first, second = min(pairs)
    clear = bool(distance < 0.03 and length >= 5 * SYNC_RATE and np.abs(reference).max() > 0)
    return round((first + second) / 2, 4), clear


def motion(view, start, duration):
    """Return how much the picture moves in each second, from 0 to 1."""
    size = (96, max(16, 2 * round(96 / view.aspect / 2)))
    filters = view.filters(max(0.0, start))
    frames = media.gray_frames(view.file, start, duration, filters, size, MOTION_FPS).astype(np.int16)
    if len(frames) < 2:
        return []
    change = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    # Without the two largest changes of a second, a single flash or a cut does not count.
    seconds = [np.sort(change[i:i + MOTION_FPS]) for i in range(0, len(change), MOTION_FPS)]
    values = [float(part[:-2].mean()) if len(part) > 4 else 0.0 for part in seconds]
    top = np.percentile(values, 98) or 1.0
    return [round(min(1.0, value / top), 2) for value in values]


def _samples(path, start, duration, rate=RATE):
    return media.audio(path, start, duration, rate, 1)[:, 0]


def analyze(project):
    """Write work/analysis.json. Times are seconds of the screen footage."""
    duration = project.end - project.start
    sound = _samples(project.screen.file, project.start, duration)
    result = {"start": project.start, "end": project.end, **beat(sound, project.bpm), "offset": 0.0}
    result["phase"] = round(result["phase"] + project.start, 3)

    player = project.player
    if player and player.offset is not None:
        result["offset"] = float(player.offset)
    elif player and player.file != project.screen.file:
        info = media.probe(player.file)
        if not info.has_audio:
            raise StepreelError("The player footage has no sound. Set offset in [player].")
        offset, clear = delay(_samples(project.screen.file, project.start, duration, SYNC_RATE),
                              _samples(player.file, 0, min(info.duration, 1800), SYNC_RATE))
        if not clear:
            raise StepreelError(
                "The sound of the two files does not match clearly enough. Set offset in [player]: "
                f"the time of one moment in the player footage minus its time in the screen footage. Best guess: "
                f"{offset - project.start:.2f}")
        result["offset"] = round(offset - project.start, 4)
    if player:
        first, last = project.start + result["offset"], project.end + result["offset"]
        length = media.probe(player.file).duration
        if last <= 0 or first >= length:
            raise StepreelError("The player footage does not cover the range. Check offset in [player].")
        result["player_covers_all"] = bool(first >= -0.05 and last <= length + 0.05)
        result["motion"] = motion(player, first, duration)
    else:
        result["motion"] = motion(project.screen, project.start, duration)
    project.work.mkdir(parents=True, exist_ok=True)
    save(project.work / "analysis.json", result)
    return result


def nearest_beat(analysis, time):
    """Move a time to the nearest beat, when the tempo is known well enough."""
    if not analysis["steady"]:
        return time
    period = 60 / analysis["bpm"]
    moved = analysis["phase"] + round((time - analysis["phase"]) / period) * period
    return round(min(max(moved, analysis["start"]), analysis["end"]), 4)


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read(path, command):
    if not path.is_file():
        raise StepreelError(f"{path.name} is missing. Run first: stepreel {command}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise StepreelError(f"{path.name} cannot be read: {error}") from None
