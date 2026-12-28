# stepreel

[日本語](README.ja.md)

> Turns footage of a dance rhythm game, such as DanceDanceRevolution, into a video for YouTube that shows one song from beginning to end, with casual impressions and small talk.

**Development is frozen since 2026-12-28.** The target and the concept were not understood correctly, so no features or fixes are planned until they are decided again ([#63](https://github.com/sa-kei728/stepreel/issues/63)). You can still use the current version as it is.

**Guide: <https://sa-kei728.github.io/stepreel/en/>**. It explains how to film, how the edit works, and what to check before you publish.

## Overview

You give it the footage of the game screen, optionally the footage of your feet, and a few notes. Claude Code looks at still pictures of the footage and writes an edit plan. You correct the plan, and the tool makes the video.

- The songs in a long recording are found by their beat.
- The song is never cut. There is no slow motion by default, and a setting adds it after the song.
- Captions and texts never cover the arrows or the judgement.
- Two cameras are matched by their sound.
- A synthetic voice reads short impressions and small talk, and the game gets quieter meanwhile.
- Every sentence says what it is based on, so that you can check it.
- The tool publishes nothing. It writes the video, the captions, and a text for the description.

## Getting Started

### Prerequisites

- Ubuntu 24.04, also in WSL2 on Windows, with Python 3.12. Other systems are not tested.
- A Japanese font: `sudo apt install fonts-noto-cjk`. In WSL2, the fonts of Windows are found too.
- [Claude Code](https://code.claude.com/docs), signed in. It writes the plan, and that counts toward your usage. Still pictures of your footage and your notes are sent to it.
- For the voice, [VOICEVOX](https://voicevox.hiroshiba.jp/) (Japanese only). Without it, use captions only, or the voice of Windows for a preview.

ffmpeg comes with the Python packages.

### Setup

```sh
git clone https://github.com/sa-kei728/stepreel.git
cd stepreel
python3 -m venv .venv
.venv/bin/pip install -e .
source .venv/bin/activate
stepreel doctor        # shows what was found
```

### Try it without footage

```sh
stepreel demo projects/demo --language en
stepreel make projects/demo
```

This draws footage of an invented game and makes `projects/demo/out/video.mp4`, without AI and without a voice.

### Make a video

```sh
stepreel new projects/my-song                 # then edit project.toml and notes.md
stepreel plan projects/my-song                # writes work/plan.json
stepreel render projects/my-song --preview    # small and fast
stepreel render projects/my-song              # out/video.mp4, captions.srt, description.txt
```

With a long recording of several songs, `stepreel songs <recording>` shows the times of each song, ready to paste into `project.toml`.

Read every sentence of `work/plan.json` before you publish. AI makes mistakes.

## Development

```sh
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/python -m pytest
.venv/bin/python scripts/build_site.py _site   # the guide, with its pictures
```

Instructions for coding agents are in [AGENTS.md](AGENTS.md). Never commit footage: it holds a person's play, and music and pictures that belong to others.

## Documentation

- [Guide](https://sa-kei728.github.io/stepreel/en/)
- [Requirements](docs/requirements.md) and [decisions](docs/decisions/) (Japanese)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [Rules of development and maintenance](docs/rules.md)
- [Security policy](SECURITY.md)

## License

No license has been chosen yet, so the code may be read but not reused.

This is not an official product. DanceDanceRevolution is a trademark of Konami Digital Entertainment. The game, its music, and its pictures belong to their owners.
