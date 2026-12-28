"""Checks that footage, stills, and plans go nowhere but to Claude Code and the chosen voice engine (REQ-035).

An audit hook of Python sees every connection and every program that this process starts. It cannot see what a
started program does, so the programs are limited too, and no argument of ffmpeg may name a network address.
"""

import hashlib
import importlib
import json
import re
import socket
import sys
import threading
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from stepreel import StepreelError, analysis, cli, media, plan, project, voice

NETWORK = {"socket.connect", "socket.sendto", "socket.sendmsg", "socket.bind", "socket.getaddrinfo",
           "socket.gethostbyname", "socket.gethostbyaddr"}
# Other ways to start a program than subprocess. os.posix_spawn is how subprocess may start one.
OTHER_STARTS = {"os.system", "os.exec", "os.spawn", "os.startfile", "os.fork", "os.forkpty"}
ADDRESS = re.compile(r"://|\b(?:https?|tcp|udp|tls|rtp|rtmps?|rtsp|srt|sctp|ftp|sftp|icecast|zmq|amqp):", re.I)
# The script can send anything, so a change to it must be read for that before this value is changed.
POWERSHELL_SCRIPT = "8cbfd74c79e60a46eeb83fe607fbddc2525ce1228e4b4bf0b6a979757c504053"

_guard = None


class Forbidden(Exception):
    pass


class Guard:
    def __init__(self, programs, address):
        self.ffmpeg = media.ffmpeg()
        self.programs = {self.ffmpeg if name == "ffmpeg" else name for name in programs}
        self.address = address
        self.violations, self.started, self.connected = [], set(), set()

    def see(self, event, arguments):
        if event in NETWORK:
            # The host and the port are the arguments of a lookup, and the address of a socket otherwise.
            target = arguments[:2] if event == "socket.getaddrinfo" else arguments[-1]
            if event not in ("socket.getaddrinfo", "socket.connect") or target != self.address:
                self.refuse(f"{event} {target}")
            self.connected.add(target)
        elif event in ("subprocess.Popen", "os.posix_spawn"):
            program, given = str(arguments[0]), [str(value) for value in arguments[1]]
            if event == "os.posix_spawn":  # Its first argument is the full path of the program that was found.
                program = given[0]
            if program not in self.programs:
                self.refuse(f"started {program}")
            if program == self.ffmpeg and any(ADDRESS.search(value) for value in given[1:]):
                self.refuse(f"ffmpeg got a network address: {given[1:]}")
            if program == "powershell.exe" and (
                    given[1:-1] != ["-NoProfile", "-NonInteractive", "-Command"]
                    or hashlib.sha256(given[-1].encode()).hexdigest() != POWERSHELL_SCRIPT):
                self.refuse("PowerShell got something else than the script of the Windows voice")
            self.started.add(program)
        elif event in OTHER_STARTS:
            self.refuse(f"{event} {arguments}")

    def refuse(self, what):
        # The code under test may catch the error, so what happened is also kept until the end.
        self.violations.append(what)
        raise Forbidden(what)


def _hook(event, arguments):
    if _guard:
        _guard.see(event, arguments)


sys.addaudithook(_hook)  # A hook cannot be removed. Without a guard it does nothing.


@contextmanager
def guarded(*programs, address=None):
    """Fail when the code starts another program, or connects to anything but `address`, a (host, port)."""
    global _guard
    guard = Guard(programs, address)
    media.probe.cache_clear()  # So that nothing is skipped because an earlier test did it.
    _guard = guard
    try:
        yield guard
    finally:
        _guard = None
        assert not guard.violations, guard.violations


@pytest.fixture(autouse=True)
def proxy(monkeypatch):
    """Set a proxy for every test, because it would be a second destination (#12)."""
    for name in ("no_proxy", "NO_PROXY", "REQUEST_METHOD"):
        monkeypatch.delenv(name, raising=False)
    for name in ("http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://192.0.2.1:3128")
    monkeypatch.setattr(urllib.request, "_opener", None)  # It keeps the proxies of the first request.
    importlib.reload(voice)  # urllib reads the proxies when voice.CONNECTION is made.


