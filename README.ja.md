# stepreel

[English](README.md)

> DanceDanceRevolutionなどのダンスゲームを撮った映像から、1曲を通しで見せて気軽な感想や雑談を添える、YouTube向けの動画を自動で作るツールです。

**2026年12月28日から、開発を凍結しています。** ターゲットとコンセプトを正しく捉えられていなかったため、決め直すまで、機能の追加や修正の予定はありません([#63](https://github.com/sa-kei728/stepreel/issues/63))。今の版は、そのまま使えます。

**使い方と編集の考え方: <https://sa-kei728.github.io/stepreel/ja/>**。撮り方、編集の仕組み、公開の前に確かめることを説明しています。

## 概要

ゲーム画面の映像と、あれば足元の映像、短いメモを渡します。Claude Codeが映像の静止画を見て編集案を書きます。それを人が直すと、ツールが動画を作ります。

- 長い録画の中の曲は、拍を手がかりに見つけます。
- 曲は途中で切りません。スローは標準では入れず、設定で曲の後に足せます。
- 字幕や文字が、矢印や判定に重なりません。
- 2台のカメラを音で合わせます。
- 合成音声が短い感想や雑談を読み、その間はゲームの音を下げます。
- 読み上げる文ごとに、何を根拠にしたかが残るので、人が確かめられます。
- ツールは何も公開しません。動画、字幕、概要欄の文を書き出すだけです。

## はじめ方

### 必要なもの

- Ubuntu 24.04とPython 3.12。WindowsではWSL2で動かします。ほかの環境では試していません。
- 日本語のフォント: `sudo apt install fonts-noto-cjk`。WSL2では、Windowsのフォントも使えます。
- ログイン済みの[Claude Code](https://code.claude.com/docs)。編集案を書くときに、利用枠を使います。映像の静止画とメモが送られます。
- 音声には[VOICEVOX](https://voicevox.hiroshiba.jp/)(日本語のみ)。ないときは字幕だけにするか、試し用にWindowsの音声を使えます。

ffmpegは、Pythonのパッケージと一緒に入ります。

### セットアップ

```sh
git clone https://github.com/sa-kei728/stepreel.git
cd stepreel
python3 -m venv .venv
.venv/bin/pip install -e .
source .venv/bin/activate
stepreel doctor        # 見つかったものを表示する
```

### 映像なしで試す

```sh
stepreel demo projects/demo
stepreel make projects/demo
```

架空のゲームの映像を描き、AIも音声も使わずに `projects/demo/out/video.mp4` を作ります。

### 動画を作る

```sh
stepreel new projects/my-song                 # この後、project.tomlとnotes.mdを書く
stepreel plan projects/my-song                # work/plan.jsonを作る
stepreel render projects/my-song --preview    # 小さく速い確認用
stepreel render projects/my-song              # out/にvideo.mp4、captions.srt、description.txt
```

何曲も続けて撮った長い録画では、`stepreel songs <録画>` が、各曲の時刻を `project.toml` に貼れる形で表示します。

公開の前に、`work/plan.json` の文をすべて読んでください。AIは間違えることがあります。

## 開発

```sh
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/python -m pytest
.venv/bin/python scripts/build_site.py _site   # 解説サイトを、画像も含めて作る
```

コーディングエージェントへの指示は [AGENTS.md](AGENTS.md)(英語)にあります。映像はコミットしないでください。プレーした人の姿や、ほかの権利者の音楽と絵が入っています。

## ドキュメント

- [解説サイト](https://sa-kei728.github.io/stepreel/ja/)
- [要求仕様](docs/requirements.md)と[決定の記録](docs/decisions/)
- [開発ツール](docs/ja/tools.md)
- [エージェントハーネス](docs/ja/harness.md)
- [開発と保守のルール](docs/ja/rules.md)
- [脆弱性の報告](SECURITY.md)

## ライセンス

まだ決めていません。コードを読むことはできますが、再利用は許諾していません。

このツールは非公式です。DanceDanceRevolutionは、コナミデジタルエンタテインメントの商標です。ゲーム、楽曲、画像の権利は、それぞれの権利者にあります。
