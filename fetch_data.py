#!/usr/bin/env python3
"""Build each night's slate of NPI games into data/slates/YYYY-MM-DD.json.

Rules for every project built from the html-report template:

- One summary file, data/data.json, with `fetched_at`, `errors`, and `stale`.
  The builder reads it and the slate files. So a fetch failure can never blank the page.
- A source that fails keeps its last good value.
- Exit 1 when any source failed, after writing the files. The workflow log
  then shows the failure while the site still builds.

Each run has these steps:

1. Read The D3 Stat Lab's gameLeverages.json, seasonSimulations.json (tournament
   chance), and newcomers.json. gameLeverages.json lists every scheduled game
   between two teams that count for the NPI. It gives season efficiency ranks,
   pregame win probability, and leverage.
2. For today and tomorrow (Eastern), read every D3 team's schedule page to find
   tipoff and the live stats feed. Then write the slate.

   A page row against another D3 team that gameLeverages.json lacks becomes a game too. It has no win chance
   or leverage until the next NPI update. An example is a tournament's second-day
   game. The pages show it as TBA (to be announced) until the first day ends. Games against
   Division I and II teams do not appear. Nor do exhibitions, or games against
   National Association of Intercollegiate Athletics (NAIA) and two-year schools.
3. For the last three days, read each game that has no box score yet. With
   --finals (the game-night run every 20 minutes), the run does only this step.
   It reads only the schedule pages those games need.

   The live feed comes first. Crews reuse a feed for their next game, so a feed
   can lack a complete box score. If the box score is missing 2.5 hours after
   tipoff, the fetcher reads the Box Score link on either team's schedule page
   instead. It does the same when a schedule page posts its final score. That page is Sidearm HTML or Presto
   StatCrew XML.

   The fetcher stores the final score and the line of every newcomer who played.
   It also stores the game's 15 best lines by any player. A score that a schedule
   page posts outranks the feed's.

   Some games have no feed that the browser can read, only a Presto box score
   page. Such a game gets a snapshot of its score and period while it is on. The
   page shows the snapshot with the time it was read. The page shows the night's
   top 15 game scores from each list.

4. Run `python fetch_data.py --presto` on the Mac before each dispatched run.
   Presto's CloudFront answers 405 to every GitHub runner. So the Mac reads every
   Presto school's schedule page. It also reads the Presto box score page of every
   game still without one. It writes data/presto_cache.json. When a Presto page
   refuses the runner, the runner uses that copy.
"""
import csv
import html
import http.client
import itertools
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from player_names import match_player
from player_names import norm as player_norm
from player_names import repair, repair_all

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
SLATES = DATA / "slates"
PLAYS = DATA / "plays"  # one file per day: {game id: {"regulation", "plays"}} for the win probability chart
OUT = DATA / "data.json"
LATER = DATA / "later.json"  # the slates of the days after tomorrow, for docs/card/
# A game gets a height gap when the two teams' minutes-weighted heights
# (data/team_heights.csv, tools/make_team_data.py) differ by this many inches or more.
HEIGHT_GAP_INCHES = 1.75
EXTRA = DATA / "extra_games.json"
# The Mac's copy of what Presto sites refuse the runner. Tools/dispatch_finals.sh runs `fetch_data.py --presto` to write it.
PRESTO_CACHE = DATA / "presto_cache.json"
PRESTO_CACHE_LIVE = timedelta(hours=2)
# Box scores that Scott's Chrome read from open Presto and StatBroadcast tabs. The extension in tools/chrome_reader
# sends each tab to tools/chrome_receiver.py. The script tools/dispatch_finals.sh pushes the file. A read of a game in progress counts as a
# snapshot for CHROME_LIVE. A final counts at any age.
CHROME_READS = DATA / "chrome_reads.json"
CHROME_LIVE = timedelta(minutes=15)
PRESTO_LIVE_BUDGET = 20  # requests in the live pass (`--presto-live`): box scores of games under way only
PRESTO_PACE = 10  # seconds between Presto requests: about six a minute from one address trip the WAF challenge
# Presto requests in the full pass. The full pass runs every 15 minutes after the live pass
# (tools/dispatch_finals.sh).
PRESTO_BUDGET = 20
MEMBERS = DATA / "ncaa_members.csv"
SITE = json.loads((BASE / "site.json").read_text())
# The bare domain: ESPN answers 403 to this user agent when it names www.tonightind3wbb.com.
UA = {"User-Agent": f"Mozilla/5.0 ({re.sub(r'^www\.', '', SITE.get('domain') or SITE['slug'])} page builder)",
      "Accept": "text/html,application/json;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}
TAG = re.compile(r"<[^>]+>")
# HTTPException covers a body cut off partway (IncompleteRead) and a dropped connection. OSError covers resets.
FETCH_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError, KeyError, IndexError,
                ET.ParseError)
EASTERN = ZoneInfo("America/New_York")
STATLAB = "https://thed3statlab.com/data"
# Testing aids: read The D3 Stat Lab files from a local checkout, and pretend today is another date.
STATLAB_DIR = os.environ.get("TONIGHT_STATLAB_DIR")
TODAY = os.environ.get("TONIGHT_TODAY")
ZONES = {"ET": "America/New_York", "EST": "America/New_York", "EDT": "America/New_York",
         "CT": "America/Chicago", "CST": "America/Chicago", "CDT": "America/Chicago",
         "MT": "America/Denver", "MST": "America/Denver", "MDT": "America/Denver",
         "PT": "America/Los_Angeles", "PST": "America/Los_Angeles", "PDT": "America/Los_Angeles",
         # Some pages spell the zone out: Hope's "5:00 PM Central" for its game at Carthage (2026-11-24).
         "EASTERN": "America/New_York", "CENTRAL": "America/Chicago", "MOUNTAIN": "America/Denver",
         "PACIFIC": "America/Los_Angeles",
         # Puerto Rico and Hawaii hold December tournaments. North Central (IL)'s page listed Gettysburg in San Juan
         # at "6 PM (AST)" (2026-12-19).
         "AST": "America/Puerto_Rico", "ADT": "America/Puerto_Rico", "ATLANTIC": "America/Puerto_Rico",
         "HST": "Pacific/Honolulu", "HT": "Pacific/Honolulu", "HAWAII": "Pacific/Honolulu",
         "AKST": "America/Anchorage", "AKDT": "America/Anchorage", "AKT": "America/Anchorage"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
SEASON_START_YEAR = 2026
SLATE_DAYS_AHEAD = 1  # today and tomorrow
CARD_DAYS = 7  # the days with games, from today, that get a file in docs/card/, as for the other sports
FINALS_DAYS_BACK = 3  # schools post a box score link hours or a day late
BOX_PAGE_AFTER = timedelta(hours=2, minutes=30)  # past this, the game is over and its box score page is the record
FINAL_EARLIEST = timedelta(minutes=45)  # no game ends sooner after tipoff, so a final before that is not this game's


def now():
    return datetime.now(timezone.utc)


WAF_CHALLENGE = re.compile(rb"awswaf|challenge\.js|gokuProps", re.I)


def waf_challenged(resp, body):
    """True when AWS WAF answered with its JavaScript challenge instead of the page. Presto's CloudFront does this
    after about six requests a minute from one address. The challenge shows as status 202, an x-amzn-waf-action
    header, or a short page that loads the challenge script.
    """
    return resp.status == 202 or bool(resp.headers.get("x-amzn-waf-action")) or (len(body) < 5000 and bool(WAF_CHALLENGE.search(body)))


def get(url, as_json=False, timeout=30):
    """GET a URL with a browser-like user agent. Raises on HTTP and network errors, and on a WAF challenge page."""
    req = urllib.request.Request(url, headers=UA)
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if waf_challenged(resp, body):
                    raise http.client.HTTPException(f"WAF challenge from {site_of(url)}")
            break
        except (TimeoutError, urllib.error.URLError) as exc:
            # Retry a timeout once. An HTTP error (404, 500) is an answer, so it gets
            # no retry.
            if attempt == 2 or isinstance(exc, urllib.error.HTTPError):
                raise
    text = body.decode("utf-8", "replace")
    # A feed can send double-encoded strings (Sidearm, 2026-12-14: "DedÃ³s"). repair_all fixes every string.
    return repair_all(json.loads(text)) if as_json else text


def text(fragment):
    return repair(re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", fragment or ""))).strip())


def absolute(url, base):
    return urllib.parse.urljoin(base, html.unescape(url.strip())) if url else None


def name_tokens(name):
    return set(re.findall(r"[a-z]+", (name or "").lower())) - {"university", "college", "of", "the", "at", "vs", "state"}


def code_hit(code, team):
    """True when a feed's team code names the team. The code can be a word of the name (MEDGAR), its initials
    (SJLI), or its start.
    """
    c = re.sub(r"[^a-z]", "", (code or "").lower())
    t = re.sub(r"[^a-z]", "", (team or "").lower())
    initials = "".join(w[0] for w in re.findall(r"[a-z]+", re.sub(r"['\u2019]", "", (team or "").lower())))
    return len(c) >= 2 and (c in name_tokens(team) or c == initials or (len(c) >= 4 and t.startswith(c)))


GENERIC_WORDS = {"university", "college", "of", "the", "at", "vs", "state", "st", "saint", "s", "institute", "inst"}
MIN_ROSTER = 5  # a shorter roster list is a team whose roster is not published yet


def name_words(name):
    """Distinctive words of a team name: "St. Joseph's (LI)" -> {'josephs', 'li'}."""
    return set(re.findall(r"[a-z]+", re.sub(r"['\u2019]", "", (name or "").lower()))) - GENERIC_WORDS


def line_last(line):
    """The last word of a box line's last name, letters only. The name comes from 'last', else 'Last, First', else
    'F. Last'. Some Presto pages have the whole name in 'last' ("Layla Verbit"), and roster_hits() compares last words."""
    abbr = (line.get("abbr") or "").strip()
    last = (line.get("last") or "").strip() or (abbr.split(",")[0] if "," in abbr else (abbr.split() or [""])[-1])
    return norm((last.split() or [""])[-1])


def roster_of(game, t):
    roster = game.get(t + "_roster") or []
    return roster if len(roster) >= MIN_ROSTER else None


def roster_hits(lines, roster):
    last = {norm(n.split()[-1]) for n in roster or [] if n.split()}
    return sum(1 for line in lines if line_last(line) in last)


def names_team(side, game, t):
    """True when a feed side's code or typed name matches any name a source uses for the team."""
    words = name_words(side.get("name"))
    for name in game.get(t + "_names") or [game[t]]:
        theirs = name_words(name)
        if code_hit(side.get("id"), name) or (words and theirs and (words <= theirs or theirs <= words)):
            return True
    return False


# Two teams can share a common last name. So this share of a side's listed players must be on our roster. With both of our
# teams named by the feed, the lower share is enough, because a crew can type a team's players wrong. build_site.py has
# the same numbers, and tests/test_fetch_data.py compares them.
OUR_SHARE, OUR_SHARE_NAMED = 0.4, 0.3


def feed_is_game(game, sides, lines):
    """Return False when the feed shows another game. A host's crew can run one feed for every game of its tournament.
    On 2026-11-06, St. Joseph's Brooklyn ran Pratt's game, then Medgar Evers vs St. Joseph's Long Island, on one
    feed.

    The function checks players first, with the rule of feedIsGame() in build_site.py. Each of our teams is on one side
    of the feed, and the crew can have them the other way around. A side that lists nobody says nothing. A team with too
    few of its players on its side is not playing: Principia's tournament feed (2026-11-07) showed Aurora vs Westminster,
    and Aurora's players alone must not make it the phantom Aurora at Principia. With no rosters or players, one feed side
    has to match one of our teams by name or code."""
    known = [t for t in ("home", "away") if roster_of(game, t)]
    if known and sum(len(lines.get(k, [])) for k in "HV") >= MIN_ROSTER:
        return any(players_fit(game, sides, lines, known, h, v) for h, v in ("HV", "VH"))
    if not any(s.get("name") or s.get("id") for s in sides.values()):
        return True
    return any(names_team(sides[k], game, t) for k in "HV" if k in sides for t in ("home", "away"))


def players_fit(game, sides, lines, known, home_side, away_side):
    """True when the players on the two sides are our teams' players, with our home team on `home_side`."""
    named = names_team(sides.get(home_side) or {}, game, "home") and names_team(sides.get(away_side) or {}, game, "away")
    share = OUR_SHARE_NAMED if named else OUR_SHARE
    listed = [(lines.get(home_side if t == "home" else away_side) or [], roster_of(game, t)) for t in known]
    seen = [(len(players), roster_hits(players, roster)) for players, roster in listed if players]
    return bool(seen) and all(hits >= min(2, n) and hits > share * n for n, hits in seen)


def side_fit(side, game, t, lines):
    """Evidence that a feed side is this team. Its players count most, then its code, then its typed name.
    """
    roster = roster_of(game, t)
    players = roster_hits(lines, roster) if roster else sum(1 for line in lines if match_newcomer(line, game.get("newcomers_" + t) or []))
    names = game.get(t + "_names") or [game[t]]
    code = any(code_hit(side.get("id"), n) for n in names)
    return 4 * players + 2 * code + (1 if any(name_tokens(side.get("name")) & name_tokens(n) for n in names) else 0)


def should_flip(game, sides, lines):
    """Return True when the feed's sides are reversed. Crews sometimes type team names on the wrong sides
    (Medgar Evers vs St. Joseph's Long Island, 2026-11-06). The function orients by players and team code before the
    typed name."""
    def fit(home, away):
        return side_fit(sides["H"], game, home, lines.get("H", [])) + side_fit(sides["V"], game, away, lines.get("V", []))
    return fit("away", "home") > fit("home", "away")


# ---------------------------------------------------------------- inputs

def statlab(name):
    if STATLAB_DIR:
        return json.loads((Path(STATLAB_DIR) / name).read_text())
    return get(f"{STATLAB}/{name}", as_json=True)


def team_names():
    """{team: [every name a source uses]} from data/team_names.csv (tools/make_team_data.py)."""
    path = DATA / "team_names.csv"
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["team"]: r["names"].split("|") for r in csv.DictReader(f)}


def other_d3_keys():
    """Name keys of the Division III teams that play this season but do not count. They come from
    data/other_d3_names.csv, which tools/make_team_data.py writes. Hollins listed "Johnson & Wales University" at
    Decatur, Ga. on 2026-11-21, which is Johnson & Wales Charlotte. The name alone read as Johnson & Wales
    Providence, which played Smith that day.
    """
    path, keys = DATA / "other_d3_names.csv", set()
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                for name in r["names"].split("|"):
                    keys |= name_keys(name) | name_keys(plain_name(name))
    return keys


def team_rosters():
    """{team: [player names]} from data/rosters.csv (tools/make_team_data.py)."""
    path, out = DATA / "rosters.csv", {}
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out.setdefault(r["team"], []).append(r["player"])
    return out


def team_classes():
    """{team: [{'name', 'class'}]} from data/rosters.csv: the class year the page shows beside a box line."""
    path, out = DATA / "rosters.csv", {}
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out.setdefault(r["team"], []).append({"name": r["player"], "class": r.get("class") or ""})
    return out


def load_schools():
    with open(DATA / "schools.csv", newline="") as f:
        return {r["team"]: r for r in csv.DictReader(f)}


def team_rankings(source, games):
    """{"poll", "npi", "source"} from teamRanks.json. The first two are {team: number}.

    The teams with votes come first in the D3hoops.com poll, in the order of teamRanks.json. All other teams come
    after them, by the Team Rating in gameLeverages.json (`home_rank` and `away_rank`). No two teams have the same
    number in the poll. In the NPI, teams with the same value do.
    """
    rating = {g[side]: g[f"{side}_rank"] for g in games for side in ("home", "away") if g.get(f"{side}_rank")}
    poll = {t["team"]: t["order"] for t in source["poll"]["teams"]}
    rest = sorted((r, team) for team, r in rating.items() if team not in poll)
    return {"poll": {**poll, **{team: len(poll) + i for i, (_, team) in enumerate(rest, 1)}},
            "npi": {t["team"]: t["rank"] for t in source["npi"]["teams"]},
            "source": {"name": source["poll"]["source"], "edition": source["poll"]["edition"], "url": source["poll"]["url"],
                       "ranked": sum(t["rank"] is not None for t in source["poll"]["teams"]), "voted": len(poll)}}


def tournament_chance(rows):
    """Team -> share of simulations that reach the NCAA tournament, 0 to 1, from seasonSimulations.json rows."""
    out = {}
    for r in rows:
        raw = str(r.get("Tourn%") or "0").rstrip("%")
        out[r["Team"]] = float(raw) / 100 if raw not in ("", "-") else 0.0
    return out


def conferences(rows):
    """Team -> conference, for the page's conference filter. The rows come from seasonSimulations.json.
    """
    return {r["Team"]: r["Conf"] for r in rows if r.get("Conf")}


QUALITY_LINE = 54.0  # NPI baseline for the quality win bonus (CLAUDE.md NPI formula in d3-bball-npi)


FIELD_SIZE = 64  # NCAA Division III women's basketball tournament field
BUBBLE_MIN = 5.0  # ALWYNI%, at or above it a team outside the projected field is "Bubble" (Scott, 2026-12-15)


def pct(value):
    """'95.4%' -> 95.4. '-' or a blank -> 0.0."""
    value = str(value or "").strip()
    return 0.0 if value in ("", "-") else float(value.rstrip("%"))


def field_tags(rows):
    """{"bids": at-large bids, "tags": team -> "AQ", "AL-NN", or "Bubble"} from seasonSimulations.json rows.

    These are the rules of at_large_order() in d3-bball-npi (myapp/data_access/at_large.py). The tags then match
    the field infographic and the at-large pages.

    The team with the best AQ% in its conference is "AQ". A tie goes
    to the better ALWYNI. Every other team takes an at-large place in ALWYNI order, best first. A tie goes to the
    team name. The bids are the field size minus the AQ teams. A team past the last bid is "Bubble" when its ALWYNI is
    BUBBLE_MIN or more, and has no tag below that.
    """
    rows = [(r["Team"], r["Conf"], pct(r["AQ%"]), pct(r["ALWYNI%"])) for r in rows]
    favorite = {}
    for team, conf, aq, alwyni in rows:
        best = favorite.get(conf)
        if aq > 0 and (best is None or (aq, alwyni) > (best[1], best[2])):
            favorite[conf] = (team, aq, alwyni)
    aq_teams = {team for team, _, _ in favorite.values()}
    bids = FIELD_SIZE - len(aq_teams)
    tags = dict.fromkeys(aq_teams, "AQ")
    others = sorted((r for r in rows if r[0] not in aq_teams), key=lambda r: (-r[3], r[0]))
    for place, (team, _, _, alwyni) in enumerate(others, 1):
        if place <= bids:
            tags[team] = f"AL-{place:02d}"
        elif alwyni >= BUBBLE_MIN:
            tags[team] = "Bubble"
    return {"bids": bids, "tags": tags}


def quality_chance(rows):
    """Team -> chance, 0 to 1, that its final NPI ends above QUALITY_LINE, from seasonSimulations.json rows.

    seasonSimulations.json gives the median, smallest, and largest final NPI of 10,000 simulations. 10,000 draws reach about 3.7
    standard deviations each way. So the estimate takes a normal curve around the median with a standard deviation
    of (largest - smallest) / 7.4.
    """
    out = {}
    for r in rows:
        try:
            med, low, high = float(r["Med-NPI"]), float(r["Min"]), float(r["Max"])
        except (KeyError, TypeError, ValueError):
            continue
        sd = (high - low) / 7.4
        out[r["Team"]] = round(0.5 * (1 + math.erf((med - QUALITY_LINE) / (sd * math.sqrt(2)))), 3) if sd > 0 else float(med > QUALITY_LINE)
    return out


def newcomers_by_team():
    out = {}
    for p in statlab("newcomers.json")["players"]:
        out.setdefault(p["team"], []).append({"name": p["name"], "class": p["class"], "reason": p["reason"]})
    return out


def regulars_by_team():
    """{team: [player, ...]} from regulars.json. Each team's list has its top 8 players by 2026-27 minutes per game,
    plus its All-American and All-Region honorees with their `honors` list, plus its returners whose 2025-26 share of
    team minutes meets the team's threshold (export_scoreboard_inputs.py in d3-bball-npi), with `last` (their 2025-26 minutes and points per game). Each player has
    per-game stats. If The
    D3 Stat Lab did not publish the file yet, the result is {}, so the rest of the page still builds.
    """
    try:
        players = statlab("regulars.json")["players"]
    except FETCH_ERRORS:
        return {}
    out = {}
    for p in players:
        out.setdefault(p["team"], []).append({k: p[k] for k in ("name", "class", "mpg", "ppg", "rpg", "apg", "honors", "last") if k in p})
    return out


def team_history(day):
    """`{team: [(box read, {the regulars who sat out, by norm(name)}), ...]}` for the team's games before `day`. The list
    is newest first, from the stored slates. A game with no final did not happen (or not yet), so the result omits
    it.
    """
    games = []
    for path in SLATES.glob("*.json"):
        if path.stem < day.isoformat():
            games += [g for g in read_json(path, {}).get("games", []) if g.get("final") and not g.get("off")]
    out = {}
    for g in sorted(games, key=lambda g: (g["date"], g.get("tip") or ""), reverse=True):
        for team in (g["home"], g["away"]):
            sat = {norm(p["name"]) for p in g.get("sat") or [] if p.get("team") == team}
            out.setdefault(team, []).append((bool(g.get("box_read")), sat))
    return out


def with_streaks(regulars, history):
    """Each regular with `out`: her team's games in a row before this night in which she had no minutes. The count
    stops at a game whose box score was never read, so it can be short but never too long."""
    def streak(name, games):
        n = 0
        for read, sat in games:
            if not read or norm(name) not in sat:
                break
            n += 1
        return n
    return {team: [{**r, "out": streak(r["name"], history.get(team, []))} for r in regs] for team, regs in regulars.items()}


# ---------------------------------------------------------------- schedule pages

def parse_month_day(label):
    """'Nov 14 (Sat)', 'Jan. 3', '01/23/2027' -> the date. Regis's Presto page prints the numeric form (2027-01-01)."""
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", label or "")
    if m:
        return date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    m = re.search(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})", label or "")
    if not m or m.group(1).lower() not in MONTHS:
        return None
    month, day = MONTHS[m.group(1).lower()], int(m.group(2))
    return date(SEASON_START_YEAR if month >= 8 else SEASON_START_YEAR + 1, month, day)