@contextmanager
def voice_engine(answer):
    """Run a server in place of VOICEVOX. `answer` gets the path and returns the status, the headers, and the body."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            status, headers, body = answer(self.path)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST

        def log_message(self, *arguments):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address
    finally:
        server.shutdown()
        server.server_close()


def voicevox_at(address):
    return f'engine = "voicevox"\ncredit = "x"\nurl = "http://127.0.0.1:{address[1]}"'


def make_project(footage, folder, voice_settings, director="offline"):
    for name in ("screen.mp4", "player.mp4"):
        (folder / name).symlink_to(footage / name)
    (folder / "project.toml").write_text(
        'title = "Private"\n[range]\nstart = "0:03"\nend = "0:20"\n[screen]\nfile = "screen.mp4"\n'
        f'[player]\nfile = "player.mp4"\n[voice]\n{voice_settings}\n[director]\nengine = "{director}"\n',
        encoding="utf-8")
    return folder


def fake_program(folder, name, code):
    path = folder / name
    path.write_text(f"#!{sys.executable}\n{code}", encoding="utf-8")
    path.chmod(0o755)


def test_nothing_is_sent_without_ai_and_a_voice(footage, tmp_path):
    folder = make_project(footage, tmp_path, 'engine = "silent"')
    with guarded("ffmpeg") as guard:
        assert cli.main(["make", str(folder)]) == 0
    assert guard.started and (folder / "out" / "video.mp4").is_file()


def test_voicevox_is_the_only_destination(footage, tmp_path):
    media.run(["-f", "lavfi", "-i", "sine=frequency=300:duration=1:sample_rate=24000", tmp_path / "tone.wav"])
    sound = (tmp_path / "tone.wav").read_bytes()

    def answer(path):
        return 200, {}, b'{"speedScale": 1.0}' if path.startswith("/audio_query") else sound

    with voice_engine(answer) as address:
        folder = make_project(footage, tmp_path, voicevox_at(address))
        with guarded("ffmpeg", address=address) as guard:
            assert cli.main(["make", str(folder), "--preview"]) == 0
        assert guard.connected == {address}


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_of_the_voice_engine_is_not_followed(footage, tmp_path, status):
    got = []
    with voice_engine(lambda path: (got.append(path), (200, {}, b"{}"))[1]) as other, \
            voice_engine(lambda path: (status, {"Location": f"http://127.0.0.1:{other[1]}{path}"}, b"")) as address:
        settings = project.load(make_project(footage, tmp_path, voicevox_at(address)))
        with guarded(address=address) as guard, pytest.raises(StepreelError, match="another address"):
            voice.speak(settings, ["こんにちは"])
    assert guard.connected == {address} and not got


def test_doctor_asks_the_voice_engine_without_a_proxy(monkeypatch, capsys):
    with voice_engine(lambda path: (200, {}, b'"0.0.0"')) as address:
        monkeypatch.setattr(voice, "URL", f"http://127.0.0.1:{address[1]}")
        with guarded(address=address):
            cli.doctor()
    assert 'VOICEVOX: "0.0.0"' in capsys.readouterr().out


def test_only_ffmpeg_claude_and_powershell_are_started(footage, tmp_path, monkeypatch):
    """Claude Code and PowerShell are replaced by small programs, so that the real code starts them."""
    folder = make_project(footage, tmp_path, 'engine = "windows"', director="claude")
    settings = project.load(folder)
    answer = plan.offline(settings, analysis.analyze(settings))
    (tmp_path / "answer.json").write_text(json.dumps({"structured_output": answer}), encoding="utf-8")
    programs = tmp_path / "programs"
    programs.mkdir()
    fake_program(programs, "claude",
                 f"import sys\nsys.stdin.read()\nprint(open({str(tmp_path / 'answer.json')!r}).read())\n")
    fake_program(programs, "powershell.exe", """\
import json, struct, wave
for line in json.load(open("voice-job.json", encoding="utf-8"))["lines"]:
    with wave.open(line["file"], "wb") as file:
        file.setparams((1, 2, 24000, 0, "NONE", ""))
        file.writeframes(struct.pack("<h", 8000) * 24000)
""")
    monkeypatch.setenv("PATH", str(programs), prepend=":")

    with guarded("ffmpeg", "claude", "powershell.exe") as guard:
        assert cli.main(["make", str(folder), "--preview"]) == 0
    assert guard.started == {media.ffmpeg(), "claude", "powershell.exe"}


@pytest.mark.parametrize("send", [
    lambda: urllib.request.urlopen("http://192.0.2.1/", timeout=1),
    lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("192.0.2.1", 9)),
    lambda: media.run(["-f", "lavfi", "-i", "anullsrc", "-t", 1, "-f", "wav", "tcp://192.0.2.1:9"]),
    lambda: voice.subprocess.run(["curl", "http://192.0.2.1/"]),
    lambda: voice.subprocess.run("true", shell=True),
    lambda: voice.subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "iwr 192.0.2.1"]),
], ids=["http", "udp", "ffmpeg", "program", "shell", "powershell"])
def test_the_guard_notices_other_traffic(send):
    """Without this, the other tests would also pass when the guard sees nothing."""
    with pytest.raises(AssertionError), guarded("ffmpeg", "powershell.exe", address=("127.0.0.1", 50021)):
        try:
            send()
        except (Forbidden, OSError):  # Code that goes on after an error is still found at the end.
            pass
