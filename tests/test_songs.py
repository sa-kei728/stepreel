import dataclasses
import hashlib

import numpy as np
import pytest

from stepreel import cli, demo, media, project, songs

RATE = 48000


def speech(length, seed):
    """Sound like somebody talking: syllables of changing length and pitch, with pauses."""
    random = np.random.default_rng(seed)
    result = np.zeros(round(length * RATE), np.float32)
    at = 0.2
    while at < length - 0.5:
        for _ in range(random.integers(3, 12)):
            duration = random.uniform(0.08, 0.3)
            first, count = round(at * RATE), round(duration * RATE)
            if first + count > len(result):
                break
            part = np.arange(count) / RATE
            pitch = 140 * random.uniform(0.8, 1.3)
            low, high = random.uniform(300, 900), random.uniform(900, 2500)
            voice = sum(np.sin(2 * np.pi * pitch * number * part)
                        * (np.exp(-((number * pitch - low) / 150) ** 2) + np.exp(-((number * pitch - high) / 250) ** 2))
                        for number in range(1, 20))
            result[first:first + count] = 0.2 * voice * np.sin(np.pi * part / duration)
            at += duration + random.uniform(0, 0.08)
        at += random.uniform(0.2, 1.2)
    return result


def song(length, bpm, seed):
    """The invented game's music with beats for `length` seconds, without what comes before and after them."""
    return demo.sound(demo.FIRST + length, bpm, seed, length)[round(demo.FIRST * RATE):]


def silence(length):
    return np.zeros(round(length * RATE), np.float32)


def record(path, parts):
    """Write a video with the parts one after another, over the noise of a room."""
    sound = np.concatenate(parts)
    sound = sound + 0.003 * np.random.default_rng(5).standard_normal(len(sound))
    raw = path.with_suffix(".f32")
    raw.write_bytes(sound.astype(np.float32).tobytes())
    media.run(["-f", "lavfi", "-i", "color=size=160x90:rate=5", "-f", "f32le", "-ar", RATE, "-ac", 1, "-i", raw,
               "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", path])
    raw.unlink()
    return path


# The length of a song of the invented game is a whole number of its beats, so that its end is exact.
SONGS = [(28.0, 150, 1), (45.0, 128, 2), (33.0, 180, 3)]
EXPECTED = [(12.0, 40.0), (55.0, 100.0), (116.0, 149.0)]


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    """Silence and talk before, between, and after three songs."""
    first, second, third = (song(*values) for values in SONGS)
    return record(tmp_path_factory.mktemp("long") / "long.mp4",
                  [speech(8, 1), silence(4), first, speech(9, 2), silence(6), second,
                   silence(3), speech(13, 3), third, speech(5, 4), silence(6)])


def test_three_songs_are_found_within_three_seconds(recording):
    found = songs.find(recording)
    assert len(found) == 3, found
    for (start, end), (first, last) in zip(found, EXPECTED, strict=True):
        assert abs(start - first) <= 3 and abs(end - last) <= 3, found


def test_songs_are_found_when_the_sound_is_read_in_pieces(recording, monkeypatch):
    whole = songs.find(recording)
    monkeypatch.setattr(songs, "PIECE", 30)  # A border of a piece falls into each of the first two songs.
    np.testing.assert_allclose(songs.find(recording), whole, atol=0.5)


def length_of(monkeypatch, duration):
    """Let every recording count as `duration` seconds long, more exactly than a file can say it."""
    probe = media.probe
    monkeypatch.setattr(media, "probe", lambda path: dataclasses.replace(probe(path), duration=duration))


@pytest.fixture(scope="module")
def one_song(tmp_path_factory):
    return record(tmp_path_factory.mktemp("one") / "long.mp4", [silence(5), song(40, 128, 2), silence(20)])


@pytest.mark.parametrize("last", [0.005, 0.02, 0.2, 0.39, 0.6])
def test_songs_are_found_however_short_the_last_piece_is(one_song, monkeypatch, last):
    monkeypatch.setattr(songs, "PIECE", 30)
    length_of(monkeypatch, 60 + last)
    np.testing.assert_allclose(songs.find(one_song), [(5, 45)], atol=3)


@pytest.mark.parametrize("length", [0.0, 0.005, 0.02, 0.2, 0.39])
def test_a_recording_shorter_than_the_smoothing_is_explained(one_song, monkeypatch, capsys, length):
    length_of(monkeypatch, length)
    assert cli.main(["songs", str(one_song)]) == 1
    error = capsys.readouterr().err
    assert "No song was found" in error and "by hand" in error and "[range]" in error


def test_a_very_short_file_is_explained(tmp_path, capsys):
    path = tmp_path / "short.mp4"
    media.run(["-f", "lavfi", "-i", "color=size=160x90:rate=5", "-f", "lavfi", "-i", "sine", "-t", 0.2, path])
    assert cli.main(["songs", str(path)]) == 1
    error = capsys.readouterr().err
    assert "No song was found" in error and "by hand" in error and "[range]" in error


