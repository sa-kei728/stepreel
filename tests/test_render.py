import re
import subprocess
from dataclasses import replace

import numpy as np
import pytest

from stepreel import StepreelError, demo, media, panels, project, render, timeline


def segment(kind, start, end, *lines, speed=1.0):
    return {"kind": kind, "heading": kind, "start": start, "end": end, "speed": speed, "focus": "screen",
            "narration": [{"at": at, "text": "x", "basis": "notes"} for at in lines]}


def voice(length):
    return np.full(round(length * timeline.RATE), 0.1, np.float32)


def test_play_keeps_its_length_and_the_last_voice_moves_forward():
    clip = timeline.place(segment("play", 10, 30, 15, 29), [voice(2), voice(3)], 60)
    assert clip.duration == 20
    assert clip.lines[0].start == 5
    assert clip.lines[1].end == pytest.approx(20)


def test_play_with_too_much_speech_is_refused():
    with pytest.raises(StepreelError, match="longer than the play"):
        timeline.place(segment("play", 0, 5, 1, 2), [voice(3), voice(3)], 60)


def test_replay_waits_for_the_voice():
    clip = timeline.place(segment("replay", 10, 12, 11, speed=0.5), [voice(6)], 60)
    assert clip.lines[0].start == 2
    assert clip.duration == pytest.approx(8 + timeline.TAIL)


def test_voices_never_overlap():
    clip = timeline.place(segment("card", 0, 4, 0, 0.5, 1), [voice(1), voice(2), voice(1)], 60)
    for line, later in zip(clip.lines, clip.lines[1:], strict=False):
        assert later.start >= line.end + timeline.GAP - 1e-9


def test_game_is_quieter_while_somebody_speaks():
    volume = timeline.duck(10 * timeline.RATE, [(2, 4)])
    assert volume[timeline.RATE] == 1
    assert volume[3 * timeline.RATE] == pytest.approx(timeline.DUCK)
    assert volume[6 * timeline.RATE] == 1


@pytest.mark.parametrize("layout", [panels.SOLO, panels.SIDE, panels.BELOW])
def test_nothing_covers_the_game(layout):
    seen = np.zeros(panels.CANVAS[::-1], int)
    for area in (layout.main, layout.info, layout.caption, layout.sub):
        if area:
            x, y, width, height = area
            assert x + width <= panels.CANVAS[0] and y + height <= panels.CANVAS[1]
            seen[y:y + height, x:x + width] += 1
    assert seen.max() == 1


