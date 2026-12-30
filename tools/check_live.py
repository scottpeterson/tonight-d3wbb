#!/usr/bin/python3
"""Report a live file that lost a value of its scheduled card, a game with no score after tipoff, and a score that stopped.

tools/dispatch_finals.sh runs this at each start, for the women's and the men's games of the night. A game is late when
it has no score 20 minutes to 4 hours after tipoff. A score stopped when a live game has no new one for 45 minutes.
logs/check_live.json keeps the texts of the night, so a text is reported one time each night. Each new text is a line in
logs/check_live.log. New lost values, new stopped scores, and new late games with a stats link also give one
notification. A late game with no link gives only the line. For a test, LIVE_CHECK_NOTIFY is a program that gets the
text of the notification.

/usr/bin/python3 runs it (3.9), with the standard library only."""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
# A night ends at 4 a.m. Eastern, as in tonight() of live_card.py. That file needs beautifulsoup4 to import.
NIGHT_ENDS = 4
# The reads of a feed are 5 minutes apart at most, so three or more reads then found no score.
LATE_FROM, LATE_TO = timedelta(minutes=20), timedelta(hours=4)
# After a first score, no game had the same score, period, and clock for more than 21 minutes and then a change (the
# files of 4 days in December 2026).
STOPPED = timedelta(minutes=45)
NOTIFIED = ("lost", "late", "stopped")
SHOWN = 3


def empty(value):
    return value is None or value in ("", [], {})


def moment(text):
    """The time of a text that ends in Z. fromisoformat() of Python 3.9 refuses the Z."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def problems(sport, live, card, now):
    """(kind, text) for each lost value, each late game, and each score that stopped. `live` and `card` are the two files of one night."""
    cards = {g["id"]: g for g in card["games"]}
    for g in live["games"]:
        scheduled = cards.get(g["id"], {})
        if g.get("status") == "final" or not empty(scheduled.get("final")):
            continue
        name = f"{g['away']['name']} at {g['home']['name']} ({sport})"
        for field, value in scheduled.items():
            # The score of a live game takes the place of its label.
            if field == "statsLabel" and g.get("status") == "live":
                continue
            if not empty(value) and empty(g.get(field)):
                yield "lost", f"{name}: {field} is missing"
        score = g.get("live") or {}
        if g.get("status") == "live" and score and not score["over"] and now - moment(score["updated"]) >= STOPPED:
            yield "stopped", f"{name}: no new score for 45 minutes"
        if g.get("status") != "scheduled" or not empty(g.get("off")) or empty(g.get("tip")):
            continue
        if LATE_FROM <= now - moment(g["tip"]) <= LATE_TO:
            yield "late, no link" if empty(g.get("stats")) else "late", f"{name}: no score"


def files(day, root, home):
    """(sport, live file, scheduled card) of one night."""
    men = home / "projects" / "d3-bball-npi" / "live-card" / "mbb"
    return [("women's", root / "live-card" / "card" / f"{day}.json", home / "projects" / "tonight-d3wbb-runner" / "docs" / "card" / f"{day}.json"),
            ("men's", men / "live" / f"{day}.json", men / "card" / f"{day}.json")]


def notify(texts, log):
    text = "\n".join(texts[:SHOWN])
    if len(texts) > SHOWN:
        text += f"\nand {len(texts) - SHOWN} more. See {log}."
    program = os.environ.get("LIVE_CHECK_NOTIFY")
    if program:
        subprocess.run([program, text], check=True)
    else:
        # The text is an argument of the script, so a quotation mark in a name cannot end a string of it.
        subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Live scores"',
                        "-e", "end run", text], check=True)


def main(now=None, root=ROOT, home=None):
    now = now or datetime.now(timezone.utc)
    day = (now.astimezone(ZoneInfo("America/New_York")) - timedelta(hours=NIGHT_ENDS)).date().isoformat()
    state, log = root / "logs" / "check_live.json", root / "logs" / "check_live.log"
    state.parent.mkdir(parents=True, exist_ok=True)
    saved = json.loads(state.read_text()) if state.exists() else {}
    texts = saved["texts"] if saved.get("date") == day else []
    new = []
    for sport, live, card in files(day, root, home or Path.home()):
        if not (live.exists() and card.exists()):
            continue
        for kind, text in problems(sport, json.loads(live.read_text()), json.loads(card.read_text()), now):
            if text not in texts:
                texts.append(text)
                new.append((kind, text))
    if new:
        with log.open("a") as f:
            f.writelines(f"{now.astimezone(timezone.utc):%F %T} {kind}: {text}\n" for kind, text in new)
    tmp = state.with_suffix(".tmp")
    tmp.write_text(json.dumps({"date": day, "texts": texts}) + "\n")
    tmp.replace(state)
    told = [text for kind, text in new if kind in NOTIFIED]
    if told:
        notify(told, log)


if __name__ == "__main__":
    main()