def parse_time(label, home_tz):
    """'7 PM (CT)', '7:30 PM EST', '12 PM' -> (hour, minute, zone, named). named is True when the label names a zone
    the site knows, False when it names none, and None when it names one the site does not know. Without a known zone,
    the zone is the school's home zone. None when the time is TBA. build_slate() then reads a time with no zone in the
    home team's zone (at_venue())."""
    # Full zone names come first in the alternation: with re.I, [A-Z]{2,4} alone reads "Central" as "Cen".
    # Maryville's page lists a noon game as "Noon" (Trinity (TX) at Maryville, 2026-12-20).
    label = re.sub(r"\bnoon\b", "12:00 PM", re.sub(r"\bmidnight\b", "12:00 AM", label or "", flags=re.I), flags=re.I)
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*([AP])\.?M\.?(?:\s*\(?(Eastern|Central|Mountain|Pacific|Atlantic|Hawaii|"
                  r"[A-Z]{2,4})\b\)?)?", label, re.I)
    if not m:
        return None
    hour = int(m.group(1)) % 12 + (12 if m.group(3).upper() == "P" else 0)
    zone = (m.group(4) or "").upper()
    named = ZONES.get(zone)
    # Only a zone in parentheses counts as unknown: "AT" before an opponent's name is a word.
    unknown = bool(zone) and re.search(r"\(\s*" + zone + r"\s*\)", label, re.I)
    return hour, int(m.group(2) or 0), named or home_tz, True if named else (None if unknown else False)


def game_blocks(page, start_pattern):
    """Slices of the page, one per game, from each game's opening tag to the next game's."""
    starts = [m.start() for m in re.finditer(start_pattern, page)]
    blocks = []
    for i, a in enumerate(starts):
        b = starts[i + 1] if i + 1 < len(starts) else len(page)
        chunk = page[a:b]
        if i + 1 == len(starts):
            cut = re.search(r"<footer|</section>|<div[^>]*class=\"[^\"]*(?:footer|page-content-body)", chunk)
            if cut:
                chunk = chunk[:cut.start()]
        blocks.append(chunk)
    return blocks


LINK_KEYS = {"live stats": "live_stats", "live stats live stats": "live_stats", "live stats (opens in new window)": "live_stats", "statview": "live_stats",
             "box score": "boxscore", "watch": "video", "video": "video", "watch live": "video", "live video": "video",
             "flosports": "video"}


def link_key(label, keys):
    """The link type for a schedule link label, or None. Schools add a note in parentheses to a label: "Watch ($)",
    "Watch (S)", "Watch (Paid)", "FloSports ($)". The label matches with or without that note. Hope's men's page
    used "FloSports ($)" on 2026-12-11. Exact matching missed it."""
    return keys.get(label) or keys.get(re.sub(r"\s*\([^)]*\)\s*$", "", label))


# A Presto site's "Live Stats" link is often a short link on the school's own site. It redirects to the stats
# page (gocobbers.com/links/rsensu, Concordia (MN) vs Minnesota Morris, 2026-11-11). Presto refuses the runner.
# So the Mac's run asks the site where each short link of a game in its window goes. It stores the answer in the
# cache's "links" map. Every reader of a link looks the short link up there.
SHORT_LINK = re.compile(r"^https?://[^/]+/links/[A-Za-z0-9]+/?$")
# A link a school copied from an email that its mail filter rewrote. Carthage's page linked Marietta vs Carthage
# (2026-12-19) as url.us.m.mimecastprotect.com/s/...?domain=statbroadcast.com. That address redirects twice inside
# Mimecast and then to the StatBroadcast events page. No tab opened for it, so the card had no score. The Mac's run
# resolves it like a short link.
WRAPPED_LINK = re.compile(r"^https?://[^/]*mimecastprotect\.com/", re.I)


# A public link shortener. East Texas Baptist's page linked its game with La Verne (2026-12-19) as
# bit.ly/WBBdaytonaBEACHliveSTATS26, which redirects to the StatBroadcast page of the Daytona Beach Shootout.
SHORTENER = re.compile(r"^https?://(www\.)?(bit\.ly|tinyurl\.com|t\.co|ow\.ly|buff\.ly|rb\.gy|is\.gd|tiny\.cc|"
                       r"shorturl\.at|cutt\.ly|goo\.gl)/", re.I)


def is_short(url):
    """True for a link the Mac's run resolves: a school's short link, a public shortener, or a mail filter's wrapped
    link."""
    return bool(url) and bool(SHORT_LINK.match(url) or SHORTENER.match(url) or WRAPPED_LINK.match(url))
STATBROADCAST = re.compile(r"statbroadcast\.com", re.I)


# StatBroadcast's own short link has the broadcast id in it: statb.us/b/686646 is broadcast 686646. Maryville's page
# linked Trinity (TX) at Maryville that way (2026-12-20). The tab opener reads only full game pages, so no tab opened.
SB_SHORT = re.compile(r"^https?://(?:www\.)?statb\.us/b/(\d+)/?$", re.I)


def unshorten(url):
    """The page a short link redirects to, once the Mac's run resolved it. Otherwise the url itself."""
    m = SB_SHORT.match(url or "")
    if m:
        return f"https://stats.statbroadcast.com/broadcast/?id={m.group(1)}"
    return presto_cache().get("links", {}).get(url, url) if is_short(url) else url


# A women's schedule page can link the host's men's stats folder. On 2026-11-11, Alvernia's page sent its game at
# Ursinus to ursinusathletics.com/sidearmstats/mbball. The card said "no live stats" while the wbball feed showed
# the final. The host's other courts (mbball2, mbball3) never include wbball. This site reads women's basketball,
# so a men's folder means the same host's women's folder.
MENS_FOLDER = re.compile(r"(sidearmstats\.com/[^/]+/|/sidearmstats/)mbball(\d*)(?=[/?#]|$)")


def womens(url):
    return MENS_FOLDER.sub(r"\1wbball\2", url) if url else url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def short_target(url, timeout=30):
    """Where a short link redirects: its Location header, made absolute. None when the link answers a page itself.
    A wrapped link redirects inside the mail filter first, so its hops are followed until the address leaves it."""
    target = _redirect(url, timeout)
    for _ in range(5):
        if not target or not WRAPPED_LINK.match(target):
            break
        target = _redirect(target, timeout)
    return None if target and WRAPPED_LINK.match(target) else target


def _redirect(url, timeout=30):
    """One hop: the Location header of `url`, made absolute, or None when the address answers a page itself."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=UA), timeout=timeout) as resp:
            if waf_challenged(resp, resp.read()):
                raise http.client.HTTPException(f"WAF challenge from {site_of(url)}")
            return None
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400 and exc.headers.get("Location"):
            return absolute(exc.headers["Location"], url)
        raise


# A "Live Stats" button can point at the game's video. FDU-Florham's did: its Live Stats and Watch buttons both went
# to a YouTube stream for its game with Roanoke, whose own page had the stat.center link (2026-12-19).
VIDEO_HOST = re.compile(r"^https?://([^/]*\.)?(youtube\.com|youtu\.be|vimeo\.com|boxcast\.tv|hudl\.com|twitch\.tv|"
                        r"facebook\.com|flosports\.tv|nfhsnetwork\.com|stretchlive\.com)/", re.I)


STAT_CENTER_LIST = re.compile(r"^https?://(www\.)?stat\.center/(?!view\.html\?e=)", re.I)


def links_in(block, base):
    links = {}
    for href, label in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S):
        key = link_key(text(label).lower(), LINK_KEYS)
        url = womens(unshorten(absolute(href, base))) if key else None
        if key == "live_stats" and VIDEO_HOST.match(url or ""):
            key = "video"
        # A stat.center tournament page lists every game of the event. Only a game's own page (view.html?e=...) is
        # its stats link (Roanoke's link for the Music City Classic, 2026-12-19).
        elif key == "live_stats" and STAT_CENTER_LIST.match(url or ""):
            continue
        if key and key not in links:
            links[key] = url
    return links


def row(day, time_parts, home, neutral, opponent, links, result_text, note, opponent_url=""):
    return {"day": day, "time": time_parts, "home": home, "neutral": neutral, "opponent": opponent,
            "links": links, "result": result_text, "exhibition": bool(re.search(r"exhib|scrimmage", f"{note} {opponent}", re.I)),
            "opponent_url": opponent_url}


def sidearm_rows(url, tz):
    page = get(url)
    out = []
    for b in game_blocks(page, r'<li[^>]*class="sidearm-schedule-game[\s"]'):
        cls = re.search(r'class="([^"]*)"', b).group(1)
        date_m = re.search(r'sidearm-schedule-game-opponent-date[^>]*>(.*?)</div>', b, re.S)
        spans = [text(s) for s in re.findall(r"<span[^>]*>(.*?)</span>", date_m.group(1), re.S)] if date_m else []
        opp_m = re.search(r'sidearm-schedule-game-opponent-name[^>]*>(.*?)</div>', b, re.S)
        # The class must end there. A postponed game also has "sidearm-schedule-game-result-final">Final (Hendrix, 2026-11-07).
        result_m = re.search(r'sidearm-schedule-game-result[\s"][^>]*>(.*?)</div>', b, re.S)
        note_m = re.search(r'sidearm-schedule-game-tournament[^>]*>(.*?)</div>', b, re.S)
        # "Exhibition" and "Scrimmage" sometimes sit in the promotion line instead.
        promo_m = re.search(r'sidearm-schedule-game-promotion-name[^>]*>(.*?)</span>', b, re.S)
        # The list layout puts the date and the time in sibling elements with a "/" element between them (Wooster,
        # Hope, Carthage, Capital, 2026-11-24). So the date region's second element is the "/". Read the time from
        # its own element, and keep the second element for pages without one.
        time_m = re.search(r'sidearm-schedule-game-time[^>]*>(.*?)</span>', b, re.S)
        label = text(time_m.group(1)) if time_m else (spans[1] if len(spans) > 1 else "")
        day = parse_month_day(spans[0] if spans else "")
        if day:
            out.append(row(day, parse_time(label, tz), "sidearm-schedule-home-game" in cls,
                           "sidearm-schedule-neutral-game" in cls, text(opp_m.group(1)) if opp_m else "", links_in(b, url),
                           text(result_m.group(1)) if result_m else "", " ".join(text(m.group(1)) for m in (note_m, promo_m) if m),
                           opponent_link(opp_m.group(1)) if opp_m else ""))
    return out or sidearm_component_rows(page, url, tz) or sidearm_table_rows(page, url, tz) or sidearm_card_rows(page, url, tz)


SCHEDULE_TXT = "/services/schedule_txt.ashx?schedule={id}"
TEXT_COLUMNS = ("Date", "Time", "At", "Opponent", "Location", "Tournament", "Result")


def sidearm_component_rows(page, url, tz):
    """Rows of Sidearm's component layout (rhodeslynx.com, 2026-11-14). It embeds games as JSON in `var obj =
    {"type":"events", ..., "data":[...]}` blocks and draws the list in the browser, so the list reader finds
    nothing. The JSON has each game's links and result but only the season's first 20 games. The site's
    plain-text schedule (schedule_txt.ashx) lists the whole season, so the rest come from there without links.
    """
    decoder, games, schedule_id = json.JSONDecoder(), {}, None
    for m in re.finditer(r"var obj = ", page):
        try:
            obj, _ = decoder.raw_decode(page, m.end())
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("type") not in ("events", "results"):
            continue
        for g in obj.get("data") or []:
            if isinstance(g, dict) and g.get("date") and g.get("id") not in games:
                games[g["id"]] = g
                schedule_id = schedule_id or (g.get("schedule") or {}).get("id")
    out = []
    for g in games.values():
        media, result, where = g.get("media") or {}, g.get("result") or {}, g.get("location_indicator")
        links = {}
        for key, href in (("live_stats", media.get("stats")), ("video", media.get("video")), ("boxscore", result.get("boxscore"))):
            if href:
                links[key] = womens(unshorten(absolute(href, url)))
        score = f'{result["status"]}, {result["team_score"]}-{result["opponent_score"]}' \
            if result.get("status") in ("W", "L", "T") and result.get("team_score") else ""
        tournament = g.get("tournament")
        note = " ".join(x for x in ((tournament.get("title") if isinstance(tournament, dict) else tournament),
                                    media.get("game_promotion_name"), media.get("game_note")) if x)
        out.append(row(date.fromisoformat(g["date"][:10]), None if g.get("tbd") else parse_time(g.get("time") or "", tz),
                       where == "H", where == "N", " ".join(((g.get("opponent") or {}).get("name") or "").split()),
                       links, score, note))
    if out and schedule_id:
        try:
            text_rows = sidearm_text_rows(get(absolute(SCHEDULE_TXT.format(id=schedule_id), url)), tz)
        except FETCH_ERRORS:
            text_rows = []
        by_game = {(r["day"], name_key(r["opponent"])): r for r in out}
        for r in text_rows:
            known = by_game.get((r["day"], name_key(r["opponent"])))
            if not known:
                out.append(r)
            elif not known["result"]:
                # The JSON gives a postponed game no result. The text says "Postponed".
                known["result"] = r["result"]
    return sorted(out, key=lambda r: r["day"])


def sidearm_text_rows(txt, tz):
    """Rows of a Sidearm plain-text schedule: fixed-width columns under a header line of Date, Time, At,
    Opponent, Location, Tournament, and Result ("L 52-83", "Postponed")."""
    lines = (txt or "").splitlines()
    header = next((i for i, line in enumerate(lines) if line.startswith("Date ") and "Opponent" in line), None)
    if header is None:
        return []
    starts = [lines[header].index(c) for c in TEXT_COLUMNS if c in lines[header]]
    cols = [c for c in TEXT_COLUMNS if c in lines[header]]
    out = []
    for line in lines[header + 1:]:
        cells = {c: line[a:b].strip() for c, a, b in zip(cols, starts, starts[1:] + [None])}
        day = parse_month_day(cells.get("Date", ""))
        if not day:
            continue
        at = cells.get("At", "").lower()
        out.append(row(day, parse_time(cells.get("Time", ""), tz), at == "home", at == "neutral", cells.get("Opponent", ""),
                       {}, cells.get("Result", ""), cells.get("Tournament", "")))
    return out


CARD_LINKS = {"live stats": "live_stats", "stats": "live_stats", "watch": "video", "box score": "boxscore"}


def sidearm_card_rows(page, url, tz):
    """Return the rows of Sidearm's newer layout (many Division I sites), with one game card per game.

    From each card, the parser reads the "vs" or "at" stamp, a date such as "Oct 28 (Wed) 7:00 PM", and the
    opponent link "<name> Website". It also reads the Live stats, Stats, and Watch links.
    """
    soup = BeautifulSoup(page, "html.parser")
    out = []
    for card in soup.select('[data-test-id="s-game-card-standard__root"]'):
        words = " ".join(card.get_text(" ", strip=True).split())
        when = re.search(r"\b([A-Z][a-z]{2})\.? (\d{1,2}) \([A-Za-z]{3}\)\s*(TBA|TBD|\d{1,2}(?::\d{2})?\s*[AP]\.?M\.?(?:\s*[ECMP][SD]?T)?)?", words)
        day = parse_month_day(f"{when.group(1)} {when.group(2)}") if when else None
        team = card.select_one('a[aria-label$="Website"]')
        if not day or not team:
            continue
        stamp = card.select_one(".s-stamp__text")
        links = {}
        for a in card.select("a[href]"):
            key = link_key(a.get_text(" ", strip=True).lower(), CARD_LINKS)
            if key and key not in links:
                links[key] = absolute(a["href"], url)
        result = re.search(r"\b[WLT],?\s*\d{1,3}\s*-\s*\d{1,3}", words)
        out.append(row(day, parse_time(when.group(3) or "", tz), (stamp.get_text(strip=True) if stamp else "") == "vs", False,
                       team.get("title") or team.get_text(" ", strip=True), links, result.group(0) if result else "",
                       "exhibition" if re.search(r"\bexhib", words, re.I) else "", team["href"].strip()))
    return out


def opponent_link(fragment):
    """The opponent's own site, which Sidearm links from the opponent's name."""
    m = re.search(r'href="(https?://[^"]+)"', fragment)
    return m.group(1) if m else ""


def sidearm_table_rows(page, url, tz):
    """Rows of the older Sidearm table layout (conference sites such as gounitedeast.com). The date
    prints as 11/11/2026, and the time as "6:00 P.M.". The opponent has "at " for away and "vs. "
    for neutral.
    """
    table = re.search(r'<table[^>]*sidearm-schedule-table.*?</table>', page, re.S)
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(0) if table else "", re.S):
        cells = [text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", cells[0]) if len(cells) >= 3 else None
        if not m:
            continue
        opponent = cells[1]
        away, neutral = opponent.lower().startswith("at "), bool(re.match(r"vs\.?\s", opponent, re.I))
        opponent = re.sub(r"^(?:at|vs\.?)\s+", "", opponent, flags=re.I)
        out.append(row(date(int(m.group(3)), int(m.group(1)), int(m.group(2))), parse_time(cells[2], tz),
                       not away and not neutral, neutral, opponent, links_in(tr, url),
                       cells[2] if re.match(r"[WLT][ ,]", cells[2]) else "", ""))
    return out


ARIA = re.compile(r"event:\s+([A-Z][a-z]+)\s+(\d{1,2})\s+(\d{1,2}):(\d{2})\s*([AP])M", re.I)


def presto_rows(url, tz):
    """Rows of a Presto schedule page. Presto has several templates (cards, tables). Every one puts "Women's
    Basketball event: November 14 02:00 PM: ..." in each link's aria-label, so date and tipoff come from there.
    A time printed with a zone in the row ("3:00 PM MST") overrides the school's zone.
    """
    soup = BeautifulSoup(get(url), "html.parser")
    out = []
    for r in soup.select(".event-row"):
        classes = r.get("class") or []
        name = (r.select_one(".event-opponent-name .team-name") or r.select_one(".event-opponent-name")
                or r.select_one(".opponent .team-name") or r.select_one(".team-name"))
        opponent = " ".join(name.get_text(" ", strip=True).split()) if name else ""
        labels = " ".join(a.get("aria-label") or "" for a in r.select("a[aria-label]"))
        m = ARIA.search(labels)
        row_text = " ".join(r.get_text(" ", strip=True).split())
        if m and m.group(1).lower()[:3] in MONTHS:
            month, day_n = MONTHS[m.group(1).lower()[:3]], int(m.group(2))
            day = date(SEASON_START_YEAR if month >= 8 else SEASON_START_YEAR + 1, month, day_n)
            hour = int(m.group(3)) % 12 + (12 if m.group(5).upper() == "P" else 0)
            printed = (hour, int(m.group(4)), tz)
        else:
            # A row with no links has no aria-label. Read the printed date. Table templates print
            # only "Sat. 14" under a month heading.
            node = r.select_one(".date") or r.select_one(".event-dateinfo") or r.select_one(".e_date")
            when = " ".join(node.get_text(" ", strip=True).split()) if node else ""
            if not parse_month_day(when):
                heading = r.find_previous(class_="month-title")
                dnum = re.search(r"\b\d{1,2}\b", when)
                when = f"{heading.get_text(' ', strip=True).split()[0]} {dnum.group(0)}" if heading and dnum else ""
            day = parse_month_day(when)
            printed = parse_time(row_text, tz)
        if not opponent or not day:
            continue
        zoned = parse_time(row_text, tz) if re.search(r"\d\s*[AP]\.?M\.?\s*\(?[ECMP][SD]?T\b", row_text) else None
        time_parts = zoned or (None if re.search(r"\bTBA\b|\bTBD\b", row_text) else printed)
        result = r.select_one(".event-result") or r.select_one(".e_result")
        out.append(row(day, time_parts, "home" in classes and "neutral" not in classes, "neutral" in classes, opponent,
                       links_in(str(r), url), result.get_text(" ", strip=True) if result else "",
                       "exhibition" if "exhibition" in classes or "Scrimmage" in row_text else ""))
    seen, unique = set(), []
    for x in out:  # Presto repeats the next game in a banner card
        key = (x["day"], x["opponent"])
        if key not in seen:
            seen.add(key)
            unique.append(x)
    return unique


def season_url(url):
    """Presto paths name the season. Point them at 2026-27."""
    label = f"{SEASON_START_YEAR}-{str(SEASON_START_YEAR + 1)[2:]}"
    return re.sub(r"/\d{4}-\d{2}(?=/|$)", f"/{label}", url)


def schedule_rows(school, fallback=True):
    if not school or not school.get("schedule"):
        return []
    presto = school["type"] == "Presto"
    reader, url = (presto_rows, season_url(school["schedule"])) if presto else (sidearm_rows, school["schedule"])
    try:
        # Some sites now and then serve a page with no games and a 200. One more read fixes it.
        rows = reader(url, school["tz"]) or reader(url, school["tz"])
    except FETCH_ERRORS:
        # Presto's CloudFront answers 405 to every GitHub runner (schedule and box score pages alike, 2026-11-07),
        # and answers the Mac, so the Mac's copy stands in.
        rows = cached_rows(school["team"]) if presto and fallback else None
        if rows is None:
            raise
    return rows or (cached_rows(school["team"]) if presto and fallback else None) or []


# ---------------------------------------------------------------- the Mac's Presto cache

_presto_cache = None


def presto_cache():
    global _presto_cache
    if _presto_cache is None:
        _presto_cache = read_json(PRESTO_CACHE, {}) or {}
    return _presto_cache


def row_to_json(r):
    return {**r, "day": r["day"].isoformat()}


def row_from_json(d):
    return {**d, "day": date.fromisoformat(d["day"]), "time": tuple(d["time"]) if d["time"] else None}


def cached_rows(team):
    rows = presto_cache().get("pages", {}).get(team)
    return [row_from_json(r) for r in rows] if rows else None


def cached_box(url):
    """Return the newest copy of a box score page that the Mac or Scott's Chrome read. A final counts at any age. A score in
    progress counts only while it is fresh. A read of Presto's live view is never complete, so a final comes before a
    newer score in progress."""
    def usable(entry, live):
        return entry and (entry["box"]["complete"] or now() - datetime.fromisoformat(entry["at"]) <= live)
    found = [e for e, live in ((presto_cache().get("boxes", {}).get(url), PRESTO_CACHE_LIVE),
                               (chrome_reads().get("boxes", {}).get(page_key(url)), CHROME_LIVE)) if usable(e, live)]
    return max(found, key=lambda e: (e["box"]["complete"], datetime.fromisoformat(e["at"])))["box"] if found else None


# ---------------------------------------------------------------- reads from Scott's Chrome

_chrome_reads = None


def chrome_reads():
    global _chrome_reads
    if _chrome_reads is None:
        _chrome_reads = read_json(CHROME_READS, {}) or {}
    return _chrome_reads


def page_key(url):
    """A page's address without scheme, query, or a leading www: 'curryathletics.com/sports/wbkb/...'. Tabs and
    schedule links differ in those parts."""
    m = re.match(r"(?:https?://)?(?:www\.)?([^/?#]+)([^?#]*)(\?[^#]*)?", (url or "").strip(), re.I)
    if not m:
        return url
    query = m.group(3) or ""
    # StatBroadcast names the game only in the query (?id=695450), and a school's events page only by its account
    # (?gid=ccmm).
    keep = re.search(r"[?&]((?:g)?id=\w+)", query) if "statbroadcast" in m.group(1).lower() else None
    return m.group(1).lower() + m.group(2).rstrip("/") + ("?" + keep.group(1) if keep else "")


# A school's events page (?gid=) lists every sport it broadcasts. A tournament's page (central.php?tid=) lists every
# game of the event: the Daytona Beach Shootout's (tid=885) had East Texas Baptist vs La Verne as broadcast 691440
# (2026-12-19). The extension finds the game on either.
SB_EVENTS = re.compile(r"statbroadcast\.com/events/[^?#]*\?(?:[^#]*&)?[gt]id=\w+", re.I)


def follow_key(link, away, home, sport=None):
    """The key of a game's record under "follow" in the Chrome reads: the events page and the game's two teams.
    One events page can list two of a day's games. Rollins's page (?gid=roll) listed Emory vs DePauw and Scranton
    vs Bethel on 2026-12-20. With the page alone as the key, Scranton vs Bethel took the Emory game's page and
    showed no live stats. The key of a game of another sport ends in that sport, because the same two schools can play
    a women's and a men's game on one day."""
    return f"{page_key(link)}#{away}|{home}" + (f"|{sport}" if sport else "")


def sb_followed(link, day, away, home):
    """The StatBroadcast game page that the extension found on the events page `link` for the game on `day`
    between `away` and `home`, or None. Concordia (MN) links its events page (?gid=ccmm), which lists every sport.
    Hamline at Concordia on 2026-12-12 was broadcast 685260. tools/chrome_receiver.py records the link under
    "follow"."""
    if not SB_EVENTS.search(link or ""):
        return None
    e = chrome_reads().get("follow", {}).get(follow_key(link, away, home)) or {}
    return e.get("to") if e.get("date") == day else None


# StatBroadcast puts "[Paused] " before the title during a break ("[Paused] CAR 50, ALL 24 - 00:00 (PRD 2)", Carthage
# vs. Allegheny at halftime, 2026-12-18). The bracket is not part of the visitor's code.
SB_TITLE = re.compile(r"^\s*(?:\[[^\]]*\]\s*)*(.+?)\s+(\d{1,3}),\s+(.+?)\s+(\d{1,3})\s+-\s+(.+?)\s*$")
SB_TEAMS = re.compile(r"^\s*(.+?)\s+vs\.?\s+(.+?)\s*$", re.I)


SB_PERIOD = re.compile(r"^(\d{1,2}:\d{2})\s*\(PRD\s*(\d+)\)$", re.I)


def sb_status(status):
    """A StatBroadcast title's status in the box score's form: '07:50 (PRD 1)' becomes '07:50 Q1' (Oglethorpe at
    Trinity (TX), 2026-12-11). Periods past the fourth are overtimes. Other statuses ("FINAL") stay as written."""
    m = SB_PERIOD.match(status.strip())
    if not m:
        return status
    clock, period = m.group(1).zfill(5), int(m.group(2))
    return f"{clock} " + (f"Q{period}" if period <= 4 else "OT" if period == 5 else f"OT{period - 4}")


def sb_code_fits(code, name):
    """True when a StatBroadcast title code ("MAR", "OGLE", "UNT") is the start, initials, or a word of a name."""
    c = re.sub(r"[^a-z]", "", (code or "").lower())
    words = re.findall(r"[a-z]+", re.sub(r"['\u2019]", "", (name or "").lower()))
    return len(c) >= 2 and ("".join(words).startswith(c) or c == "".join(w[0] for w in words) or c in words)


def statbroadcast_box(title, text):
    """A StatBroadcast game page as a box without player lines, or None before the game starts. The tab title gives
    the score and status, visitor first ("UNT 38, UTSA 39 - FINAL", North Texas at UTSA, 2026-12-05). The page names
    the teams "Visitor vs. Home" in full. The title's short names become each side's code."""
    m = SB_TITLE.match(title or "")
    if not m:
        return None
    v_code, h_code = m.group(1), m.group(3)
    # StatBroadcast prints the line twice, once in capitals. The mixed-case copy keeps the school's own spelling, so
    # it is tried first. A tournament page also has a header line, "DIII Orlando Classic: Marietta vs. Waynesburg"
    # (Waynesburg at Marietta, 2026-12-18), that names the home team first. So the text before a colon is dropped,
    # and the title's codes, which are in visitor-home order, decide which name is which side.
    pairs = [SB_TEAMS.match(ln.rsplit(":", 1)[-1]) for ln in sorted((text or "").splitlines(), key=str.isupper)]
    pairs = [(p.group(1), p.group(2)) for p in pairs if p]
    visitor, home = next(
        ((a, b) if sb_code_fits(v_code, a) and sb_code_fits(h_code, b) else (b, a)
         for a, b in pairs
         if (sb_code_fits(v_code, a) and sb_code_fits(h_code, b)) or (sb_code_fits(v_code, b) and sb_code_fits(h_code, a))),
        pairs[0] if pairs else (v_code, h_code))
    status = sb_status(m.group(5))
    score = {"V": int(m.group(2)), "H": int(m.group(4))}
    if sb_countdown(m.group(5), score):
        return None
    return {"status": status, "complete": status.lower().startswith("final") or sb_horn(m.group(5), score),
            "sides": {"V": {"name": visitor, "id": m.group(1)}, "H": {"name": home, "id": m.group(3)}},
            "score": score, "lines": {"V": [], "H": []}}


def sb_countdown(status, score):
    """True while the clock counts down to tipoff. StatBroadcast shows that clock as the first period: "24:10 (PRD 1)",
    then "00:00 (PRD 1)", at 0-0. The app showed it as halftime (Hardin-Simmons vs Johns Hopkins men, 2027-01-01).
    No period is longer than 20 minutes, and no game is 0-0 at the end of the first one."""
    m = SB_PERIOD.match(status.strip())
    if not m or int(m.group(2)) != 1 or score["V"] or score["H"]:
        return False
    minutes, seconds = map(int, m.group(1).split(":"))
    return not 0 < minutes * 60 + seconds <= 20 * 60


def sb_horn(status, score):
    """True when the clock reads 00:00 in the 4th quarter or an overtime and the score is not tied. The game is over
    then. A crew can leave the title at "00:00 (PRD 4)" long after the game: Mount Union at Marymount, 2026-12-20,
    ended 76-57 and the title never said FINAL, so the tab stayed open. A tied score at 00:00 means overtime."""
    m = SB_PERIOD.match(status.strip())
    return bool(m) and int(m.group(2)) >= 4 and m.group(1).replace(":", "").strip("0") == "" and score["V"] != score["H"]


def statbroadcast_read(game):
    """The newest StatBroadcast read for this game: the event its card links, or a page whose two teams are this
    game's teams. A read before tipoff, a read in progress older than CHROME_LIVE, and a final before
    FINAL_EARLIEST are not this game's."""
    want = page_key(sb_followed(game.get("link"), game.get("date"), game.get("away"), game.get("home")) or game.get("link") or "")
    want = want if "?id=" in want else None
    tip = datetime.fromisoformat(game["tip"].replace("Z", "+00:00")) if game.get("tip") else None
    best = None
    for key, e in chrome_reads().get("boxes", {}).items():
        # A men's game can have the same two teams on the same day (tools/read_other_sport.py).
        if e.get("source") != "statbroadcast" or e.get("sport"):
            continue
        at, box = datetime.fromisoformat(e["at"]), e["box"]
        if tip and at < tip - timedelta(minutes=30):
            continue
        if not tip and at.astimezone(EASTERN).date().isoformat() != game["date"]:
            continue
        if not box["complete"] and now() - at > CHROME_LIVE:
            continue
        if box["complete"] and not final_can_exist(game):
            continue
        ours = key == want or all(any(names_team(box["sides"][k], game, t) for t in ("home", "away")) for k in "VH")
        if ours and (best is None or at > best[0]):
            best = (at, {**box, "read_at": e["at"]})
    return best[1] if best else None


def presto_snapshot(previous=None, live_only=False):
    """The Mac's run (`fetch_data.py --presto`). It reads Presto pages one at a time, PRESTO_PACE seconds apart. It
    writes data/presto_cache.json for the runner, which Presto's CloudFront refuses.

    The run reads in this order, up to PRESTO_BUDGET requests. First come the box score pages already known for
    games past tipoff. Next come the schedule pages of Presto schools with a game in the finals window, teams of
    games past tipoff first. Then any box score page those pages add for a game past tipoff. Last come the other
    Presto schools.

    On a Saturday, more than PRESTO_BUDGET Presto schools are in the window. When the schedule pages came first,
    they used up every request before any live box score. On 2026-11-21, only one of today's box scores was read
    by 18:41 UTC.
    So box scores come first.

    A game before tipoff has no box score to read. A page that fails or comes back empty keeps its last copy. Twelve parallel reads got the WAF challenge on every box score page (2026-11-08).

    With live_only (`--presto-live`), the run reads only the box scores of games past tipoff. It reads up to
    PRESTO_LIVE_BUDGET requests and writes the cache at once. A full run took 8 minutes. Presto scores then reached
    the site 29 minutes old (2026-11-24). So the dispatcher publishes the live cache before it reads the schedule
    pages. Scott set the limit: no game in progress goes more than 18 minutes between updates.
    """
    out = {"fetched_at": now().isoformat(timespec="seconds"), "errors": []}
    schools = load_schools()
    extra = read_json(EXTRA, {"schools": {}})
    for name, school in extra.get("schools", {}).items():
        schools.setdefault(name, {"team": name, "extra": True, **school})
    old = presto_cache()
    presto = {s["team"]: s for s in schools.values() if s["type"] == "Presto"}

    today = date.fromisoformat(TODAY) if TODAY else datetime.now(EASTERN).date()
    window = [today - timedelta(days=i) for i in range(FINALS_DAYS_BACK + 1)]
    games = [g for d in window for g in (read_json(SLATES / f"{d.isoformat()}.json") or {}).get("games", [])
             if not g.get("box_read") and not g.get("off")]
    def started(g):
        return not g.get("tip") or datetime.fromisoformat(g["tip"].replace("Z", "+00:00")) <= now()

    under_way = [g for g in games if started(g)]
    playing = [t for t in dict.fromkeys(t for g in under_way + games for t in (g["home"], g["away"])) if t in presto]
    order = playing + [t for t in presto if t not in playing]

    pages = dict(old.get("pages", {}))
    boxes = dict(old.get("boxes", {}))
    plays = {u: v for u, v in old.get("plays", {}).items() if (presto_box_date(u) or window[-1]) >= window[-1]}
    limit = PRESTO_LIVE_BUDGET if live_only else PRESTO_BUDGET
    budget = [limit]

    def paced(fn, *args):
        if budget[0] <= 0:
            return
        if budget[0] < limit:
            time.sleep(PRESTO_PACE)
        budget[0] -= 1
        fn(*args)

    def load(team):
        try:
            rows = schedule_rows(presto[team], fallback=False)
        except FETCH_ERRORS as exc:
            out["errors"].append(f"{team} schedule: {exc}")
            return
        if rows:
            pages[team] = [row_to_json(r) for r in rows]

    followups = []

    def read(url):
        try:
            page = get(url)
            box = None if page.lstrip().startswith("<?xml") else presto_box(page)
        except FETCH_ERRORS as exc:
            out["errors"].append(f"{url}: {exc}")
            return
        if box:
            boxes[url] = {"at": now().isoformat(timespec="seconds"), "box": box}
            # The play-by-play of a finished game, for the runner: record_plays() reads it when Presto refuses it the page.
            found = presto_plays(BeautifulSoup(page, "html.parser")) if box["complete"] else None
            if found:
                plays[url] = found
        else:
            live = pt3_source(page, url)
            if live:
                followups.append((url, live))

    def read_live(url, live):
        try:
            box = pt3_box(get(live, as_json=True))
        except (*FETCH_ERRORS, TypeError, AttributeError) as exc:
            out["errors"].append(f"{live}: {exc}")
            return
        if box["sides"]:
            boxes[url] = {"at": now().isoformat(timespec="seconds"), "box": box}

    links = dict(old.get("links", {}))
    done = set()

    def read_boxes():
        """Each box score page of a game past tipoff not read yet in this run, today's first, then its live JSON."""
        urls = set()
        for g in under_way:
            rows = {t: [row_from_json(r) for r in pages.get(t, [])] for t in (g["home"], g["away"])}
            link, _ = box_link(g, rows)
            candidates = [link, g.get("boxscore"), g.get("link"), *stats_links(g)]
            urls.update(u for u in (links.get(c, c) for c in candidates) if presto_box_date(u))
        # The full pass skips a box score the live pass read in the last 5 minutes, so its budget goes to the
        # schedule pages.
        # Both passes skip a box score that Scott's Chrome read with player lines in the last 5 minutes. A read of
        # the live view has the score only, so the pass still reads the page for the lines and the final.
        chrome = chrome_reads().get("boxes", {})
        fresh = {u for u in urls if (not live_only and u in boxes
                                     and now() - datetime.fromisoformat(boxes[u]["at"]) < timedelta(minutes=5))
                 or (page_key(u) in chrome and any(chrome[page_key(u)]["box"]["lines"].values())
                     and now() - datetime.fromisoformat(chrome[page_key(u)]["at"]) < timedelta(minutes=5))}
        for url in sorted(urls - done - fresh, key=lambda u: (presto_box_date(u) != today, u)):
            done.add(url)
            paced(read, url)
        while followups:
            paced(read_live, *followups.pop(0))

    def stats_links(g):
        return [r["links"].get("live_stats") for t in (g["home"], g["away"]) for r in pages.get(t, []) if r.get("day") == g["date"]]

    read_boxes()
    if live_only:
        PRESTO_CACHE.write_text(json.dumps({"fetched_at": out["fetched_at"], "pages": pages, "boxes": boxes, "links": links, "plays": plays}, separators=(",", ":")))
        out["pages"], out["boxes"], out["requests"] = len(pages), len(boxes), limit - budget[0]
        return out
    for team in playing:
        paced(load, team)

    def resolve(url):
        try:
            target = short_target(url)
        except FETCH_ERRORS as exc:
            out["errors"].append(f"{url}: {exc}")
            return
        if target:
            links[url] = target

    # Short links of the window's games, one request each, once: the answer stays in the cache. The slate's own link
    # counts too. It is the only place a Sidearm school's short link reaches this run, because `pages` holds Presto
    # pages alone (East Texas Baptist's bit.ly link for La Verne, 2026-12-19).
    for url in dict.fromkeys(u for g in games for u in [*stats_links(g), g.get("link")] if is_short(u) and u not in links):
        paced(resolve, url)
    for rows in pages.values():
        for r in rows:
            if "links" in r:
                r["links"] = {k: links.get(u, u) for k, u in r["links"].items()}
    old["links"] = links
    read_boxes()

    def read_plays(url):
        try:
            found = presto_plays(BeautifulSoup(get(url), "html.parser"))
        except FETCH_ERRORS as exc:
            out["errors"].append(f"{url}: {exc}")
            return
        plays[url] = found or {"tries": plays.get(url, {}).get("tries", 0) + 1}

    # A finished game whose plays no run has saved: its box score was read before this pass saved plays, or by the
    # runner on a day Presto let it in. Up to PRESTO_PLAYS_BUDGET pages a run, before the other schools' schedules.
    saved = {i for d in window for i, v in (read_json(PLAYS / f"{d.isoformat()}.json", {}) or {}).items() if "plays" in v}
    finished = [g for d in window for g in (read_json(SLATES / f"{d.isoformat()}.json") or {}).get("games", [])
                if chartable(g) and presto_box_date(g.get("boxscore")) and g["id"] not in saved]
    unread = [g["boxscore"] for g in finished
              if "plays" not in plays.get(g["boxscore"], {}) and plays.get(g["boxscore"], {}).get("tries", 0) < PLAY_TRIES]
    for url in unread[:PRESTO_PLAYS_BUDGET]:
        paced(read_plays, url)
    for team in order[len(playing):]:
        paced(load, team)

    PRESTO_CACHE.write_text(json.dumps({"fetched_at": out["fetched_at"], "pages": pages, "boxes": boxes, "links": links, "plays": plays}, separators=(",", ":")))
    out["pages"], out["boxes"], out["requests"] = len(pages), len(boxes), limit - budget[0]
    return out


def find_row(rows, day, opponent, exhibition=False):
    """Return the page's row for the game on `day` against `opponent`. A team rarely plays twice a day, so the date decides.
    Opponent-name overlap breaks a tie. Exhibition rows count only for extra games. With exhibition=None either kind
    counts: a Division I host and its D3 guest often label the same game differently.
    """
    same_day = [r for r in rows if r["day"] == day and (exhibition is None or r["exhibition"] == exhibition)]
    if len(same_day) <= 1:
        return same_day[0] if same_day else None
    want = name_tokens(opponent)
    return max(same_day, key=lambda r: len(want & name_tokens(r["opponent"])))


# ---------------------------------------------------------------- opponents outside Division III

NAME_FILLER = {"university", "college", "the", "of", "at", "and"}


def site_of(url):
    """'http://www.odusports.com/' -> 'odusports.com'."""
    host = re.sub(r"^https?://", "", (url or "").strip().lower()).split("/")[0]
    return re.sub(r"^www\.", "", host)


def plain_name(raw):
    """'#12 The College of New Jersey (Exhibition)' -> 'College of New Jersey'.

    The function drops text in parentheses, a rank number, a leading "vs" or "at", and a leading "The".
    "University" and "College" stay."""
    name = re.sub(r"\([^)]*\)|#\d+|\bNo\. \d+\b", " ", raw or "")
    name = re.sub(r"^\s*(?:vs\.?|at)\s+", "", name, flags=re.I)
    name = re.sub(r"^\s*The\s+", "", name.strip())
    return " ".join(name.split())


def opponent_name(raw):
    """'#12 Old Dominion University (Exhibition)' -> 'Old Dominion'."""
    return re.sub(r"\s+(?:University|College)$", "", plain_name(raw))


def name_key(name):
    return frozenset(w for w in re.findall(r"[a-z]+", opponent_name(name).lower()) if w not in NAME_FILLER)


def load_members():
    """{'site': {domain: row}, 'name': {name key: [rows]}} from data/ncaa_members.csv."""
    by_site, by_name = {}, {}
    if not MEMBERS.exists():
        return {"site": by_site, "name": by_name}
    with open(MEMBERS, newline="") as f:
        for m in csv.DictReader(f):
            m["division"] = int(m["division"])
            if m["site"]:
                by_site[m["site"]] = m
            by_name.setdefault(name_key(m["name"]), []).append(m)
    return {"site": by_site, "name": by_name}


def opponent_division(r, members):
    """The NCAA division of a schedule row's opponent: by the opponent link's site, then by a name that
    fits exactly one member. None for NAIA, two-year, and unknown opponents."""
    m = members["site"].get(site_of(r.get("opponent_url")))
    if not m:
        hits = members["name"].get(name_key(r["opponent"]), [])
        m = hits[0] if len(hits) == 1 else None
    return (m["division"], m) if m else (None, None)

PLACEHOLDER = re.compile(r"\b(?:Tournament|Tourney|Classic|Invitational|Tip-?Off|Challenge|Shootout|Showcase|TBA|TBD|"
                         r"Winner|Loser|Consolation|Semifinals?|Championship)\b|\S\s+(?:vs\.?|v\.|or)\s+\S", re.I)
# "A or B" is a tournament's second-day opponent before the first day ends. Dickinson listed "Messiah or Gwynedd
# Mercy" linking gomessiah.com, which read as Dickinson at Messiah on 2026-11-21. Messiah played RIT.


def page_games(day, schools, pages, known, ranks, members):
    """Games on `day` between two D3 teams that a schedule page lists and `known` (the Stat Lab's list) lacks. A
    tournament's second-day game shows as TBA on the pages until the first day ends. So games.txt and
    gameLeverages.json list it a day late.

    The opponent resolves by its link's site, then by a name that fits one D3 school and no Division I or II
    member (Pacific). A game either page calls an exhibition or scrimmage stays out. Win chance and leverage
    stay at 0.5 and 0 until the next NPI update lists the game. The ids match, so the slate's previous entry
    keeps nothing.
    """
    resolve = opponent_resolver(schools, members)
    pairs = {frozenset((g["home"], g["away"])) for g in known}
    games = []
    for team, rows in sorted(pages.items()):
        if schools.get(team, {}).get("extra"):
            continue
        for r in rows:
            if r["day"] != day or r["exhibition"]:
                continue
            opp = resolve(r)
            if not opp or opp == team or frozenset((team, opp)) in pairs:
                continue
            # The other page can call it a scrimmage when this one does not (Lehman listed Merchant Marine plain,
            # Merchant Marine listed "Lehman (Scrimmage)", 2026-11-07).
            if any(o["exhibition"] for o in pages.get(opp, []) if o["day"] == day and resolve(o) == team):
                continue
            pairs.add(frozenset((team, opp)))
            home, away = (team, opp) if r["home"] else (opp, team)
            games.append({"date": day.isoformat(), "home": home, "away": away, "neutral": r["neutral"], "label": None,
                          "home_rank": ranks.get(home), "away_rank": ranks.get(away), "pregame_wp": 0.5, "pregame_margin": 0.0,
                          "modeled": False})
    return games


def opponent_resolver(schools, members):
    """A function from a schedule row to the D3 school its opponent names, or None. It matches by the link's site,
    then by a name that fits one D3 school. The name must not fit a Division I or II member, or a Division III
    team that does not count. A placeholder row ("WashU Tournament" linking the host's site) names no opponent.
    Neither does an undecided opponent ("Messiah or Gwynedd Mercy"), or a host's listing of another game
    ("Benedictine (Ill.) vs. Central College").
    """
    sites, keys, upper, others = team_sites(schools), d3_keys(schools), upper_sites(members), other_d3_keys()
    written = d3_keys(schools, as_written=True)
    own = {}

    def own_sites(team):
        """The team's schedule site and its NCAA member site, which can differ (Alvernia: athletics.alvernia.edu)."""
        if team not in own:
            own[team] = {s for s, t in sites.items() if t == team} | {
                m["site"] for n in aliases(team) for m in members["name"].get(name_key(n), []) if m["site"]}
        return own[team]

    def resolve(r):
        if PLACEHOLDER.search(r["opponent"] or ""):
            return None
        site = site_of(r.get("opponent_url"))
        opp = sites.get(site)
        # A neutral row's link often points at the tournament host instead of the opponent. Aurora's
        # "Westminster University" linked principiaathletics.com on 2026-11-07. So the link counts only when
        # the name fits.
        if opp and r["neutral"] and not any(name_key(r["opponent"]) & name_key(n) for n in aliases(opp)):
            opp = None
        if not opp and site not in upper:
            row_keys = name_keys(opponent_name(r["opponent"])) | name_keys(plain_name(r["opponent"]))
            hits = {keys[k] for k in row_keys if k in keys}
            above = [m for m in members["name"].get(name_key(r["opponent"]), []) if m["division"] in (1, 2)]
            # A name with its qualifier ("Johnson & Wales (RI)") still fits one team when the bare name does not.
            exact = {written[k] for k in name_keys(r["opponent"] or "") if k in written}
            opp = hits.pop() if len(hits) == 1 and not above and (len(exact) == 1 or not row_keys & others) else None
            # A link to another NCAA member's site names that member, whatever the name fits. NC Wesleyan listed
            # "Johnson & Wales (N.C.)" linking charlotte.jwuathletics.com on 2026-11-15. By name alone it read
            # as Johnson & Wales Providence. The site then showed a game Providence never played.
            if opp and site in members["site"] and site not in own_sites(opp):
                opp = None
        return opp
    return resolve


RESCHEDULE_DAYS = 3


def rescheduled(g, day, pages, resolve):
    """The day the schedule pages put a Stat Lab game on. It applies when neither page lists the partner on `day`
    and the pages agree on one day within RESCHEDULE_DAYS. The Stat Lab listed La Verne vs Pacific on 2026-11-07
    and 2026-11-08. La Verne's page said Sunday the 8th only. None when the pages list it on `day` or say
    nothing.
    """
    found = set()
    for team, partner in ((g["home"], g["away"]), (g["away"], g["home"])):
        rows = [r for r in pages.get(team, []) if not r["exhibition"] and resolve(r) == partner]
        if any(r["day"] == day for r in rows):
            return None
        found |= {r["day"] for r in rows if 0 < abs((r["day"] - day).days) <= RESCHEDULE_DAYS}
    return found.pop() if len(found) == 1 else None


def unlisted(g, day, pages):
    """True when both teams' schedule pages were read and neither lists a game on `day`. Massey listed Buena Vista at
    North Central (MN) on 2026-11-10. Neither page had a row that day. A page that failed to load has no rows and
    keeps the game. A row with a TBA opponent counts as a listing.
    """
    for team in (g["home"], g["away"]):
        rows = pages.get(team) or []
        if not rows or any(r["day"] == day and not r["exhibition"] for r in rows):
            return False
    return True


def place_games(games, days, pages, resolve, notes):
    """The Stat Lab's games for `days`, by day, after the schedule pages are applied. A projected pairing that both
    pages contradict stays out. So does one that neither page lists at all. A game that the pages date
    differently moves to their day. If the list already has the pair on that day, the game goes.
    """
    by_day = {d: [] for d in days}
    listed = {(g["date"], frozenset((g["home"], g["away"]))) for g in games}
    for g in games:
        d = date.fromisoformat(g["date"])
        if d not in by_day:
            continue
        if contradicted(g, d, pages, resolve):
            notes.append(f'{g["away"]} at {g["home"]} {d.isoformat()}: both schedule pages list other opponents, left out')
            continue
        if unlisted(g, d, pages):
            notes.append(f'{g["away"]} at {g["home"]} {d.isoformat()}: neither schedule page lists a game that day, left out')
            continue
        moved = rescheduled(g, d, pages, resolve)
        if moved and (moved.isoformat(), frozenset((g["home"], g["away"]))) in listed:
            notes.append(f'{g["away"]} at {g["home"]} {d.isoformat()}: the pages list it on {moved.isoformat()}, where the list has it too, left out')
            continue
        if moved:
            notes.append(f'{g["away"]} at {g["home"]} {d.isoformat()}: the pages list it on {moved.isoformat()}, moved')
            g = {**g, "date": moved.isoformat()}
            if moved not in by_day:
                continue
        by_day[date.fromisoformat(g["date"])].append(g)
    return by_day


HOST_ROW = re.compile(r"^(.*\S)\s+(?:vs\.?|v\.)\s+(\S.*)$", re.I)


def host_listings(day, pages, schools):
    """{frozenset((A, B)): row} for the rows a host's page lists as "A vs. B" on `day`, with both names resolving to
    one D3 school each. The host's live stats link is the feed for that game. On 2026-11-07, Susquehanna listed
    "SUNY Cobleskill vs. Christopher Newport" with its own feed. Christopher Newport's page linked its own idle
    feed.
    """
    keys, out = d3_keys(schools), {}
    for rows in pages.values():
        for r in rows:
            m = HOST_ROW.match(r["opponent"] or "") if r["day"] == day else None
            if not m:
                continue
            teams = set()
            for part in m.groups():
                hits = {keys[k] for k in name_keys(opponent_name(part)) if k in keys}
                if len(hits) == 1:
                    teams |= hits
            if len(teams) == 2:
                out.setdefault(frozenset(teams), r)
    return out


def contradicted(g, day, pages, resolve):
    """True when each team's schedule page lists other D3 opponents on `day`, none of them the partner. One of those
    opponents' pages must also name the team back. The Stat Lab's list includes a tournament's projected second-day
    pairings. An example is Salisbury at Marywood, 2026-11-07, when the pages said Salisbury vs Widener and Marywood vs
    Centenary.
    """
    def named(team):
        return {resolve(r) for r in pages.get(team, []) if r["day"] == day and not r["exhibition"]} - {None}
    for team, partner in ((g["home"], g["away"]), (g["away"], g["home"])):
        others = named(team)
        if not others or partner in others or not any(team in named(o) for o in others):
            return False
    return True


def other_games(day, schools, pages, members, ranks, covered):
    """Games on `day` between a D3 team and a Division I or II team, read from the D3 team's page."""
    games, hosts = [], {}
    for team, rows in pages.items():
        school = schools.get(team)
        if not school or school.get("extra") or (day.isoformat(), team) in covered:
            continue
        for r in rows:
            if r["day"] != day:
                continue
            division, member = opponent_division(r, members)
            if division not in (1, 2):
                continue
            opp = opponent_name(r["opponent"])
            if r["home"]:
                home, away = team, opp
            else:
                home, away = opp, team
            games.append({"date": day.isoformat(), "home": home, "away": away, "neutral": r["neutral"],
                          "label": "Exhibition" if r["exhibition"] else None, "division": division, "d3": team,
                          "home_rank": ranks.get(home), "away_rank": ranks.get(away), "pregame_wp": 0.5, "pregame_margin": 0.0,
                          "modeled": False})
            if member["site"] and opp not in schools:
                # The host's own schedule page fills a tipoff or live stats link that the D3 page omits. Its
                # Sidearm feed is a fallback. Its times print without a zone. The D3 team's zone is the best guess.
                hosts[opp] = {"team": opp, "type": "Sidearm", "schedule": f"https://{member['site']}/sports/womens-basketball/schedule",
                              "tz": school["tz"], "extra": True}
    return games, hosts


# ---------------------------------------------------------------- live feeds

_feed_cache = {}


def live_feed(url):
    """The machine-readable feed behind a live stats link, or None when there is none."""
    url = womens(unshorten(url))
    if not url:
        return None
    if url in _feed_cache:
        return _feed_cache[url]
    feed = None
    try:
        m = re.match(r"https?://(?:www\.)?sidearmstats\.com/([^/]+)/([^/?#]+)", url)
        p = re.match(r"https?://(?:www\.)?prestolivestats\.com/([^/]+)/([^/?#]+)", url)
        s = re.match(r"(https?://[^/]+)/sidearmstats/([^/?#]+)", url)
        if m:
            feed = {"type": "sidearm", "url": f"https://sidearmstats.com/{m.group(1)}/{m.group(2)}/game.json"}
        elif p:
            feed = {"type": "presto", "url": f"https://data.prestolivestats.com/xml/{p.group(1)}/events/{p.group(2)}.xml"}
        elif s:
            client = sidearm_client(s.group(1), url)
            if client:
                feed = {"type": "sidearm", "url": f"https://sidearmstats.com/{client}/{s.group(2)}/game.json"}
    except FETCH_ERRORS:
        feed = None
    _feed_cache[url] = feed
    return feed


_client_cache = {}


def sidearm_client(site, url):
    """The Sidearm client a school's stats pages publish under, read from the page at `url`. The crew publishes
    under the folder name, which can differ from the client name (Case Western: client "casewestern", folder
    "case"). A school has one client, so one page read serves its other feeds (wbball2) with no second read."""
    if site not in _client_cache:
        page = get(url)
        # Spalding's page sets the folder name to "Golden Eagles", which is no folder (2026-12-12). A name with
        # characters a folder never has falls back to the client name.
        client = (re.search(r'livestats_foldername\s*=\s*"([\w-]+)"', page)
                  or re.search(r'client_shortname\s*=\s*"([^"]+)"', page))
        if not client:
            return None
        _client_cache[site] = client.group(1)
    return _client_cache[site]


SIBLING_FEEDS = 2  # a host's other courts: wbball2 and wbball3


def sibling_feeds(feed):
    """A Sidearm host's other women's basketball feeds. A tournament host runs its own game on wbball and the other
    game on wbball2 (Hope's Michele Schoon Tournament, 2026-11-07). Until the crews settle which game is on
    which, the schools' pages can link either folder.
    """
    if (feed or {}).get("type") != "sidearm":
        return []
    m = re.match(r"(https://sidearmstats\.com/[^/]+/)([a-z]+?)(\d*)/game\.json$", feed["url"])
    if not m:
        return []
    folders = [m.group(2)] + [f"{m.group(2)}{n}" for n in range(2, SIBLING_FEEDS + 2)]
    return [{"type": "sidearm", "url": f"{m.group(1)}{x}/game.json"} for x in folders if x != m.group(2) + m.group(3)]


def sibling_link(link, feed):
    """The stats page behind `feed` when `link` is the same host's page for another folder. Else `link` as is."""
    folder = re.search(r"/([a-z]+?\d*)/game\.json$", feed["url"]).group(1)
    return re.sub(r"/sidearmstats/[a-z]+?\d*/", f"/sidearmstats/{folder}/", link) if link else link


def sidearm_sides(g):
    return {k: {"name": (g.get(key) or {}).get("Name"), "id": (g.get(key) or {}).get("Id")}
            for k, key in (("H", "HomeTeam"), ("V", "VisitingTeam"))}


def find_sibling(game, day):
    """The host's other feed, an alternative feed the pages gave, or a school's own wbball feed, that shows this game
    today, with its full read, or (None, None). Reads each candidate's game.json (about 4 KB) for the names, then the
    full file for the players. A host's other court can have a game of the same team name.

    The own feed covers a schedule link to an old folder. TCNJ's page linked sidearmstats/wbb, which still showed
    a 2021 game. The crew ran Montclair St. at TCNJ on wbball (2026-12-12)."""
    global _SCHOOLS
    if _SCHOOLS is None:
        _SCHOOLS = load_schools()
    teams = (game["home"], game["away"]) if game.get("neutral") else (game["home"],)
    # The own feeds come last and are found only when the others fail: each can cost a read of the school's page.
    def houses():
        for t in teams:
            try:
                yield house_feed(_SCHOOLS.get(t))
            except (*FETCH_ERRORS, TypeError, AttributeError):
                continue
    seen = []
    for feed in itertools.chain(sibling_feeds(game.get("feed")), [a["feed"] for a in game.get("alt_feeds") or []], houses()):
        if not feed:
            continue
        if feed in seen or feed.get("type") != "sidearm" or feed == game.get("feed"):
            continue
        seen.append(feed)
        try:
            g = get(feed["url"], as_json=True)["Game"]
        except (*FETCH_ERRORS, TypeError, AttributeError):
            continue
        if not (g.get("HasStarted") and sidearm_date_matches(g.get("Date"), day) and feed_is_game(game, sidearm_sides(g), {})):
            continue
        full = get(feed["url"] + "?detail=full", as_json=True)
        if feed_is_game(game, sidearm_sides(full["Game"]), sidearm_lines(full)):
            return feed, full
    return None, None


def adopt_feed(game, feed):
    """Switch the game to `feed`, and keep the feed it replaces in "passed_over". refresh_feed() never takes a passed
    over feed again. For Montclair St. at TCNJ (2026-12-12), each finals run switched back to the schedule's link to
    sidearmstats/wbb. At 19:50 UTC the search for wbball failed, so the run recorded no final."""
    old = (game.get("feed") or {}).get("url")
    if old and old != feed.get("url") and old not in game.setdefault("passed_over", []):
        game["passed_over"].append(old)
    alt = next((a for a in game.get("alt_feeds") or [] if a["feed"] == feed), None)
    game["link"] = alt["link"] if alt and alt.get("link") else sibling_link(game.get("link"), feed)
    game["feed"] = feed


CLOCK_FINAL = timedelta(minutes=4)  # as CLOCK_FINAL_MS in build_site.py
CLOCK_WATCH = timedelta(minutes=15)  # as CLOCK_WATCH_MS in live_card.js


def sidearm_over(game, g):
    """True when a Sidearm feed's game is over. Some crews never set IsComplete (Butler, 2026-10-28). So the clock at
    0:00 in the last period of regulation or later, with no tie, also counts, when a pass at least CLOCK_FINAL later
    reads the same score and the same newest play. `clock_end` of the slate's game keeps the first read.

    The game clock can read 0:00 while play goes on. St. Mary's (MD) vs Goucher read over at 64-38 with time left, and
    the site kept that final. The game ended 66-40 (2026-12-19). A newest play above 0:00 is no sign of that: most
    games end with their last play before 0:00."""
    if g.get("IsComplete"):
        return True
    regulation = 2 if num((g.get("Rules") or {}).get("PeriodMinutes")) >= 20 else 4
    home, away = num(g["HomeTeam"].get("Score")), num(g["VisitingTeam"].get("Score"))
    period = num(g.get("Period"))
    newest = (g.get("LastPlays") or [{}])[0]  # LastPlays lists the newest play first
    same_period = newest.get("Period") in (None, g.get("Period"))
    ended = period >= regulation and g.get("ClockSeconds") == 0 and home != away and same_period
    first = game.get("clock_end")
    if first and first.get("final"):
        # The rule of afterFinal() in live_card.js. A feed in an earlier period shows the host's next game.
        if period < first["read"][2]:
            return False
        if ended and [home, away] == first["read"][:2]:
            return True
        drop_final(game)  # play went on after the final from the clock
        game.pop("clock_end", None)
        first = None
    if not ended:
        game.pop("clock_end", None)
        return False
    if not final_can_exist(game):
        return False  # too early for an end: the feed still shows the host's last game
    read = [home, away, period, json.dumps(newest, sort_keys=True)]
    if not first or first["read"] != read:
        game["clock_end"] = {"at": now().isoformat(timespec="seconds"), "read": read}
        return False
    return now() - datetime.fromisoformat(first["at"]) >= CLOCK_FINAL


def watch_over(end):
    """True when CLOCK_WATCH has passed since the final from the clock."""
    return now() - datetime.fromisoformat(end["at"]) >= CLOCK_FINAL + CLOCK_WATCH


def watch_clock_final(game, g):
    """True for CLOCK_WATCH after a final from the clock. The next passes then read the feed again."""
    end = game.get("clock_end")
    if g.get("IsComplete") or not end or watch_over(end):
        game.pop("clock_end", None)
        return False
    end["final"] = True
    return True


def house_feed(school):
    """A Sidearm school's own women's basketball feed, used when a home game has no live stats link yet. The feed
    answers 404 until the school's first game starts, so a 404 before tipoff says nothing about the game."""
    if not school or school["type"] != "Sidearm":
        return None
    host = re.match(r"(https?://[^/]+)", school["schedule"]).group(1)
    feed = live_feed(f"{host}/sidearmstats/wbball")
    return feed if feed and feed["type"] == "sidearm" else None


# ---------------------------------------------------------------- Sidearm hub and ESPN

HUB = "https://aggregation-service.sidearmsports.com/services/games.ashx"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/womens-college-basketball"


def hub_games(day):
    """Women's basketball games on `day` from the feed behind sidearmstats.com/hub. It lists every game a Sidearm
    school lists. Each game has the tipoff in UTC, both teams' sites, and the live stats link. The feed answers
    only for about yesterday through tomorrow.

    A TBA game shows midnight UTC on its date. So the window opens then. The date field picks the day.
    `listing_home` says which side posted the listing. Its live stats link belongs to that side.
    """
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    query = urllib.parse.urlencode({"start_date": start.isoformat().replace("+00:00", "Z"),
                                    "end_date": (start + timedelta(hours=36)).isoformat().replace("+00:00", "Z")})
    out = []
    for g in get(f"{HUB}?{query}", as_json=True).get("data") or []:
        info, home, away = g.get("date_info") or {}, g.get("home_team"), g.get("away_team")
        if (g.get("sport") or {}).get("shortname") != "wbball" or (info.get("date") or "")[:10] != day.isoformat() \
                or not isinstance(home, dict) or not isinstance(away, dict) or g.get("status") == "C":
            continue
        timed = not info.get("tbd") and not info.get("all_day") and info.get("datetime_utc")
        names = f"{home.get('name') or ''} {away.get('name') or ''}"
        han = (g.get("location") or {}).get("han")
        out.append({"home": home.get("name") or "", "away": away.get("name") or "", "division": (g.get("division") or {}).get("name"),
                    "home_site": site_of(home.get("website")), "away_site": site_of(away.get("website")),
                    "home_id": home.get("school_global_id"), "away_id": away.get("school_global_id"),
                    "neutral": han == "N", "listing_home": han != "A",
                    "exhibition": bool(re.search(r"exhib|scrimmage", g.get("game_promotion_name") or "", re.I)
                                       or re.search(r"\(ex|exhib|scrimmage", names, re.I)),
                    "tip": info["datetime_utc"] if timed else None, "livestats": (g.get("media") or {}).get("livestats")})
    return out


def espn_games(day):
    """Regular-season Division I games on `day` from ESPN's scoreboard. A team outside Division I has no conference
    and isActive false. ESPN lists no exhibitions."""
    out = []
    for e in get(f"{ESPN}/scoreboard?dates={day:%Y%m%d}&groups=50&limit=500", as_json=True).get("events") or []:
        c = e["competitions"][0]
        tip = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
        if tip.astimezone(EASTERN).date() != day:
            continue
        sides = {x["homeAway"]: {"name": x["team"].get("location") or "", "d1": bool(x["team"].get("isActive"))} for x in c["competitors"]}
        if "home" in sides and "away" in sides:
            out.append({"id": e["id"], "home": sides["home"], "away": sides["away"], "neutral": bool(c.get("neutralSite")),
                        "tip": None if (c.get("timeValid") is False) else tip.isoformat().replace("+00:00", "Z")})
    return out


def espn_feed(event_id):
    """The game's light ESPN feed (about 14 KB) and its summary with player box scores (about 500 KB). Both allow
    reads from any site."""
    return {"type": "espn", "url": f"{ESPN}/scoreboard/{event_id}", "full": f"{ESPN}/summary?event={event_id}"}


def name_keys(name):
    """Spellings of a team name for matching ESPN's: 'Fitchburg St.' -> {'fitchburgst', 'fitchburgstate'}."""
    base = re.sub(r"[^a-z()]", "", name.lower().replace("&", "and"))
    return {base, re.sub(r"st$", "state", base) if re.search(r"\bSt\.?$", name) else base, re.sub(r"[()]", "", base)}


def team_sites(schools):
    """{site: team} for D3 schools whose schedule page is on their own site (not a conference site several share)."""
    by_site = {}
    for team, s in schools.items():
        if not s.get("extra") and s.get("schedule"):
            by_site.setdefault(site_of(s["schedule"]), []).append(team)
    return {site: teams[0] for site, teams in by_site.items() if len(teams) == 1}


_aliases = None


def aliases(team):
    """The names sources use for `team`, the canonical name first: data/team_names.csv lists "College of NJ" and
    "The College of New Jersey" for TCNJ."""
    global _aliases
    if _aliases is None:
        _aliases = team_names()
    return [team, *(n for n in _aliases.get(team, []) if n != team)]


def d3_keys(schools, as_written=False):
    """{name key: team} for D3 schools, from each school's name and its aliases. It keeps only keys that fit one school.
    On 2026-11-14, Mary Washington's page listed "The College of New Jersey", which "TCNJ" alone never matched. So
    the Stat Lab's projected Mary Washington at DeSales pairing stayed on the page. An alias keeps its "University"
    or "College": cut, "Colorado College" would claim a page's "Colorado". With as_written True, an alias also keeps
    its qualifier: "Johnson & Wales (RI)" gives no key for "Johnson & Wales".
    """
    keys = {}
    for team, s in schools.items():
        if not s.get("extra"):
            for name in aliases(team):
                for k in name_keys(name) | (name_keys(plain_name(name)) if name != team and not as_written else set()):
                    keys.setdefault(k, set()).add(team)
    return {k: next(iter(v)) for k, v in keys.items() if len(v) == 1}


def hub_teams(h, sites, keys, others=frozenset(), by_name=True):
    """(home, away) as D3 team names, None for a team outside Division III. The hub's team sites do not always match ours
    (SUNY Geneseo: knights.geneseo.edu, schedule on geneseoknights.com). So the listing team's live stats link and
    then the name are fallbacks. Names repeat across divisions (Pacific). So a site in `others` (Division I and II
    members) rules out a name match. With by_name False, only sites count.
    """
    def which(name, *hosts):
        found = next((sites[s] for s in hosts if s in sites), None)
        if found or others & set(hosts) or not by_name:
            return found
        return next((keys[k] for k in name_keys(hub_name(name)) if k in keys), None)
    stats = site_of(h["livestats"])
    return (which(h["home"], h["home_site"], *([stats] if h.get("listing_home", True) else [])),
            which(h["away"], h["away_site"], *([] if h.get("listing_home", True) else [stats])))


def hub_name(raw):
    """Return a hub team name for matching. The function drops an "(exhibition)" note and "University" or "College". A state
    qualifier stays, so "Bethel University (Ind.)" stays apart from Bethel in Minnesota."""
    name = re.sub(r"\((?:exhibition|exh?\.?)\)", "", raw or "", flags=re.I)
    return " ".join(re.sub(r"\b(?:University|College)\b", "", name).split())


def upper_sites(members):
    return frozenset(s for s, m in members["site"].items() if m["division"] in (1, 2))


def find_hub(g, hub, schools, others=frozenset()):
    """Return the hub's listing of game g. One D3 team must match. The other team's names must share a word,
    so a namesake listing (Thomas University for Thomas in Maine) does not count. NAIA listings are
    skipped.
    """
    sites, keys = team_sites(schools), d3_keys(schools)
    for h in hub:
        if h["division"] not in ("DI", "DII", "DIII"):
            continue
        home, away = hub_teams(h, sites, keys, others)
        for mine, theirs, other_mine, other_theirs in ((home, g["home"], g["away"], h["away"]), (away, g["away"], g["home"], h["home"])):
            if mine and mine == theirs and name_tokens(other_mine) & name_tokens(hub_name(other_theirs)):
                return h
    return None


def find_espn(g, espn, keys):
    """ESPN's listing of game g. The D3 team's name must match ESPN's non-D1 team. The other names must share a word.
    """
    for e in espn:
        for mine, theirs, other_mine, other_theirs in ((g["home"], e["home"], g["away"], e["away"]), (g["away"], e["away"], g["home"], e["home"])):
            if not theirs["d1"] and any(keys.get(k) == mine for k in name_keys(theirs["name"])) \
                    and name_tokens(other_mine) & name_tokens(other_theirs["name"]):
                return e
    return None


def espn_confirmed(g, day, schools, pages):
    host = g["away"] if g["home"] == g["d3"] else g["home"]
    site = site_of(schools[g["d3"]].get("schedule"))
    return any(r["day"] == day and site_of(r.get("opponent_url")) == site for r in pages.get(host, []))


def listed_games(day, hub, espn, schools, members, ranks, taken, blocked):
    """Games against Division I and II teams that no D3 schedule page gave. D3 pages often omit an exhibition at a
    Division I school (Spalding at Bellarmine). So games come from the hub, with the D3 team found by its site
    only. They come from ESPN only for a team in `blocked`, whose page could not be read. Those games get the source
    "espn", and collect() checks them against the host's page.

    `taken` is the set of D3 teams that already have a game that day. Like other_games(), it returns the games and host
    entries for opponents outside schools.csv.
    """
    sites, keys, games, hosts = team_sites(schools), d3_keys(schools), [], {}
    # A team plays once a day. A school's listing can name the wrong opponent record. Indiana listed "Marian"
    # with Marian of Wisconsin's site, while Marian of Indiana listed the game too. So a team that the hub puts
    # against two different schools that day adds nothing. NAIA listings count here.
    faced = {}
    for h in hub:
        if h.get("home_id") and h.get("away_id"):
            faced.setdefault(h["home_id"], set()).add(h["away_id"])
            faced.setdefault(h["away_id"], set()).add(h["home_id"])

    def add(team, opp, team_home, neutral, label, division, tip, site, **mark):
        home, away = (team, opp) if team_home else (opp, team)
        games.append({"date": day.isoformat(), "home": home, "away": away, "neutral": neutral, "label": label,
                      "division": division, "d3": team, "home_rank": ranks.get(home), "away_rank": ranks.get(away),
                      "pregame_wp": 0.5, "pregame_margin": 0.0, "tip": tip, **mark})
        taken.add(team)
        if site and opp not in schools:
            hosts[opp] = {"team": opp, "type": "Sidearm", "schedule": f"https://{site}/sports/womens-basketball/schedule",
                          "tz": schools[team]["tz"], "extra": True}

    for h in hub:
        # Return the listing school's division. An NAIA school's listing of a game is about NAIA
        # teams.
        if h["division"] not in ("DI", "DII", "DIII"):
            continue
        home_team, away_team = hub_teams(h, sites, keys, by_name=False)
        team = home_team or away_team
        if bool(home_team) == bool(away_team) or team in taken \
                or any(len(faced.get(h.get(k), ())) > 1 for k in ("home_id", "away_id")):
            continue
        raw = h["away"] if home_team else h["home"]
        member = members["site"].get(h["away_site"] if home_team else h["home_site"])
        if not member and hub_name(raw) == hub_name(re.sub(r"\([^)]*\)", "", raw)):
            # By name only when no state qualifier says it is another school ("Holy Cross College (Ind.)").
            hits = members["name"].get(name_key(raw), [])
            member = hits[0] if len(hits) == 1 else None
        if member and member["division"] in (1, 2):
            add(team, opponent_name(raw), bool(home_team), h["neutral"], "Exhibition" if h.get("exhibition") else None,
                member["division"], h["tip"], member["site"])
    for e in espn:
        for mine, other, team_home in ((e["home"], e["away"], True), (e["away"], e["home"], False)):
            team = next((keys[k] for k in name_keys(mine["name"]) if k in keys), None)
            if team and team in blocked and team not in taken and not mine["d1"] and other["d1"]:
                hits = members["name"].get(name_key(other["name"]), [])
                if len(hits) == 1:
                    add(team, other["name"], team_home, e["neutral"], None, 1, e["tip"], hits[0]["site"], source="espn")
    return games, hosts


# ---------------------------------------------------------------- finals and newcomers

def game_score(s):
    """Hollinger game score from a box line."""
    return (s["pts"] + 0.4 * s["fgm"] - 0.7 * s["fga"] - 0.4 * (s["fta"] - s["ftm"]) + 0.7 * s["oreb"] + 0.3 * s["dreb"]
            + s["stl"] + 0.7 * s["ast"] + 0.7 * s["blk"] - 0.4 * s["pf"] - s["to"])


TOP_N = 15  # the page shows the 15 best game scores of the night. One team can supply all 15


def line_name(line):
    """Return 'First Last' for one player's name. Feeds give first and last, 'LAST,FIRST', or 'Last, First'.

    An all-caps word becomes capitalized: 'SMITH' becomes 'Smith'.
    """
    if line.get("first") and line.get("last"):
        name = f'{line["first"]} {line["last"]}'
    else:
        name = re.sub(r"^\s*(.+?),\s*(.+)$", r"\2 \1", line.get("abbr") or "")
    return " ".join(w[0] + w[1:].lower() if len(w) > 1 and w.isupper() else w for w in name.split())


def played(s):
    """True when the box line shows the player on the floor. Some crews leave minutes blank."""
    return (s.get("min") or 0) > 0 or any((s.get(k) or 0) > 0 for k in ("pts", "reb", "ast", "stl", "blk", "fga", "fta", "to", "pf"))


def made_attempted(v):
    m = re.match(r"\s*(\d+)\s*-\s*(\d+)", str(v or ""))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def num(v):
    try:
        return int(float(str(v).strip() or 0))
    except ValueError:
        return 0


def sidearm_lines(full):
    """{'H'|'V': [{'first','last','abbr', stats...}]} from a ?detail=full Sidearm feed."""
    out = {}
    for side, key in (("H", "HomeTeam"), ("V", "VisitingTeam")):
        # A feed read before its game starts can have no stats block yet.
        team = (full.get("Stats") or {}).get(key) or {}
        people = {p.get("PersonId"): p for p in team.get("Players") or [] if p.get("PersonId")}
        by_uni = {p.get("UniformNumber"): p for p in team.get("Players") or []}
        lines = []
        for v in ((team.get("PlayerGroups") or {}).get("Players") or {}).get("Values") or []:
            person = people.get(v.get("PersonId")) or by_uni.get(v.get("Uni")) or {}
            fgm, fga = made_attempted(v.get("Fgam"))
            ftm, fta = made_attempted(v.get("Ftma"))
            lines.append({"first": person.get("FirstName", ""), "last": person.get("LastName", ""), "abbr": v.get("Name", ""),
                          "min": num(v.get("Minutes")), "pts": num(v.get("Points")), "fgm": fgm, "fga": fga, "ftm": ftm, "fta": fta,
                          "oreb": num(v.get("OffensiveRebounds")), "dreb": num(v.get("DefensiveRebounds")), "reb": num(v.get("TotalRebounds")),
                          "ast": num(v.get("Assists")), "to": num(v.get("Turnovers")), "stl": num(v.get("Steals")),
                          "blk": num(v.get("Blocks")), "pf": num(v.get("PersonalFouls"))})
        out[side] = lines
    return out


def presto_lines(root):
    """{'H'|'V': [...]} from StatCrew XML: <team vh><player name checkname><stats .../></player></team>."""
    out = {}
    for team in root.iter("team"):
        lines = []
        for p in team.iter("player"):
            s = p.find("stats")
            if s is None or p.get("code") == "TM":
                continue
            a = s.attrib
            name = p.get("name") or p.get("checkname") or ""
            last, _, first = name.partition(",") if "," in name else (name.split(" ")[-1], "", " ".join(name.split(" ")[:-1]))
            lines.append({"first": first.strip(), "last": last.strip(), "abbr": name, "min": num(a.get("min")),
                          "pts": num(a.get("tp")), "fgm": num(a.get("fgm")), "fga": num(a.get("fga")), "ftm": num(a.get("ftm")),
                          "fta": num(a.get("fta")), "oreb": num(a.get("oreb")), "dreb": num(a.get("dreb")), "reb": num(a.get("treb")),
                          "ast": num(a.get("ast")), "to": num(a.get("to")), "stl": num(a.get("stl")), "blk": num(a.get("blk")),
                          "pf": num(a.get("pf"))})
        out[team.get("vh")] = lines
    return out


BOX_COLUMNS = {"MIN": "min", "PTS": "pts", "REB": "reb", "A": "ast", "AST": "ast", "TO": "to", "STL": "stl", "BLK": "blk", "PF": "pf"}


HOPE = "Hope"
HOPE_SCHEDULES = {
    "2025-26": "https://athletics.hope.edu/sports/womens-basketball/schedule/2025-26",
    "2026-27": "https://athletics.hope.edu/sports/womens-basketball/schedule/2026-27",
}
TOTAL_KEYS = ("fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "to", "stl", "pts")


def box_totals(page):
    """The Totals row of each team on a Sidearm box score page, keyed 'V' and 'H' like sidearm_box, each with the
    team's name. The Totals row includes team rebounds and team turnovers. None when the page lacks the rows."""
    box = sidearm_box(page)
    if not box:
        return None
    soup = BeautifulSoup(page, "html.parser")
    tables = [t for t in soup.select("table.overall-stats") if t.select_one("thead") and "Player" in t.select_one("thead").get_text()][:2]
    out = {"date": box["date"]}
    for side, table in zip(("V", "H"), tables):
        heads = [c.get_text(" ", strip=True) for c in table.select("thead tr")[-1].find_all(["th", "td"])]
        foot = next((r for r in table.select("tfoot tr") if "Totals" in r.get_text()), None)
        if foot is None:
            return None
        v = {h: c.get_text(strip=True) for h, c in zip(heads, foot.find_all(["th", "td"]))}
        fgm, fga = made_attempted(v.get("FG", ""))
        fg3m, fg3a = made_attempted(v.get("3PT", ""))
        ftm, fta = made_attempted(v.get("FT", ""))
        orb, drb = made_attempted(v.get("ORB-DRB", ""))
        out[side] = {"name": box["sides"][side]["name"], "fgm": fgm, "fga": fga, "fg3m": fg3m, "fg3a": fg3a, "ftm": ftm,
                     "fta": fta, "orb": orb, "drb": drb, "to": num(v.get("TO", "")), "stl": num(v.get("STL", "")),
                     "pts": num(v.get("PTS", ""))}
    return out


def hope_games(cache_path=None):
    """Hope's box score totals for 2025-26 and 2026-27, from athletics.hope.edu, as
    [{'season', 'date' (ISO), 'url', 'hope': totals, 'opp': totals}]. Exhibitions stay out. Each box score is read once
    and kept in data/hope_boxes.json."""
    cache_path = cache_path or DATA / "hope_boxes.json"
    cache = read_json(cache_path, {})
    games = []
    for season, url in HOPE_SCHEDULES.items():
        for r in sidearm_rows(url, "America/New_York"):
            link = (r.get("links") or {}).get("boxscore")
            if not link or r.get("exhibition"):
                continue
            if link not in cache:
                try:
                    totals = box_totals(get(link))
                except FETCH_ERRORS:
                    continue
                if not totals:
                    continue
                cache[link] = totals
            t = cache[link]
            side = next((k for k in ("H", "V") if t[k]["name"] == HOPE), None)
            if side is None or not t.get("date"):
                continue
            m, d, y = (int(x) for x in t["date"].split("/"))
            games.append({"season": season, "date": date(y, m, d).isoformat(), "url": link,
                          "hope": t[side], "opp": t["V" if side == "H" else "H"]})
    cache_path.write_text(json.dumps(cache, indent=1))
    return games


def sum_totals(rows):
    return {k: sum(r[k] for r in rows) for k in TOTAL_KEYS}


def hope_section(day, games):
    """Return the Hope comparison for a slate game on `day`.

    It returns summed totals for 2025-26, for 2026-27 before `day`, and for both. It also returns this game's totals once
    its box score is posted."""
    groups = {
        "2025-26": [g for g in games if g["season"] == "2025-26"],
        "2026-27": [g for g in games if g["season"] == "2026-27" and g["date"] < day.isoformat()],
    }
    groups["both"] = groups["2025-26"] + groups["2026-27"]
    base = {k: {"n": len(v), "hope": sum_totals([g["hope"] for g in v]), "opp": sum_totals([g["opp"] for g in v])}
            for k, v in groups.items() if v}
    today = next((g for g in games if g["date"] == day.isoformat()), None)
    return {"base": base, "game": {"hope": today["hope"], "opp": today["opp"]} if today else None}


def sidearm_box(page):
    """A Sidearm box score page as {'date': 'M/D/YYYY', 'sides': {...}, 'score': {...}, 'lines': {...}}, keyed 'V' and
    'H' like a feed. None when the page lacks two player tables. The page lists the visiting team first.
    """
    soup = BeautifulSoup(page, "html.parser")
    tables = [t for t in soup.select("table.overall-stats") if t.select_one("thead") and "Player" in t.select_one("thead").get_text()]
    board = soup.select_one("table.sidearm-table")
    teams = [tr for tr in (board.select("tr")[1:] if board else []) if tr.find_all("td")]
    # Some pages add a box score per period after the full game's two tables.
    if len(tables) < 2 or len(teams) != 2:
        return None
    tables = tables[:2]
    board_heads = [c.get_text(" ", strip=True) for c in board.select("tr")[0].find_all(["th", "td"])]
    total = next((i for i, h in enumerate(board_heads) if h.startswith("Total")), None)
    if total is None:
        return None
    sides, score, lines = {}, {}, {}
    for side, tr, table in zip(("V", "H"), teams, tables):
        cells = tr.find_all(["th", "td"])
        label = re.sub(r"^\s*Winner\s+", "", cells[0].get_text(" ", strip=True))
        code, _, name = label.partition(" ")
        sides[side] = {"name": name or code, "id": code}
        score[side] = num(cells[total].get_text(strip=True)) if total < len(cells) else 0
        heads = [c.get_text(" ", strip=True) for c in table.select("thead tr")[-1].find_all(["th", "td"])]
        out = []
        for row in table.select("tbody tr"):
            v = dict(zip(heads, row.find_all(["th", "td"])))
            who = v.get("Player")
            if who is None:
                continue
            for jersey in who.select(".mobile-jersey-number"):
                jersey.decompose()
            abbr = repair(re.sub(r"\s*,\s*", ", ", who.get_text(" ", strip=True)))
            if not abbr or abbr.upper() == "TEAM":
                continue
            last, _, first = abbr.partition(", ")
            stat = {key: num(v[col].get_text(strip=True)) for col, key in BOX_COLUMNS.items() if col in v}
            fgm, fga = made_attempted(v["FG"].get_text(strip=True) if "FG" in v else "")
            ftm, fta = made_attempted(v["FT"].get_text(strip=True) if "FT" in v else "")
            oreb, dreb = made_attempted(v["ORB-DRB"].get_text(strip=True) if "ORB-DRB" in v else "")
            out.append({"first": first.strip(), "last": last.strip(), "abbr": abbr, "fgm": fgm, "fga": fga, "ftm": ftm,
                        "fta": fta, "oreb": oreb, "dreb": dreb, **{k: 0 for k in BOX_COLUMNS.values()}, **stat})
        lines[side] = out
    when = re.search(r"\bon (\d{1,2}/\d{1,2}/\d{4})", soup.title.get_text() if soup.title else "")
    return {"date": when.group(1) if when else None, "sides": sides, "score": score, "lines": lines}


PRESTO_COLUMNS = {"MIN": "min", "PTS": "pts", "OREB": "oreb", "DREB": "dreb", "REB": "reb", "AST": "ast", "STL": "stl",
                  "BLK": "blk", "TO": "to", "PF": "pf"}
PRESTO_SKIP = {"team", "totals", "starters", "reserves", "bench"}


def presto_box(page):
    """A Presto box score page as {'status', 'complete', 'sides', 'score', 'lines'}, keyed 'V' and 'H' like a feed. The
    `boxscores/<date>_<id>.xml` link serves HTML. None when the page lacks the linescore or two player tables. The
    page updates during the game, so it also gives a live score. Its date line can run a day ahead (UTC), so the
    date comes from the link.
    """
    soup = BeautifulSoup(page, "html.parser")
    board = soup.select_one(".linescore table") or soup.select_one("table.table")
    teams = [tr for tr in board.select("tr") if tr.find("td")] if board else []
    tables = [t for t in soup.select("table") if t.select("thead tr")
              and {"Player", "MIN"} <= {c.get_text(" ", strip=True) for c in t.select("thead tr")[-1].find_all(["th", "td"])}]
    if len(teams) != 2 or len(tables) < 2:
        return None
    status = board.select_one("tr th").get_text(" ", strip=True)
    sides, score, lines = {}, {}, {}
    for side, tr, table in zip(("V", "H"), teams, tables[:2]):
        sides[side] = {"name": tr.find("th").get_text(" ", strip=True)}
        total = tr.select_one("td.total") or tr.find_all("td")[-1]
        score[side] = num(total.get_text(strip=True))
        heads = [c.get_text(" ", strip=True) for c in table.select("thead tr")[-1].find_all(["th", "td"])]
        out = []
        for row in table.select("tbody tr"):
            cells = row.find_all(["th", "td"])
            if len(cells) < len(heads):
                continue
            v = dict(zip(heads, (c.get_text(" ", strip=True) for c in cells)))
            # Most templates mark the name (.player-name). Others write "F 5 Marissa Nudd" or "25 - Long,Caroline - F".
            marked = cells[heads.index("Player")].select_one(".player-name") if "Player" in heads else None
            name = marked.get_text(" ", strip=True) if marked else v.get("Player", "").strip()
            name = re.sub(r"^(?:[A-Z]{1,2}(?:/[A-Z]{1,2})?\s+)?(?:\d+\s*-?|-)\s+", "", name)
            name = re.sub(r"\s+-\s+[A-Z]{1,2}(?:/[A-Z]{1,2})?$", "", name).strip()
            if not name or name.lower() in PRESTO_SKIP:
                continue
            if "," in name:
                last, _, first = (s.strip() for s in name.partition(","))
            else:
                first, _, last = name.partition(" ")
            fgm, fga = made_attempted(v.get("FGM-A"))
            ftm, fta = made_attempted(v.get("FTM-A"))
            out.append({"first": first, "last": last, "abbr": name, "fgm": fgm, "fga": fga, "ftm": ftm, "fta": fta,
                        **{key: num(v.get(col)) for col, key in PRESTO_COLUMNS.items()}})
        lines[side] = out
    return {"status": status, "complete": status.lower().startswith("final"), "sides": sides, "score": score, "lines": lines}


PERIODS = {"1st": "Q1", "2nd": "Q2", "3rd": "Q3", "4th": "Q4"}


def presto_live_box(page):
    """The score on Presto's live view ("PrimeTime") as Chrome shows it (Fitchburg St. at Curry, 2026-12-11). The box
    score link serves that view while a game is on. Script fills its scoreboard, so only a page Chrome rendered has
    the score. A fetched copy goes through pt3_source() instead. The status takes the box score's form ("05:30 Q2").

    The box has no player lines and is never complete. The final comes from the live update JSON or the box score
    layout. None when the rendered view shows no scoreboard with two scores."""
    soup = BeautifulSoup(page, "html.parser")
    board = soup.select_one(".pt-match-scoreboard")
    names = [soup.select_one(f".{side}-team-name") for side in ("visitor", "home")]
    scores = [board.select_one(f".{side}-team-score") for side in ("visitor", "home")] if board else []
    if not board or not all(names) or not all(scores) \
            or not all(re.fullmatch(r"\d+", t.get_text(strip=True)) for t in scores):
        return None
    clock = board.select_one(".scoreboard-time")
    period = board.select_one(".scoreboard-period")
    clock = clock.get_text(strip=True) if clock else ""
    period = period.get_text(" ", strip=True) if period else ""
    if re.fullmatch(r"\d{1,2}:\d{2}", clock):
        clock = clock.zfill(5)
    status = " ".join(x for x in (clock, PERIODS.get(period, period)) if x)
    return {"status": status, "complete": False,
            "sides": {k: {"name": n.get_text(" ", strip=True)} for k, n in zip("VH", names)},
            "score": {k: num(t.get_text(strip=True)) for k, t in zip("VH", scores)}, "lines": {"V": [], "H": []}}


def presto_box_date(url):
    """'.../boxscores/20261106_h03q.xml' -> date(2026, 11, 6), or None."""
    m = re.search(r"/boxscores/(\d{4})(\d{2})(\d{2})_", url or "")
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def espn_lines(summary):
    """{'H'|'V': [...]} from an ESPN summary. Each team's statistics list names its columns (`MIN`, `PTS`, `FG` as
    "made-attempted", and so on). The header says which team is home."""
    side = {c["team"]["id"]: "H" if c["homeAway"] == "home" else "V" for c in summary["header"]["competitions"][0]["competitors"]}
    out = {}
    for team in (summary.get("boxscore") or {}).get("players") or []:
        block = (team.get("statistics") or [{}])[0]
        names = block.get("names") or block.get("labels") or []
        lines = []
        for a in block.get("athletes") or []:
            v = dict(zip(names, a.get("stats") or []))
            if not v:
                continue  # did not play
            full = a["athlete"].get("displayName") or ""
            first, _, last = full.partition(" ")
            fgm, fga = made_attempted(v.get("FG"))
            ftm, fta = made_attempted(v.get("FT"))
            lines.append({"first": first, "last": last, "abbr": a["athlete"].get("shortName") or full, "min": num(v.get("MIN")),
                          "pts": num(v.get("PTS")), "fgm": fgm, "fga": fga, "ftm": ftm, "fta": fta, "oreb": num(v.get("OREB")),
                          "dreb": num(v.get("DREB")), "reb": num(v.get("REB")), "ast": num(v.get("AST")), "to": num(v.get("TO")),
                          "stl": num(v.get("STL")), "blk": num(v.get("BLK")), "pf": num(v.get("PF"))})
        out[side.get(team["team"]["id"], "V")] = lines
    return out


def norm(name):
    return player_norm(name)


def match_newcomer(line, roster):
    """The roster player a box line belongs to, or None (player_names.match_player: the roster name is canonical)."""
    return match_player(line, roster)


def newcomer_of(line, newcomers, roster):
    """Return the newcomer for a box line, or None. The line is matched against the whole roster first. So a
    teammate who is not a newcomer still counts as a candidate.

    Maine Farmington's box score for Springfield, 2026-11-14, named "Pingree, Jaydn", who scored 34 points. Her
    sister Jazmine is the only Pingree on the newcomer list. Against that list alone, the initial-and-last-name
    step gave the line to Jazmine. With no roster published, only the newcomer list is used.
    """
    if roster:
        who = match_player(line, roster)
        if who:
            hit = [n for n in newcomers if norm(n["name"]) == norm(who["name"])]
            return hit[0] if hit else None
    return match_player(line, newcomers)


def line_class(line, roster):
    """The class year of the roster player a box line belongs to, or '' when no one fits."""
    who = match_newcomer(line, roster)
    return (who or {}).get("class") or ""


def roster_player(line, roster):
    """(name, class) for a box line: the roster player's when one fits, else the feed's spelling with no class."""
    who = match_newcomer(line, roster)
    return (who["name"], who.get("class") or "") if who else (line_name(line), "")


def feed_date_matches(feed_date, day):
    return feed_date == f"{day.month}/{day.day}/{day.year}"


def sidearm_date_matches(feed_date, day):
    """True when a Sidearm feed's date is `day`, or has the right month and day with a wrong year. The CMS crew set
    11/27/1926 for SUNY Canton vs Pomona-Pitzer (2026-11-27). The callers also check the teams. LIVE_JS checks
    them in the browser too."""
    if feed_date_matches(feed_date, day):
        return True
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/\d{4}", feed_date or "")
    return bool(m) and (int(m.group(1)), int(m.group(2))) == (day.month, day.day)


def read_final(game):
    """Read a game's feed once. Returns {'home','away','newcomers':[...]} when the feed reports it complete."""
    feed, watch = game.get("feed"), False
    if not feed:
        return None
    day = date.fromisoformat(game["date"])
    if feed["type"] == "espn":
        summary = get(feed["full"], as_json=True)
        comp = summary["header"]["competitions"][0]
        if not comp["status"]["type"].get("completed"):
            return None
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        home_score, away_score = num(sides["home"].get("score")), num(sides["away"].get("score"))
        feed_sides = {k: {"name": sides[h]["team"].get("location"), "id": sides[h]["team"].get("abbreviation")}
                      for k, h in (("H", "home"), ("V", "away"))}
        lines = espn_lines(summary)
    elif feed["type"] == "sidearm":
        game.pop("feed_404", None)
        try:
            full = get(feed["url"] + "?detail=full", as_json=True)
        except urllib.error.HTTPError as exc:
            # A folder answers 404 until its crew starts a game there. The slate can name a school's own wbball folder
            # with no link on either schedule page, and the crew can run the game in another folder. Spalding's wbball
            # still answered 404 at 6:46 PM for Piedmont at Spalding, tipoff 5:00 PM (2026-12-15).
            if exc.code != 404:
                raise
            full = None
            game["feed_404"] = True
        g = full["Game"] if full else {}
        if not full or not sidearm_date_matches(g.get("Date"), day) or not feed_is_game(game, sidearm_sides(g), sidearm_lines(full)):
            # The feed shows another game, or none. A tournament host runs the other game on another court's feed.
            sibling, full = find_sibling(game, day)
            if not sibling:
                return None
            adopt_feed(game, sibling)
            game.pop("feed_404", None)
            g = full["Game"]
        if not sidearm_over(game, g):
            note_half(game, g)
            return None
        watch = watch_clock_final(game, g)
        home_score, away_score = num(g["HomeTeam"]["Score"]), num(g["VisitingTeam"]["Score"])
        feed_sides, lines = sidearm_sides(g), sidearm_lines(full)
        if game.get("id"):
            FEED_PLAYS[game["id"]] = feed_plays(full)
    else:
        root = ET.fromstring(get(feed["url"]))
        venue, status = root.find(".//venue"), root.find(".//status")
        if venue is None or status is None or status.get("complete") != "Y" or not feed_date_matches(venue.get("date"), day):
            return None
        scores = {t.get("vh"): num((t.find("linescore").attrib if t.find("linescore") is not None else {}).get("score")) for t in root.iter("team")}
        home_score, away_score = scores.get("H", 0), scores.get("V", 0)
        feed_sides = {"H": {"name": venue.get("homename")}, "V": {"name": venue.get("visname")}}
        for t in root.iter("team"):
            if t.get("vh") in feed_sides:
                feed_sides[t.get("vh")] = {"name": t.get("name") or feed_sides[t.get("vh")]["name"], "id": t.get("id")}
        lines = presto_lines(root)
        if not feed_is_game(game, feed_sides, lines):
            return None
    result = box_result(game, home_score, away_score, feed_sides, lines)
    result["watch"] = watch
    return result


# ---------------------------------------------------------------- slates

def named_first(rows):
    """The schedule rows in their order: a time label with a known zone first, then one with no zone, and last one
    whose zone the site does not know, because its hour may be in any zone."""
    return sorted(rows, key=lambda r: {True: 0, False: 1, None: 2}[r["time"][3] if len(r["time"]) > 3 else False])


def at_venue(r, venue_tz):
    """The row with a time that names no zone read in the zone where the game is played. A school's page prints an
    away game's time in the host's zone: Trinity (TX)'s page listed its noon Eastern game at Maryville as
    "12:00 PM", and the site read it as Central, an hour late (2026-12-20). Concordia (WI)'s page did the same for
    a game in San Juan (2026-12-19)."""
    t = (r or {}).get("time")
    if not t or not venue_tz or (len(t) > 3 and t[3] is not False):
        return r
    return {**r, "time": (t[0], t[1], venue_tz, *t[3:])}


def kept_tip(old_tip, tip, at):
    """The tipoff to store. A tipoff that has passed stays when a page later gives a later time or none. A page
    changes after the game starts: Gettysburg's dropped its time when it posted the result, and the site took North
    Central (IL)'s "6 PM (AST)" in its place, 2 hours late (2026-12-19). An earlier time replaces it: the game
    started sooner than the site thought (Trinity (TX) at Maryville, 2026-12-20)."""
    if old_tip and tip != old_tip and datetime.fromisoformat(old_tip.replace("Z", "+00:00")) <= at:
        if not tip or tip > old_tip:
            return old_tip, False
    return tip, None


def tip_time(r, day):
    if not r or not r["time"]:
        return None, True
    hour, minute, zone = r["time"][:3]
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(zone)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z"), False


def first_tip(rows, day, neutral):
    """The tipoff from schedule rows in named_first() order. At a neutral site where no page names its zone, each
    page's time is read in its own school's zone, and the pages can disagree. UMass Boston's page listed its game
    with Concordia (WI) in San Juan at "1:30 PM", Eastern time. Concordia's page listed "2:30 PM", Puerto Rico time,
    and the site read it as Central: 3:30 PM ET. The game ended before then, and no live score showed (2026-12-20).
    The earlier tip is taken: a tab that opens early waits for the game, and one that opens late misses it."""
    if not rows:
        return None, True
    zoned = lambda r: r["time"][3] if len(r["time"]) > 3 else False  # noqa: E731
    plain = [r for r in rows if zoned(r) is False]
    if not neutral or zoned(rows[0]) is True or not plain:
        return tip_time(rows[0], day)
    return min((tip_time(r, day) for r in plain), key=lambda t: t[0])


def box_result(game, home_score, away_score, sides, lines):
    """The stored final, oriented to the schedule's home and away. It has the score, the newcomer lines, and each team's 15
    best lines.
    """
    # The feed's home side follows the stat crew, and so do its labels. Flip when the evidence says so.
    if should_flip(game, sides, lines):
        home_score, away_score = away_score, home_score
        lines = {"H": lines.get("V", []), "V": lines.get("H", [])}
    lines = {side: crew_named(game, side, lines.get(side, [])) for side in ("H", "V")}
    found = []
    classes = {"H": game.get("home_classes") or [], "V": game.get("away_classes") or []}
    for side, team, roster in (("H", game["home"], game["newcomers_home"]), ("V", game["away"], game["newcomers_away"])):
        for line in lines.get(side, []):
            who = newcomer_of(line, roster, classes[side])
            if who and played(line):
                found.append({"team": team, "name": who["name"], "reason": who["reason"], "gmsc": round(game_score(line), 1),
                              "class": who.get("class") or line_class(line, classes[side]),
                              "line": {k: line[k] for k in ("min", "pts", "reb", "ast", "stl", "blk", "fgm", "fga")}})
    # The page can filter the list by team rank, so each team keeps its own 15 best: one team can fill the list alone.
    top = []
    for side, team in (("H", game["home"]), ("V", game["away"])):
        mine = [{"team": team, "name": who[0], "reason": "", "gmsc": round(game_score(line), 1), "class": who[1],
                 "line": {k: line[k] for k in ("min", "pts", "reb", "ast", "stl", "blk", "fgm", "fga")}}
                for line in lines.get(side, []) if played(line) for who in (roster_player(line, classes[side]),)]
        top += sorted(mine, key=lambda x: -x["gmsc"])[:TOP_N]
    sat = []
    for side, team, regs in (("H", game["home"], game.get("regulars_home")), ("V", game["away"], game.get("regulars_away"))):
        sat += sat_out(team, regs or [], lines.get(side, []), classes[side])
    return {"home": home_score, "away": away_score, "newcomers": sorted(found, key=lambda x: -x["gmsc"]),
            "top": sorted(top, key=lambda x: -x["gmsc"]), "sat": sorted(sat, key=lambda x: -x["mpg"])}


def sat_out(team, regulars, lines, roster):
    """The regulars with no minutes in one team's box lines, from a 0-minute line or no line at all. A side with fewer
    than MIN_ROSTER players who played is a box score that lost the team, so it lists no one. A played line that fits
    no one may be a regular's line under another spelling. So a regular whose last name is on that line stays off the
    list.
    """
    played_lines = [line for line in lines if played(line)]
    if len(played_lines) < MIN_ROSTER:
        return []
    seen, loose = set(), set()
    for line in played_lines:
        who = (match_player(line, roster) if roster else None) or match_player(line, regulars)
        if who:
            seen.add(norm(who["name"]))
        else:
            loose.add(line_last(line))
    return [{"team": team, **r} for r in regulars
            if norm(r["name"]) not in seen and norm((r["name"].split() or [""])[-1]) not in loose]


def crew_named(game, side, lines):
    """The side's box lines without the ones a stat crew named after the other team's players. Rhodes's box score
    for Babson at Dallas, 2026-11-14, put six Rhodes names (same jersey numbers) on Babson's side. Menendez had
    23 points for Babson and 7 for Rhodes. A line is dropped when its name fits the other roster and not its own.
    Both rosters must be published.
    """
    own, other = (roster_of(game, t) for t in (("home", "away") if side == "H" else ("away", "home")))
    if not own or not other:
        return lines
    own, other = [{"name": n} for n in own], [{"name": n} for n in other]
    return [line for line in lines if match_player(line, own) or not match_player(line, other)]


PT3_HASH = re.compile(r"eventIdHashCode\s*=\s*'([^']+)'")
PT3_ENTRY = re.compile(r"gamedayServiceEntryPointUrl\s*=\s*'([^']+)'")
PT3_STATS = {"fgm": "fgm", "fga": "fga", "ftm": "ftm", "fta": "fta", "min": "min", "tp": "pts", "oreb": "oreb", "dreb": "dreb",
             "treb": "reb", "ast": "ast", "stl": "stl", "blk": "blk", "to": "to", "pf": "pf"}


def pt3_source(page, url):
    """The live update URL a new-template Presto box score page loads its numbers from, or None. The page itself
    has empty tables and a `conf` block with the event hash (SUNY Delhi, Curry, Eureka, 2026-11-08). The JSON
    is on the school's own site at /action/sports/liveupdate?e=<event>&h=<hash>.
    """
    h, e = PT3_HASH.search(page or ""), PT3_ENTRY.search(page or "")
    return absolute(e.group(1) + "h=" + urllib.parse.quote(h.group(1)), url) if h and e else None


def pt3_box(data):
    """{'status', 'complete', 'sides', 'score', 'lines'} like presto_box(), from PrimeTime3 live JSON. That JSON
    is the "Basketball LiveStats In-Arena Tool" export. It has the status, the venue rules, and
    team[].linescore, totals, player.
    """
    if isinstance(data.get("data"), str):
        data = repair_all(json.loads(data["data"]))

    def one(v):
        return num(v[0] if isinstance(v, list) else v)
    status = data.get("status") or {}
    complete = status.get("complete") == "Y"
    periods = status.get("period") or []
    period = one(periods[-1]) if periods else 0
    regulation = one((data.get("venue") or {}).get("rules", {}).get("prds")) or 4
    if complete:
        text = "Final" + (" (OT)" if period > regulation else "")
    elif period:
        text = f"{status.get('clock') or ''} " + (f"Q{period}" if period <= regulation else f"OT{period - regulation}" if period > regulation + 1 else "OT")
    else:
        text = "Pregame"
    sides, score, lines = {}, {}, {}
    for t in data.get("team") or []:
        side = "H" if t.get("vh") == "H" else "V"
        sides[side] = {"name": t.get("name")}
        score[side] = one((t.get("linescore") or {}).get("score") or 0)
        out = []
        for p in t.get("player") or []:
            name = (p.get("name") or "").strip()
            if not name or name.lower() in PRESTO_SKIP or (p.get("uni") or "").upper() == "TM":
                continue
            if "," in name:
                last, _, first = (x.strip() for x in name.partition(","))
            else:
                first, _, last = name.partition(" ")
            st = p.get("stats") or {}
            out.append({"first": first, "last": last, "abbr": name, **{key: one(st.get(col)) for col, key in PT3_STATS.items()}})
        lines[side] = out
    return {"status": text.strip(), "complete": complete, "sides": sides, "score": score, "lines": lines}


def presto_page_box(page, url):
    """Return the box from a Presto box score page. It is parsed from the HTML. For the new template, it is read from the
    live update JSON the page would load, as a second request to the same site. None for the XML or an empty
    page.
    """
    if page.lstrip().startswith("<?xml"):
        return None
    box = presto_box(page)
    if box is None:
        live = pt3_source(page, url)
        if live:
            box = pt3_box(get(live, as_json=True))
    return box


def read_presto_page(game, url):
    """A Presto box score page for this game, final or in progress, or None when it shows another day or game."""
    if presto_box_date(url) != date.fromisoformat(game["date"]):
        return None
    try:
        box = presto_page_box(get(url), url)
    except FETCH_ERRORS:
        # Presto refuses the runner the page. Or it serves the page and answers 403 for the live update JSON behind
        # it (Carnegie Mellon, Goucher, La Roche, Suffolk, 2026-11-18). The Mac's copy stands in
        box = cached_box(url)
        if box is None:
            raise
    else:
        box = box or cached_box(url)
    return box if box and feed_is_game(game, box["sides"], box["lines"]) else None


def oriented(game, box):
    """A box's (home, away) score, with the sides turned when the box has them the wrong way round."""
    home, away = box["score"]["H"], box["score"]["V"]
    return (away, home) if should_flip(game, box["sides"], box["lines"]) else (home, away)


HALF_STATUS = re.compile(r"^0?0:00\s+Q2$|^half", re.I)


def at_half(status):
    """True for a box status at halftime: '00:00 Q2' from Presto and StatBroadcast, or 'Halftime'."""
    return bool(HALF_STATUS.match((status or "").strip()))


def snapshot(game, box):
    """A score read from a box score page during the game, oriented to the card, for a game the browser cannot follow.

    At halftime it has `half_at`, when halftime began, so the card can count the 15 minutes. The Chrome reader's
    time comes first. Else the time stays from the last snapshot at halftime. Else it is this read's time, which can
    be up to a finals pass (5 minutes) late, so `half_rough` is true."""
    home, away = oriented(game, box)
    # A Chrome read keeps its own time. With the run's time, the read of a tab closed at 18:37 UTC looked new at 18:44,
    # and tools/open_game_tabs.py waited to open a new tab (Scranton vs Bethel, 2026-12-20).
    snap = {"home": home, "away": away, "status": box["status"], "at": box.get("read_at") or now().isoformat(timespec="seconds")}
    if at_half(box["status"]):
        old = game.get("snapshot") or {}
        if box.get("half_at"):
            snap["half_at"], snap["half_rough"] = box["half_at"], bool(box.get("half_rough"))
        elif old.get("half_at") and at_half(old.get("status")):
            snap["half_at"], snap["half_rough"] = old["half_at"], bool(old.get("half_rough"))
        else:
            snap["half_at"], snap["half_rough"] = snap["at"], True
    return snap


def note_half(game, g):
    """Record in `half_at` the first finals pass that reads a Sidearm feed at halftime. A card loaded during
    halftime has no read of its own from the end of the second quarter. It counts from this time, which can be up
    to a finals pass (5 minutes) late."""
    regulation = 2 if num((g.get("Rules") or {}).get("PeriodMinutes")) >= 20 else 4
    if g.get("HasStarted") and num(g.get("Period")) == regulation // 2 and g.get("ClockSeconds") == 0:
        game.setdefault("half_at", now().isoformat(timespec="seconds"))


def is_over(game, today):
    """True once a game is BOX_PAGE_AFTER past tipoff, or, with no tipoff, once its day is over."""
    if game.get("tip"):
        return datetime.fromisoformat(game["tip"].replace("Z", "+00:00")) < now() - BOX_PAGE_AFTER
    return date.fromisoformat(game["date"]) < today


def final_can_exist(game, today=None):
    """False while the game cannot be over yet. That is before FINAL_EARLIEST past a known tipoff, or, with no tipoff,
    before its day.

    A final stored earlier came from something else. It can be a result typed on a page's wrong row,
    a host's feed showing its earlier game, or a development run. A slate keeps a final from run to run, so the
    check runs on every build and finals pass. UW-Stevens Point vs St. Scholastica, 2026-11-07, showed a final from
    a 2026-10-27 build for eleven days.
    """
    if game.get("tip"):
        return datetime.fromisoformat(game["tip"].replace("Z", "+00:00")) <= now() - FINAL_EARLIEST
    return date.fromisoformat(game["date"]) <= (today or now().astimezone(EASTERN).date())


def drop_final(game):
    """Forget a stored final and what was read with it."""
    game.update(final=None, newcomer_games=[], top_lines=[], sat=[], box_read=False)


def box_link(game, pages):
    """The Box Score link and posted result from either team's schedule page, as (link, (home, away) or None).
    """
    day = date.fromisoformat(game["date"])
    exhibition = None if game.get("division") else game.get("label") == "Exhibition"
    home_row = find_row(pages.get(game["home"], []), day, game["away"], exhibition)
    away_row = find_row(pages.get(game["away"], []), day, game["home"], exhibition)
    link = next((r["links"]["boxscore"] for r in (home_row, away_row) if r and r["links"].get("boxscore")), None)
    return link or game.get("boxscore"), result_score(home_row, True) or result_score(away_row, False)


def refresh_feed(game, pages, links=None):
    """Take a live stats link a schedule page added or changed since the last full run. Schools post the link on
    game day. A tournament host moved its second game from wbball to wbball2 in the hour before tipoff (Hope,
    2026-11-07). A new link counts when the game has no feed, or when the link is on the same site as the old
    link. So another school's own stats page never replaces the host's. A link set in extra_games.json stays.
    """
    if (links or {}).get(game.get("id")):
        return False
    day = date.fromisoformat(game["date"])
    exhibition = None if game.get("division") else game.get("label") == "Exhibition"
    rows = (find_row(pages.get(game["home"], []), day, game["away"], exhibition),
            find_row(pages.get(game["away"], []), day, game["home"], exhibition))
    old = game.get("link")
    own = {own_site(game["home"]), own_site(game["away"])} - {""}
    for url in (r["links"].get("live_stats") for r in rows if r):
        if not url or url == old:
            continue
        # A host's stats page replaces a team's own page. SUNY Canton's page linked the host's page for its game
        # against Pomona-Pitzer at Claremont-Mudd-Scripps after the last full run. The card still used
        # Pomona-Pitzer's idle feed (2026-11-27).
        host_over_own = site_of(old) in own and site_of(url) not in own
        if not old or not game.get("feed") or site_of(url) == site_of(old) or host_over_own:
            feed = live_feed(url)
            if feed and feed != game.get("feed") and feed["url"] not in game.get("passed_over", []):
                game["feed"], game["link"] = feed, url
                return True
            # A short link the Mac resolved to StatBroadcast gives no feed. But the card can say so from tipoff
            # instead of "no live stats" 45 minutes later (Concordia (MN) vs Minnesota Morris, 2026-11-11).
            if not feed and not game.get("feed") and STATBROADCAST.search(url) and (not old or is_short(old)):
                game["link"] = url
                return True
        # A link the card does not take stays as an alternative. read_final tries it when the feed shows another game.
        feed = live_feed(url)
        alts = game.setdefault("alt_feeds", [])
        if feed and feed != game.get("feed") and all(a["feed"] != feed for a in alts):
            alts.append({"feed": feed, "link": url})
    return False


def own_site(team):
    """The site of a team's own schedule page: 'sagehens.com' for Pomona-Pitzer. Empty for a team not in schools.csv."""
    global _SCHOOLS
    if _SCHOOLS is None:
        _SCHOOLS = load_schools()
    return site_of((_SCHOOLS.get(team) or {}).get("schedule"))


_SCHOOLS = None


def read_box_page(game, url):
    """The final from a box score page a schedule links: Presto's StatCrew XML or a Sidearm HTML page."""
    day = date.fromisoformat(game["date"])
    if presto_box_date(url):
        box = read_presto_page(game, url)
        return box_result(game, box["score"]["H"], box["score"]["V"], box["sides"], box["lines"]) if box and box["complete"] else None
    box = sidearm_box(get(url))
    if not box or (box["date"] and not feed_date_matches(box["date"], day)):
        return None
    return box_result(game, box["score"]["H"], box["score"]["V"], box["sides"], box["lines"])



# ---------------------------------------------------------------- play-by-play for the win probability chart

PRESTO_PLAYS_BUDGET = 5  # play-by-play pages the Mac's Presto pass reads in one run
PLAY_TRIES = 4  # reads of one box score page before the finals pass stops asking it for a play-by-play


def clock_seconds(text):
    """'09:45' -> 585. None when the text is not a clock ('--' on an assist row)."""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", text or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def scoring_plays(rows):
    """[[period, clock seconds, visitor score, home score]] for each row where the score changed. `rows` has
    (period, clock text, visitor score, home score) for every play in order. A row with no clock takes the clock of
    the play before it."""
    out, last, clock = [], (0, 0), None
    for period, when, v, h in rows:
        sec = clock_seconds(when)
        clock = sec if sec is not None else clock
        if v is None or h is None or (v, h) == last or clock is None:
            continue
        last = (v, h)
        out.append([period, clock, v, h])
    return out


def regulation_of(captions):
    """2 when the period headings name halves, else 4."""
    return 2 if any(re.search(r"\bhalf\b", c, re.I) for c in captions) else 4


def sidearm_plays(soup):
    """The scoring plays on a Sidearm box score page, or None. The page has one play-by-play table per period, in
    order, with the visitor's score in the third cell and the home score in the fifth."""
    tables, seen = [], set()
    for t in soup.select("table.play-by-play"):
        caption = t.caption.get_text(" ", strip=True) if t.caption else ""
        if caption not in seen:
            seen.add(caption)
            tables.append((caption, t))
    rows = []
    for period, (_, t) in enumerate(tables, 1):
        for tr in t.select("tbody tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
            if len(cells) < 5:
                continue
            v, h = (re.match(r"\d+", cells[i]) for i in (2, 4))
            rows.append((period, cells[0], int(v.group()) if v else None, int(h.group()) if h else None))
    plays = scoring_plays(rows)
    return {"regulation": regulation_of([c for c, _ in tables]), "plays": plays} if plays else None


def presto_plays(soup):
    """The scoring plays on a Presto box score page, or None. Each period's table has a caption with id prd<N>,
    and each row has the score after the play (.v-score, .h-score)."""
    rows, captions = [], []
    for t in soup.select("table"):
        mark = t.select_one('caption [id^="prd"]')
        m = re.match(r"prd(\d+)$", mark.get("id", "")) if mark else None
        if not m:
            continue
        captions.append(mark.get_text(" ", strip=True))
        for tr in t.select("tr.row"):
            when, v, h = tr.select_one("td.time"), tr.select_one(".v-score"), tr.select_one(".h-score")
            if when and v and h and v.get_text(strip=True).isdigit() and h.get_text(strip=True).isdigit():
                rows.append((int(m.group(1)), when.get_text(strip=True), int(v.get_text(strip=True)), int(h.get_text(strip=True))))
    plays = scoring_plays(rows)
    return {"regulation": regulation_of(captions), "plays": plays} if plays else None


FEED_PLAYS = {}  # game id -> the plays of a Sidearm feed read at its final in this run, for record_plays()


def feed_plays(full):
    """{'regulation', 'plays': [[period, clock seconds, visitor score, home score]]} from a full Sidearm feed
    (?detail=full), one entry for each change of score, or None when the feed lists no scoring play."""
    g = full.get("Game") or {}
    out, last = [], (0, 0)
    for p in full.get("Plays") or []:
        score = (p or {}).get("Score")
        if not score:
            continue
        now_at = (num(score.get("VisitingTeam")), num(score.get("HomeTeam")))
        if now_at != last:
            last = now_at
            out.append([num(p.get("Period")), num(p.get("ClockSeconds")), *now_at])
    regulation = 2 if num((g.get("Rules") or {}).get("PeriodMinutes")) >= 20 else 4
    return {"regulation": regulation, "plays": out} if out else None


def page_plays(page, url):
    """{'regulation', 'plays': [[period, clock seconds, visitor score, home score]]} as a box score page has them,
    or None when the page has no play-by-play."""
    soup = BeautifulSoup(page, "html.parser")
    return presto_plays(soup) if presto_box_date(url) else sidearm_plays(soup)


def game_plays(game, found):
    """{'regulation', 'plays': [[period, clock seconds, home score, away score]]} from a page's plays, with the
    sides as the schedule has them. The last score decides the sides, because a page's play-by-play columns can be
    in the other order from its box score (Plattsburgh St. vs Allegheny, 2026-12-19). None when the last score is
    not the game's final, which means the page is another game's or the crew's play-by-play is incomplete."""
    if not found or not found.get("plays"):
        return None
    final, last = list(game["final"]), found["plays"][-1][2:]
    if last == final:
        return found
    if last == final[::-1]:
        return {"regulation": found["regulation"], "plays": [[p, c, h, v] for p, c, v, h in found["plays"]]}
    return None


def chartable(game):
    """True for a finished game the page draws a win probability chart for."""
    return bool(game.get("final") and not game.get("division") and not game.get("off")
                and game.get("modeled", True) and game["final"][0] != game["final"][1])


def record_plays(out, days, every_try=False, pages=None):
    """Save the scoring plays of each finished game on `days` into data/plays/<day>.json. The page's chart reads
    them once the host's live feed has moved on to another game.

    The plays come from the Sidearm feed read at the final in this run, else from the game's box score page. A
    page with no play-by-play is read PLAY_TRIES times, then left alone, unless `every_try` is set. A Presto page
    is requested only with `every_try`, on the Mac, because Presto refuses GitHub's runners. Without it, a Presto
    game's plays come from the Presto cache. With `pages` (schedule pages), a game with no stored box score link
    takes the link on either team's schedule page."""
    def link_of(g):
        return g.get("boxscore") or (box_link(g, pages)[0] if pages is not None else None)

    def read(g):
        fed = game_plays(g, FEED_PLAYS.get(g["id"]))
        if fed:
            return g, fed, None
        url = link_of(g)
        if not url:
            return g, None, None
        # Presto refuses the runner most pages. The Mac's pass saves a finished game's plays in the Presto cache.
        cached = game_plays(g, presto_cache().get("plays", {}).get(url))
        if cached:
            return g, cached, None
        if presto_box_date(url) and not every_try:
            return g, None, None
        try:
            return g, game_plays(g, page_plays(get(url), url)), None
        except (*FETCH_ERRORS, AttributeError, TypeError, IndexError) as exc:
            return g, None, f'{g["away"]} at {g["home"]} play-by-play: {exc!r}'

    PLAYS.mkdir(parents=True, exist_ok=True)
    saved = 0
    for d in days:
        slate = read_json(SLATES / f"{d.isoformat()}.json")
        if not slate:
            continue
        path = PLAYS / f"{d.isoformat()}.json"
        stored = read_json(path, {}) or {}
        due = [g for g in slate["games"] if chartable(g) and "plays" not in stored.get(g["id"], {})
               and (FEED_PLAYS.get(g["id"]) or g.get("boxscore") or pages is not None)
               and (every_try or FEED_PLAYS.get(g["id"]) or stored.get(g["id"], {}).get("tries", 0) < PLAY_TRIES
                    or "plays" in presto_cache().get("plays", {}).get(g.get("boxscore"), {}))]
        if not due:
            continue
        # Parallel reads get Presto's WAF challenge on every page (2026-11-08), so its pages go one at a time.
        presto = [g for g in due if presto_box_date(g.get("boxscore"))]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(read, [g for g in due if g not in presto]))
        for i, g in enumerate(presto):
            if every_try and i:
                time.sleep(PRESTO_PACE)
            results.append(read(g))
        for g, plays, error in results:
            if error:
                out["errors"].append(error)
            if plays:
                stored[g["id"]] = plays
                saved += 1
            else:
                stored[g["id"]] = {"tries": stored.get(g["id"], {}).get("tries", 0) + 1}
        path.write_text(json.dumps(stored, separators=(",", ":"), sort_keys=True) + "\n")
    return saved



OFF = re.compile(r"\b(postponed|ppd|cancel+ed)\b", re.I)


def off_status(r):
    """'Postponed' or 'Canceled' when a schedule row's result column says so (Hendrix vs Rhodes, 2026-11-07), else None."""
    m = OFF.search((r or {}).get("result") or "")
    return None if not m else "Canceled" if m.group(1).lower().startswith("c") else "Postponed"


def game_off_status(home_row, away_row):
    """Return the game's off status, read from the home and away schedule rows. When one page says Postponed and the other says Canceled,
    the game shows Postponed. For Centenary (NJ) at Franklin & Marshall on 2026-12-04, F&M's page said Canceled.
    Centenary's page and F&M's own story said postponed."""
    states = {off_status(home_row), off_status(away_row)} - {None}
    return "Postponed" if "Postponed" in states else "Canceled" if states else None


def result_score(r, page_is_home):
    """'W 70-62' or 'L, 106-26' on a schedule page -> (home, away). Pages put the winner's score first, or
    sometimes their own, so the W or L decides which score is the page team's."""
    m = re.search(r"\b([WLT])\b\s*,?\s*(\d{1,3})\s*-\s*(\d{1,3})", (r or {}).get("result") or "")
    if not m:
        return None
    a, b = int(m.group(2)), int(m.group(3))
    mine, theirs = (max(a, b), min(a, b)) if m.group(1) == "W" else (min(a, b), max(a, b)) if m.group(1) == "L" else (a, b)
    return (mine, theirs) if page_is_home else (theirs, mine)


def team_heights():
    """{team: inches} from data/team_heights.csv (tools/make_team_data.py): average player height, weighted by minutes."""
    path = DATA / "team_heights.csv"
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["team"]: float(r["inches"]) for r in csv.DictReader(f)}


def height_gap(home, away, heights, division=None):
    """{"team": taller team, "inches": gap} when the gap is HEIGHT_GAP_INCHES or more, else None.

    The slate is the one place this is decided: the page and the Stat Lab's daily
    schedule report both read the slate's height_gap.
    """
    a, b = heights.get(away), heights.get(home)
    if division or a is None or b is None or abs(a - b) < HEIGHT_GAP_INCHES:
        return None
    return {"team": away if a > b else home, "inches": round(abs(a - b), 1)}


def build_slate(day, games, schools, pages, tourn, newcomers, previous, links=None, hub=(), espn=(), others=frozenset(),
                names=None, rosters=None, hosted=None, classes=None, regulars=None):
    prev = {g["id"]: g for g in (previous or {}).get("games", [])}
    names, rosters, hosted, classes, regulars = names or {}, rosters or {}, hosted or {}, classes or {}, regulars or {}
    keys = d3_keys(schools)
    heights = team_heights()
    out = []
    for g in games:
        # Games against Division I and II teams stay off the page. extra_games.json can still list them.
        if g.get("division"):
            continue
        gid = f'{g["date"]}-{norm(g["away"])}-at-{norm(g["home"])}'
        # A Division I host and its D3 guest often disagree on whether a game is an exhibition.
        exhibition = None if g.get("division") else g.get("label") == "Exhibition"
        home_row = find_row(pages.get(g["home"], []), day, g["away"], exhibition)
        away_row = find_row(pages.get(g["away"], []), day, g["home"], exhibition)
        listed, espn_game = find_hub(g, hub, schools, others), find_espn(g, espn, keys) if g.get("division") else None
        # Tipoff order: a D3 page, then a tip set by hand in extra_games.json. Next come the hub and ESPN
        # (both UTC). Last is a Division I or II host's page, whose zone is a guess.
        venue_tz = None if g.get("neutral") else schools.get(g["home"], {}).get("tz")
        own = [at_venue(r, venue_tz) for t, r in ((g["home"], home_row), (g["away"], away_row))
               if r and r["time"] and not schools.get(t, {}).get("extra")]
        # A page that names its time zone comes first. Away from both campuses, a page can print the time where the
        # game is played with no zone. Concordia (WI)'s page listed Messiah in San Juan at "2:30 PM", Puerto Rico
        # time, and the site read it as Central: 3:30 PM ET. Messiah's page said "1:30 PM EST" (2026-12-19).
        own = named_first(own)
        hosts = [r for t, r in ((g["home"], home_row), (g["away"], away_row)) if r and r["time"] and schools.get(t, {}).get("extra")]
        tip, tbd = first_tip(own, day, g.get("neutral"))
        for later in (g.get("tip"), (listed or {}).get("tip"), (espn_game or {}).get("tip")):
            if not tip and later:
                tip, tbd = later, False
        if not tip and hosts:
            tip, tbd = tip_time(hosts[0], day)
        tip, kept = kept_tip(prev.get(gid, {}).get("tip"), tip, now())
        tbd = tbd if kept is None else kept
        # Feed order: a third school's listing of the game ("A vs. B" on the host's page) comes first. For a neutral
        # game, either page's link to a site that is neither team's own comes next. Then come the home page's live
        # stats link, and the hub's link when the home school posted the listing. After those come the home school's
        # own Sidearm feed, the away side's links, and ESPN. A school's link can point at its own idle feed
        # (Christopher Newport's did while it played at Susquehanna, 2026-11-07). So every other feed found is kept
        # as an alternative to try after tipoff.
        home_link = (home_row or {}).get("links", {}).get("live_stats")
        away_link = (away_row or {}).get("links", {}).get("live_stats")
        hub_link = (listed or {}).get("livestats")
        hub_home = (listed or {}).get("listing_home", True)
        host_link = hosted.get(frozenset((g["home"], g["away"])), {}).get("links", {}).get("live_stats")
        feed, link = live_feed(host_link), host_link
        if not feed and g["neutral"]:
            own = [house_feed(schools.get(t)) for t in (g["home"], g["away"])]
            for u in (home_link, away_link):
                if live_feed(u) and live_feed(u) not in own:
                    feed, link = live_feed(u), u
                    break
        if not feed:
            feed, link = live_feed(home_link), home_link
        if not feed and hub_link and hub_home:
            feed, link = live_feed(hub_link), link or hub_link
        # A home page that links StatBroadcast says the crew is not on Sidearm tonight. The house feed then shows an
        # older game. For Texas Lutheran at Millsaps (2026-11-20), Millsaps's feed showed its 2026-02-21 game against
        # Oglethorpe. So the house feed is kept only as an alternative.
        # A page drops its live stats link when it posts the result. The StatBroadcast link an earlier run stored
        # still says the same: Maryville's page dropped statb.us/b/686646 after Trinity (TX) at Maryville
        # (2026-12-20), and the card took Maryville's Sidearm feed, which answers 404, and its stats page.
        on_sb = STATBROADCAST.search(home_link or "") or (not home_link and STATBROADCAST.search(prev.get(gid, {}).get("link") or ""))
        if not feed and not g["neutral"] and not on_sb:
            feed = house_feed(schools.get(g["home"]))
            if feed and not link:
                # Link the host's stat page, the one the feed reads, rather than the away school's.
                link = f'{re.match(r"(https?://[^/]+)", schools[g["home"]]["schedule"]).group(1)}/sidearmstats/wbball/summary'
        if not feed and hub_link and not hub_home:
            feed, away_link = live_feed(hub_link), away_link or hub_link
        if not feed:
            feed = live_feed(away_link)
        if not feed and espn_game:
            feed = espn_feed(espn_game["id"])
            link = link or f'https://www.espn.com/womens-college-basketball/game/_/gameId/{espn_game["id"]}'
        link = (links or {}).get(gid) or link or away_link
        alternatives = []
        for u in (host_link, home_link, hub_link, away_link):
            other = live_feed(u)
            if other and other != feed and other not in [a["feed"] for a in alternatives]:
                alternatives.append({"feed": other, "link": u})
        if not g["neutral"]:
            house = house_feed(schools.get(g["home"]))
            if house and house != feed and house not in [a["feed"] for a in alternatives]:
                alternatives.append({"feed": house, "link": None})
        video = (home_row or {}).get("links", {}).get("video") or (away_row or {}).get("links", {}).get("video")
        old = prev.get(gid, {})
        off = game_off_status(home_row, away_row)
        final = list(g["final"]) if g.get("final") else None
        if not final and not off:
            score = result_score(home_row, True) or result_score(away_row, False)
            final = list(score) if score else old.get("final")
        # A box score that adds up to the saved final outranks the Stat Lab. Massey reversed five finals in the evening of
        # 2026-11-07, and a run wrote them over the right ones. correct_finals() settles a difference on the next day.
        if old.get("final") and lines_confirm({**old, "home": g["home"], "away": g["away"]}, old["final"]):
            final = old["final"]
        entry = {
            "id": gid, "date": g["date"], "tip": tip or old.get("tip"), "tbd": tbd and not old.get("tip"),
            "home": g["home"], "away": g["away"], "neutral": g["neutral"],
            "home_rank": g.get("home_rank"), "away_rank": g.get("away_rank"), "label": g.get("label"),
            "division": g.get("division"), "d3": g.get("d3"),
            "pregame_wp": g.get("pregame_wp", 0.5), "pregame_margin": g.get("pregame_margin", 0.0),
            # [home, away] points from the schedule report's model (export_scoreboard_inputs.py). The MIAA dashboard
            # shows it on its women's game cards. None for a game no model priced.
            "pregame_score": g.get("pregame_score"),
            # False for a game no model priced (one the schedule pages added): the page then calls no result an upset.
            "modeled": g.get("modeled", True) and g.get("pregame_margin") is not None, "off": off,
            "home_lev": g.get("home_lev") or 0, "away_lev": g.get("away_lev") or 0,
            # The teams for which this is a ripple game, from gameLeverages.json (export_scoreboard_inputs.py).
            "ripple": g.get("ripple") or [],
            # Percentage points of expected tournament bids the game moves for the ripple teams' conference mates.
            "ripple_swing": g.get("ripple_swing") or 0,
            "height_gap": height_gap(g["home"], g["away"], heights, g.get("division")),
            "home_tourn": round(tourn.get(g["home"], 0.0), 4), "away_tourn": round(tourn.get(g["away"], 0.0), 4),
            "feed": feed or old.get("feed"), "link": link or old.get("link"), "alt_feeds": alternatives,
            "video": video or old.get("video"),
            "final": final, "newcomer_games": old.get("newcomer_games", []),
            "boxscore": next((r["links"]["boxscore"] for r in (home_row, away_row) if r and r["links"].get("boxscore")), None) or old.get("boxscore"),
            "top_lines": old.get("top_lines", []), "sat": old.get("sat", []), "box_read": old.get("box_read", False),
            "newcomers_home": newcomers.get(g["home"], []), "newcomers_away": newcomers.get(g["away"], []),
            "regulars_home": regulars.get(g["home"], []), "regulars_away": regulars.get(g["away"], []),
            # The names the sources use for each team, and its full roster. LIVE_JS uses them to detect a feed that
            # shows another game.
            "home_names": names.get(g["home"], [g["home"]]), "away_names": names.get(g["away"], [g["away"]]),
            "home_roster": rosters.get(g["home"], []), "away_roster": rosters.get(g["away"], []),
            # Both rosters with class years. The page shows the class beside a box line.
            "home_classes": classes.get(g["home"], []), "away_classes": classes.get(g["away"], []),
        }
        if old.get("clock_end"):
            entry["clock_end"] = old["clock_end"]  # sidearm_over() needs it in the next finals pass
        if off or (entry["final"] and not final_can_exist(entry)):
            drop_final(entry)
        out.append(entry)
    return {"date": day.isoformat(), "built": now().isoformat(timespec="seconds"), "games": out}


class SchedulePages(dict):
    """Schedule rows by team, read on first use: the finals-only run reads just the pages its games need."""

    def __init__(self, schools, errors=None):
        super().__init__()
        self.schools = schools
        self.errors = errors if errors is not None else []

    def get(self, team, default=None):
        if team not in self:
            try:
                self[team] = schedule_rows(self.schools.get(team))
            except FETCH_ERRORS as exc:
                self[team] = []
                self.errors.append(f"{team} schedule: {exc}")
        return self[team] or default


NO_STATS_AFTER = timedelta(minutes=20)


def no_stats_reason(g, pages, scored):
    """Why a game in progress has no live stats, from both schedule pages and the feed, or None. The card shows it
    in place of "no live stats". It is set 20 minutes after tipoff, when a late crew has had time to start.
    A game whose link goes to StatBroadcast or a Presto box score has its own label, so it gets no reason."""
    if scored or g.get("final") or g.get("off") or not g.get("tip"):
        return None
    if now() < datetime.fromisoformat(g["tip"].replace("Z", "+00:00")) + NO_STATS_AFTER:
        return None
    if g.get("feed") and not g.get("feed_404"):
        return None
    if not g.get("feed") and (STATBROADCAST.search(g.get("link") or "") or presto_box_date(g.get("link"))):
        return None
    day = date.fromisoformat(g["date"])
    exhibition = None if g.get("division") else g.get("label") == "Exhibition"
    rows = [find_row(pages.get(t, []), day, opp, exhibition) for t, opp in ((g["home"], g["away"]), (g["away"], g["home"]))]
    if any(r and r["links"].get("live_stats") for r in rows):
        return "live stats feed not started" if g.get("feed_404") else None
    return "no live stats link on either schedule page"


def record_finals(out, today, pages, links=None):
    """For the last FINALS_DAYS_BACK days, read each game without a box score. An unfinished game first takes any
    live stats link its schedule pages added or changed since the last full run. The live feed comes first. A crew
    can reuse it for its next game, so once the game is over, the box score page a schedule links is read instead.
    A score a schedule page posts outranks a feed's. A game the browser cannot follow (no feed, but a Presto box
    score page) gets a snapshot of its score while it is on. So does a game with a StatBroadcast link, also when it has
    a feed, because a crew can start the feed late."""
    def final(g):
        try:
            return read_game(g)
        except (*FETCH_ERRORS, AttributeError, TypeError) as exc:
            # One game's odd page or feed costs that game this run, never the whole pass.
            return g, None, None, g.get("boxscore"), None, [f'{g["away"]} at {g["home"]}: {exc!r}']

    def read_game(g):
        errors, result, snap = [], None, None
        if not g.get("final"):
            try:
                refresh_feed(g, pages, links)
            except FETCH_ERRORS as exc:
                errors.append(f'{g["away"]} at {g["home"]} live stats link: {exc}')
        if g.get("feed"):
            try:
                result = read_final(g)
            except FETCH_ERRORS as exc:
                errors.append(f'{g["away"]} at {g["home"]} feed: {exc}')
        link, posted = box_link(g, pages)
        presto_link = next((u for u in (link, g.get("link")) if presto_box_date(u)), None)
        try:
            if not result and presto_link and not g.get("feed"):
                box = read_presto_page(g, presto_link)
                if box and box["complete"]:
                    result = box_result(g, box["score"]["H"], box["score"]["V"], box["sides"], box["lines"])
                elif box:
                    snap = snapshot(g, box)
            # A schedule page that posts the final score has a finished box score behind it. UW-Oshkosh vs Calvin
            # at UW-Platteville, 2026-11-21: both pages posted 67-58 by 22:28 UTC. The host's feed was already on
            # its next game. The box score waited for BOX_PAGE_AFTER (23:00). So Sammi Beyer's second game in a row
            # with no minutes reached the page an hour late.
            if not result and link and (posted or is_over(g, today)):
                result = read_box_page(g, link)
        except FETCH_ERRORS as exc:
            errors.append(f'{g["away"]} at {g["home"]} box score: {exc}')
        # Scott's Chrome can read a StatBroadcast game. Its final stays until a box score page gives the lines.
        if not result and not posted and STATBROADCAST.search(g.get("link") or ""):
            box = statbroadcast_read(g)
            if box and box["complete"]:
                posted = oriented(g, box)
            elif box:
                snap = snapshot(g, box)
        if result and posted:
            result["home"], result["away"] = posted
        g["no_stats"] = no_stats_reason(g, pages, bool(result or posted or snap))
        return g, result, posted, link, snap, errors

    for d in (today - timedelta(days=i) for i in range(FINALS_DAYS_BACK + 1)):
        path = SLATES / f"{d.isoformat()}.json"
        slate = read_json(path)
        if not slate:
            continue
        for g in slate["games"]:
            if g.get("final") and (g.get("off") or not final_can_exist(g, today)):
                drop_final(g)
            # A link set by hand in extra_games.json holds in every run. A finals run that started before a full run
            # pushed can replace that run's slate when its push wins the conflict (Scranton vs Bethel, 2026-12-20).
            if (links or {}).get(g["id"]) and g.get("link") != links[g["id"]]:
                g["link"] = links[g["id"]]
        due = [g for g in slate["games"] if not g.get("box_read") and not g.get("off")
               and not (g.get("tip") and datetime.fromisoformat(g["tip"].replace("Z", "+00:00")) > now())]
        with ThreadPoolExecutor(max_workers=12) as pool:
            for g, result, posted, link, snap, errors in pool.map(final, due):
                out["errors"].extend(errors)
                g["boxscore"] = link or g.get("boxscore")
                if snap:
                    g["snapshot"] = snap
                if posted and not result:
                    g["final"] = list(posted)
                if result:
                    g["final"] = [result["home"], result["away"]]
                    g["newcomer_games"] = result["newcomers"]
                    g["top_lines"] = result["top"]
                    g["sat"] = result["sat"]
                    g["newcomers_read"] = g["box_read"] = not result.get("watch")
                    g.pop("snapshot", None)
                    if g["box_read"]:
                        g.pop("clock_end", None)
                elif (g.get("clock_end") or {}).get("final") and watch_over(g["clock_end"]):
                    # The feed moved on after the final from the clock. The box score of that read stands.
                    g["newcomers_read"] = g["box_read"] = True
                    del g["clock_end"]
        path.write_text(json.dumps(slate, separators=(",", ":")))
    record_plays(out, [today - timedelta(days=i) for i in range(FINALS_DAYS_BACK + 1)])


def finals_only(previous):
    """The game-night run: finals and snapshots only, reading only the schedule pages those games need."""
    out = {**previous, "fetched_at": now().isoformat(timespec="seconds"), "errors": []}
    schools = load_schools()
    extra = read_json(EXTRA, {"schools": {}})
    for name, school in extra.get("schools", {}).items():
        schools.setdefault(name, {"team": name, "extra": True, **school})
    today = date.fromisoformat(TODAY) if TODAY else datetime.now(EASTERN).date()
    record_finals(out, today, SchedulePages(schools, out["errors"]), extra.get("links"))
    return out


def d3_team(g, side):
    """The name of one team of a slate's game, or None for a Division I or II team. Union of Division II has the name of a
    Division III team, so a table of Division III teams must not be read by its name."""
    return g[side] if not g.get("division") or g[side] == g["d3"] else None


def restamp_defense(defense, written):
    """Write the current defense factors into every stored slate not written this run.

    The ratings move with each daily export. The season lists read the factor each slate stores. So
    an old slate keeps a factor from the day it was last built, unless this function rewrites it. A
    slate is rewritten only when a factor changes. An empty factor list leaves every slate as it
    is.
    """
    if not defense:
        return
    for path in sorted(SLATES.glob("*.json")):
        if path.stem in written:
            continue
        slate = read_json(path)
        if not slate:
            continue
        changed = False
        for g in slate.get("games", []):
            factors = defense.get(d3_team(g, "home")), defense.get(d3_team(g, "away"))
            if (g.get("home_def"), g.get("away_def")) != factors:
                g["home_def"], g["away_def"] = factors
                changed = True
        if changed:
            path.write_text(json.dumps(slate, separators=(",", ":")))


def records_before(day, finals):
    """{team: [wins, losses]} before `day`. `finals` has a (date, home, away, score) for each game, in order."""
    wl = {}
    for played, home, away, (hs, aws) in finals:
        if played >= day:
            break
        if hs == aws:
            continue
        winner, loser = (home, away) if hs > aws else (away, home)
        wl.setdefault(winner, [0, 0])[0] += 1
        wl.setdefault(loser, [0, 0])[1] += 1
    return wl


def season_finals(games):
    return sorted((g["date"], g["home"], g["away"], g["final"]) for g in games if g.get("final"))


def lines_score(game):
    """[home, away] points of the saved player lines."""
    return [sum((x.get("line") or {}).get("pts") or 0 for x in game.get("top_lines") or [] if x.get("team") == game[side])
            for side in ("home", "away")]


def box_fault(game, result):
    """Why a box score page cannot be this game's, or None: its points do not add up, or half or more of a team's
    players are not on that team's roster."""
    for side in ("home", "away"):
        team, mine = game[side], [x for x in result["top"] if x["team"] == game[side]]
        points = sum(x["line"]["pts"] for x in mine)
        if points != result[side]:
            return f"the players of {team} have {points} points, and the page has {result[side]}"
        roster = {norm(n) for n in game.get(f"{side}_roster") or []}
        if sum(norm(x["name"]) in roster for x in mine) * 2 <= len(mine):
            return f"half or more of the players are not on the roster of {team}: {', '.join(x['name'] for x in mine)}"
    return None


def lines_confirm(game, final):
    """True when the saved player lines are of this game's teams and add up to `final`. The lines of Penn St. Berks at
    Penn St. Abington (2026-12-05) were another game's, and so was the final that they added up to."""
    box = {"home": final[0], "away": final[1], "top": game.get("top_lines") or []}
    return bool(game.get("box_read") and lines_score(game) == list(final) and not box_fault(game, box))


def take_box(game, result, url):
    """Put the final and the player lines of a box score page into a stored game."""
    game.update(final=[result["home"], result["away"]], top_lines=result["top"], newcomer_games=result["newcomers"],
                sat=result["sat"], boxscore=url, box_read=True)


def fit_plays(game, url=None):
    """Make the stored plays of a past game end at its final. Plays with the two teams reversed are turned around.
    Others are replaced from the box score page at `url`, or deleted, so the chart never shows another result."""
    path = PLAYS / f'{game["date"]}.json'
    stored = read_json(path, {}) or {}
    old = stored.get(game["id"], {})
    new = game_plays(game, old)
    if not new and url:
        try:
            new = game_plays(game, page_plays(get(url), url))
        except (*FETCH_ERRORS, AttributeError, TypeError, IndexError) as exc:
            print(f'{game["id"]} play-by-play: {exc!r}')
    if new == old or not (new or old.get("plays")):
        return
    stored[game["id"]] = new or {"tries": PLAY_TRIES}
    path.write_text(json.dumps(stored, separators=(",", ":"), sort_keys=True) + "\n")


REREADS = 10  # box score pages that correct_finals() reads in one run


def correct_finals(games, today):
    """Compare each saved final of a past day with the Stat Lab's. The box score decides which one is right.

    Either source can be wrong. Massey reversed five games of 2026-11-07 and corrected them later. Other box scores
    were read before the school finished them. So the Stat Lab's final is written only when the saved player lines add
    up to it, or when the box score page, read again, has it. Otherwise nothing changes and the run shows a warning.
    """
    finals = {(day, frozenset((home, away))): {home: hs, away: aws}
              for day, home, away, (hs, aws) in season_finals(games)}
    reads = 0
    for path in sorted(SLATES.glob("*.json")):
        if date.fromisoformat(path.stem) >= today:
            continue
        slate, changed = read_json(path), False
        for g in (slate or {}).get("games", []):
            right = finals.get((path.stem, frozenset((g["home"], g["away"]))))
            if not right or not g.get("final") or g.get("division"):
                continue
            score, old, url = [right[g["home"]], right[g["away"]]], g["final"], g.get("boxscore")
            if old == score:
                continue
            if lines_confirm(g, score):
                g["final"], url = score, None
            else:
                result = None
                if url and reads < REREADS:
                    reads += 1
                    try:
                        result = read_box_page(g, url)
                    except (*FETCH_ERRORS, AttributeError, TypeError) as exc:
                        print(f'{g["id"]} box score: {exc!r}')
                if not result or [result["home"], result["away"]] != score or box_fault(g, result):
                    print(f'::warning::{g["id"]}: the saved final is {old}, and the Stat Lab has {score}')
                    continue
                take_box(g, result, url)
            print(f'{g["id"]}: final {old} is now {score}')
            fit_plays(g, url)
            changed = True
        if changed:
            path.write_text(json.dumps(slate, separators=(",", ":")))


def write_later(days, placed, schools, pages, tourn, ranks, members, links, d3_games):
    """data/later.json: a slate for each day of `days`, for the card files only. A slate has no rosters, because no game
    of these days can have a live score. It makes no request, because `pages` already has each schedule page."""
    finals, slates = season_finals(d3_games), []
    for d in days:
        known = placed[d]
        slate = build_slate(d, known + page_games(d, schools, pages, known, ranks, members), schools, pages, tourn, {}, None, links)
        wl = records_before(d.isoformat(), finals)
        for g in slate["games"]:
            g["home_wl"], g["away_wl"] = wl.get(d3_team(g, "home")), wl.get(d3_team(g, "away"))
        slates.append(slate)
    LATER.write_text(json.dumps(slates, separators=(",", ":")))


def stamp_records(games):
    """Write each team's Division III wins and losses before the slate's date into every stored slate.

    The records come from the finals in gameLeverages.json, which lists only games between two Division
    III teams: the games NPI counts. A game gets ``home_wl`` and ``away_wl`` as [wins, losses]. The value is
    None for a team with no final before that date. A slate is rewritten only when a record changes.
    """
    finals = season_finals(games)
    for path in sorted(SLATES.glob("*.json")):
        slate = read_json(path)
        if not slate:
            continue
        wl = records_before(path.stem, finals)
        changed = False
        for g in slate.get("games", []):
            pair = wl.get(d3_team(g, "home")), wl.get(d3_team(g, "away"))
            if (g.get("home_wl"), g.get("away_wl")) != pair:
                g["home_wl"], g["away_wl"] = pair
                changed = True
        if changed:
            path.write_text(json.dumps(slate, separators=(",", ":")))


def read_json(path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def next_games(pages, today, resolve, previous=None):
    """{team: {'date', 'opponent', 'site'}} from each schedule page: the first row on or after `today` that has
    no result and is not an exhibition. The opponent is the D3 team the row names, else the name as the page writes it. A
    team whose page failed this run keeps its entry from `previous`. The short-handed list shows these."""
    out = {}
    for team, rows in pages.items():
        if not rows:
            if (previous or {}).get(team):
                out[team] = previous[team]
            continue
        for r in sorted(rows, key=lambda r: str(r["day"])):
            if str(r["day"]) < today.isoformat() or r.get("exhibition") or (r.get("result") or "").strip():
                continue
            site = "neutral" if r.get("neutral") else "home" if r.get("home") else "away"
            out[team] = {"date": str(r["day"]), "opponent": resolve(r) or plain_name(r["opponent"]), "site": site}
            break
    return out


def matchups_by_day(games):
    """The away and the home team of each game of the schedule, by date. A Division I or II team is None, because it
    can have the name of a Division III team."""
    days = {}
    for g in games:
        teams = [d3_team(g, side) for side in ("away", "home")]
        days.setdefault(g["date"], []).append(teams)
    return days


def upcoming_by_day(games, today):
    """The remaining games of the schedule, by date, in the format of docs/card/upcoming.json. build_site.py takes the days
    with a card file from the slates. `today` is YYYY-MM-DD. A game with a Division I or II team has no chance."""
    days = {}
    for g in sorted((g for g in games if g["date"] >= today), key=lambda g: (g["date"], g["home"], g["away"])):
        row = {"away": g["away"], "home": g["home"]}
        for side in ("away", "home"):
            if d3_team(g, side) is None:
                row[f"{side}Division"] = g["division"]
        if not g.get("division") and g.get("pregame_wp") is not None:
            row["homeChance"] = round(g["pregame_wp"], 3)
        if g.get("neutral"):
            row["neutral"] = True
        days.setdefault(g["date"], []).append(row)
    return days


def collect(previous):
    out = {"fetched_at": now().isoformat(timespec="seconds"), "errors": [], "stale": {}}
    SLATES.mkdir(parents=True, exist_ok=True)
    schools = load_schools()
    try:
        statlab_games = statlab("gameLeverages.json")
        games = statlab_games["games"]
        d3_games = games
        # Average adjusted defense / the team's own: the page multiplies it into each opposing player's game score.
        defense = statlab_games.get("defense", {})
        sims = statlab("seasonSimulations.json")
        tourn = tournament_chance(sims)
        out["conferences"] = conferences(sims)
        out["quality"] = quality_chance(sims)
        out["field"] = field_tags(sims)
        newcomers = newcomers_by_team()
        regulars = regulars_by_team()
    except FETCH_ERRORS as exc:
        out["errors"].append(f"The D3 Stat Lab: {exc}")
        out["stale"]["statlab"] = previous.get("stale", {}).get("statlab") or previous.get("fetched_at")
        out["dates"] = previous.get("dates", {})
        out["matchups"] = previous.get("matchups", {})
        out["upcoming"] = previous.get("upcoming", {})
        out["conferences"] = previous.get("conferences", {})
        out["quality"] = previous.get("quality", {})
        out["field"] = previous.get("field", {})
        out["rankings"] = previous.get("rankings", {})
        return out
    try:
        out["rankings"] = team_rankings(statlab("teamRanks.json"), games)
    except (*FETCH_ERRORS, KeyError, TypeError) as exc:
        out["errors"].append(f"The D3 Stat Lab, teamRanks.json: {exc!r}")
        out["rankings"] = previous.get("rankings", {})
    extra = read_json(EXTRA, {"schools": {}, "games": []})
    names, rosters, classes = team_names(), team_rosters(), team_classes()
    for name, school in extra.get("schools", {}).items():
        schools.setdefault(name, {"team": name, "extra": True, **school})
    for g in extra.get("games", []):
        margin = g.get("pregame_margin")
        if margin is not None:
            g["pregame_wp"] = round(0.5 * (1 + math.erf(margin / 11 / math.sqrt(2))), 3)
    games = games + extra.get("games", [])
    today = date.fromisoformat(TODAY) if TODAY else datetime.now(EASTERN).date()
    out["matchups"] = matchups_by_day(games)
    out["upcoming"] = upcoming_by_day(games, today.isoformat())
    out["dates"] = {day: len(teams) for day, teams in out["matchups"].items()}

    by_day = {}
    for g in games:
        by_day.setdefault(g["date"], []).append(g)

    # Read every D3 team's schedule page in parallel. NPI games need tipoff and feed. A page is
    # the only place a game against a Division I or II team appears.
    window = [today + timedelta(days=i) for i in range(SLATE_DAYS_AHEAD + 1)]
    teams = sorted(set(schools) | {t for d in window for g in by_day.get(d.isoformat(), []) for t in (g["home"], g["away"])})
    pages = {}

    def load(team):
        try:
            return team, schedule_rows(schools.get(team)), None
        except FETCH_ERRORS as exc:
            return team, [], f"{team} schedule: {exc}"

    with ThreadPoolExecutor(max_workers=12) as pool:
        for team, rows, err in pool.map(load, teams):
            pages[team] = rows
            if err:
                out["errors"].append(err)

    members = load_members()
    ranks = {}
    for g in games:
        for side in ("home", "away"):
            if g.get(f"{side}_rank"):
                ranks[g[side]] = g[f"{side}_rank"]
    for g in extra.get("games", []):
        g["home_rank"], g["away_rank"] = g.get("home_rank") or ranks.get(g["home"]), g.get("away_rank") or ranks.get(g["away"])
    def listing(source, reader, d):
        try:
            return reader(d)
        except (*FETCH_ERRORS, TypeError, AttributeError, KeyError, IndexError) as exc:
            # A changed JSON shape costs this listing only. The run
            # goes on.
            out["errors"].append(f"{source} {d.isoformat()}: {exc!r}")
            return []

    resolve = opponent_resolver(schools, members)
    out["next_games"] = next_games(pages, today, resolve, previous.get("next_games"))
    out["notes"] = []
    placed = place_games(games, window, pages, resolve, out["notes"])
    hope = None  # Hope's box score totals, read once when the window has a Hope game
    for d in window:
        hub = listing("Sidearm hub", hub_games, d)
        known = placed[d]
        added = page_games(d, schools, pages, known, ranks, members)
        if added:
            out["dates"][d.isoformat()] = out["dates"].get(d.isoformat(), 0) + len(added)
        path = SLATES / f"{d.isoformat()}.json"
        slate = build_slate(d, known + added, schools, pages, tourn, newcomers, read_json(path),
                            extra.get("links"), hub, (), upper_sites(members), names, rosters, host_listings(d, pages, schools), classes,
                            with_streaks(regulars, team_history(d)))
        for g in slate["games"]:
            g["home_def"], g["away_def"] = defense.get(g["home"]), defense.get(g["away"])
            if HOPE in (g["home"], g["away"]) and g.get("division") is None:
                if hope is None:
                    try:
                        hope = hope_games()
                    except (*FETCH_ERRORS, ValueError, KeyError) as exc:
                        out["errors"].append(f"Hope box scores: {exc!r}")
                        hope = []
                if hope:
                    g["hope"] = hope_section(d, hope)
        path.write_text(json.dumps(slate, separators=(",", ":")))
    restamp_defense(defense, {d.isoformat() for d in window})
    stamp_records(d3_games)
    correct_finals(d3_games, today)

    later = [d for d in sorted({date.fromisoformat(day) for day in by_day if day >= today.isoformat()})[:CARD_DAYS] if d not in window]
    write_later(later, place_games(games, later, pages, resolve, out["notes"]), schools, pages, tourn, ranks, members, extra.get("links"), d3_games)

    record_finals(out, today, pages, extra.get("links"))
    return out


# Python ends a crash with 1. This code says that the data is written and some pages did not answer.
SOME_PAGES_FAILED = 3


def main():
    DATA.mkdir(exist_ok=True)
    if "--presto" in sys.argv[1:] or "--presto-live" in sys.argv[1:]:
        out = presto_snapshot(live_only="--presto-live" in sys.argv[1:])
        print(f"[{now():%Y-%m-%d %H:%M} UTC] wrote {PRESTO_CACHE.relative_to(BASE)}: {out['pages']} schedule pages, {out['boxes']} box scores, {out['requests']} requests")
    elif "--plays" in sys.argv[1:]:
        # One-time read of the play-by-play for every stored game day before the finals pass's window.
        out, first = {"errors": []}, datetime.now(EASTERN).date() - timedelta(days=FINALS_DAYS_BACK)
        days = sorted(d for d in (date.fromisoformat(p.stem) for p in SLATES.glob("*.json")) if d < first)
        schools = load_schools()
        for name, school in read_json(EXTRA, {"schools": {}}).get("schools", {}).items():
            schools.setdefault(name, {"team": name, "extra": True, **school})
        pages = SchedulePages(schools, out["errors"])
        for i, d in enumerate(days, 1):
            saved = record_plays(out, [d], every_try=True, pages=pages)
            print(f"[{i}/{len(days)}] {d}: {saved} games saved", flush=True)
    else:
        previous = read_json(OUT, {})
        out = finals_only(previous) if "--finals" in sys.argv[1:] else collect(previous)
        OUT.write_text(json.dumps(out, indent=1))
        print(f"[{now():%Y-%m-%d %H:%M} UTC] wrote {OUT.relative_to(BASE)}")
    for note in out.get("notes") or []:
        print(f"  note: {note}")
    if out["errors"]:
        print(f"{len(out['errors'])} errors:", *out["errors"][:40], sep="\n  ", file=sys.stderr)
        return SOME_PAGES_FAILED
    return 0


if __name__ == "__main__":
    sys.exit(main())
