import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from stepreel import StepreelError, media, voice


@pytest.fixture
def engine(settings, tmp_path, monkeypatch):
    """A small server that answers like VOICEVOX. `state` changes its answers and counts the texts it reads."""
    media.run(["-f", "lavfi", "-i", "sine=frequency=300:duration=1:sample_rate=24000", tmp_path / "tone.wav"])
    state = {"sound": (tmp_path / "tone.wav").read_bytes(), "status": 200, "read": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            asked = self.path.startswith("/audio_query")
            state["read"] += not asked
            self.send_response(state["status"])
            self.end_headers()
            self.wfile.write(json.dumps({"speedScale": 1.0}).encode() if asked else state["sound"])

        def log_message(self, *arguments):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for old in settings.work.glob("voice-*.wav"):
        old.unlink()
    monkeypatch.setitem(settings.voice, "engine", "voicevox")
    monkeypatch.setitem(settings.voice, "url", f"http://127.0.0.1:{server.server_port}")
    yield state
    server.shutdown()
    server.server_close()


def test_each_text_is_read_once(settings, engine):
    first = voice.speak(settings, ["こんにちは", "さようなら"])
    assert engine["read"] == 2
    assert all(0.9 < len(samples) / voice.RATE < 1.2 and np.abs(samples).max() > 0.05 for samples in first)
    voice.speak(settings, ["こんにちは", "別の文"])
    assert engine["read"] == 3


@pytest.mark.parametrize("change, message", [
    ({"status": 422}, "refused the text"),
    ({"sound": b"<html>"}, "does not answer like VOICEVOX"),
])
def test_wrong_answers_are_explained_and_not_kept(settings, engine, change, message):
    engine.update(change)
    with pytest.raises(StepreelError, match=message):
        voice.speak(settings, ["こんにちは"])
    assert not list(settings.work.glob("voice-*.wav"))


def test_missing_engine_is_explained(settings, engine, monkeypatch):
    monkeypatch.setitem(settings.voice, "url", "http://127.0.0.1:9")
    with pytest.raises(StepreelError, match="silent"):
        voice.speak(settings, ["こんにちは"])


def test_voicevox_is_refused_for_english(settings, engine, monkeypatch):
    object.__setattr__(settings, "language", "en")
    try:
        with pytest.raises(StepreelError, match="Japanese only"):
            voice.speak(settings, ["Hello"])
    finally:
        object.__setattr__(settings, "language", "ja")