def streams(path):
    done = subprocess.run([media.ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True)
    return done.stderr.decode("utf-8", "replace")


def test_video_has_the_right_form(video):
    text = streams(video)
    assert "1920x1080" in text and "60 fps" in text and "48000 Hz, stereo" in text


def test_video_has_the_form_that_youtube_recommends(video):
    text = streams(video)
    assert re.search(r"Video: h264 \(High\).*yuv420p\(tv, bt709, progressive\)", text)
    assert re.search(r"Audio: aac \(LC\).*48000 Hz, stereo", text)
    data = video.read_bytes()
    assert data[4:8] == b"ftyp" and data.index(b"moov") < data.index(b"mdat")


def test_every_picture_is_there(video, plan, settings):
    wanted = timeline.build(plan, render.voice.speak(settings, [line["text"] for part in plan["segments"]
                                                                for line in part["narration"]]), 60)
    expected = sum(clip.frames for clip in wanted)
    done = subprocess.run([media.ffmpeg(), "-hide_banner", "-nostdin", "-i", str(video), "-map", "0:v", "-c", "copy",
                           "-f", "null", "-"], capture_output=True)
    assert int(re.findall(r"frame=\s*(\d+)", done.stderr.decode())[-1]) == expected


def test_loudness(video):
    assert media.loudness(video) == pytest.approx(render.LOUDNESS, abs=1)


def test_loudness_is_right_when_the_limiter_works_hard(tmp_path):
    # Short, loud kicks over a quiet song, as in footage in which the feet are louder than the game.
    time = np.arange(20 * timeline.RATE) / timeline.RATE
    sound = 0.05 * np.sin(2 * np.pi * 440 * time) + 0.9 * np.sin(2 * np.pi * 200 * time) * np.exp(-60 * (time % 0.5))
    source, result = tmp_path / "source.wav", tmp_path / "result.wav"
    render._write_wav(source, np.repeat(sound[:, None], 2, 1))
    media.run(["-i", source, "-af", render._master(source), result])
    assert media.loudness(result) == pytest.approx(render.LOUDNESS, abs=1)


@pytest.mark.parametrize("recorded", [0.1, 1.0, 1.6])
def test_song_is_as_loud_as_a_voice_however_the_footage_was_recorded(settings, tmp_path, recorded):
    footage = tmp_path / "screen.mp4"
    media.run(["-i", settings.screen.file, "-map", "0:a", "-af", f"volume={recorded}", "-c:a", "aac", footage])
    quiet = replace(settings, screen=replace(settings.screen, file=footage))
    clips = timeline.build({"segments": [segment("play", 5, 25)]}, [], 60)
    sound = tmp_path / "sound.wav"
    render._write_wav(sound, timeline.mix(quiet, clips))
    assert media.loudness(sound) == pytest.approx(timeline.VOICE, abs=1)


def test_picture_and_sound_of_the_play_belong_together(video, plan):
    """In the footage, an arrow lights its panel at the moment of its bass drum. The same must be true in the video."""
    begin = plan["segments"][0]["end"] - plan["segments"][1]["start"]
    when, column = demo.steps()[20]
    game = media.audio(video, begin + when - 0.2, 0.4, channels=1)[:, 0]
    source = media.audio(video.parent.parent / "screen.mp4", when - 0.2, 0.4, channels=1)[:, 0]
    lag = np.argmax(np.correlate(game, source, "full")) - (len(source) - 1)
    assert abs(lag) / timeline.RATE < 1 / 60

    def lit(time):
        x, y, width, height = panels.contain(panels.SIDE.sub, 540 / 960)
        spot = [(0.22, 0.72), (0.5, 0.84), (0.5, 0.6), (0.78, 0.72)][column]
        # Near the upper left corner of the panel, where no foot covers it.
        point = (round(x + (spot[0] - 0.11) * width), round(y + (spot[1] - 0.06) * height))
        found = np.array(media.frame(video, begin + time).getpixel(point), int)
        return np.abs(found - demo.COLORS[column]).max() < 60

    assert not lit(when - 0.06)
    assert lit(when + 0.06)


def test_slow_replay_keeps_the_pitch(tmp_path):
    media.run(["-f", "lavfi", "-i", "sine=frequency=440:duration=4:sample_rate=48000", tmp_path / "tone.wav"])
    for tempo in (0.5, 0.75):
        samples = media.audio(tmp_path / "tone.wav", 0, 4, channels=1, tempo=tempo)[:, 0]
        assert len(samples) == round(4 / tempo * 48000)
        middle = samples[48000:3 * 48000]
        peak = np.abs(np.fft.rfft(middle * np.hanning(len(middle)))).argmax() * 48000 / len(middle)
        assert peak == pytest.approx(440, abs=5)


def test_render_works_without_ai_and_a_stop_keeps_the_old_video(video, settings, plan, studied, monkeypatch):
    before = video.read_bytes()
    monkeypatch.setitem(settings.director, "engine", "claude")
    monkeypatch.setitem(settings.director, "command", "no-such-program")
    monkeypatch.setattr(render, "_clip", lambda *arguments: None)
    real = media.run

    def stop(args, stdin=None):
        if "concat" in args:
            raise StepreelError("stopped")
        return real(args, stdin)

    monkeypatch.setattr(media, "run", stop)
    with pytest.raises(StepreelError, match="stopped"):
        render.render(settings, plan, studied, report=lambda text: None)
    assert video.read_bytes() == before


def test_captions_and_description(video, settings):
    captions = (settings.out / "captions.srt").read_text(encoding="utf-8")
    assert captions.startswith("1\n00:00:00,400 --> ")
    text = (settings.out / "description.txt").read_text(encoding="utf-8")
    assert "Demo Song" in text and "非公式" in text
    # This video has neither an AI plan nor a voice, so it must not claim them.
    assert "生成AI" not in text and "合成音声" not in text


def test_description_names_the_ai_and_the_voice(settings, plan, monkeypatch):
    monkeypatch.setitem(settings.director, "engine", "claude")
    monkeypatch.setitem(settings.voice, "engine", "voicevox")
    monkeypatch.setitem(settings.voice, "credit", "VOICEVOX:ずんだもん")
    clips = [timeline.Clip({"heading": "x"}, 60, 60)]
    text = render.description(settings, plan, clips)
    assert "生成AI" in text and "合成音声" in text and "VOICEVOX:ずんだもん" in text


def test_description_fits_youtube(settings, plan):
    clips = [timeline.Clip({"heading": "x"}, 60, 60)]
    settings = replace(settings, title="<Demo> Song")
    text = render.description(settings, {**plan, "video_title": "<Demo> Song", "summary": "<3"}, clips)
    assert "＜Demo＞ Song" in text and "＜3" in text and not set("<>") & set(text)
    # 1,700 characters are fewer than 5,000, but not their bytes.
    with pytest.raises(StepreelError, match="YouTube takes 5000"):
        render.render(settings, {**plan, "summary": "あ" * 1700}, {}, report=lambda text: None)


def test_chapters_need_three_of_ten_seconds():
    def clips(*lengths):
        result, begin = [], 0
        for number, length in enumerate(lengths):
            result.append(timeline.Clip({"heading": str(number)}, length * 60, 60, begin))
            begin += length
        return result
    assert render.chapters(clips(5, 90, 12, 12)) == [(0, "0"), (95, "2"), (107, "3")]
    assert render.chapters(clips(5, 90)) == []
    assert render.chapters(clips(12, 90, 12, 4)) == [(0, "0"), (12, "1"), (102, "2")]


@pytest.mark.parametrize("player", ["", '[player]\nfile = "screen.mp4"\ncrop = [0, 0, 640, 200]\n'])
def test_one_file_can_hold_both_views(footage, tmp_path, player):
    """SOLO without a player view, and BELOW with a wide one that is cut out of the same file."""
    (tmp_path / "screen.mp4").symlink_to(footage / "screen.mp4")
    (tmp_path / "project.toml").write_text(
        'title = "One file"\nlanguage = "en"\n[range]\nstart = "0:03"\nend = "0:15"\n[screen]\nfile = "screen.mp4"\n'
        'corners = [[0, 0], [640, 0], [0, 360], [640, 360]]\n'
        f'{player}[voice]\nengine = "silent"\n[director]\nengine = "offline"\n', encoding="utf-8")
    from stepreel import analysis, director
    settings = project.load(tmp_path)
    assert panels.layout(settings) == (panels.BELOW if player else panels.SOLO)
    studied = analysis.analyze(settings)
    assert studied["offset"] == 0
    plan = director.direct(settings, studied, report=lambda text: None)
    result = render.render(settings, plan, studied, preview=True, report=lambda text: None)
    assert "960x540" in streams(result)


def test_corners_make_the_screen_straight(tmp_path):
    """A screen that was filmed at an angle: its four corners must fill the picture."""
    from PIL import Image, ImageDraw
    corners = ((100, 60), (560, 20), (80, 300), (600, 340))
    colors = ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0))
    image = Image.new("RGB", (640, 360), "black")
    draw = ImageDraw.Draw(image)
    draw.polygon([corners[0], corners[1], corners[3], corners[2]], fill="white")
    for (x, y), color in zip(corners, colors, strict=True):
        draw.ellipse((x - 25, y - 25, x + 25, y + 25), fill=color)
    image.save(tmp_path / "angle.png")
    filters = project.View(tmp_path / "angle.png", corners=corners).filters(0.0)
    media.run(["-i", tmp_path / "angle.png", "-vf", ",".join(filters), "-y", tmp_path / "straight.png"])
    result = Image.open(tmp_path / "straight.png").convert("RGB")
    for point, color in zip(((4, 4), (635, 4), (4, 355), (635, 355)), colors, strict=True):
        assert np.abs(np.array(result.getpixel(point), int) - color).max() < 80
