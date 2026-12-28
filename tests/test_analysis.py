from dataclasses import replace

import numpy as np
import pytest

from stepreel import analysis, cli, demo
from stepreel import plan as plans


def drums(bpm, phase, length=45):
    """A bass drum on each beat, and a quieter cymbal between the beats."""
    random = np.random.default_rng(0)
    result = 0.02 * random.standard_normal(int(length * analysis.RATE))
    part = np.arange(4000) / analysis.RATE
    kick = 0.6 * np.sin(2 * np.pi * 55 * part) * np.exp(-14 * part)
    for number in range(int((length - phase - 0.3) * bpm / 30)):
        first = int((phase + number * 30 / bpm) * analysis.RATE)
        hat = 0.3 * random.standard_normal(4000) * np.exp(-60 * part)
        result[first:first + 4000] += hat if number % 2 else kick
    return result.astype(np.float32)


@pytest.mark.parametrize("bpm", [90, 128, 150, 172.5, 200, 220])
def test_tempo_and_place_of_the_beat(bpm):
    found = analysis.beat(drums(bpm, 0.31))
    assert found["steady"]
    assert found["bpm"] == pytest.approx(bpm, abs=0.1)
    away = (found["phase"] - 0.31) * bpm / 60
    assert abs(away - round(away)) * 60 / bpm < 0.02


def test_song_that_changes_tempo_is_not_steady():
    found = analysis.beat(np.concatenate([drums(140, 0.1, 30), drums(190, 0.1, 30)]))
    assert not found["steady"]
    assert analysis.nearest_beat({**found, "start": 0, "end": 60}, 12.3456) == 12.3456


def test_silence_has_no_tempo():
    assert not analysis.beat(np.zeros(20 * analysis.RATE, np.float32))["steady"]


def test_two_cameras_are_matched_within_one_picture(studied):
    assert studied["offset"] == pytest.approx(demo.LEAD, abs=1 / 60)


def test_footage_of_another_song_is_refused():
    random = np.random.default_rng(5)
    one, other = (random.standard_normal(40 * analysis.SYNC_RATE).astype(np.float32) for _ in range(2))
    assert not analysis.delay(one, other)[1]


def test_demo_beat(studied):
    assert studied["bpm"] == demo.BPM
    away = (studied["phase"] - demo.FIRST) * demo.BPM / 60
    assert abs(away - round(away)) * 60 / demo.BPM < 0.02


def test_movement_is_highest_in_the_busy_part(studied):
    motion = studied["motion"]
    busy = np.mean(motion[int(demo.BUSY[0]):int(demo.BUSY[1])])
    assert busy > 1.3 * np.mean(motion[int(demo.FIRST) + 1:int(demo.BUSY[0])]) > 0


def changing_song(tempos, cymbal=0.3, start=0.31):
    """A song of parts (BPM, beats) without a gap: a bass drum on each beat, and a cymbal between the beats.

    Return the sound, the times of the beats, and the times at which the tempo changes.
    """
    random = np.random.default_rng(0)
    beats, changes, time = [], [], start
    for bpm, count in tempos:
        changes.append(time)
        beats += [(time + number * 60 / bpm, 60 / bpm) for number in range(count)]
        time += count * 60 / bpm
    result = 0.02 * random.standard_normal(int((time + 0.5) * analysis.RATE))
    part = np.arange(4000) / analysis.RATE
    for beat, period in beats:
        for at, sound in ((beat, 0.6 * np.sin(2 * np.pi * 55 * part) * np.exp(-14 * part)),
                          (beat + period / 2, cymbal * random.standard_normal(4000) * np.exp(-60 * part))):
            first = int(at * analysis.RATE)
            result[first:first + 4000] += sound[:len(result) - first]
    return result.astype(np.float32), [beat for beat, _ in beats], changes[1:]


SOFLAN = ((150, 50), (75, 24), (150, 50))


@pytest.mark.parametrize("cymbal", [0.12, 0.3])
def test_changes_of_the_tempo_are_found(cymbal):
    sound, _, changes = changing_song(SOFLAN, cymbal)
    parts = analysis.tempos(sound)
    assert [part["bpm"] for part in parts] == pytest.approx([150, 75, 150], rel=0.01)
    # One beat of the faster tempo, the stricter one of the two.
    assert [part["from"] for part in parts[1:]] == pytest.approx(changes, abs=60 / 150)


