import copy
import json
from dataclasses import replace

import pytest

from stepreel import StepreelError, director
from stepreel import plan as plans
from stepreel.analysis import nearest_beat


def test_plan_without_ai_keeps_the_rules(plan, studied):
    assert plans.problems(plan, studied, "ja", True) == []
    assert [segment["kind"] for segment in plan["segments"]] == ["card", "play", "replay"]


def test_slow_motion_written_by_hand_is_kept(plan, studied):
    plans.require_valid(plan, studied, "ja", True)
    assert plan["segments"][2]["kind"] == "replay"


@pytest.mark.parametrize("slow", [True, False])
def test_claude_is_told_to_chat_and_not_to_make_up_feelings(settings, studied, monkeypatch, slow):
    monkeypatch.setitem(settings.director, "slow", slow)
    text = director.prompt(settings, studied, [])
    assert "It is not a lesson." in text and "small talk" in text
    assert "What the player felt, thought, did, or plans comes only from the notes." in text
    assert ("`replay`, one to three times" in text) == slow
    assert ("\n5. `card`" in text) == slow and "\n4. " in text


def test_long_song_name_fits_the_title_without_ai(settings, studied):
    settings = replace(settings, title="あ" * 120)
    plan = plans.normalize(plans.offline(settings, studied), studied)
    assert plans.problems(plan, studied, "ja", True) == []


def say(text, at, basis="notes"):
    return {"at": at, "text": text, "basis": basis}


@pytest.mark.parametrize("change, message", [
    (lambda p: p["segments"].append(copy.deepcopy(p["segments"][1])), "exactly one play"),
    (lambda p: p["segments"].pop(1), "exactly one play"),
    (lambda p: p["segments"][1].update(end=999), "stay between"),
    (lambda p: p["segments"][2].update(end=p["segments"][2]["start"] + 1), "1.5 to 20"),
    (lambda p: p["segments"][0].update(end=60), "2 to 15"),
    (lambda p: p.update(points=[]), "one to four points"),
    (lambda p: p.update(video_title="あ" * 101), "YouTube takes 100"),
    (lambda p: p["segments"][1]["narration"].append(say("あ" * 61, 5)), "the limit is 60"),
    (lambda p: p["segments"][1]["narration"].append(say("足の動き", 300)), "outside of the segment"),
    (lambda p: p["segments"][1]["narration"].append(say("足の動き", 5, "guess")), "basis"),
    (lambda p: p["segments"][1]["narration"].extend([say("あ" * 40, 5), say("い", 6)]), "still running"),
    (lambda p: p["segments"][1]["narration"].append(say("あ" * 40, 36)), "does not end before"),
    (lambda p: p["segments"][1]["narration"].extend(say("あ" * 45, at) for at in (4, 12, 20)), "without speech"),
])
def test_broken_rules_are_named(plan, studied, change, message):
    changed = copy.deepcopy(plan)
    change(changed)
    assert message in " ".join(plans.problems(changed, studied, "ja", True))


def test_focus_needs_player_footage(plan, studied):
    assert "no player footage" in " ".join(plans.problems(plan, studied, "ja", False))


def test_borders_of_a_replay_are_on_the_beat(plan, studied):
    replay = plan["segments"][2]
    for border in (replay["start"], replay["end"]):
        assert nearest_beat(studied, border) == pytest.approx(border, abs=0.001)


def test_nothing_moves_when_the_tempo_is_not_steady(studied):
    assert nearest_beat({**studied, "steady": False}, 12.345) == 12.345


def test_new_plan_keeps_the_old_one(settings, studied, plan):
    file = settings.work / "plan.json"
    for number in (1, 2):
        file.write_text(f'"corrected {number}"', encoding="utf-8")
        director.direct(settings, studied, report=lambda text: None)
        assert (settings.work / f"plan-old-{number}.json").read_text(encoding="utf-8") == f'"corrected {number}"'
    for old in settings.work.glob("plan-old-*.json"):
        old.unlink()


def test_wrong_form_is_an_error_and_not_a_crash(studied):
    with pytest.raises(StepreelError, match="right form"):
        plans.require_valid({"segments": [{"kind": "play"}]}, studied, "ja", True)


@pytest.fixture
def with_ai(settings, monkeypatch):
    monkeypatch.setitem(settings.director, "engine", "claude")
    return settings


def test_claude_gets_the_broken_rules_and_the_closer_pictures(with_ai, plan, studied, monkeypatch):
    bad = copy.deepcopy(plan)
    bad["points"] = []
    answers, questions = [bad, plan, plan], []

    def ask(project, text):
        questions.append(text)
        return copy.deepcopy(answers[len(questions) - 1])

    monkeypatch.setattr(director, "ask", ask)
    assert director.direct(with_ai, studied, report=lambda text: None) == plan
    assert "one to four points" in questions[1]
    assert "replay-1-sheet-player.jpg" in questions[2]
    assert (with_ai.work / "replay-1-sheet-player.jpg").is_file()
    assert (with_ai.work / "screen-sheet-1.jpg").is_file()


def test_no_slow_motion_unless_it_is_chosen(with_ai, plan, studied, monkeypatch):
    monkeypatch.setitem(with_ai.director, "slow", False)
    offline = plans.normalize(plans.offline(with_ai, studied), studied)
    assert [segment["kind"] for segment in offline["segments"]] == ["card", "play"]
    assert plans.problems(offline, studied, "ja", True, slow=False) == []
    # The AI is not asked for a replay, and one that it writes all the same goes back to it.
    answers, questions = [plan, offline], []

    def ask(project, text):
        questions.append(text)
        return copy.deepcopy(answers[len(questions) - 1])

    monkeypatch.setattr(director, "ask", ask)
    assert director.direct(with_ai, studied, report=lambda text: None) == offline
    assert "replay" not in questions[0] and "leave out every replay" in questions[1]
    assert len(questions) == 2


def test_plan_that_stays_broken_stops_the_tool(with_ai, plan, studied, monkeypatch):
    bad = {**copy.deepcopy(plan), "points": []}
    calls = []
    monkeypatch.setattr(director, "ask", lambda project, text: calls.append(text) or copy.deepcopy(bad))
    with pytest.raises(StepreelError, match="one to four points"):
        director.direct(with_ai, studied, report=lambda text: None)
    assert len(calls) == director.ATTEMPTS


def test_claude_can_only_read(with_ai, monkeypatch):
    seen = {}

    def run(command, **options):
        seen.update(command=command, **options)

        class Done:
            stdout, stderr, returncode = json.dumps({"structured_output": {"a": 1}}).encode(), b"", 0
        return Done

    monkeypatch.setattr(director.subprocess, "run", run)
    assert director.ask(with_ai, "text") == {"a": 1}
    command = seen["command"]
    assert command[command.index("--tools") + 1] == "Read"
    assert "--strict-mcp-config" in command and "--safe-mode" in command
    assert "text" not in command and seen["input"] == b"text"