def test_songs_with_a_short_gap_stay_apart_and_a_stop_does_not_cut_a_song(tmp_path):
    stopped = song(60, 150, 1)
    stopped[30 * RATE:34 * RATE] = 0  # Some songs stop for a moment and go on.
    path = record(tmp_path / "long.mp4", [silence(5), stopped, silence(8), song(40, 128, 2), silence(5)])
    np.testing.assert_allclose(songs.find(path), [(5, 65), (73, 113)], atol=3)


def test_the_same_song_twice_is_found_twice(tmp_path):
    """The gap of 8 s is 20 beats, so that the second song goes on at the same place of the beat."""
    path = record(tmp_path / "long.mp4", [silence(5), song(40, 150, 1), silence(8), song(40, 150, 1), silence(5)])
    np.testing.assert_allclose(songs.find(path), [(5, 45), (53, 93)], atol=3)


def test_borders_are_found_between_two_steps(tmp_path, monkeypatch):
    """Without silence next to the song, only its beat shows where it begins and ends."""
    path = record(tmp_path / "long.mp4", [speech(23, 1), song(41, 128, 2), speech(20, 3)])
    monkeypatch.setattr(songs, "_loaded", lambda beats, levels, part, first: part[0])
    monkeypatch.setattr(songs, "_rough", lambda beats: [(32.0, 54.0, 128 / 60)])
    np.testing.assert_allclose(songs.find(path), [(23, 64)], atol=1)


def test_a_song_that_stops_early_is_not_cut(tmp_path):
    stopped = song(80, 150, 1)
    stopped[20 * RATE:24 * RATE] = 0
    path = record(tmp_path / "long.mp4", [silence(5), stopped, silence(5)])
    np.testing.assert_allclose(songs.find(path), [(5, 85)], atol=3)


def test_a_song_that_changes_its_tempo_stays_one_song(tmp_path):
    path = record(tmp_path / "long.mp4", [silence(5), song(32, 150, 1), song(45, 128, 2), silence(5)])
    np.testing.assert_allclose(songs.find(path), [(5, 82)], atol=3)


def test_a_preview_of_the_song_before_it_is_left_out(tmp_path):
    """A game plays a part of the song while the player chooses it, and is silent while it loads."""
    whole = song(80, 150, 1)
    path = record(tmp_path / "long.mp4", [silence(5), whole[:12 * RATE], silence(8), whole, silence(5)])
    np.testing.assert_allclose(songs.find(path), [(25, 105)], atol=3)


def test_talk_over_a_quiet_song_does_not_cut_it(tmp_path):
    talked = 0.3 * song(80, 150, 1)
    talked[10 * RATE:70 * RATE] += speech(60, 1)
    path = record(tmp_path / "long.mp4", [speech(20, 2), silence(2), talked, silence(2), speech(20, 3)])
    np.testing.assert_allclose(songs.find(path), [(24, 104)], atol=3)


def test_printed_range_can_be_used_in_a_project(recording, tmp_path, capsys):
    assert cli.main(["songs", str(recording)]) == 0
    text = capsys.readouterr().out
    block = text.split("# Song 2")[1].split("\n\n")[0].split("\n", 1)[1]
    (tmp_path / "long.mp4").symlink_to(recording)
    (tmp_path / "project.toml").write_text(
        f'title = "Song"\n[screen]\nfile = "long.mp4"\n[voice]\nengine = "silent"\n{block}\n', encoding="utf-8")
    settings = project.load(tmp_path)
    assert abs(settings.start - EXPECTED[1][0]) <= 3 and abs(settings.end - EXPECTED[1][1]) <= 3


def test_finding_songs_leaves_the_recording_as_it_was(recording):
    def state():
        return (hashlib.sha256(recording.read_bytes()).hexdigest(), recording.stat().st_mtime_ns,
                sorted(recording.parent.iterdir()))

    before = state()
    assert cli.main(["songs", str(recording)]) == 0
    assert state() == before


@pytest.mark.parametrize("parts, reason", [
    (lambda: [silence(60)], "silent"),
    (lambda: [speech(60, 1), silence(5), speech(60, 2)], "steady beat"),
    (lambda: [speech(10, 1), song(12, 150, 1), speech(10, 2)], "steady beat"),
    (None, "no sound"),
], ids=["silence", "talk", "short", "no-track"])
def test_no_song_is_explained_with_the_way_by_hand(tmp_path, capsys, parts, reason):
    if parts:
        path = tmp_path / "long.mp4"
        # Without the noise of record(), silence stays silent.
        record(path, parts()) if reason != "silent" else media.run(
            ["-f", "lavfi", "-i", "color=size=160x90:rate=5", "-f", "lavfi", "-i", "anullsrc", "-t", 60, path])
    else:
        path = tmp_path / "mute.mp4"
        media.run(["-f", "lavfi", "-i", "color=size=160x90:rate=5", "-t", 30, path])
    assert cli.main(["songs", str(path)]) == 1
    error = capsys.readouterr().err
    assert reason in error and "by hand" in error and "[range]" in error
