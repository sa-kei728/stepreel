# 要求仕様

stepreelが満たすべきことと、その理由です。作り方を決めた理由は[決定の記録](decisions/)にあります。

## 目的

ダンスゲームを撮った人が、編集ソフトを使わずに、YouTubeで公開する1曲の動画を作れるようにします。1曲を通しで見せ、気軽な感想や雑談を添えます。見る人が、曲、譜面、足の動きを最後まで追えることを、何より優先します。

- **公開先:** YouTube。形式、題名、概要欄は、YouTubeの決まりに合わせる。投稿は人が行う([D-14](decisions/D-14.md))。
- **使う人:** 自分のプレーを撮り、YouTubeに公開したい人。コマンドの入力はできるが、動画編集には詳しくない。
- **見る人:** 同じゲームをする人と、これから始める人。
- **最初の版で作るもの:** 1曲を通しで見せる動画(横長、曲の長さに10〜30秒を足したもの)。題名、曲の全体、結果、短いまとめの順に並ぶ。スローは標準では入れず、選んだときだけ曲の後に入れる([D-50](decisions/D-50.md))。

## 要求

「語り」は、声と字幕で伝える文のことです。短い感想、反応、雑談が中心です。スローについての要求は、スローの入った動画だけに当てはまります。

「確かめる場所」は、`tests/` にあるテストの名前です。「仮」と書いた数値は、[仮の数値](#仮の数値)のとおりに決め直します。

### 編集

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-001 | 動画には、プレーの区間がいつも1つだけあり、途中で切れない | 切ると、曲と判定のつながりが失われる | 必須 | `test_broken_rules_are_named` |
| REQ-002 | プレーの区間は、語りが入っても元の映像と同じ長さである | 速さを変えると、音楽と譜面が壊れる | 必須 | `test_play_keeps_its_length_and_the_last_voice_moves_forward` |
| REQ-003 | プレーの区間では、映像と音のずれが60分の1秒以内である | ずれると、踏むタイミングが違って見える | 必須 | `test_picture_and_sound_of_the_play_belong_together` |
| REQ-004 | 字幕、見出し、足元の映像が、ゲーム画面に重ならない | 矢印と判定が隠れると、プレーを追えない | 必須 | `test_nothing_covers_the_game` |
| REQ-005 | テンポが一定の曲と、同じテンポが12秒(仮)以上続く所では、スローの始まりと終わりが、その場所の拍から30ミリ秒以内にある | 拍の途中で切れると、音楽として不自然に聞こえる | 必須 | `test_borders_of_a_replay_are_on_the_beat`、`test_changes_of_the_tempo_are_found`、`test_borders_are_on_the_beat_of_their_place`、`test_replay_of_a_song_that_changes_tempo_is_on_the_beat`、`test_half_time_drums_keep_the_beat_of_the_whole_song`、`test_half_tempo_keeps_its_own_beat_in_a_song_that_is_steady_as_a_whole`、`test_slow_song_with_cymbals_between_the_beats_is_not_taken_for_twice_as_fast`、`test_song_with_a_busy_bass_is_on_the_beat`、`test_tempo_is_not_taken_for_two_thirds`、`test_tempo_is_not_taken_for_one_and_a_half_times`、`test_part_of_a_song_is_not_taken_for_two_thirds`、`test_changes_of_the_tempo_are_found_with_a_busy_bass` |
| REQ-006 | 拍が分からない曲と、曲の中の拍が分からない所では、スローの始まりと終わりを動かさない | 誤った拍に合わせると、かえってずれる | 必須 | `test_nothing_moves_when_the_tempo_is_not_steady`、`test_nothing_moves_without_a_clear_beat`、`test_part_of_a_song_that_is_not_steady_never_moves_off_the_beat`、`test_nothing_moves_when_a_busy_bass_leaves_doubt`、`test_raised_tempo_does_not_move_to_a_loud_bass_halfway`、`test_raised_tempo_does_not_move_to_a_bass_as_loud_as_the_drum`、`test_change_from_or_to_a_raised_tempo_does_not_move_off_the_beat`、`test_wrong_part_of_a_song_with_a_busy_bass_is_not_used` |
| REQ-007 | スローでも、音の高さが変わらない | 低くなった音では、曲と分からない | 必須 | `test_slow_replay_keeps_the_pitch` |
| REQ-008 | 本番の動画は、1920x1080、毎秒60コマである | 流れる矢印は、30コマでは追いにくい | 必須 | `test_video_has_the_right_form` |
| REQ-009 | 各区間のコマが、1つも欠けずに動画に入る | 欠けると、後ろの区間ほど音とずれる | 必須 | `test_every_picture_is_there` |

### 音声と字幕

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-010 | 語りの間は、ゲームの音を11デシベル下げる(仮) | 声が聞き取れ、曲も途切れない | 必須 | `test_game_is_quieter_while_somebody_speaks` |
| REQ-011 | プレーの区間の半分以上に、語りを入れない(仮) | 主役は曲とプレーである | 必須 | `test_broken_rules_are_named` |
| REQ-012 | 語りの文どうしが重ならない | 重なると聞き取れない | 必須 | `test_voices_never_overlap` |
| REQ-013 | プレー以外の区間は、語りが終わるまで続く | 文の途中で場面が変わらないようにする | 必須 | `test_replay_waits_for_the_voice` |
| REQ-014 | 動画全体の音量は、-14 LUFS(誤差1以内)である | YouTubeで、ほかの動画との音量の差を小さくする | 必須 | `test_loudness`、`test_loudness_is_right_when_the_limiter_works_hard` |
| REQ-015 | 語りと同じ時刻の字幕ファイルを作る | 音を出せない人と、耳の聞こえにくい人も見られる | 必須 | `test_captions_and_description` |
| REQ-016 | 日本語と英語の語りを選べる | 見る人が国内だけではない | 推奨 | `test_one_file_can_hold_both_views` |
| REQ-017 | 同じ設定で読んだ文は、もう一度読まない | 文を1つ直すたびに、全部を待たずに済む | 推奨 | `test_each_text_is_read_once` |
| REQ-018 | 音声を使わず、字幕だけの動画も作れる | 音声エンジンがなくても使える | 必須 | `test_captions_and_description` |

### 映像の読み込み

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-019 | 画面と足元を別々に撮ったとき、音から60分の1秒以内に合わせる | 手で合わせるのは難しく、時間もかかる | 必須 | `test_two_cameras_are_matched_within_one_picture` |
| REQ-020 | 音で合わせた結果がはっきりしないとき、動画を作らずに止まり、手で指定する方法を示す | ずれた動画は、見ただけでは気付きにくい | 必須 | `test_footage_of_another_song_is_refused` |
| REQ-021 | 1つのファイルに画面と足元が入った映像も使える | 配信の録画は、この形が多い | 必須 | `test_one_file_can_hold_both_views` |
| REQ-022 | 足元の映像がなくても動画を作れる | 画面だけを撮る人もいる | 必須 | `test_one_file_can_hold_both_views` |
| REQ-023 | 画面の四隅を指定すると、斜めから撮った画面を正面に直す | 店舗では、正面から撮れないことが多い | 推奨 | `test_corners_make_the_screen_straight` |
| REQ-024 | 切り抜く位置を調べるために、目盛りの付いた静止画を書き出せる | 数値を読み取る別のソフトが要らない | 推奨 | `test_grid_picture` |

### AIと編集案

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-025 | 編集案の語りには、1文ごとに根拠の種類(メモ、静止画、解析、曲の情報)が付く | 人が、確かめる文を選べる | 必須 | `test_broken_rules_are_named` |
| REQ-026 | 編集案が規則を破ったとき、破った点を伝えて直させ、3回で直らなければ理由を示して止まる | 終わらない繰り返しで、利用枠を使い切らない | 必須 | `test_plan_that_stays_broken_stops_the_tool` |
| REQ-027 | スローの語りは、細かい間隔の静止画で見直してから決める | 粗い間隔の静止画では、左右の足を誤った | 必須 | `test_claude_gets_the_broken_rules_and_the_closer_pictures` |
| REQ-028 | 動画の書き出しは、人が直した編集案だけを使い、AIを呼ばない | 直した内容が変わらず、何度でも作り直せる | 必須 | `test_render_works_without_ai_and_a_stop_keeps_the_old_video` |
| REQ-029 | 編集案を作り直すとき、前の案を別の名前で残す | 人が直した内容を失わない | 必須 | `test_new_plan_keeps_the_old_one` |
| REQ-030 | AIの処理は、ファイルの読み取りだけができる | メモや映像に書かれた指示で、PCを操作されない | 必須 | `test_claude_can_only_read` |
| REQ-031 | AIを使わずに、決まった形の編集案でも動画を作れる | AIの契約がなくても試せる | 推奨 | `test_plan_without_ai_keeps_the_rules` |

### 公開の準備

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-032 | 概要欄の文に、AIの案と合成音声を使ったことを、使ったときだけ書く | 見る人に正直に伝える | 必須 | `test_description_names_the_ai_and_the_voice` |
| REQ-033 | VOICEVOXを使うとき、クレジットの指定がなければ止まる | 利用規約が、表記を求めている | 必須 | `test_mistakes_are_explained` |
| REQ-034 | 概要欄のチャプターは、0:00から始まり、10秒以上のものが3つ以上あるときだけ書く | YouTubeがチャプターとして扱う条件である | 推奨 | `test_chapters_need_three_of_ten_seconds` |
| REQ-035 | 映像、静止画、編集案を、Claude Codeと、指定された音声エンジン以外に送らない | 公開するかどうかは、撮った人が決める | 必須 | `test_nothing_is_sent_without_ai_and_a_voice`、`test_voicevox_is_the_only_destination`、`test_only_ffmpeg_claude_and_powershell_are_started`、`test_a_redirect_of_the_voice_engine_is_not_followed` |
| REQ-036 | 映像とプロジェクトのフォルダは、gitの対象にならない | 個人の映像と、他者の楽曲を公開しない | 必須 | `test_footage_is_never_committed` |

### 使いやすさと性能

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-037 | 設定、映像、音声エンジン、空き容量の問題は、何を直せばよいかを1つの文で示し、終了コード1で終わる | プログラムの内部の表示では、使う人が直せない | 必須 | `test_mistakes_are_explained`、`test_missing_engine_is_explained`、`test_full_disk_is_explained`、`test_wrong_blur_areas_are_explained` |
| REQ-038 | 書き出しが途中で止まっても、前に作った動画は壊れない | 壊れた動画を公開しない | 必須 | `test_render_works_without_ai_and_a_stop_keeps_the_old_video` |
| REQ-039 | 解説サイトは、日本語と英語で同じ節を持つ | 片方だけが古くならない | 必須 | `test_both_languages_have_the_same_sections` |
| REQ-040 | 本番の書き出しは、動画の長さ以内に終わる(仮) | 直して見直す作業を、続けられる | 推奨 | なし(手で測る) |

### YouTubeの決まり

値の出典は[D-14](decisions/D-14.md)にあります。

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-041 | 編集案の動画の題名は、100文字以内である | これより長い題名は、YouTubeに登録できない | 必須 | `test_broken_rules_are_named`、`test_long_song_name_fits_the_title_without_ai` |
| REQ-042 | 概要欄の文がUTF-8で5,000バイトを超えるとき、書き出しを始めずに止まる | これより長い文は、YouTubeに登録できないことがある。書き出した後では、待った時間が無駄になる | 必須 | `test_description_fits_youtube` |
| REQ-043 | 題名と概要欄の文に、半角の `<` と `>` を残さない | YouTubeが受け付けない文字である | 必須 | `test_description_fits_youtube` |
| REQ-044 | 本番の動画は、MP4、H.264 High、4:2:0、BT.709、AAC-LC 48kHzステレオで、目次(moov)が先頭にある | YouTubeが勧める形式で、変換による色と音の変化を避けられる | 必須 | `test_video_has_the_form_that_youtube_recommends` |

### 写り込みを隠す

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-045 | 指定した範囲を、AIに渡す静止画と、書き出す動画のすべてのコマでぼかす | 写り込んだ人と名前を、公開する前に隠せるようにする | 必須 | `test_blurred_areas_cannot_be_made_out_in_the_video`、`test_blurred_areas_cannot_be_made_out_in_the_pictures_for_the_ai`、`test_filters_leave_every_pixel_outside_as_it_was` |
| REQ-046 | 時刻を指定した範囲は、元の映像のその時刻の間だけぼかす | 名前の位置は画面ごとに違う。名前を隠すために、譜面まで見えなくなるのを防ぐ | 必須 | `test_time_limits_hold_for_exactly_their_frames`、`test_time_limits_follow_the_footage_in_the_video`、`test_time_limits_hold_in_the_pictures_for_the_ai` |

### 長い録画

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-047 | 長い録画に、拍の分かる20秒以上の曲が、無音や話し声を8秒以上挟んで入っているとき、各曲の始まりと終わりを、3秒以内の誤差で、`project.toml`の`[range]`に書ける形で示す | 始まりと終わりの時刻を、自分で調べて書くのは手間がかかる | 推奨 | `test_three_songs_are_found_within_three_seconds`、`test_songs_with_a_short_gap_stay_apart_and_a_stop_does_not_cut_a_song`、`test_the_same_song_twice_is_found_twice`、`test_a_song_that_changes_its_tempo_stays_one_song`、`test_a_preview_of_the_song_before_it_is_left_out`、`test_talk_over_a_quiet_song_does_not_cut_it`、`test_printed_range_can_be_used_in_a_project` |
| REQ-048 | 長い録画で曲が見つからないとき、その理由と、時刻を手で書く方法を示す | 次に何をすればよいかが分からないと、動画を作れない | 必須 | `test_no_song_is_explained_with_the_way_by_hand`、`test_a_recording_shorter_than_the_smoothing_is_explained`、`test_a_very_short_file_is_explained` |
| REQ-049 | 長い録画から曲を探すとき、元の録画を変えない | 撮り直せない映像を失わない | 必須 | `test_finding_songs_leaves_the_recording_as_it_was` |

### 拍を手で決める

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-050 | テンポが一定の曲で、`beat`に正しい拍から40ミリ秒以内の時刻があり、テンポの推定か`bpm`が正しいとき、スローの始まりと終わりが、正しい拍から30ミリ秒以内にある | 音だけでは、拍と、拍の間の音を見分けられない曲がある | 推奨 | `test_beat_from_the_user_decides_where_the_beat_is`、`test_beat_from_the_user_is_not_moved_to_a_note_between_the_beats` |
| REQ-051 | `beat`があり`bpm`がない曲で、テンポが一定に聞こえないとき、スローの始まりと終わりを動かさず、`bpm`も書く方法を示す | テンポの変わる曲を1つの拍からそろえると、誤った所へ動く | 必須 | `test_beat_from_the_user_is_not_enough_when_the_tempo_is_not_steady`、`test_beat_from_the_user_does_not_help_without_sound` |

### 雑談とスロー

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-052 | `slow`の設定がないとき、作った編集案にスローが入らない | 同じ場面を何度も見せると、くどく感じる人がいる | 必須 | `test_no_slow_motion_unless_it_is_chosen` |
| REQ-053 | `slow = true`のとき、曲の後にスローを入れた編集案を作れる | 足運びなどを、もう一度見せたい人もいる | 推奨 | `test_plan_without_ai_keeps_the_rules`、`test_claude_is_told_to_chat_and_not_to_make_up_feelings` |
| REQ-054 | 人が編集案に書いたスローは、`slow`の設定がなくても受け付ける | 人が直した案を、設定のために書き直させない | 推奨 | `test_slow_motion_written_by_hand_is_kept` |
| REQ-055 | AIへの指示は、撮った人の感想と体験を、メモにあることだけから書くよう求める | 本人が思っていないことを、本人の言葉として公開しない | 必須 | `test_claude_is_told_to_chat_and_not_to_make_up_feelings` |

### 曲と声の大きさ

| ID | 要求 | 理由 | 優先度 | 確かめる場所 |
|---|---|---|---|---|
| REQ-056 | 声と混ぜる前の曲の大きさは、録画の音の大きさによらず、-20 LUFS(誤差1以内)である(仮) | 主役は曲とプレーである。声もおよそ-20 LUFSなので、小さく録れた曲も声に負けない | 必須 | `test_song_is_as_loud_as_a_voice_however_the_footage_was_recorded` |

## 仮の数値

| 要求 | 仮の値 | 今までに分かったこと | 決める場所 |
|---|---|---|---|
| REQ-005 | 同じテンポが12秒以上 | 本物の録画の29曲で測った。テンポが一定と判定された15曲は、すべての時刻が正しい拍へ動いた。一定なのに一定と判定されない13曲は、1曲で2つの区間が見つかり、12曲では動かない。テンポの変わる曲は1曲だけで、動かない([D-37](decisions/D-37.md)、[D-39](decisions/D-39.md))。見つかった区間が少ないので、12秒という長さが足りるかは、分かっていない | テンポの変わる本物の曲を、もっと多く測ったとき |
| REQ-010 | 11デシベル | 1曲で、Windowsの音声で確かめた | VOICEVOXで3曲を作ったとき(1.0の条件) |
| REQ-011 | 半分 | 読む速さは、日本語で毎秒6.5文字と見積もった | 同じ |
| REQ-056 | -20 LUFS | 音の小さい録画の1曲で、声のない所の平均が、約-34デシベルから約-20デシベルに上がった。耳では確かめていない | REQ-010と同じ |
| REQ-040 | 動画の長さ | 2分35秒の動画を64秒で書き出した。開発に使うPC1台での値 | 同じ |

## うまくいかないとき

起きることと、その扱いです。番号は、対応する要求です。

| 相手 | ない | 遅い | 途中で止まる | 2回起きる | 大きすぎる | 内容や版が違う | 相手が違う |
|---|---|---|---|---|---|---|---|
| 映像ファイル | 止まる(037) | ローカルのファイルなので、待つ | 読めない映像として止まる(037) | 読むだけなので、影響なし | 1曲、10分まで(037)。曲を探す録画の長さは制限せず、10分ずつ読む | HDRは警告する。音のない画面の映像では止まる(037)。曲が見つからなければ、理由を示す(048) | 違う曲なら、音が合わずに止まる(020) |
| `project.toml` と編集案 | 作るコマンドを示して止まる(037) | 該当なし | 形の誤りとして止まる(037) | `new` は上書きしない。編集案は前のものを残す(029) | 語り、題名、概要欄の文の長さを制限する(011、041、042) | 知らない項目、規則の違反、範囲の外の`beat`、範囲の変更で止まる(037)。`beat`が正しい拍かは、音からは分からないので、直した後の時刻を示し、使う人が確かめる(050) | 該当なし |
| Claude Code | 入れ方か、AIなしの設定を示して止まる(037) | 15分で止まる(037) | 案が得られないと止まる(037) | 前の案を残す(029) | 静止画の枚数に上限がある | 規則に合わない案は直させ、3回で止まる(026) | 読み取りしかできない(030) |
| 音声エンジン | 起動するか、字幕だけにする方法を示して止まる(037) | 1文につき120秒で止まる(037) | 作りかけの音声を消して止まる(037) | 同じ文は読み直さない(017) | 語りの長さを制限する(011) | 読めない文や声の番号を示して止まる(037) | 音声でない返事なら、`url` を確かめるよう示して止まる(037) |
| 書き出し先 | フォルダを作る | 待つ | 前の動画を残す(038) | 新しい動画に置き換える | 空き容量がないと示して止まる(037) | 該当なし | 該当なし |

## 品質特性

ISO/IEC 25010:2023の9つの特性と、対応する要求です。

| 特性 | 要求、または要求がない理由 |
|---|---|
| 機能適合性 | REQ-001〜REQ-034、REQ-041、REQ-042、REQ-045〜REQ-048、REQ-050〜REQ-056 |
| 性能効率性 | REQ-017、REQ-040 |
| 互換性 | REQ-008、REQ-014、REQ-034、REQ-041〜REQ-044 |
| インタラクション能力 | REQ-024、REQ-037、REQ-039 |
| 信頼性 | REQ-020、REQ-029、REQ-038、REQ-049 |
| セキュリティ | REQ-030、REQ-035、REQ-036、REQ-045、REQ-046 |
| 保守性 | 要求はない。CIの検査とテストで保つ |
| 柔軟性 | REQ-018、REQ-022、REQ-031 |
| 安全性 | 要求はない。動画を作るだけで、人や物を動かさない。画面の点滅は、ツールからは加えない |

## 対応環境

- **対応する:** Ubuntu 24.04(WSL2を含む)、Python 3.12、SDRの映像、1曲で10秒以上10分以内の範囲。
- **対応しない:** Windowsで直接動かすこと(Smart App Controlが、Pythonの部品を止めることがあるため)、HDRの映像(色が薄くなるので警告する)。
- **試していない:** macOS、ほかのLinux、2台のカメラで実際に撮った映像。

## 最初の版で作らないもの

縦長の短い動画、長い録画からの見どころ探し、写り込んだ顔を自動で見つけてぼかすこと、画面の切り替わりを自動で見つけてぼかす範囲を変えること、動く人を追いかけてぼかすこと、HDRの変換、切り抜く位置の自動検出、VOICEVOX以外の英語の合成音声、少しずつテンポが変わる曲での拍合わせ、サムネイルの画像、YouTubeへの自動の投稿。必要なものから、issueで扱います。

## 指標

2026-12-28に数えました。

| No. | 指標 | 結果 | 補足 |
|---|---|---|---|
| 1 | 理由 | 56/56 | |
| 2 | 要求は1つずつ | 56/56 | |
| 3 | 合否が決まる | 56/56 | |
| 4 | 受け入れ条件 | 55/56 | REQ-055は指示の文だけを確かめる。AIが守ったかは、人が編集案を読んで確かめる。REQ-040は、テストで確かめていない。REQ-047の3秒以内は、本物の録画では29曲中16曲だった([D-23](decisions/D-23.md))。REQ-005は、本物の録画の29曲では、テンポが一定と判定された15曲だけが、曲全体で満たす。残りの14曲のうち、1曲は一部で拍に合い、13曲ではスローを動かさない([D-39](decisions/D-39.md))。この13曲も、`beat`を書くと合わせられる(3曲は`bpm`も要る)。REQ-050は、拍の4分の1前のベースが特に強い合成音では、900回のうち894回だけ満たす([D-48](decisions/D-48.md)) |
| 5 | テスト | 55/55 | テストが挙がっている要求。名前があることは `test_requirements_name_real_tests` が確かめる |
| 6 | 仮の数値 | 5/5 | |
| 7 | 品質特性 | 9/9 | |
| 8 | うまくいかないとき | 35/35 | |
| 9 | 残っている矛盾 | 0 | |
