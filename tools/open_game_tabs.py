"""Open the box score page of each game in progress that has no fresh score, in Scott's Chrome.

tools/dispatch_finals.sh runs this every 5 minutes, and every 2 minutes in its --reads job, after it pulls the
runner clone. The extension in
tools/chrome_reader then reads each page, and tools/chrome_receiver.py stores the reads.

A game gets a tab when all of these are true:

- It tipped off less than 4 hours ago. A game with a saved score, and each game of another sport, gets a tab until the
  night ends at 09:00 UTC. For another sport, the caller already left out a game that never showed a score.
- The slate shows neither a final nor a postponement for it.
- Its card links a Presto box score, a StatBroadcast game page, or a StatBroadcast events page. An events page
  (?gid=ccmm) lists every sport a school broadcasts. The URL then carries the game's date and teams after the tag.
  The extension finds the game's row, sends the receiver the game page's link, and goes to that page. Once the
  receiver has that link, this script uses the game page. Concordia (MN) linked its events page for Hamline on
  2026-12-12, and before this no tab opened.
- The slate has no snapshot from the last FRESH minutes, and Chrome has no read of the page from the last FRESH minutes.
  A StatBroadcast page uses SB_FRESH and SB_REOPEN in place of FRESH and REOPEN, because its tab posts each minute.
- An events page tab is for one game. Its follow record and its opened-file key both have the game's teams, so a
  second game on the same events page gets its own tab (Scranton vs Bethel, 2026-12-20).
- No tab sent the page to the receiver in the last FRESH minutes, with or without a box. A tab that shows the
  Presto rate-limit page sends no box, but it is still open. On 2026-12-12 the script opened a second tab for
  two such pages, and the extra reloads kept the limit in force.
- This script did not open the page in the last REOPEN minutes. A closed tab sends no reads. A tab can close
  before the game ends. On 2026-12-11 the Hendrix tab closed at 8:53 PM with 7:32 left, and the card showed
  that score until 9:47 PM. So the script opens the page again once its reads are stale. If Scott closes a tab
  while the game is on, it comes back.

Each run opens at most PRESTO_PER_RUN Presto pages. Presto refuses requests for a while when one address sends
more than about six a minute. On 2026-12-12 the script opened four Presto pages at 12:01 PM, and Presto then
refused the Westfield St. and Anderson pages.

Each URL ends in #tonight-auto. The extension's background worker records a tab with that tag by its tab id, and
closes it when the receiver says the game is complete, after 30 minutes with no answer from the receiver, or after
4 hours (tools/chrome_reader/background.js). Tabs that Scott opens himself stay open.

Usage: open_game_tabs.py <runner clone>
"""

import datetime
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fetch_data as f

LOGS = Path(__file__).resolve().parent.parent / "logs"
READS = LOGS / "chrome_reads.json"
OPENED = LOGS / "opened_tabs.json"
FRESH = datetime.timedelta(minutes=10)
WINDOW = datetime.timedelta(hours=4)
REOPEN = datetime.timedelta(minutes=15)
# A StatBroadcast tab posts a read each minute. A tab that has not posted for 3 minutes is gone, so the game gets a new
# tab. With the 10 minutes above and the 5-minute cycle, Scranton vs Bethel's card kept a read 15 minutes old after
# its tab closed (2026-12-20). An events page needs up to a minute to find its game, so it waits 4 minutes to reopen.
SB_FRESH = datetime.timedelta(minutes=3)
SB_REOPEN = datetime.timedelta(minutes=4)
TAG = "#tonight-auto"
PRESTO_PER_RUN = 1


def readable(url):
    """True for a page the extension reads. The extension reads Presto box scores, StatBroadcast game pages, and
    StatBroadcast events pages."""
    return bool(url) and ("stats.statbroadcast.com/broadcast/" in url and "id=" in url or bool(f.presto_box_date(url))
                          or bool(f.SB_EVENTS.search(url)))


def tab_key(url):
    """The key of a tab in the opened file. An events page tab is for one game, so its key has the teams from the
    URL's #...teams= part, in the form of fetch_data.follow_key()."""
    base, _, extra = url.partition("#")
    teams = urllib.parse.parse_qs(extra).get("teams", [""])[0]
    return f.page_key(base) + ("#" + teams if teams and f.SB_EVENTS.search(base) else "")


