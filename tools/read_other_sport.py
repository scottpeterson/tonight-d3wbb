"""Print the scores of another sport's games from Scott's Chrome as JSON, and open their pages there.

The program that writes a slate for live_card.py runs this each minute (README.md, "Another sport"). A game takes part
when its `link` or `boxscore` is a page that open_game_tabs.readable() accepts: a Presto box score, a StatBroadcast game
page, or a StatBroadcast events page. The tabs follow the rules of tools/open_game_tabs.py. Each tab's URL has the sport,
so chrome_receiver.py records it with the read. The women's games ignore a read that has a sport.

A short link gets the address behind it. logs/links_SPORT.json keeps the addresses.

The interest score sets how often a Presto tab reloads, as for the women's games. The live card of the night, in the folder
`live` next to the folder of the slate, has the scores. logs/tiers_SPORT.json gives them to chrome_receiver.py.

Output, for each game with a read that counts: {"GAME ID": {"final": [home, away]}} or {"GAME ID": {"snapshot": {...}}}.
A game with a short link also has "link", the address behind it.
A page gives the period as a number. This script reads each game as two halves, so it is not for a sport with quarters.

Usage: read_other_sport.py --sport mbb --slate live-card/mbb/slates/2026-12-28.json [--games ID ID] [--no-tabs]
"""

import argparse
import datetime
import http.client
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import open_game_tabs as tabs
from build_site import COLD_INTEREST, HOT_INTEREST

f = tabs.f
LINK_TRIES = 3  # a short link that gives an error three times keeps its own address
# The caller stops this script after 60 seconds. A link can need 6 requests.
LINK_TIMEOUT = 5
LINK_SECONDS = 15  # after this time, the next run asks for the other links


def resolve(games, known, clock=time.monotonic):
    """Add to `known` where each short link of the games goes: {short link: {"to": address or None, "tries": count}}."""
    start = clock()
    for link in dict.fromkeys(g["link"] for g in games if f.is_short(g.get("link"))):
        entry = known.setdefault(link, {"to": None, "tries": 0})
        if entry["to"] or entry["tries"] >= LINK_TRIES:
            continue
        if clock() - start > LINK_SECONDS:
            return
        entry["tries"] += 1
        try:
            entry["to"] = f.short_target(link, LINK_TIMEOUT) or link
        except (OSError, http.client.HTTPException) as error:
            print(f"{link}: not resolved: {error!r}", file=sys.stderr)


def with_links(game, known):
    """The game with the address behind its short link."""
    link = f.unshorten(game.get("link"))
    return dict(game, link=(known.get(link) or {}).get("to") or link)


def right_day(page, game):
    """False for a Presto page of another date, as in fetch_data.read_presto_page()."""
    day = f.presto_box_date(page)
    return day is None or day.isoformat() == game["date"]


def page_of(game, follows=None, sport=None):
    """The page of the game that Chrome can read, or None. The extension finds the game page behind an events page."""
    page = next((p for p in (game.get("link"), game.get("boxscore")) if tabs.readable(p) and right_day(p, game)), None)
    if page and f.SB_EVENTS.search(page):
        hit = (follows or {}).get(f.follow_key(page, game["away"], game["home"], sport)) or {}
        return hit["to"] if hit.get("date") == game.get("date") else page
    return page


def tier(interest):
    return "hot" if interest >= HOT_INTEREST else "cold" if interest < COLD_INTEREST else "warm"


def tiers_of(games, card):
    """{page key: tier} of the games, from the interest scores of the live card. A game that is not on it has no tier."""
    interest = {c["id"]: ((c.get("live") or {}).get("interest") or c.get("interest") or {}).get("rating") for c in card.get("games", [])}
    return {f.page_key(g["link"]): tier(interest[g["id"]]) for g in games if interest.get(g["id"]) is not None}


def period_of(status):
    """(clock, period number) of a status that fetch_data.sb_status() wrote for quarters, or None: "15:46 Q2" gives
    ("15:46", 2), and "02:10 OT" gives ("02:10", 5)."""
    m = re.match(r"^(?:(\d+:\d\d) )?(?:Q(\d)|OT(\d*))$", status)
    return m and (m[1] or "", int(m[2]) if m[2] else 4 + int(m[3] or 1))


