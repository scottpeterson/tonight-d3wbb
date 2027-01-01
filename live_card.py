#!/usr/bin/env python3
"""Write docs/card/<date>.json with the live scores of one night, while its games are on.

    python3 live_card.py --out FOLDER [--day 2026-12-28]

The script runs the page's own functions (LIVE_JS in build_site.py) in one Node process: the scheduler, the feed
reader, the win probability, the interest score, and the final rules. So it gives the values of the page. The interest
score sets the time between two reads of a game, with 30 minutes at most, or the same time for all games when too many are on. live_card.js replaces the browser: it gives the functions the slate, and
it writes FOLDER/<date>.json in place of drawing cards. README.md describes `status` and `live`.

With --if-due it stops at once unless a game tips off in the next 20 minutes or can be live now. tools/start_live_card.sh
uses that. It stops when no game of the night can be live any more. A second copy stops at once with exit code 75."""
import argparse
import fcntl
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from build_site import CARD_PARTS, CARD_STATUS_JS, SITE, js_part
from fetch_data import UA

ROOT = Path(__file__).resolve().parent
# A night ends at 4 a.m. Eastern. A game that tipped off late can still be on after midnight.
NIGHT_ENDS = 4
# The exit code that asks for another start later: a second copy runs, or the site did not answer.
TRY_LATER = 75
# The functions and constants of LIVE_JS that read feeds and decide when to read, on top of the ones for a card.
READ_PARTS = [
    "BUDGET_PER_MIN", "GAME_MS", "HALF_MS", "tokens", "WAIT_CURVE", "waitMs", "SIBLING_FEEDS", "siblingFeeds", "siblingLink", "probeFeeds", "nextCheck", "lastLook",
    "teamTokens", "overlap", "initials", "codeHit", "GENERIC_WORDS", "CP1252", "repair", "feedJson", "unaccent", "nameWords", "lineLast", "rosterOf",
    "rosterHits", "namesTeam", "OUR_SHARE", "feedIsGame", "otherGame", "sideFit", "orientFit", "mdy", "feedDateOk", "periodName", "statusText", "num", "ma",
    "sidearmLines", "hockeyState", "sidearmTotals", "espnState", "espnLines", "CLOCK_FINAL_MS", "clockFinal", "readFeed", "norm", "words", "lineWords", "matchNewcomer",
    "rememberLive", "rememberHalf", "remember", "halfUpdate", "atHalf", "halfStart", "halfText", "SNAP_LIVE_MS", "snapLive",
    "feedMovedOn", "check", "isToday", "prevDay", "firstCheck", "SLATE_MS", "dueOrder", "LIVE_POLL", "liveTier", "liveWait", "refreshLive", "refreshSlate", "tick",
    "wpElapsed", "wpPoints"]


def sport_line(sport):
    """The const statement of LIVE_JS with the numbers of women's basketball, or the same statement for `sport`."""
    if not sport:
        return js_part("SD")
    numbers = {"closeMargin": 7, "oneScore": 3, **sport}
    return (f"const SD={float(numbers['marginSd'])},RANK_SPAN={int(numbers['teams']) - 1},OWN_FOLDER={json.dumps(numbers['folder'])},"
            f"CLOSE_MARGIN={float(numbers['closeMargin'])},ONE_SCORE={float(numbers['oneScore'])};")


def script(options):
    """The JavaScript of one run. A const statement can name two parts, so each piece of LIVE_JS comes in one time."""
    pieces = dict.fromkeys(sport_line(options.get("sport")) if name == "SD" else js_part(name) for name in CARD_PARTS + READ_PARTS)
    return "\n".join(["(function(){", f"const OPT={json.dumps(options)};", CARD_STATUS_JS, *pieces, (ROOT / "live_card.js").read_text(), "})();"])


def tonight(now):
    """The date of the night that `now` is in."""
    return (now.astimezone(ZoneInfo("America/New_York")) - timedelta(hours=NIGHT_ENDS)).date().isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="the folder for <date>.json")
    parser.add_argument("--day", default=tonight(datetime.now(ZoneInfo("UTC"))), help="the night (default: tonight)")
    parser.add_argument("--source", default=f"https://{SITE['domain']}/", help="the address or the folder of the built site")
    parser.add_argument("--state", type=Path, default=ROOT / "logs" / "live_card_state.json", help="what the browser keeps in localStorage")
    parser.add_argument("--if-due", action="store_true", help="stop unless a game is on or tips off in the next 20 minutes")
    parser.add_argument("--sport", type=json.loads, metavar="JSON",
                        help='the numbers of another sport: {"marginSd": 12.88, "teams": 402, "folder": "mbball"} (default: women\'s basketball). '
                             'A game id does not have the sport, so another sport needs its own --source, --out, and --state')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.state.parent.mkdir(parents=True, exist_ok=True)
    with args.state.with_suffix(".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if not args.if_due:
                print("live_card.py runs already.")
            return TRY_LATER
        options = {"day": args.day, "out": str(args.out.resolve()), "source": args.source, "state": str(args.state.resolve()), "agent": UA["User-Agent"],
                   "ifDue": args.if_due, "tryLater": TRY_LATER, "sport": args.sport}
        try:
            # Node keeps the lock too. If only this program is stopped, a second copy still cannot start.
            return subprocess.run(["node", "-"], input=script(options), text=True, pass_fds=(lock.fileno(),)).returncode
        except KeyboardInterrupt:
            return 130


if __name__ == "__main__":
    sys.exit(main())
