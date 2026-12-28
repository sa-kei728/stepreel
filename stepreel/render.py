"""Makes the video, the captions, and the text for the description."""

import json
import os
import re
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from stepreel import StepreelError, media, panels, timeline, voice

LOUDNESS = -14.0
LONGEST_DESCRIPTION = 5000  # bytes in UTF-8; the limit of YouTube
COLORS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def _clip(project, plan, analysis, clip, number, target, fps, factor):
    """Encode one segment without sound."""
    segment = clip.segment
    kind = segment["kind"]
    prefix = target.with_suffix("")
    size = tuple(2 * round(value * factor / 2) for value in panels.CANVAS)
    background = f"{prefix}-background.png"
    panels.background(project, plan, segment).resize(size).save(background)
    inputs = ["-loop", 1, "-framerate", fps, "-i", background]
    graph = ["[0:v]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v0]"]
    count, last = 1, "v0"

    if kind != "card":
        areas = panels.layout(project).scaled(factor)
        views = [(project.screen, 0.0)]
        if project.player:
            views.append((project.player, analysis["offset"]))
            if segment["focus"] == "player":
                views.reverse()
        for (view, offset), box in zip(views, (areas.main, areas.sub), strict=False):
            begin = segment["start"] + offset
            lead = max(0.0, -begin)
            x, y, width, height = panels.contain(box, view.aspect)
            inputs += ["-ss", f"{max(0.0, begin):.6f}", "-t", f"{segment['end'] - segment['start'] + 0.5:.3f}",
                       "-i", view.file]
            chain = [*view.filters(max(0.0, begin), f"blur{count}"),
                     f"scale={width}:{height}:flags=bicubic", "setsar=1",
                     f"setpts=(PTS+{lead:.6f}/TB)/{segment['speed']}", f"fps={fps}:start_time=0",
                     "tpad=stop_mode=clone:stop=-1", "format=yuv420p"]
            graph.append(f"[{count}:v]{','.join(chain)}[s{count}]")
            graph.append(f"[{last}][s{count}]overlay={x}:{y}:format=yuv420[v{count}]")
            last = f"v{count}"
            count += 1
    for index, line in enumerate(clip.lines):
        picture, box = panels.caption(project, segment, line.text)
        x, y, width, height = (2 * round(value * factor / 2) for value in box)
        path = f"{prefix}-caption-{index}.png"
        picture.resize((width, height)).save(path)
        inputs += ["-i", path]
        graph.append(f"[{count}:v]scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[c{count}]")
        graph.append(f"[{last}][c{count}]overlay={x}:{y}:format=yuv420:"
                     f"enable='between(t,{line.start:.3f},{line.end + 0.15:.3f})'[v{count}]")
        last = f"v{count}"
        count += 1

    # The options in COLORS alone do not reach the file: the pictures of the filters say "unknown", and that wins.
    graph.append(f"[{last}]setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv[colored]")
    script = f"{prefix}-graph.txt"
    with open(script, "w", encoding="utf-8") as file:
        file.write(";\n".join(graph))
    encoder = project.render.get("encoder", "libx264")
    if factor < 1:
        quality = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", 26]
    elif encoder == "libx264":
        quality = ["-c:v", "libx264", "-preset", "fast", "-crf", 18]
    elif encoder == "h264_nvenc":
        quality = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", 20, "-b:v", 0]
    else:
        raise StepreelError(f'project.toml: the encoder is "libx264" or "h264_nvenc", not "{encoder}"')
    # Without B-frames, the clips can be joined without a new encoding and without a shift in time.
    media.run([*inputs, "-/filter_complex", script, "-map", "[colored]", "-frames:v", clip.frames, "-r", fps,
               *quality, "-bf", 0, "-g", fps * 2, "-pix_fmt", "yuv420p", *COLORS, "-y", target])


def _write_wav(path, samples):
    peak = float(np.abs(samples).max()) or 1.0
    if peak > 0.98:
        samples = samples * (0.98 / peak)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(timeline.RATE)
        file.writeframes((samples * 32767).astype("<i2").tobytes())


