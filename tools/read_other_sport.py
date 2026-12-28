"""Print the StatBroadcast scores of another sport's games as JSON, and open their pages in Scott's Chrome.

The program that writes a slate for live_card.py runs this each minute (README.md, "Another sport"). A game takes part
when its `link` is a StatBroadcast game page. The tabs follow the rules of tools/open_game_tabs.py. Each tab's URL has
the sport, so chrome_receiver.py records it with the read. The women's games ignore a read that has a sport.

Output, for each game with a read that counts: {"GAME ID": {"final": [home, away]}} or {"GAME ID": {"snapshot": {...}}}.
A page gives the period as a number. This script reads each game as two halves, so it is not for a sport with quarters.

Usage: read_other_sport.py --sport mbb --slate live-card/mbb/slates/2026-12-28.json [--games ID ID] [--no-tabs]
"""

import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

import open_game_tabs as tabs

f = tabs.f
GAME_PAGE = re.compile(r"^https?://stats\.statbroadcast\.com/broadcast/\?id=\d+$")


def period_of(status):
    """(clock, period number) of a status that fetch_data.sb_status() wrote for quarters, or None: "15:46 Q2" gives
    ("15:46", 2), and "02:10 OT" gives ("02:10", 5)."""
    m = re.match(r"^(\d+:\d\d) (?:Q(\d)|OT(\d*))$", status)
    return m and (m[1], int(m[2]) if m[2] else 4 + int(m[3] or 1))


def in_halves(status):
    """The status of a game with two halves: "15:46 Q2" gives "15:46 2nd half", and "02:10 Q3" gives "02:10 OT"."""
    at = period_of(status)
    if not at:
        return status
    clock, n = at
    return f"{clock} " + {1: "1st half", 2: "2nd half", 3: "OT"}.get(n, f"OT{n - 2}")


def is_final(box):
    """True for a page that says so. A clock at 0:00 with a leader is no final: a corrected shot can still tie the game."""
    return box["status"].lower().startswith("final")


def shows_game(game, box):
    """False when the page has the full names of its teams and none of them is a team of the game. A page with codes only,
    such as CRN and DRX for Cairn at Drexel, says nothing."""
    sides = box["sides"].values()
    if any(s["name"] == s["id"] for s in sides):
        return True
    return any(f.names_team(s, game, t) for s in sides for t in ("home", "away"))


def home_away(game, box):
    """The (home, away) score, or None at a neutral site when the page's names and codes fit both ways equally well. The
    page's home team is then a guess."""
    def fit(home, away):
        return sum(f.side_fit(box["sides"][k], game, t, []) + any(f.sb_code_fits(box["sides"][k]["id"], n) for n in game.get(t + "_names") or [game[t]])
                   for k, t in (("H", home), ("V", away)))
    same, turned = fit("home", "away"), fit("away", "home")
    if game.get("neutral") and same == turned:
        return None
    score = [box["score"]["H"], box["score"]["V"]]
    return score[::-1] if turned > same else score


def score_of(game, entry, now):
    """The final or the snapshot that one read gives the game, or None for a read that does not count."""
    tip, at = (datetime.datetime.fromisoformat(x) for x in (game["tip"], entry["at"]))
    box = entry["box"]
    score = home_away(game, box)
    if at < tip or not score or not shows_game(game, box):
        return None
    if is_final(box):
        return {"final": score} if at - tip >= f.FINAL_EARLIEST else None
    if now - at > f.CHROME_LIVE:
        return None
    home, away = score
    return {"snapshot": {"home": home, "away": away, "status": in_halves(box["status"]), "at": entry["at"]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sport", required=True)
    parser.add_argument("--slate", type=Path, required=True)
    parser.add_argument("--games", nargs="*", metavar="ID", help="only these games of the slate")
    parser.add_argument("--no-tabs", action="store_true", help="open no page")
    parser.add_argument("--reads", type=Path, default=tabs.READS)
    args = parser.parse_args()
    now = datetime.datetime.now(datetime.UTC)
    games = [g for g in json.loads(args.slate.read_text())["games"] if g.get("tip") and GAME_PAGE.match(g.get("link") or "")
             and (args.games is None or g["id"] in args.games)]
    data = tabs.load(args.reads, {})
    reads = data.get("boxes", {})
    if not args.no_tabs:
        # Each sport has its own file, because two programs would write one file at the same time.
        over = {k for k, e in reads.items() if is_final(e["box"])}
        playing = [g for g in games if f.page_key(g["link"]) not in over]
        tabs.open_tabs(playing, data, now, tabs.LOGS / f"opened_tabs_{args.sport}.json", f"&sport={args.sport}")
    found = {}
    for g in games:
        entry = reads.get(f.page_key(g["link"]))
        if entry and (score := score_of(g, entry, now)):
            found[g["id"]] = score
    print(json.dumps(found))


if __name__ == "__main__":
    sys.exit(main())
