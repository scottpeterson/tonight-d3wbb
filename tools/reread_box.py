#!/usr/bin/env python3
"""Read the box score of one past game again, and replace its player lines in the stored slate.

Use it when a card of a past night has the players of another game. Give the address of the box score page of a team
whose own players must be right. The script changes nothing in two cases: the players' points on the page are not its
final, or half or more of a team's players on the page are not on that team's roster.

Usage: uv run --with beautifulsoup4 python tools/reread_box.py GAME_ID URL [--apply]
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fetch_data as f  # noqa: E402


def reread(game, url):
    """Put the lines of the box score page at `url` into `game`. Returns the page's (home, away) score."""
    result = f.read_box_page(game, url)
    if not result:
        raise SystemExit(f"{game['id']}: {url} is no finished box score of that date")
    fault = f.box_fault(game, result)
    if fault:
        raise SystemExit(f"{game['id']}: {fault}")
    f.take_box(game, result, url)
    return tuple(game["final"])


def main(args):
    apply = "--apply" in args
    gid, url = [a for a in args if a != "--apply"]
    path = f.SLATES / f"{gid[:10]}.json"
    slate = json.loads(path.read_text())
    game = next(g for g in slate["games"] if g["id"] == gid)
    before = (game.get("final"), len(game.get("top_lines") or []))
    score = reread(game, url)
    print(f"{gid}: final {before[0]} is {list(score)}, {before[1]} lines are {len(game['top_lines'])}")
    for team in (game["home"], game["away"]):
        print(f"  {team}: " + ", ".join(f"{x['name']} {x['line']['pts']}" for x in game["top_lines"] if x["team"] == team))
    if apply:
        path.write_text(json.dumps(slate, separators=(",", ":")))
        f.fit_plays(game, url)


if __name__ == "__main__":
    main(sys.argv[1:])
