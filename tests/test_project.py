import subprocess
from pathlib import Path

import pytest

from stepreel import StepreelError, cli, project

GOOD = 'title = "Song"\n[screen]\nfile = "screen.mp4"\n[voice]\nengine = "silent"\n'


@pytest.mark.parametrize("value, expected", [("75.5", 75.5), (75, 75), ("1:15", 75), ("1:02:03", 3723)])
def test_times(value, expected):
    assert project.seconds(value) == expected


@pytest.mark.parametrize("value", ["soon", "-5"])
def test_wrong_times(value):
    with pytest.raises(StepreelError):
        project.seconds(value)


@pytest.mark.parametrize("text, message", [
    (GOOD.replace('"Song"', '""'), "title"),
    (GOOD + "speeed = 1\n", "speeed"),
    (GOOD.replace("screen.mp4", "none.mp4"), "does not exist"),
    (GOOD.replace('"silent"', '"voicevox"'), "credit"),
    (GOOD.replace('"silent"', '"robot"'), "engine"),
    (GOOD + '[director]\nslow = "no"\n', "slow .* true or false"),
    (GOOD.replace('screen.mp4"', 'screen.mp4"\ncrop = [600, 0, 400, 300]'), "does not fit"),
    (GOOD.replace('screen.mp4"', 'screen.mp4"\ncorners = [[0, 0]]'), "four corners"),
    (GOOD + '[range]\nstart = "0:30"\nend = "0:35"\n', "10 s"),
    ('beat = "soon"\n' + GOOD, 'beat: "soon" is not a time'),
    ('beat = "9:00"\n' + GOOD, "beat .* outside the range"),
    ('beat = "0:02"\n' + GOOD + '[range]\nstart = "0:05"\n', "beat .* outside the range"),
    (GOOD + "= 3", "cannot be read"),
])
def test_mistakes_are_explained(footage, tmp_path, text, message):
    (tmp_path / "screen.mp4").symlink_to(footage / "screen.mp4")
    (tmp_path / "project.toml").write_text(text, encoding="utf-8")
    with pytest.raises(StepreelError, match=message):
        project.load(tmp_path)


def test_new_project_can_be_read_and_is_never_overwritten(footage, tmp_path, capsys):
    assert cli.main(["new", str(tmp_path)]) == 0
    for name in ("screen.mp4", "player.mp4"):
        (tmp_path / name).symlink_to(footage / name)
    settings = project.load(tmp_path)
    assert settings.voice["engine"] == "voicevox" and settings.director["slow"] is False
    assert cli.main(["new", str(tmp_path)]) == 1
    assert "exists already" in capsys.readouterr().err


def test_render_needs_a_plan_for_the_same_range(footage, tmp_path, capsys):
    (tmp_path / "screen.mp4").symlink_to(footage / "screen.mp4")
    (tmp_path / "project.toml").write_text(GOOD, encoding="utf-8")
    assert cli.main(["render", str(tmp_path)]) == 1
    assert "stepreel plan" in capsys.readouterr().err


def test_full_disk_is_explained(footage, monkeypatch, capsys):
    def full(settings):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(cli, "analyze", full)
    assert cli.main(["plan", str(footage)]) == 1
    assert "No space left" in capsys.readouterr().err


def test_footage_is_never_committed():
    root = Path(__file__).parent.parent
    for name in ("a.mp4", "sub/b.MOV", "c.mkv", "projects/song/notes.md"):
        assert subprocess.run(["git", "check-ignore", "-q", name], cwd=root).returncode == 0, name


def test_grid_picture(footage, tmp_path):
    assert cli.main(["frame", str(footage / "screen.mp4"), "0:05", str(tmp_path / "grid.png")]) == 0
    assert (tmp_path / "grid.png").is_file()