@pytest.mark.parametrize("tempos", [SOFLAN, ((140, 60), (190, 80)), ((180, 60), (90, 30), (180, 60))])
def test_borders_are_on_the_beat_of_their_place(tempos):
    sound, beats, _ = changing_song(tempos)
    found = {"tempos": analysis.tempos(sound), "steady": False, "start": 0, "end": len(sound) / analysis.RATE}
    # Also from halfway between two beats, so that no border of a replay can end up on a cymbal.
    for time in np.arange(beats[0], beats[-1], 0.1):
        assert min(abs(analysis.nearest_beat(found, time) - beat) for beat in beats) <= 0.03
    for beat in beats:
        for near in (beat - 0.06, beat + 0.06):
            moved = analysis.nearest_beat(found, near)
            assert moved == pytest.approx(beat, abs=0.03)
            assert analysis.nearest_beat(found, moved) == moved


def unclear(seed):
    """Drum hits at random times."""
    random = np.random.default_rng(seed)
    result = 0.02 * random.standard_normal(60 * analysis.RATE)
    part = np.arange(4000) / analysis.RATE
    time = 0.0
    while time < 59:
        first = int(time * analysis.RATE)
        result[first:first + 4000] += 0.6 * np.sin(2 * np.pi * 55 * part) * np.exp(-14 * part)
        time += random.uniform(0.15, 0.9)
    return result.astype(np.float32)


@pytest.mark.parametrize("sound", [
    lambda: unclear(0), lambda: unclear(12), lambda: unclear(34), lambda: unclear(154),
    lambda: np.zeros(30 * analysis.RATE, np.float32),
    lambda: np.random.default_rng(1).standard_normal(60 * analysis.RATE).astype(np.float32)])
def test_nothing_moves_without_a_clear_beat(sound):
    sound = sound()
    assert analysis.tempos(sound) == []
    found = {**analysis.beat(sound), "tempos": [], "start": 0, "end": 60}
    assert analysis.nearest_beat(found, 12.3456) == 12.3456


def test_replay_of_a_song_that_changes_tempo_is_on_the_beat(settings, monkeypatch):
    sound, beats, _ = changing_song(SOFLAN)
    # The range of the song starts 10 s into the footage, and the user has not given a tempo.
    later = replace(settings, start=10.0, end=10.0 + len(sound) / analysis.RATE, player=None, bpm=None)
    monkeypatch.setattr(analysis, "_samples", lambda *arguments: sound)
    monkeypatch.setattr(analysis, "motion", lambda *arguments: [])
    monkeypatch.setattr(analysis, "save", lambda path, data: None)
    found = analysis.analyze(later)
    assert [part["bpm"] for part in found["tempos"]] == pytest.approx([150, 75, 150], rel=0.01)
    # One replay in the slow part, and one over both changes.
    for start, end in ((beats[55] + 0.1, beats[65] - 0.1), (beats[40] + 0.1, beats[90] - 0.1)):
        replay = {"kind": "replay", "start": 10 + start, "end": 10 + end, "narration": []}
        plans.normalize({"segments": [replay]}, found)
        for border in (replay["start"], replay["end"]):
            assert min(abs(border - 10 - beat) for beat in beats) <= 0.03
    assert analysis.analyze(replace(later, bpm=150))["tempos"] == []


def half_time_song(bpm, start=0.31):
    """A song of one tempo in 4/4: 12 bars, 10 bars in half time, and 12 bars. Return the sound and the beats.

    In half time, the bass drum is on beat 1 and 3, the snare on beat 3, and the cymbal on every half beat.
    Else the bass drum is on every beat, the snare on 2 and 4, and the cymbal between the beats.
    """
    random = np.random.default_rng(0)
    beat = 60 / bpm
    result = 0.02 * random.standard_normal(int((start + 136 * beat + 0.5) * analysis.RATE))
    part = np.arange(4000) / analysis.RATE

    def add(at, sound):
        first = int(at * analysis.RATE)
        result[first:first + 4000] += sound[:len(result) - first]

    for number in range(136):
        time, half, place = start + number * beat, 48 <= number < 88, number % 4
        if not half or place in (0, 2):
            add(time, 0.6 * np.sin(2 * np.pi * 55 * part) * np.exp(-14 * part))
        if place == 2 if half else place in (1, 3):
            add(time, 0.35 * random.standard_normal(4000) * np.exp(-30 * part))
        for at in (time, time + beat / 2) if half else (time + beat / 2,):
            add(at, 0.15 * random.standard_normal(4000) * np.exp(-60 * part))
    return result.astype(np.float32), [start + number * beat for number in range(136)]


