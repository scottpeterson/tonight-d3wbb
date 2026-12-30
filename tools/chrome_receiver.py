"""Receive box score reads from the Chrome extension in tools/chrome_reader and keep the newest one per page.

Presto and StatBroadcast refuse scripted requests, but they serve Scott's own Chrome once he passes any challenge.
The extension sends each open box score tab here once a minute. This server parses the page with the fetcher's own
readers. It writes logs/chrome_reads.json. The script tools/dispatch_finals.sh copies that file into the runner clone as
data/chrome_reads.json and pushes it with the Presto cache.

Run: uv run --with beautifulsoup4 python3 tools/chrome_receiver.py
The `launchd` job runs it at login (tools/com.scottpeterson.tonight-d3wbb-reader.plist).

The server listens on 127.0.0.1 only. It takes a POST to /read only with the X-Tonight-Reader header and a JSON
body. A web page cannot send that header to another address without a preflight request. The server answers no
preflight. So only the extension can post reads.
"""

import urllib.parse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fetch_data as f  # noqa: E402

PORT = 8787
OUT = Path(__file__).resolve().parent.parent / "logs" / "chrome_reads.json"
# The live file of the runner clone, which tools/dispatch_finals.sh pulls every 2 minutes. build_site.py writes each
# game's interest tier there.
LIVE = Path.home() / "projects" / "tonight-d3wbb-runner" / "docs" / "live"
# How often a Presto tab reloads, by the game's tier. More than about six Presto requests a minute from one address
# get a bot challenge (tools/chrome_reader/content.js), so a hot game reloads every 90 seconds, not every 30.
RELOAD_MS = {"hot": 90_000, "warm": 180_000, "cold": 360_000}
PER_MINUTE = 6  # the Presto requests a minute of all tabs together
TAB_OPEN = timedelta(minutes=3)  # an open tab posts each minute
_tabs = {}  # by page key: the time of the last post of an open Presto tab, and the reload time of its tier
KEEP = timedelta(days=4)  # FINALS_DAYS_BACK is 3, so older reads are never used
NO_BOX = OUT.parent / "last_no_box.html"  # the last page with no box, to read when a parse fails
MAX_BODY = 8 * 1024 * 1024
RATE_LIMITED = "temporarily rate limited"  # the text of the Presto page that refuses a request
GAME_PAGE = re.compile(r"^https://stats\.statbroadcast\.com/broadcast/\?id=\d+$")
SPORT = re.compile(r"#(?:.*&)?sport=(\w+)")  # tools/read_other_sport.py puts it in the URL of its tabs
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_lock = Lock()


def parse(read):
    """(key, entry) for one read from the extension, or None when the tab shows no box score yet."""
    url = read.get("url") or ""
    if f.STATBROADCAST.search(url):
        box = f.statbroadcast_box(read.get("title") or "", read.get("text") or "")
        source = "statbroadcast"
    elif f.presto_box_date(url):
        page = read.get("html") or ""
        box = f.presto_box(page) or f.presto_live_box(page)
        source = "presto"
    else:
        return None
    if not box:
        return None
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return f.page_key(url), {"at": at, "url": url, "source": source, "box": box}


HALF_FRESH = timedelta(minutes=3)  # the page's HALF_SEEN_MS: a second-quarter read this recent makes the start exact
SECOND_QUARTER = re.compile(r"\bQ2$")


def half_start(entry, old):
    """Set box["half_at"] on a read at halftime: when halftime began, for the card's 15-minute count. A read that
    follows a halftime read keeps its time. A first halftime read is exact (half_rough false) when the read before
    it was in the second quarter at most HALF_FRESH earlier. The tabs post once a minute."""
    box = entry["box"]
    if not f.at_half(box.get("status")):
        return
    prev = (old or {}).get("box") or {}
    if f.at_half(prev.get("status")) and prev.get("half_at"):
        box["half_at"], box["half_rough"] = prev["half_at"], bool(prev.get("half_rough"))
        return
    fresh = bool(old) and not f.at_half(prev.get("status")) and SECOND_QUARTER.search((prev.get("status") or "").strip()) \
        and datetime.fromisoformat(entry["at"]) - datetime.fromisoformat(old["at"]) <= HALF_FRESH
    box["half_at"], box["half_rough"] = entry["at"], not fresh