def last_look(g, tip, sport):
    """The time after which a game gets no tab. A game that started late keeps its score until its final, so a game with a
    score has the whole night (Ramapo at Worcester St., 2026-12-29). With a `sport`, the caller chose the games."""
    if g.get("snapshot") or sport:
        return datetime.datetime.fromisoformat(g["date"] + "T09:00:00+00:00") + datetime.timedelta(days=1)
    return tip + WINDOW


def to_open(games, reads, opened, now, seen=None, follows=None, sport=None):
    """The URLs to open for these slate games. The `seen` argument has the time each page's tab last posted to the
    receiver. The `follows` argument has the game page the extension found on each events page, with the game's
    date. An events page URL
    ends in #date=...&teams=..., for the extension."""
    seen, follows = seen or {}, follows or {}
    out = []
    presto = 0
    for g in games:
        if g.get("final") or g.get("off") or not g.get("tip"):
            continue
        tip = datetime.datetime.fromisoformat(g["tip"].replace("Z", "+00:00"))
        if not tip <= now <= last_look(g, tip, sport):
            continue
        url = next((u for u in (g.get("link"), g.get("boxscore")) if readable(u)), None)
        if not url:
            continue
        if f.SB_EVENTS.search(url):
            hit = follows.get(f.follow_key(url, g["away"], g["home"], sport)) or {}
            if hit.get("date") == g.get("date"):
                url = hit["to"]
            else:
                url = url.split("#")[0] + "#" + urllib.parse.urlencode({"date": g.get("date"), "teams": f'{g["away"]}|{g["home"]}'})
        sb = bool(f.STATBROADCAST.search(url))
        fresh, reopen = (SB_FRESH, SB_REOPEN) if sb else (FRESH, REOPEN)
        last = opened.get(tab_key(url))
        if last and now - datetime.datetime.fromisoformat(last) < reopen:
            continue
        snap = g.get("snapshot") or {}
        if snap.get("at") and now - datetime.datetime.fromisoformat(snap["at"]) < fresh:
            continue
        read = reads.get(f.page_key(url))
        if read and now - datetime.datetime.fromisoformat(read["at"]) < fresh:
            continue
        alive = seen.get(f.page_key(url))
        if alive and now - datetime.datetime.fromisoformat(alive) < fresh:
            continue
        if f.presto_box_date(url):
            if presto >= PRESTO_PER_RUN:
                continue
            presto += 1
        out.append(url)
    return out


def load(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def open_tabs(games, data, now, opened_file, sport=None):
    """Open the pages that to_open() gives and record them in `opened_file`. Each URL names the `sport`, except for women's
    basketball."""
    tag = TAG + (f"&sport={sport}" if sport else "")
    reads, seen, follows = data.get("boxes", {}), data.get("seen", {}), data.get("follow", {})
    opened = {k: v for k, v in load(opened_file, {}).items()
              if now - datetime.datetime.fromisoformat(v) < datetime.timedelta(days=2)}
    for url in to_open(games, reads, opened, now, seen, follows, sport):
        base, _, extra = url.partition("#")
        subprocess.run(["/usr/bin/open", "-g", "-a", "Google Chrome", base + tag + ("&" + extra if extra else "")], check=False)
        opened[tab_key(url)] = now.isoformat(timespec="seconds")
        # The caller of read_other_sport.py reads its output as JSON.
        print(f"{now:%F %T} opened {url}", file=sys.stderr)
    opened_file.write_text(json.dumps(opened, indent=1, sort_keys=True))


def main():
    runner = Path(sys.argv[1])
    now = datetime.datetime.now(datetime.UTC)
    today = now.astimezone(f.EASTERN).date()
    games = []
    for day in (today - datetime.timedelta(days=1), today):
        games += load(runner / "data" / "slates" / f"{day}.json", {}).get("games", [])
    open_tabs(games, load(READS, {}), now, OPENED)


if __name__ == "__main__":
    main()