def analyzed(settings, monkeypatch, sound, start=10.0, bpm=None, beat=None):
    """analyze() a song whose range starts `start` seconds into the footage. The user gives `bpm` and `beat`."""
    later = replace(settings, start=start, end=start + len(sound) / analysis.RATE, player=None, bpm=bpm, beat=beat)
    monkeypatch.setattr(analysis, "_samples", lambda *arguments: sound)
    monkeypatch.setattr(analysis, "motion", lambda *arguments: [])
    monkeypatch.setattr(analysis, "save", lambda path, data: None)
    return analysis.analyze(later)


@pytest.mark.parametrize("bpm", [145, 150])
def test_half_time_drums_keep_the_beat_of_the_whole_song(settings, monkeypatch, capsys, bpm):
    sound, beats = half_time_song(bpm)
    found = analyzed(settings, monkeypatch, sound)
    monkeypatch.setattr(analysis, "analyze", lambda project: found)
    cli.analyze(replace(settings, player=None))
    assert f"Beat: {bpm} BPM. The bass drum plays at half of it from " in capsys.readouterr().out
    assert found["steady"] and found["bpm"] == bpm
    for time in np.arange(beats[0], beats[-1], 0.1):
        moved = analysis.nearest_beat(found, 10 + time) - 10
        assert min(abs(moved - beat) for beat in beats) <= 0.03


def break_song(bpm, cymbal=0.15, start=0.31):
    """A song of one tempo in 4/4: 12 bars, a break of 8 bars, and 12 bars. Return the sound and the beats.

    The cymbal is always between the beats. Outside the break, the bass drum is on every beat and the snare on 2
    and 4. In the break, only the cymbal is left.
    """
    random = np.random.default_rng(0)
    beat = 60 / bpm
    result = 0.02 * random.standard_normal(int((start + 128 * beat + 0.5) * analysis.RATE))
    part = np.arange(4000) / analysis.RATE

    def add(at, sound):
        first = int(at * analysis.RATE)
        result[first:first + 4000] += sound[:len(result) - first]

    for number in range(128):
        time = start + number * beat
        if not 48 <= number < 80:
            add(time, 0.6 * np.sin(2 * np.pi * 55 * part) * np.exp(-14 * part))
            if number % 2:
                add(time, 0.35 * random.standard_normal(4000) * np.exp(-30 * part))
        add(time + beat / 2, cymbal * random.standard_normal(4000) * np.exp(-60 * part))
    return result.astype(np.float32), [start + number * beat for number in range(128)]


# The second cymbal is loud: more of it is heard in the bass, and the song as a whole may be judged as not steady.
@pytest.mark.parametrize("cymbal", [0.15, 0.5])
@pytest.mark.parametrize("bpm", [120, 125, 128, 130, 132, 135, 138, 140, 142, 145, 155, 160, 170, 174])
def test_break_without_the_bass_drum_does_not_move_the_beat(settings, monkeypatch, bpm, cymbal):
    sound, beats = break_song(bpm, cymbal)
    found = analyzed(settings, monkeypatch, sound)
    if cymbal == 0.15 and bpm not in (155, 160, 170):
        assert found["steady"]
    for time in np.arange(beats[0], beats[-1], 0.1):
        moved = analysis.nearest_beat(found, 10 + time) - 10
        near = min(abs(moved - beat) for beat in beats) <= 0.03
        # Only in a song that is not steady as a whole may a time stay where it is.
        assert near or (not found["steady"] and moved == pytest.approx(time, abs=0.001))


