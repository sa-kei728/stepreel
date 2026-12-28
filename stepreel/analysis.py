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
WINDOW = 8.0     # s in which the tempo of a part is estimated, for songs that change it
STEP = 1.0       # s from one window to the next
HELD = 4         # windows that have to agree before a tempo counts, so about 11 s
CHECKED = 4.0    # s of a part whose beats are compared with its grid on their own
DRIFT = 0.025    # s that the beats of such a piece may be away from the grid
SOUNDING = 0.8   # of the beats of a part have the bass drum on them
FAINT = 0.25     # of the loud bass of the song. A part whose beats are weaker than this has no bass drum
APART = 0.036    # s. Two grids of one tempo whose beats are farther apart than this do not agree
# A bass drum every three quarters of a beat and the like looks like one of these times the tempo of the song.
RATIOS = (2 / 3, 3 / 4, 4 / 5, 5 / 6, 6 / 5, 5 / 4, 4 / 3, 3 / 2)

IN_A_ROW = 8     # beats that are compared at once to see where a part leaves its grid
NEARER = 0.2     # of its strength is what a place loses a quarter of a beat away from the beat of the user
CLEAR = 1.5      # times the bass halfway. A place of the beat with a weaker bass may be half a beat off
# For a tempo that _two_thirds() raised. Below one of these, nothing moves.
DRUMMED = 1.3    # times the drum halfway
SNARED = 1.5     # times the high sounds halfway, on every other beat


def blur(values, kernel):
    """Like np.convolve with "same" and an odd kernel, but as long as `values` also when the kernel is longer."""
    if not len(values):
        return values
    first = len(kernel) // 2
    return np.convolve(values, kernel)[first:first + len(values)]