def loudness(path):
    """Return the integrated loudness in LUFS."""
    done = subprocess.run([media.ffmpeg(), "-hide_banner", "-nostdin", "-i", str(path), "-vn",
                           "-af", "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True)
    found = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", done.stderr.decode("utf-8", "replace"))
    if not found:
        raise StepreelError("The loudness of the sound could not be measured")
    return float(json.loads(found.group())["input_i"])


def _clock(value, comma=False):
    millis = round(value * 1000)
    hours, rest = divmod(millis, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    if comma:
        return f"{hours:02}:{minutes:02}:{rest // 1000:02},{rest % 1000:03}"
    return f"{hours * 60 + minutes}:{rest // 1000:02}"


def subtitles(clips):
    lines = [(clip.begin + line.start, clip.begin + line.end, line.text) for clip in clips for line in clip.lines]
    return "\n".join(f"{number}\n{_clock(start, True)} --> {_clock(end, True)}\n{text}\n"
                     for number, (start, end, text) in enumerate(lines, 1))


def chapters(clips):
    """Chapters for YouTube: the first at 0:00, each at least 10 s long, and at least three or none."""
    result = []
    for clip in clips:
        if not result or clip.begin - result[-1][0] >= 10:
            result.append((clip.begin, clip.segment["heading"]))
    total = clips[-1].begin + clips[-1].duration
    if len(result) > 1 and total - result[-1][0] < 10:
        result.pop()
    return result if len(result) >= 3 else []


def description(project, plan, clips):
    ja = project.language == "ja"
    song = " / ".join(part for part in (project.title, project.artist, project.chart) if part)
    parts = [plan["video_title"], plan["summary"], ("曲: " if ja else "Song: ") + song]
    marks = chapters(clips)
    if marks:
        parts.append("\n".join(f"{_clock(int(start))} {heading}" for start, heading in marks))
    made = []
    if project.director["engine"] != "offline":
        made.append("この動画の構成と話す内容は、生成AIの案をもとに作りました。" if ja
                    else "The structure and the narration of this video are based on a draft by generative AI.")
    if project.voice["engine"] != "silent":
        made.append("音声は合成音声です。" if ja else "The voice is synthetic.")
    if made:
        parts.append("\n".join(made))
    if project.voice["engine"] == "voicevox":
        parts.append(project.voice["credit"])
    parts.append("ゲームと楽曲の権利は、それぞれの権利者にあります。非公式の動画です。" if ja
                 else "The game and the music belong to their owners. This video is not official.")
    text = "\n\n".join(parts) + "\n"
    text = text.replace("<", "＜").replace(">", "＞")  # YouTube refuses the narrow ones.
    size = len(text.encode())
    if size > LONGEST_DESCRIPTION:
        raise StepreelError(f"The text for the description has {size} bytes, and YouTube takes {LONGEST_DESCRIPTION}. "
                            "Shorten summary or the headings in plan.json.")
    return text


def render(project, plan, analysis, preview=False, report=print):
    """Make the video and return its path."""
    fps, factor = (30, 0.5) if preview else (60, 1.0)
    texts = [line["text"] for segment in plan["segments"] for line in segment["narration"]]
    report(f"Reading {len(texts)} narrations with the engine {project.voice['engine']}")
    clips = timeline.build(plan, voice.speak(project, texts), fps)
    about = description(project, plan, clips)  # Before the slow part, because it may be too long.
    total = clips[-1].begin + clips[-1].duration
    project.out.mkdir(parents=True, exist_ok=True)
    name = "preview" if preview else "video"

    sound = project.work / f"{name}.wav"
    _write_wav(sound, timeline.mix(project, clips))
    gain = min(30.0, LOUDNESS - loudness(sound))
    files = [project.work / f"{name}-{number:02}.mp4" for number in range(1, len(clips) + 1)]
    report(f"Making {len(clips)} segments, {_clock(total)} in all")
    with ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 2) // 4))) as pool:
        jobs = [pool.submit(_clip, project, plan, analysis, clip, number, file, fps, factor)
                for number, (clip, file) in enumerate(zip(clips, files, strict=True), 1)]
        for job in jobs:
            job.result()

    listing = project.work / f"{name}-list.txt"
    listing.write_text("".join(f"file '{file.name}'\n" for file in files), encoding="utf-8")
    target = project.out / f"{name}.mp4"
    unfinished = project.work / f"{name}-unfinished.mp4"
    media.run(["-f", "concat", "-safe", 0, "-i", listing, "-i", sound, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
               "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false:latency=1",
               "-c:a", "aac", "-b:a", "320k", "-ar", timeline.RATE, "-movflags", "+faststart", "-y", unfinished])
    unfinished.replace(target)  # So a stop in the middle never leaves a broken video.
    if not preview:
        (project.out / "captions.srt").write_text(subtitles(clips), encoding="utf-8")
        (project.out / "description.txt").write_text(about, encoding="utf-8")
    return target