def test_half_tempo_keeps_its_own_beat_in_a_song_that_is_steady_as_a_whole(settings, monkeypatch):
    sound, beats, _ = changing_song(SOFLAN)
    found = analyzed(settings, monkeypatch, sound)
    assert found["steady"]
    assert [part["bpm"] for part in found["tempos"]] == pytest.approx([150, 75, 150], rel=0.01)
    for time in np.arange(beats[0], beats[-1], 0.1):
        moved = analysis.nearest_beat(found, 10 + time) - 10
        assert min(abs(moved - beat) for beat in beats) <= 0.03


def patterned_song(parts, start=0.31):
    """A song of parts (BPM, beats, drum, offset, cymbal) without a gap. Return the sound and the beats.

    The bass drum comes every `drum` beats, first `offset` beats into the part. A cymbal is between the beats.
    """
    random = np.random.default_rng(0)
    length = start + sum(count * 60 / bpm for bpm, count, *_ in parts) + 0.5
    result = 0.02 * random.standard_normal(int(length * analysis.RATE))
    part = np.arange(4000) / analysis.RATE

    def add(at, sound):
        first = int(at * analysis.RATE)
        result[first:first + 4000] += sound[:len(result) - first]

    beats, time = [], start
    for bpm, count, drum, offset, cymbal in parts:
        beat = 60 / bpm
        for number in range(round(count / drum)):
            add(time + (offset + number * drum) * beat, 0.6 * np.sin(2 * np.pi * 55 * part) * np.exp(-14 * part))
        for number in range(count):
            beats.append(time + number * beat)
            add(beats[-1] + beat / 2, cymbal * random.standard_normal(4000) * np.exp(-60 * part))
        time += count * beat
    return result.astype(np.float32), beats


def offbeat_drum(bpm):
    """One tempo. Twice, the bass drum moves to halfway between the beats."""
    on, off = (bpm, 64, 1, 0, 0.3), (bpm, 64, 1, 0.5, 0.3)
    return [on, off, on, off, (bpm, 32, 1, 0, 0.3)]


def three_quarter_drum(bpm):
    """One tempo. Twice, the bass drum comes every three quarters of a beat, and nothing else is heard."""
    on, off = (bpm, 48, 1, 0, 0.3), (bpm, 64, 0.75, 0, 0.0)
    return [on, off, on, off, (bpm, 32, 1, 0, 0.3)]


def short_slow_end(first, count, tail):
    """A part at 200 BPM, and after it a part at 110 BPM that is too short to be found."""
    return [(first, 40, 1, 0, 0.3), (200, count, 1, 0, 0.3), (110, tail, 1, 0, 0.3)]


@pytest.mark.parametrize("parts", [
    offbeat_drum(155), offbeat_drum(159), offbeat_drum(190), three_quarter_drum(105),
    short_slow_end(115, 80, 8), short_slow_end(115, 80, 10), short_slow_end(130, 80, 10)],
    ids=["offbeat-155", "offbeat-159", "offbeat-190", "three-quarter-105", "200-110", "200-110-longer",
         "130-200-110"])
def test_part_of_a_song_that_is_not_steady_never_moves_off_the_beat(settings, monkeypatch, parts):
    sound, beats = patterned_song(parts)
    found = analyzed(settings, monkeypatch, sound)
    assert not found["steady"]
    moved_at_all = False
    for time in np.arange(beats[0], beats[-1], 0.1):
        moved = analysis.nearest_beat(found, 10 + time) - 10
        assert min(abs(moved - beat) for beat in beats) <= 0.03 or moved == pytest.approx(time, abs=0.001)
        moved_at_all |= abs(moved - time) > 0.001
    # The songs with a change at the end keep their clear parts.
    assert moved_at_all or parts[0][0] == parts[-1][0]


def test_song_with_one_tempo_keeps_one_grid(studied):
    assert studied["tempos"] == []