def onsets(samples, window=1024, top=6200, soft=True, bottom=0):
    """Return how much new sound from `bottom` to `top` Hz starts in each 10 ms, as an array without its slow changes.

    With `soft`, quiet sounds count almost like loud ones. Without it, a quiet sound counts little.
    """
    bins = max(2, round(top * window / RATE))
    first_bin = round(bottom * window / RATE) + 1
    padded = np.pad(samples, (window // 2, window))
    count = len(samples) // HOP
    strength = np.zeros(count, np.float32)
    shape = np.hanning(window).astype(np.float32)
    before = None
    for first in range(0, count, 4096):
        starts = np.arange(first, min(count, first + 4096)) * HOP
        frames = padded[starts[:, None] + np.arange(window)] * shape
        spectrum = np.abs(np.fft.rfft(frames, axis=1))[:, first_bin:bins + 1]
        spectrum = (np.log1p(100 * spectrum) if soft else spectrum).astype(np.float32)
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


def _envelopes(samples):
    """Return the new sound of all pitches and of the bass only, both a little blurred."""
    shape = [0.25, 0.5, 1, 0.5, 0.25]
    blurred = np.convolve(onsets(samples), shape, "same")
    bass = np.convolve(onsets(samples, 512, 160), shape, "same")
    return blurred, bass if bass.any() else blurred


def _drum(samples):
    """Return the new sound of the bass like `_envelopes`, but quiet sounds count little. That leaves the bass drum."""
    return np.convolve(onsets(samples, 512, 160, soft=False), [0.25, 0.5, 1, 0.5, 0.25], "same")


def _fit(envelope, rough, widths=((0.04, 0.1), (0.001, 0.01))):
    """Return the tempo near `rough` whose beats are the strongest."""
    for width, step in widths:
        candidates = np.arange(rough * (1 - width), rough * (1 + width) + step, step)
        rough = max(candidates, key=lambda value: _grid(envelope, value)[1])
    return float(rough)


def _rounded(bpm):
    bpm = round(bpm, 2)
    return float(round(bpm)) if abs(bpm - round(bpm)) <= 0.05 else bpm


def _tempo(blurred):
    """Estimate the tempo of a sound that is not silent."""
    size = 2 ** math.ceil(math.log2(len(blurred) * 2))
    spectrum = np.fft.rfft(blurred - blurred.mean(), size)
    correlation = np.fft.irfft(np.abs(spectrum) ** 2)[: len(blurred)]
    lags = np.arange(int(60 / 240 / FRAME), int(60 / 70 / FRAME) + 1)
    # Half and double of a tempo fit almost as well. Prefer the usual range of dance games.
    prior = np.exp(-0.5 * (np.log2(60 / (lags * FRAME) / 150) / 0.6) ** 2)
    return _fit(blurred, 60 / (lags[(correlation[lags] * prior).argmax()] * FRAME))


def _doubled(bass, bpm):
    """The bass drum is just as strong halfway, so this was half of the tempo."""
    return bpm <= 120 and _grid(bass, bpm * 2)[1] > 0.8 * _grid(bass, bpm)[1]


def _halved(low, bpm):
    """The bass drum is only on every other beat, so this was twice the tempo.

    `low` must count quiet sounds little. The cymbals of a slow song are between its beats, and a little of them is
    heard in the bass.
    """
    return bpm >= 140 and _grid(low, bpm)[1] < 0.6 * _grid(low, bpm / 2)[1]


def _two_thirds(blurred, low, bpm):
    """The beats are just as strong at one and a half times this tempo, so this was two thirds of it.

    Beats one and a half apart put the bass drum and the cymbal between the beats on each other, so they fit too.
    At one and a half times a right tempo, only one beat of three is on the drum. `low` must count quiet sounds
    little. All pitches are asked too: a bass drum in triplets alone does not make the tempo faster.
    """
    return 90 <= bpm <= 130 and all(_grid(envelope, bpm * 1.5)[1] > 0.8 * _grid(envelope, bpm)[1]
                                    for envelope in (blurred, low))


def _places(envelope, bpm, phase, step=15):
    """Return how many beats the best place of the beat is from `phase`, and how clear it is, in 15 s every `step` s."""
    part = int(15 / FRAME)
    found = []
    for first in range(0, len(envelope) - part + 1, int(step / FRAME)):
        piece = envelope[first:first + part]
        local, strong = _grid(piece, bpm)
        shift = (local + first * FRAME - phase) * bpm / 60
        found.append((shift - round(shift), strong / (piece.mean() or 1.0)))
    return np.array(found).reshape(-1, 2)


def _on_and_halfway(envelope, bpm, phase, first=0.0, last=None):
    """Return the strength of the envelope at each beat and at each place halfway, from `first` to `last` s."""
    last = (len(envelope) - 1) * FRAME if last is None else last
    strongest = _strongest(envelope)
    return [strongest[np.rint(_beats({"bpm": bpm, "phase": place}, first, last) / FRAME).astype(int)
                      .clip(0, len(strongest) - 1)] for place in (phase, phase + 30 / bpm)]


def _against_halfway(envelope, bpm, phase, first=0.0, last=None, step=1):
    """How many times as strong the envelope is on the beats as halfway between them.

    With `step` 2, only every other beat counts: the stronger half of the beats against the stronger half of the
    places halfway.
    """
    on, halfway = (max(values[start::step].mean() for start in range(step))
                   for values in _on_and_halfway(envelope, bpm, phase, first, last))
    return on / (halfway or 1.0)


def _beat_or_halfway(low, high, bpm, phase, first=0.0, last=None):
    """Whether it is clear that `phase` is the beat and not halfway, as a tempo that _two_thirds() raised needs.

    Such a song did not move before. A bass halfway that is louder than the drum passes for the drum, so the low
    sounds are not enough. A snare on every other beat is a second sign, and high sounds show it.
    """
    return (_against_halfway(low, bpm, phase, first, last) >= DRUMMED
            and _against_halfway(high, bpm, phase, first, last, 2) >= SNARED)


def _snare(samples):
    """Return the new high sound, where the bass does not reach. Quiet sounds count little, like in `_drum`."""
    return np.convolve(onsets(samples, soft=False, bottom=1000), [0.25, 0.5, 1, 0.5, 0.25], "same")


def _keeps(blurred, bpm, step=15):
    """Whether the sound as a whole has a clear beat at the same place all the time.

    It may change between the beat and the cymbals halfway, so only half beats are compared.
    """
    places = _places(blurred, bpm, 0.0, step)
    middle = np.angle(np.exp(4j * np.pi * places[:, 0]).sum()) / (4 * np.pi)
    away = (places[:, 0] - middle) * 2
    return bool(np.all((np.abs(away - np.round(away)) < 0.2) & (places[:, 1] > 2)))


def _one_beat(blurred, bass, low, bpm, phase):
    """Whether a song with a busy bass still has one tempo, and `phase` is its beat.

    Notes of the bass between the beats hide the bass drum in the bass, but the sound as a whole keeps its place.
    Which half is the beat must be clear: the bass on it has to be much stronger than halfway.
    """
    if not len(_places(blurred, bpm, phase)) or not _keeps(blurred, bpm):
        return False
    if max(np.mean(np.abs(_places(envelope, bpm, phase)[:, 0]) < 0.12) for envelope in (bass, low)) < 0.7:
        return False
    ratios = [_against_halfway(envelope, bpm, phase) for envelope in (bass, low)]
    return max(ratios) >= CLEAR and min(ratios) >= 1


def _snap(bass, low, bpm, near):
    """Return the place of the beat with the strongest bass, less than a quarter of a beat away from `near`.

    A person is seldom exact to 0.05 s, and neither is the picture. A quarter of a beat away, a note of the bass may
    be as strong as the beat. So the bass drum counts too, and of two equal places the nearer one is taken.
    """
    period = 60 / bpm / FRAME
    steps = math.ceil(period / 4) - 1
    away = np.array(sorted(range(-steps, steps + 1), key=abs))
    places = (near / FRAME + away) % period
    beats = np.arange(int((len(bass) - period) / period))
    positions = np.minimum(np.rint(places[:, None] + beats * period).astype(int), len(bass) - 1)
    heard = [envelope[positions].mean(axis=1) for envelope in (bass, low)]
    score = sum(strength / (strength.max() or 1.0) for strength in heard) * (1 - NEARER * np.abs(away) / (period / 4))
    return float(places[score.argmax()] * FRAME)


def beat(samples, bpm=None, near=None):
    """Return {"bpm", "phase", "steady", "clear"}. A song that changes tempo is not steady.

    `clear` is whether the bass alone shows that. A steady song that is not clear has a busy bass.

    The user may give the tempo, and with `near` about where one beat is, in seconds from the first sample. That
    beat is never doubted. The tempo of a song with it is doubted only when it is an estimate.
    """
    given = bpm is not None
    # Cymbals are often between the beats, and the bass drum is on them. So the bass decides where the beat is.
    blurred, bass = _envelopes(samples)
    if not blurred.any():
        return {"bpm": bpm or 0.0, "phase": 0.0, "steady": False, "clear": False}
    low = _drum(samples)
    raised = False
    if not given:
        bpm = _rounded(_tempo(blurred))
        if _doubled(bass, bpm):
            bpm *= 2
        elif _halved(low, bpm):
            bpm /= 2
        elif _two_thirds(blurred, low, bpm):
            bpm = _rounded(_fit(blurred, bpm * 1.5))
            raised = True
    if near is not None:
        # Pieces that overlap, because one with another tempo may have its beats at the same place by chance.
        steady = given or _keeps(blurred, bpm, 5)
        return {"bpm": float(bpm), "phase": round(_snap(bass, low, bpm, near), 3),
                "steady": steady, "clear": given}
    _, strength = _grid(blurred, bpm)
    phase, _ = _grid(bass, bpm)
    # In a song with one tempo, every 15 s have their beats at the same place.
    # With another tempo, the best place is an accident, and no place is much better than the mean.
    places = _places(bass, bpm, phase)
    agreeing = np.mean((np.abs(places[:, 0]) < 0.12) & (places[:, 1] > 2)) if len(places) else 1.0
    heard = strength > 2 * blurred.mean()
    clear = bool(heard and agreeing >= 0.7)
    steady = clear or bool(heard and _one_beat(blurred, bass, low, bpm, phase))
    if raised and not _beat_or_halfway(low, _snare(samples), bpm, phase):
        steady = clear = False
    return {"bpm": float(bpm), "phase": round(phase, 3), "steady": steady, "clear": clear}


def _phase(bass, low, bpm):
    """Return the place of the beat. The bass drum says which sound it is, and `bass` says when it starts."""
    rough, _ = _grid(low, bpm)
    period = 60 / bpm / FRAME
    beats = np.arange(int((len(bass) - period) / period))
    near = rough / FRAME + np.arange(-5, 6)
    positions = np.clip(np.rint(near[:, None] + beats * period).astype(int), 0, len(bass) - 1)
    return float(near[bass[positions].mean(axis=1).argmax()] * FRAME)


def _local(blurred, bass, low):
    """Return (bpm, phase, raised) of one window, or None when its beat is not clear.

    `raised` is whether _two_thirds() raised the tempo.
    """
    if not blurred.any():
        return None
    bpm = _tempo(blurred)
    # A part at half of the tempo has its cymbals where the other parts have a beat. Only the bass drum tells them
    # apart, so quiet sounds must count little here.
    raised = False
    if _doubled(low, bpm):
        bpm *= 2
    elif _halved(low, bpm):
        bpm /= 2
    elif _two_thirds(blurred, low, bpm):
        bpm = _fit(blurred, bpm * 1.5)
        raised = True
    if _grid(blurred, bpm)[1] <= 2 * blurred.mean():
        return None
    return bpm, _phase(bass, low, bpm), raised


def _off(time, section):
    """How far `time` is from the nearest beat of the section, in beats."""
    beats = (time - section["phase"]) * section["bpm"] / 60
    return abs(beats - round(beats))


def _same(one, other, time):
    """Whether two grids are one: the same tempo, and at `time` the same place of the beat."""
    period = 60 / other["bpm"]
    near = other["phase"] + round((time - other["phase"]) / period) * period
    return abs(other["bpm"] / one["bpm"] - 1) < 0.015 and _off(near, one) < 0.15


def _runs(blurred, bass, low):
    """Return the parts in which window after window has the same beat."""
    size = int(WINDOW / FRAME)
    runs, run = [], []
    for first in range(0, len(blurred) - size + 1, int(STEP / FRAME)):
        found = _local(*(envelope[first:first + size] for envelope in (blurred, bass, low)))
        here = found and {"bpm": found[0], "phase": first * FRAME + found[1], "at": first * FRAME, "raised": found[2]}
        # A tempo that slowly gets faster must not pass as one, so the whole run is compared too.
        if run and not (here and _same(run[-1], here, here["at"] + WINDOW / 2)
                        and abs(here["bpm"] / np.median([item["bpm"] for item in run]) - 1) < 0.01):
            runs.append(run)
            run = []
        if here:
            run.append(here)
    return [run for run in runs + [run] if len(run) >= HELD]


def _refit(blurred, bass, low, section, first, last):
    """Set the tempo and the phase of a section from the sound between `first` and `last` seconds."""
    start = max(0, round(first / FRAME))
    piece = slice(start, round(last / FRAME))
    section["bpm"] = _rounded(_fit(blurred[piece], section["bpm"], ((0.008, 0.01),)))
    section["phase"] = start * FRAME + _phase(bass[piece], low[piece], section["bpm"])


def _beats(section, first, last):
    period = 60 / section["bpm"]
    numbers = np.arange(math.ceil((first - section["phase"]) / period),
                        math.floor((last - section["phase"]) / period) + 1)
    return section["phase"] + numbers * period


def _strongest(low):
    """The strongest within 20 ms of each moment."""
    return np.max([np.roll(low, shift) for shift in range(-2, 3)], axis=0)


def _holds(low, section):
    """Whether the bass drum is on the grid of the section, and stays there. `low` is the bass of the whole song.

    Hits at random times are on many beats of some grid by chance, but not on almost all of them. A tempo that
    slowly changes drifts away from its grid. In a break without the bass drum, a little of the cymbals is heard in
    the bass, often half a beat away from the beat. That is faint beside the bass drum in the rest of the song.
    """
    times = _beats(section, section["from"], section["to"])
    at = np.clip(np.rint(times / FRAME).astype(int), 0, len(low) - 1)
    heard = _strongest(low)[at]
    usual = np.median(heard)
    if not usual or usual < FAINT * np.percentile(low, 99) or np.mean(heard > 0.5 * usual) < SOUNDING:
        return False
    away = {}
    for time, strength in zip(times, heard, strict=True):
        first = max(0, round(time / FRAME) - 8)
        near = low[first:round(time / FRAME) + 9]
        if strength > 0.5 * usual and len(near):
            away.setdefault(int((time - section["from"]) / CHECKED), []).append((first + near.argmax()) * FRAME - time)
    # The peaks may be a little before or after the grid everywhere. Only a change of that counts.
    usual_away = np.median([value for found in away.values() for value in found])
    return all(abs(np.median(found) - usual_away) <= DRIFT for found in away.values() if len(found) >= 3)


def _border(low, one, other):
    """End the section `one` and begin `other`, at the beat that explains the bass drum between them best."""
    first, last = (one["first"] + one["last"]) / 2, (other["first"] + other["last"]) / 2
    # The strongest within 20 ms, so that a beat of both grids is equally strong on both.
    near = _strongest(low)
    sides = []
    for section in (one, other):
        times = _beats(section, first, last)
        heard = near[np.clip(np.rint(times / FRAME).astype(int), 0, len(low) - 1)]
        usual = np.median(near[np.clip(np.rint(_beats(section, section["first"], section["last"]) / FRAME)
                                       .astype(int), 0, len(low) - 1)]) or 1.0
        sides.append((times, np.minimum(heard / usual, 1.0)))
    (before, early), (after, late) = sides
    borders = np.unique(np.concatenate([before, after]))
    # A beat that sounds counts for its grid, and a beat of the grid without a sound against it.
    # Both grids often share a beat. It counts for one side only, also when the two differ by rounding.
    scores = [(early[before < time - 0.05] - 0.5).sum() + (late[after >= time - 0.05] - 0.5).sum()
              for time in borders]
    # Where two places explain it about as well, the faster grid gets the shorter share: a beat of the slower one
    # is seldom wrong, but the faster one may put a beat on a cymbal.
    near = borders[np.array(scores) >= max(scores) - 0.25]
    border = float(near[0] if one["bpm"] > other["bpm"] else near[-1])

    def reach(times, strength):
        """Go towards the border until two beats in a row are silent."""
        found, silent = times[0] if len(times) else border, 0
        for time, value in zip(times, strength, strict=True):
            silent = 0 if value > 0.35 else silent + 1
            if silent == 2:
                break
            if not silent:
                found = time
        return float(found)

    end = reach(before[before <= border], early[before <= border])
    begin = reach(after[after >= border][::-1], late[after >= border][::-1])
    if begin - end <= 120 / min(one["bpm"], other["bpm"]) + 0.05:
        end = begin = border
    one["to"], other["from"] = end, begin


def _trim(low, section):
    """End a part where the beat moves off its grid, or falls silent. `low` is the bass of the whole song.

    The windows at an end of a part may reach into a part with another tempo, which was not found. Notes between the
    beats are normal in a busy bass, so single sounds tell nothing. But over some beats in a row, no other place
    in the beat may be clearly stronger than the beat itself.
    """
    times = _beats(section, section["from"], section["to"])
    if len(times) < IN_A_ROW:
        return
    period = 60 / section["bpm"]
    places = np.arange(round(period / FRAME)) * FRAME
    heard = _strongest(low)[np.clip(np.rint((times[:, None] + places) / FRAME).astype(int), 0, len(low) - 1)]
    usual = np.median(heard[:, 0])
    # One very loud sound must not decide for all the beats around it.
    heard = np.minimum(heard, 1.5 * usual)
    # A row for each beat from which IN_A_ROW beats follow, and a column for each place in the beat.
    means = np.array([heard[first:first + IN_A_ROW].mean(axis=0) for first in range(len(times) - IN_A_ROW + 1)])
    best = means.argmax(axis=1)
    away = np.minimum(best, len(places) - best) / len(places)
    left = (means[:, 0] < 0.5 * usual) | (away > 0.15) & (means.max(axis=1) > 1.15 * means[:, 0])
    # Go from the middle to each end. The first beats that left the grid may have left it at once.
    middle = (section["from"] + section["to"]) / 2
    after = [first for first in np.flatnonzero(left) if times[first] >= middle]
    before = [first + IN_A_ROW - 1 for first in np.flatnonzero(left) if times[first + IN_A_ROW - 1] < middle]
    if after:
        section["to"] = float(times[after[0]])
    if before:
        section["from"] = float(times[before[-1]])


def _apart(part, other):
    """How many seconds the two grids are apart in the time of `part`, at most beats of the slower one."""
    slow, fast = sorted((part, other), key=lambda grid: grid["bpm"])
    times = _beats(slow, part["from"], part["to"])
    return float(np.median([_off(time, fast) * 60 / fast["bpm"] for time in times])) if len(times) else 0.0


def _sure(samples, low, sections, found):
    """Leave out of the parts in `found` what a tempo that _two_thirds() raised may get wrong.

    `sections` are all parts that were heard. A raised part has to be clear about its beat. Without the raise, it
    would not be there, and with only one other part, that one was not used either. Such a part has to be clear too,
    and must not be at twice its tempo. With a snare on every other beat, the beats between are quieter in the high
    sounds than the cymbals halfway. At twice the tempo, the cymbals are on those beats.
    """
    if not any(section["raised"] for section in sections):
        return found
    lone = sum(not section["raised"] for section in sections) < 2
    high = _snare(samples)

    def clear(part):
        if not (part["raised"] or lone):
            return True
        grid = (part["bpm"], part["phase"], part["from"], part["to"])
        if not _beat_or_halfway(low, high, *grid):
            return False
        on, halfway = _on_and_halfway(high, *grid)
        return part["raised"] or min(on[0::2].mean(), on[1::2].mean()) < halfway.mean()

    return [part for part in found if clear(part)]


def _near(value, target, within=0.015):
    return abs(value / target - 1) < within


def _doubtful(part, parts, song):
    """Whether a part of a song that is not steady as a whole cannot be trusted.

    A low sound between the beats makes a part with the right tempo and the wrong place, and a pattern of the bass
    drum makes a part with a tempo that the song does not have. Both sound like a clear beat inside the part.
    """
    ratio = part["bpm"] / song["bpm"]
    if any(_near(ratio, other, 0.01) for other in RATIOS):
        return True
    if any(_near(ratio, times) for times in (0.5, 1, 2)) and _apart(part, song) > APART:
        return True
    # Which of two places of one tempo is the beat is not known.
    return any(_near(other["bpm"], part["bpm"]) and max(_apart(part, other), _apart(other, part)) > APART
               for other in parts)


def _trusted(low, sections, song):
    """Return the parts whose beat is clear, and fits what beat() found for the whole song."""
    sections = [section for section in sections if _holds(low, section)]
    if not song["steady"]:
        return [section for section in sections if not _doubtful(section, sections, song)]
    if not song["clear"]:
        # The busy bass of such a song also makes parts with its tempo and the wrong place. The song knows better.
        return [section for section in sections if not _near(section["bpm"], song["bpm"])]
    return sections


def tempos(samples, song=None):
    """Return [{"from", "to", "bpm", "phase"}] for a song whose beat changes, else an empty list.

    `song` is what beat() found for the whole song. When that is not steady, a part has to pass more checks.

    Seconds count from the first sample. Between two parts, and in a part without a clear beat, there is no entry.
    A part that is shorter than about 11 s is not found. When parts were heard but none can be used because of a
    raised tempo, `song` is changed to not steady.
    """
    song = song or beat(samples)
    blurred, bass = _envelopes(samples)
    low = _drum(samples)
    length = len(samples) / RATE
    sections = []
    for run in _runs(blurred, bass, low):
        section = {"bpm": float(np.median([item["bpm"] for item in run])), "phase": 0.0,
                   "first": run[0]["at"], "last": run[-1]["at"] + WINDOW,
                   "raised": sum(item["raised"] for item in run) > len(run) / 2}
        _refit(blurred, bass, low, section, section["first"], section["last"])
        if sections and _same(sections[-1], section, section["first"]):
            sections[-1]["last"] = section["last"]
            sections[-1]["raised"] |= section["raised"]
        else:
            sections.append(section)
    if len(sections) < 2:
        return []
    heard = list(sections)
    # A window at an end of the song may hold silence, so the outer parts reach as far as the song.
    for section in sections:
        section["from"], section["to"] = section["first"], section["last"]
    if sections[0]["from"] < WINDOW:
        sections[0]["from"] = 0.0
    if sections[-1]["to"] > length - WINDOW:
        sections[-1]["to"] = length
    for one, other in zip(sections, sections[1:], strict=False):
        _border(low, one, other)
    # A part that its neighbours left too short to check is dropped.
    sections = [section for section in sections if section["to"] - section["from"] >= WINDOW]
    for section in sections:
        _refit(blurred, bass, low, section, section["from"], section["to"])
    sections = _trusted(low, sections, song)
    if not song["steady"]:
        # Only parts that were trusted as a whole. The rest of a wrong part may pass the checks by chance.
        for section in sections:
            _trim(low, section)
        sections = [section for section in sections if section["to"] - section["from"] >= WINDOW]
        for section in sections:
            _refit(blurred, bass, low, section, section["from"], section["to"])
        sections = _trusted(low, sections, song)
    sections = _sure(samples, low, heard, sections)
    if not sections and any(section["raised"] for section in heard):
        # Another tempo was heard, so the grid of the whole song must not take the place of the parts.
        song["steady"] = False
    return [{key: round(float(section[key]), 3) for key in ("from", "to", "bpm", "phase")} for section in sections]


def _on_beats_of(part, song):
    """Whether every beat of the part is a beat of the whole song: the same or half the tempo, at the same place."""
    if not any(abs(part["bpm"] * times / song["bpm"] - 1) < 0.015 for times in (1, 2)):
        return False
    return all(_off(beat, song) * 60 / song["bpm"] <= 0.03 for beat in _beats(part, part["from"], part["to"]))


def _over_song(parts, song, length):
    """Give a steady song its own grid everywhere, except in the parts at half of its tempo.

    Return an empty list when there is no such part, so that the grid of the whole song is all there is.
    """
    period = 60 / song["bpm"]
    whole = {"bpm": song["bpm"], "phase": song["phase"]}
    result, at = [], 0.0
    for part in parts:
        if part["bpm"] > 0.75 * song["bpm"]:
            continue
        if part["from"] > at:
            result.append({"from": at, "to": part["from"], **whole})
        # Every other beat of the whole song, which is more exact than the grid of the part.
        phase = song["phase"] + round((part["phase"] - song["phase"]) / period) * period
        result.append({**part, "bpm": song["bpm"] / 2, "phase": round(phase, 3)})
        at = part["to"]
    if result and at < length:
        result.append({"from": at, "to": round(length, 3), **whole})
    return result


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
    result = {"start": project.start, "end": project.end, "offset": 0.0,
              **beat(sound, project.bpm, None if project.beat is None else project.beat - project.start)}
    # A tempo that the user gives holds for the whole song.
    parts = [] if project.bpm else tempos(sound, result)
    # Parts whose beats are all beats of a steady song leave no doubt about the rest of it.
    result["one_grid"] = result["steady"] and all(_on_beats_of(part, result) for part in parts)
    if result["steady"] and not result["clear"] and not result["one_grid"]:
        # A part with another tempo is heard, so the song may only have looked like one tempo.
        result["steady"], parts = False, []
    if project.beat is not None and not result["steady"]:
        # Only the user knows where the beat is, and one beat does not tell that for parts with their own tempo.
        parts = []
    if result["one_grid"]:
        parts = _over_song(parts, result, duration)
    result["phase"] = round(result["phase"] + project.start, 3)
    result["tempos"] = [{**part, **{key: round(part[key] + project.start, 3) for key in ("from", "to", "phase")}}
                        for part in parts]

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
    """Move a time to the nearest beat, when the beat is known well enough at this time."""
    parts = analysis.get("tempos")
    if not parts:
        if not analysis["steady"]:
            return time
        parts = [{"from": -math.inf, "to": math.inf, "bpm": analysis["bpm"], "phase": analysis["phase"]}]
    found = []
    for part in parts:
        period = 60 / part["bpm"]
        if not part["from"] - period / 2 <= time <= part["to"] + period / 2:
            continue
        number = round((time - part["phase"]) / period)
        beats = (part["phase"] + (number + step) * period for step in (-1, 0, 1))
        # A beat at a border may be a few milliseconds on the other side of it.
        found += [beat for beat in beats if part["from"] - 0.03 <= beat <= part["to"] + 0.03]
    if not found:
        return time
    moved = min(found, key=lambda beat: abs(beat - time))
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
