"""The edit plan: its form, its rules, and a fixed plan without AI."""

from stepreel import StepreelError
from stepreel.analysis import nearest_beat

KINDS = ("card", "play", "replay", "result")
BASES = ("notes", "frames", "analysis", "project")
SPEEDS = (0.5, 0.75, 1.0)
# Characters that a voice reads in one second. Provisional; docs/requirements.md says where they are decided.
PACE = {"ja": 6.5, "en": 14.0}
LONGEST = {"ja": 60, "en": 130}
LONGEST_TITLE = 100  # characters; the limit of YouTube

NARRATION = {
    "type": "object",
    "properties": {
        "at": {"type": "number"},
        "text": {"type": "string"},
        "basis": {"type": "string", "enum": list(BASES)},
    },
    "required": ["at", "text", "basis"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {
        "video_title": {"type": "string"},
        "summary": {"type": "string"},
        "points": {"type": "array", "items": {"type": "string"}},
        "segments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "heading": {"type": "string"},
                    "body": {"type": "string"},
                    "start": {"type": "number"},
                    "end": {"type": "number"},
                    "speed": {"type": "number", "enum": list(SPEEDS)},
                    "focus": {"type": "string", "enum": ["screen", "player"]},
                    "narration": {"type": "array", "items": NARRATION},
                },
                "required": ["kind", "heading", "start", "end", "narration"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["video_title", "summary", "points", "segments"],
    "additionalProperties": False,
}


def reading_time(text, language):
    return len(text) / PACE[language]


def normalize(plan, analysis):
    """Fill in defaults, and move the borders of replays to the beat."""
    for segment in plan.get("segments", []):
        segment.setdefault("body", "")
        segment.setdefault("focus", "screen")
        segment.setdefault("speed", 1.0)
        if segment["kind"] != "replay":
            segment["speed"] = 1.0
        else:
            segment["start"] = nearest_beat(analysis, segment["start"])
            segment["end"] = nearest_beat(analysis, segment["end"])
        segment["narration"].sort(key=lambda line: line["at"])
    return plan


def problems(plan, analysis, language, has_player, slow=True):
    """Return what breaks the rules of the edit, as sentences that a person or the AI can act on.

    `slow` says whether replays are allowed. They always are in a plan that a person has corrected.
    """
    found = []
    segments = plan.get("segments", [])
    plays = [segment for segment in segments if segment["kind"] == "play"]
    if len(plays) != 1:
        found.append(f"There must be exactly one play segment, so that the song is never cut. Found {len(plays)}.")
    if len(plan["video_title"]) > LONGEST_TITLE:
        found.append(f"video_title has {len(plan['video_title'])} characters; YouTube takes {LONGEST_TITLE}.")
    if not 1 <= len(plan.get("points", [])) <= 4:
        found.append("Give one to four points.")
    for number, segment in enumerate(segments, 1):
        where = f"Segment {number} ({segment['kind']})"
        length = segment["end"] - segment["start"]
        if segment["kind"] == "card":
            if segment["start"] != 0 or not 2 <= length <= 15:
                found.append(f"{where}: start is 0 and end is 2 to 15 seconds.")
        elif segment["start"] < analysis["start"] or segment["end"] > analysis["end"] + 0.01:
            found.append(f"{where}: stay between {analysis['start']:.1f} and {analysis['end']:.1f}.")
        if segment["kind"] == "replay" and not slow:
            found.append(f"{where}: leave out every replay. This video has no slow motion.")
        if segment["kind"] == "play" and length < 5:
            found.append(f"{where}: the play is shorter than 5 s.")
        if segment["kind"] == "replay" and not 1.5 <= length <= 20:
            found.append(f"{where}: a replay shows 1.5 to 20 seconds of the footage.")
        if segment["kind"] == "result" and not 1 <= length <= 30:
            found.append(f"{where}: the result takes 1 to 30 seconds.")
        if segment["focus"] == "player" and not has_player:
            found.append(f"{where}: there is no player footage to focus on.")
        spoken = 0.0
        for line in segment["narration"]:
            if not segment["start"] <= line["at"] <= segment["end"]:
                found.append(f"{where}: narration at {line['at']} is outside of the segment.")
            if not line["text"].strip():
                found.append(f"{where}: a narration is empty.")
            if len(line["text"]) > LONGEST[language]:
                found.append(f"{where}: a narration has {len(line['text'])} characters; "
                             f"the limit is {LONGEST[language]}. Split it: {line['text'][:20]}...")
            if line["basis"] not in BASES:
                found.append(f"{where}: the basis of a narration is one of {', '.join(BASES)}.")
            spoken += reading_time(line["text"], language)
        if segment["kind"] == "play":
            if spoken > length * 0.5:
                found.append(f"{where}: about {spoken:.0f} s of speech in {length:.0f} s. "
                             "Leave at least half of the play without speech.")
            for line, later in zip(segment["narration"], segment["narration"][1:], strict=False):
                if line["at"] + reading_time(line["text"], language) > later["at"] + 0.5:
                    found.append(f"{where}: the narration at {line['at']} is still running at {later['at']}.")
            if segment["narration"]:
                last = segment["narration"][-1]
                if last["at"] + reading_time(last["text"], language) > segment["end"]:
                    found.append(f"{where}: the last narration does not end before the play ends.")
    return found


def require_valid(plan, analysis, language, has_player, slow=True):
    try:
        found = problems(plan, analysis, language, has_player, slow)
    except (KeyError, TypeError, AttributeError) as error:
        raise StepreelError(f"plan.json does not have the right form: {error!r}") from None
    if found:
        raise StepreelError("plan.json needs a correction:\n- " + "\n- ".join(found))


def busiest(analysis, length=6):
    """Return the second at which the player moves most over `length` seconds."""
    values = analysis["motion"]
    if len(values) <= length:
        return analysis["start"]
    sums = [sum(values[i:i + length]) for i in range(len(values) - length + 1)]
    return analysis["start"] + sums.index(max(sums))


def offline(project, analysis):
    """A plan without AI: title, whole range, and a slow replay if it is chosen. It claims nothing about the play."""
    ja = project.language == "ja"
    title = project.title
    hello = f"今回の曲は、{title}です。" if ja else f"This time we look at {title}."
    if len(hello) > LONGEST[project.language]:
        hello = "今回の曲は、こちらです。" if ja else "Let's look at this song."
    plan = {
        "video_title": f"{title} {project.chart}".strip()[:LONGEST_TITLE],
        "summary": title,
        "points": ["曲の始まりから終わりまで"] if ja else ["The whole song in one piece"],
        "segments": [
            {"kind": "card", "heading": title, "body": project.chart, "start": 0, "end": 4, "narration": [
                {"at": 0.4, "text": hello, "basis": "project"}]},
            {"kind": "play", "heading": "プレー" if ja else "Play", "start": analysis["start"],
             "end": analysis["end"], "narration": []},
        ],
    }
    if project.director["slow"]:
        first = busiest(analysis)
        plan["segments"].append({
            "kind": "replay", "heading": "スロー" if ja else "Slow motion", "start": first,
            "end": min(first + 6, analysis["end"]), "speed": 0.5,
            "focus": "player" if project.player else "screen", "narration": [
                {"at": first + 0.3,
                 "text": "動きが最も多い場面を、半分の速さで見てみましょう。" if ja
                 else "Here is the busiest part at half speed.", "basis": "analysis"}]})
    return plan