def three_to_one(sound):
    """Bring 48 kHz down to the rate of the analysis."""
    return sound[:len(sound) // 3 * 3].reshape(-1, 3).mean(axis=1).astype(np.float32)


@pytest.mark.parametrize("bpm", [72, 75, 80, 85, 90, 95])
def test_slow_song_with_cymbals_between_the_beats_is_not_taken_for_twice_as_fast(bpm):
    found = analysis.beat(three_to_one(demo.sound(60, bpm=bpm, song=55)))
    assert found["bpm"] == pytest.approx(bpm, abs=0.05)
    assert found["steady"]
    away = (found["phase"] - demo.FIRST) * bpm / 60
    assert abs(away - round(away)) * 60 / bpm <= 0.03


def busy_song(parts, bass, seed, offbeat=(0, 0), loud=1.0, start=0.31):
    """Return (sound, beats) for `parts`, a list of (BPM, seconds).

    The bass plays a note of any strength up to `bass` at every quarter of a beat, over a bass drum of 0.5 on every
    beat. Between the two times of `offbeat`, its notes halfway between the beats have the strength `loud`.
    """
    rate = analysis.RATE
    random = np.random.default_rng(seed)
    result = random.standard_normal(int((sum(seconds for _, seconds in parts) + 1) * rate)) * 0.002
    hit = np.arange(int(0.12 * rate)) / rate
    kick = 0.5 * np.sin(2 * np.pi * (50 * hit + 8 * (1 - np.exp(-30 * hit)))) * np.exp(-14 * hit)
    beats, begin = [], start
    for bpm, seconds in parts:
        count = int(seconds * bpm / 60)
        for number in range(count * 4):
            time = begin + number * 15 / bpm
            level = bass * random.uniform(0, 1)
            if number % 4 == 2 and offbeat[0] <= time < offbeat[1]:
                level = loud
            sound = level * np.sin(2 * np.pi * random.choice([80, 95, 110, 127]) * hit) * np.exp(-18 * hit)
            if number % 4 == 0:
                beats.append(time)
                sound += kick
            if number % 4 == 2:
                sound += 0.12 * random.standard_normal(len(hit)) * np.exp(-60 * hit)
            piece = result[round(time * rate):][:len(hit)]
            piece += sound[:len(piece)]
        begin += count * 60 / bpm
    return result.astype(np.float32), np.array(beats)


@pytest.mark.parametrize(("bpm", "bass", "seed"), [(155, 0.3, 1), (155, 0.5, 2), (172, 0.5, 2), (190, 0.6, 2)])
def test_song_with_a_busy_bass_is_on_the_beat(settings, monkeypatch, bpm, bass, seed):
    sound, beats = busy_song([(bpm, 75)], bass, seed)
    found = analyzed(settings, monkeypatch, sound)
    assert found["steady"] and found["bpm"] == bpm
    for time in np.arange(12, 82, 0.37):
        assert np.abs(beats + 10 - analysis.nearest_beat(found, time)).min() <= 0.03


@pytest.mark.parametrize(("parts", "bass", "seed", "offbeat"), [
    # The bass is a little stronger halfway between the beats, so its place would be half a beat off.
    ([(155, 75)], 0.5, 2, (0, 99)),
    # The bass alone looks like one tempo, but the last part with another tempo is heard.
    ([(160, 55), (120, 20)], 0.3, 1, (0, 0)),
])
def test_nothing_moves_when_a_busy_bass_leaves_doubt(settings, monkeypatch, parts, bass, seed, offbeat):
    sound, _ = busy_song(parts, bass, seed, offbeat, loud=0.36)
    found = analyzed(settings, monkeypatch, sound)
    assert not found["steady"]
    for time in np.arange(12, 82, 0.37):
        assert analysis.nearest_beat(found, time) == time


def backbeat_song(parts, bass=0.0, start=0.31):
    """A song of parts (BPM, bars) without a gap. Return the sound and the beats.

    The bass drum is on every beat, the snare on 2 and 4, and the cymbal between the beats, where a note of the
    bass has the strength `bass`.
    """
    random = np.random.default_rng(0)
    length = start + sum(bars * 240 / bpm for bpm, bars in parts) + 0.5
    result = 0.02 * random.standard_normal(int(length * analysis.RATE))
    part = np.arange(4000) / analysis.RATE

    def add(at, sound):
        first = int(at * analysis.RATE)
        result[first:first + 4000] += sound[:len(result) - first]

    beats, time = [], start
    for bpm, bars in parts:
        beat = 60 / bpm
        for number in range(bars * 4):
            beats.append(time + number * beat)
            add(beats[-1], 0.6 * np.sin(2 * np.pi * 55 * part) * np.exp(-14 * part))
            if number % 2:
                add(beats[-1], 0.35 * random.standard_normal(4000) * np.exp(-30 * part))
            add(beats[-1] + beat / 2, 0.15 * random.standard_normal(4000) * np.exp(-60 * part))
            add(beats[-1] + beat / 2, bass * np.sin(2 * np.pi * 80 * part) * np.exp(-14 * part))
        time += bars * 240 / bpm
    return result.astype(np.float32), beats


@pytest.mark.parametrize("bass", [0.0, 0.3, 0.4])
@pytest.mark.parametrize("bpm", range(140, 201, 5))
def test_tempo_is_not_taken_for_two_thirds(settings, monkeypatch, bpm, bass):
    sound, beats = backbeat_song([(bpm, 28)], bass)
    found = analyzed(settings, monkeypatch, sound)
    assert found["bpm"] == pytest.approx(bpm, abs=0.1)
    # A known limit: the bass halfway is heard as the beat here, so nothing moves.
    doubt = bass == 0.4 and bpm in (150, 180)
    assert found["steady"] != doubt
    for time in np.arange(beats[0], beats[-1], 0.1):
        moved = analysis.nearest_beat(found, 10 + time) - 10
        if doubt:
            assert moved == pytest.approx(time, abs=0.001)
        else:
            assert min(abs(moved - beat) for beat in beats) <= 0.03


@pytest.mark.parametrize("bpm", [145, 160, 175])
def test_raised_tempo_does_not_move_to_a_loud_bass_halfway(settings, monkeypatch, bpm):
    sound, _ = backbeat_song([(bpm, 28)], 0.5)
    found = analyzed(settings, monkeypatch, sound)
    assert found["bpm"] == pytest.approx(bpm, abs=0.1) and not found["steady"]
    for time in np.arange(0, len(sound) / analysis.RATE, 0.1):
        assert analysis.nearest_beat(found, 10 + time) == 10 + time


@pytest.mark.parametrize("bass", [0.0, 0.3])
@pytest.mark.parametrize("bpm", range(90, 126, 5))
def test_tempo_is_not_taken_for_one_and_a_half_times(bpm, bass):
    found = analysis.beat(backbeat_song([(bpm, 28)], bass)[0])
    assert found["bpm"] != pytest.approx(1.5 * bpm, rel=0.02)


@pytest.mark.parametrize("bass", [0.0, 0.3])
def test_part_of_a_song_is_not_taken_for_two_thirds(bass):
    parts = analysis.tempos(backbeat_song([(150, 12), (200, 12)], bass)[0])
    assert [part["bpm"] for part in parts] == pytest.approx([150, 200], abs=0.1)


def moves(found, beats, first=10):
    """Return which part of the times moves to a beat, and which part moves off the beats."""
    times = np.arange(1, beats[-1], 0.1)
    moved = np.array([analysis.nearest_beat(found, first + time) - first for time in times])
    moving = np.abs(moved - times) > 0.001
    right = np.abs(beats[:, None] - moved).min(axis=0) <= 0.03
    return np.mean(moving & right), np.mean(moving & ~right)


@pytest.mark.parametrize("error", [-0.06, 0, 0.06])
@pytest.mark.parametrize(("bpm", "loud"), [(155, 0.36), (155, 1.0), (190, 0.36)])
def test_beat_from_the_user_decides_where_the_beat_is(settings, monkeypatch, capsys, bpm, loud, error):
    # Halfway between the beats, the bass is as strong as on them or stronger. The sound alone does not tell them apart.
    sound, beats = busy_song([(bpm, 75)], 0.5, 2, (0, 99), loud)
    assert moves(analyzed(settings, monkeypatch, sound), beats)[0] == 0
    found = analyzed(settings, monkeypatch, sound, beat=10 + beats[90] + error)
    assert found["bpm"] == bpm
    right, wrong = moves(found, beats)
    assert right > 0.9 and wrong == 0
    monkeypatch.setattr(analysis, "analyze", lambda project: found)
    cli.analyze(replace(settings, player=None, beat=10 + beats[90] + error))
    printed = capsys.readouterr().out
    assert f"Beat: {bpm} BPM. The beat of project.toml at {10 + beats[90] + error:.2f} s was moved to " in printed


@pytest.mark.parametrize("error", [-0.04, 0.04])
@pytest.mark.parametrize(("bpm", "bass", "seed"), [(127, 0.6, 1), (140, 0.8, 0), (170, 0.6, 5)])
def test_beat_from_the_user_is_not_moved_to_a_note_between_the_beats(settings, monkeypatch, bpm, bass, seed, error):
    # The bass plays a quarter of a beat before the beat, almost as strong as on it, and the user wrote a time between.
    sound, beats = busy_song([(bpm, 60)], bass, seed)
    found = analyzed(settings, monkeypatch, sound, beat=10 + beats[60] + error)
    right, wrong = moves(found, beats)
    assert right > 0.9 and wrong == 0


def test_beat_from_the_user_is_not_enough_when_the_tempo_is_not_steady(settings, monkeypatch, capsys):
    sound, beats = busy_song([(160, 55), (120, 20)], 0.3, 1)
    beat = 10 + beats[20]
    # With both, the user has the last word.
    found = analyzed(settings, monkeypatch, sound, bpm=160, beat=beat)
    for time in np.arange(12, 60, 0.37):
        assert np.abs(beats + 10 - analysis.nearest_beat(found, time)).min() <= 0.03
    found = analyzed(settings, monkeypatch, sound, beat=beat)
    assert moves(found, beats) == (0, 0)
    monkeypatch.setattr(analysis, "analyze", lambda project: found)
    cli.analyze(replace(settings, player=None, bpm=None, beat=beat))
    assert "write bpm" in capsys.readouterr().out


def test_beat_from_the_user_does_not_help_without_sound(settings, monkeypatch):
    found = analyzed(settings, monkeypatch, np.zeros(30 * analysis.RATE, np.float32), beat=20)
    assert analysis.nearest_beat(found, 15.1) == 15.1


@pytest.mark.parametrize(("parts", "seed"), [([(128, 30), (174, 40)], 2), ([(140, 35), (190, 35)], 31)])
def test_changes_of_the_tempo_are_found_with_a_busy_bass(settings, monkeypatch, parts, seed):
    sound, beats = busy_song(parts, 0.3, seed)
    found = analyzed(settings, monkeypatch, sound)
    assert not found["steady"]
    assert [part["bpm"] for part in found["tempos"]] == pytest.approx([bpm for bpm, _ in parts], abs=0.05)
    right, wrong = moves(found, beats)
    assert right > 0.9 and wrong == 0


@pytest.mark.parametrize(("parts", "seed"), [
    # A part at 194 BPM seems to reach into both parts. It has to end where the beat leaves it.
    ([(105, 10), (97, 40)], 295),
    # A wrong part at 180 BPM. A piece of it passes every check, so it must not be cut before the checks.
    ([(173, 6), (95, 6), (90, 10)], 178),
])
def test_wrong_part_of_a_song_with_a_busy_bass_is_not_used(settings, monkeypatch, parts, seed):
    sound, beats = busy_song(parts, 0.4, seed)
    found = analyzed(settings, monkeypatch, sound)
    assert not found["steady"]
    assert moves(found, beats)[1] <= 0.01


def moved_wrong(found, beats):
    """Return which part of the times moves off the beats."""
    return moves(found, np.array(beats))[1]


@pytest.mark.parametrize("bass", [0.6, 0.8, 1.5])
@pytest.mark.parametrize("bpm", [145, 160, 185])
def test_raised_tempo_does_not_move_to_a_bass_as_loud_as_the_drum(settings, monkeypatch, bpm, bass):
    sound, beats = backbeat_song([(bpm, 28)], bass)
    found = analyzed(settings, monkeypatch, sound)
    assert not found["steady"] and not found["tempos"]
    assert moved_wrong(found, beats) == 0


@pytest.mark.parametrize("bass", [0.3, 0.6])
@pytest.mark.parametrize("tempos", [(100, 160), (120, 160), (160, 100), (160, 140), (175, 100), (175, 120)])
def test_change_from_or_to_a_raised_tempo_does_not_move_off_the_beat(settings, monkeypatch, tempos, bass):
    sound, beats = backbeat_song([(bpm, 20) for bpm in tempos], bass)
    found = analyzed(settings, monkeypatch, sound)
    assert moved_wrong(found, beats) == 0