def in_halves(status, presto=False):
    """The status of a game with two halves: "15:46 Q2" gives "15:46 2nd half", and "02:10 Q3" gives "02:10 OT". Presto
    writes the overtime itself, so its "OT" is the first one."""
    at = period_of(status)
    if not at or (presto and "OT" in status):
        return status
    clock, n = at
    return f"{clock} ".lstrip() + {1: "1st half", 2: "2nd half", 3: "OT"}.get(n, f"OT{n - 2}")


def is_final(box):
    """True for a page that says so. A clock at 0:00 with a leader is no final: a corrected shot can still tie the game."""
    return box["status"].lower().startswith("final")


def shows_game(game, box):
    """False when the page has the full names of its teams and none of them is a team of the game. A page with codes only,
    such as CRN and DRX for Cairn at Drexel, says nothing. A Presto page has no codes. Its names and players decide, as for
    a women's game."""
    sides = box["sides"].values()
    if any("id" not in s for s in sides):
        return f.feed_is_game(game, box["sides"], box["lines"])
    if any(s["name"] == s["id"] for s in sides):
        return True
    return any(f.names_team(s, game, t) for s in sides for t in ("home", "away"))


def home_away(game, box):
    """The (home, away) score, or None at a neutral site when the names and codes of a StatBroadcast page fit both ways
    equally well. The page's home team is then a guess. A Presto page follows the rule of the women's games."""
    if "id" not in box["sides"]["H"]:
        return list(f.oriented(game, box))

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
    if not home and not away:  # a clock before tipoff, as in snapshot() of fetch_data.py
        return None
    return {"snapshot": {"home": home, "away": away, "status": in_halves(box["status"], entry.get("source") == "presto"), "at": entry["at"]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sport", required=True)
    parser.add_argument("--slate", type=Path, required=True)
    parser.add_argument("--games", nargs="*", metavar="ID", help="only these games of the slate")
    parser.add_argument("--no-tabs", action="store_true", help="open no page")
    parser.add_argument("--reads", type=Path, default=tabs.READS)
    args = parser.parse_args()
    now = datetime.datetime.now(datetime.UTC)
    data = tabs.load(args.reads, {})
    listed = [g for g in json.loads(args.slate.read_text())["games"] if g.get("tip") and (args.games is None or g["id"] in args.games)]
    links_file = tabs.LOGS / f"links_{args.sport}.json"
    known = tabs.load(links_file, {})
    resolve(listed, known)
    links_file.write_text(json.dumps(known, indent=1, sort_keys=True))
    resolved = [with_links(g, known) for g in listed]
    games = [dict(g, link=page) for g in resolved if (page := page_of(g, data.get("follow"), args.sport))]
    tiers = tiers_of(games, tabs.load(args.slate.parent.parent / "live" / args.slate.name, {}))
    (tabs.LOGS / f"tiers_{args.sport}.json").write_text(json.dumps(tiers, indent=1, sort_keys=True))
    reads = data.get("boxes", {})
    if not args.no_tabs:
        # Each sport has its own file, because two programs would write one file at the same time.
        over = {k for k, e in reads.items() if is_final(e["box"])}
        # An extension that names no version finds only women's rows on an events page.
        playing = [g for g in games if f.page_key(g["link"]) not in over and (data.get("reader") or not f.SB_EVENTS.search(g["link"]))]
        tabs.open_tabs(playing, data, now, tabs.LOGS / f"opened_tabs_{args.sport}.json", args.sport)
    # The caller also gets the address behind a short link, because it can be the feed of another school.
    found = {g["id"]: {"link": g["link"]} for g, old in zip(resolved, listed, strict=True) if g["link"] != old["link"]}
    for g in games:
        entry = reads.get(f.page_key(g["link"]))
        if entry and (score := score_of(g, entry, now)):
            found.setdefault(g["id"], {}).update(score)
    print(json.dumps(found))


if __name__ == "__main__":
    sys.exit(main())