def store(key, entry, path=OUT, follow=None, version=None):
    """Write the read into the file, drop reads older than KEEP, and replace the file in one step.

    The "seen" map gets the time of every post from a tab, with or without a box. The script
    tools/open_game_tabs.py reads it to tell a closed tab from an open tab that shows no box. A Presto rate-limit
    page is one such open tab. The `entry` argument is None for a post with no box. The `follow` argument is {'to', 'date'}, the
    game page that the extension found on a StatBroadcast events page. The file keeps it under "follow" by the
    events page's key, "#", and the game's teams from the tab's URL (fetch_data.follow_key()). `version` is the version of the extension that
    sent the post, which the file keeps under "reader".
    """
    with _lock:
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            data = {}
        now = datetime.now(timezone.utc)
        boxes = data.get("boxes", {})
        seen = data.get("seen", {})
        follows = data.get("follow", {})
        if follow:
            follows[f"{key}#{follow['teams']}"] = {**follow, "at": now.isoformat(timespec="seconds")}
        if entry:
            half_start(entry, boxes.get(key))
            # StatBroadcast can drop the end of the URL, also on the way from an events page. So a page keeps the sport of
            # its earlier read, and it gets the sport of the events page tab that led to it.
            tag = SPORT.search(entry.get("url") or "")
            led = (v["sport"] for v in follows.values() if v.get("sport") and f.page_key(v["to"]) == key)
            if sport := tag[1] if tag else boxes.get(key, {}).get("sport") or next(led, None):
                entry["sport"] = sport
            boxes[key] = entry
        seen[key] = now.isoformat(timespec="seconds")
        cutoff = now - KEEP
        boxes = {k: v for k, v in boxes.items() if datetime.fromisoformat(v["at"]) >= cutoff}
        seen = {k: v for k, v in seen.items() if datetime.fromisoformat(v) >= cutoff}
        follows = {k: v for k, v in follows.items() if datetime.fromisoformat(v["at"]) >= cutoff}
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".chrome_reads.")
        with os.fdopen(fd, "w") as out:
            json.dump({"boxes": boxes, "seen": seen, "follow": follows, "reader": version}, out, indent=1, sort_keys=True)
        os.replace(tmp, path)


def tab_tier(url):
    """The interest tier of the game whose box score page `url` is: hot, warm, or cold. warm when no live file names
    it. A StatBroadcast events link counts for the game page the extension followed it to."""
    key = f.page_key(url or "")
    follows = (f.read_json(OUT, {}) or {}).get("follow", {})
    today = datetime.now(f.EASTERN).date()
    for day in (today, today - timedelta(days=1)):
        live = f.read_json(LIVE / f"{day.isoformat()}.json", {}) or {}
        for g in (live.get("games") or {}).values():
            for link in (g.get("link"), g.get("boxscore")):
                if not link:
                    continue
                # A follow record's key is the events page, "#", and the game's teams.
                tos = [v.get("to") or "" for k, v in follows.items() if k.split("#")[0] == f.page_key(link)]
                if key in (f.page_key(link), *(f.page_key(to) for to in tos)):
                    return g.get("tier") or "warm"
    # tools/read_other_sport.py writes one file for each other sport.
    others = (f.read_json(path, {}) or {} for path in sorted(OUT.parent.glob("tiers_*.json")))
    return next((tiers[key] for tiers in others if key in tiers), "warm")


