"""Turns narrations into sound."""

import hashlib
import json
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import numpy as np

from stepreel import StepreelError, media
from stepreel.plan import reading_time

RATE = 48000
URL = "http://127.0.0.1:50021"

# The names of the files are fixed and the text comes from a file, so nothing from the plan is part of the command.
WINDOWS = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$folder = (Get-Location).ProviderPath
$job = [IO.File]::ReadAllText("$folder\\voice-job.json", [Text.Encoding]::UTF8) | ConvertFrom-Json
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$found = $voice.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $job.language }
if (-not $found) { throw "Windows has no voice for the language $($job.language)" }
$voice.SelectVoice(@($found)[0].VoiceInfo.Name)
$voice.Rate = 1
foreach ($line in $job.lines) {
  $voice.SetOutputToWaveFile("$folder\\$($line.file)")
  $voice.Speak($line.text)
}
$voice.Dispose()
"""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *arguments):
        return None  # urllib then raises HTTPError.


# The narration goes to the address in the project and nowhere else, so proxies and redirects are not used (REQ-035).
CONNECTION = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def _request(url, body=None):
    request = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    with CONNECTION.open(request, timeout=120) as answer:
        return answer.read()


def _voicevox(project, lines):
    base = project.voice.get("url", URL).rstrip("/")
    speaker = int(project.voice.get("speaker", 3))
    try:
        for path, text in lines:
            query = json.loads(_request(
                f"{base}/audio_query?" + urllib.parse.urlencode({"text": text, "speaker": speaker})))
            query["speedScale"] = float(project.voice.get("speed", 1.1))
            sound = _request(f"{base}/synthesis?speaker={speaker}", json.dumps(query).encode())
            if not sound.startswith(b"RIFF"):
                raise ValueError("no sound")
            path.write_bytes(sound)
    except urllib.error.HTTPError as error:
        if 300 <= error.code < 400:
            raise StepreelError(f"The program at {base} points to another address, and stepreel does not follow it. "
                                "Check url.") from None
        raise StepreelError(f"VOICEVOX refused the text or the speaker {speaker}: {error}") from None
    except (ValueError, TypeError) as error:
        raise StepreelError(f"The program at {base} does not answer like VOICEVOX ({error}). Check url.") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise StepreelError(
            f"VOICEVOX does not answer at {base} ({error}). Start it, or set engine = \"silent\" in [voice].") from None


def _windows(project, lines):
    if not shutil.which("powershell.exe"):
        raise StepreelError("The engine \"windows\" needs Windows or WSL2.")
    job = {"language": project.language, "lines": [{"file": path.name, "text": text} for path, text in lines]}
    file = project.work / "voice-job.json"
    file.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS],
                          cwd=project.work, capture_output=True)
    if done.returncode:
        raise StepreelError(f"The Windows voice failed: {done.stderr.decode('utf-8', 'replace').strip()[-300:]}")


def speak(project, texts):
    """Return the samples (mono, 48 kHz) of each text. Texts that did not change are not read again."""
    engine = project.voice["engine"]
    if engine == "silent":
        return [np.zeros(round(reading_time(text, project.language) * RATE), np.float32) for text in texts]
    if engine == "voicevox" and project.language != "ja":
        raise StepreelError("VOICEVOX reads Japanese only. Use the engine \"windows\" or \"silent\" for English.")
    project.work.mkdir(parents=True, exist_ok=True)
    settings = [engine, project.language, *(project.voice.get(key) for key in ("speaker", "speed"))]
    paths = []
    for text in texts:
        key = hashlib.sha256(json.dumps([*settings, text]).encode()).hexdigest()[:16]
        paths.append(project.work / f"voice-{key}.wav")
    missing = {path: text for path, text in zip(paths, texts, strict=True) if not path.is_file()}
    if missing:
        try:
            {"voicevox": _voicevox, "windows": _windows}[engine](project, list(missing.items()))
        except BaseException:
            for path in missing:  # A file that is only half written must not be used the next time.
                path.unlink(missing_ok=True)
            raise
    result = []
    for path in paths:
        data = media.run(["-i", path, "-ac", 1, "-ar", RATE, "-f", "f32le", "-"])
        samples = np.frombuffer(data, np.float32)
        loud = np.flatnonzero(np.abs(samples) > 0.003)
        if not len(loud):
            raise StepreelError(f"The voice is silent for: {texts[paths.index(path)]}")
        result.append(samples[max(0, loud[0] - 480): loud[-1] + 2400])
    return result
