import numpy as np
import pytest

from stepreel import analysis, demo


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