def reload_ms(url, complete=False, now=None, box=True):
    """The wait before the next reload of a Presto tab. A page with no box is warm. If the open tabs of all sports together need more than PER_MINUTE
    requests, each wait gets longer by the same factor, so a game with more interest still reloads more often."""
    now, key, wait = now or datetime.now(timezone.utc), f.page_key(url or ""), RELOAD_MS[tab_tier(url) if box else "warm"]
    if not f.presto_box_date(url or ""):
        return wait
    with _lock:
        _tabs[key] = (now, wait)
        for old in [k for k, (at, _) in _tabs.items() if now - at > TAB_OPEN or (complete and k == key)]:
            del _tabs[old]
        requests = sum(60_000 / tab for _, tab in _tabs.values())
    return round(wait * max(1, requests / PER_MINUTE))


class Handler(BaseHTTPRequestHandler):
    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/read" or self.headers.get("X-Tonight-Reader") != "1" \
                or not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self.answer(403, {"ok": False, "error": "not the reader"})
        size = int(self.headers.get("Content-Length") or 0)
        if size <= 0 or size > MAX_BODY:
            return self.answer(413, {"ok": False, "error": "body size"})
        try:
            read = json.loads(self.rfile.read(size))
            if read.get("follow") is not None:
                return self.followed(read)
            parsed = parse(read)
        except Exception as exc:  # one odd page must not stop the server
            return self.answer(400, {"ok": False, "error": repr(exc)})
        if not parsed:
            print(f'no box: {read.get("url")} title {read.get("title")!r} '
                  f'html {len(read.get("html") or "")} text {len(read.get("text") or "")}', flush=True)
            page = read.get("html") or read.get("text") or ""
            NO_BOX.write_text(page)
            if f.presto_box_date(read.get("url") or "") or f.STATBROADCAST.search(read.get("url") or ""):
                store(f.page_key(read["url"]), None, version=read.get("version"))
            return self.answer(200, {"ok": True, "complete": False, "box": False, "blocked": RATE_LIMITED in page,
                                     "reload_ms": reload_ms(read.get("url"), box=False)})
        key, entry = parsed
        store(key, entry, version=read.get("version"))
        box = entry["box"]
        print(f'{entry["at"]} {entry["source"]} {box["sides"]["V"].get("name")} {box["score"]["V"]}, '
              f'{box["sides"]["H"].get("name")} {box["score"]["H"]} ({box["status"]})', flush=True)
        return self.answer(200, {"ok": True, "complete": box["complete"], "box": True,
                                 "reload_ms": reload_ms(read.get("url"), box["complete"])})

    def followed(self, read):
        """An events page tab found its game's page: record the link. The tab then goes to that page."""
        url, to, day = read.get("url") or "", read.get("follow") or "", read.get("date") or ""
        # tools/open_game_tabs.py puts the game's teams in the tab's URL: #tonight-auto&date=...&teams=Away|Home.
        teams = urllib.parse.parse_qs(url.partition("#")[2]).get("teams", [""])[0]
        if not f.SB_EVENTS.search(url) or not GAME_PAGE.match(to) or not DAY.match(day) or "|" not in teams:
            return self.answer(400, {"ok": False, "error": "not a StatBroadcast events page with teams and a game page"})
        follow = {"to": to, "date": day, "teams": teams}
        if sport := read.get("sport"):
            follow |= {"teams": f"{teams}|{sport}", "sport": sport}
        store(f.page_key(url), None, follow=follow, version=read.get("version"))
        print(f"followed {url} to {to} for {day}", flush=True)
        return self.answer(200, {"ok": True})

    def log_request(self, code="-", size="-"):
        if str(code) != "200":  # a read prints its own line. A refused or failed request prints this one
            super().log_request(code, size)

    def log_message(self, fmt, *args):
        print(f"{self.log_date_time_string()} {fmt % args}", flush=True)


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"listening on 127.0.0.1:{PORT}, writing {OUT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
