#!/bin/bash
# Start the site's update runs on GitHub Actions from the Mac. `launchd` runs this every 5 minutes
# (com.scottpeterson.tonight-d3wbb-finals). On busy days GitHub's own cron starts hours late or not at all.
# The 6 a.m. Eastern run never started on 2026-11-07. A dispatched run starts within seconds.
#
# - A full run (slates for today and tomorrow) once in each of the workflow's daily hours. The hours are 11, 17,
#   and 21 UTC, plus 7 UTC from November to March. A marker file keeps it to one per hour.
# - A finals pass every 5 minutes from 23:00 to 05:59 UTC, November to March. That is the game-night window.
# - A finals pass at other times while a game in the live slates is 0 to 4 hours past tipoff without a final. A game
#   with a saved score counts until the night ends, at 09:00 UTC.
#   Saturday afternoon tournaments need it (2026-11-07). The window started 30 minutes after tipoff until
#   2026-12-19. Chrome reads a StatBroadcast game from tipoff, but Plattsburgh St. at Allegheny (noon ET) showed
#   "Not started" for 30 minutes because no run pushed the reads.
# - Before each run, the runner clone (~/projects/tonight-d3wbb-runner) reads the Presto pages that Presto's
#   CloudFront refuses to GitHub's runners (`fetch_data.py --presto`). Then it pushes data/presto_cache.json.
# - It also copies logs/chrome_reads.json into the runner clone as data/chrome_reads.json and pushes it with the
#   cache. That file has the box scores read from Presto and StatBroadcast tabs in Scott's Chrome
#   (tools/chrome_receiver.py).
# - Before the Presto reads, tools/open_game_tabs.py opens a Chrome tab for each game in progress that has no
#   fresh score and a Presto or StatBroadcast link.
#
# Before all of that, it starts live_card.py if a game is on (tools/start_live_card.sh). That program runs until the
# games of the night are over.
#
# With --reads (launchd com.scottpeterson.tonight-d3wbb-reads, every 2 minutes), it runs tools/open_game_tabs.py, pushes
# the Chrome reads, and dispatches a finals run, and only while a game in the live file (docs/live, from build_site.py) is in the hot
# interest tier. Warm and cold games wait for the 5-minute cycle. A run of the 5-minute cycle holds the lock, so the
# two never use the runner clone at once (Scott, 2026-12-19: Wittenberg's card was 9 minutes old).
set -u
READS_ONLY=0
[ "${1:-}" = --reads ] && READS_ONLY=1
GH=/opt/homebrew/bin/gh
UV=/Users/scottpeterson/.local/bin/uv
REPO=scottpeterson/tonight-d3wbb
RUNNER=/Users/scottpeterson/projects/tonight-d3wbb-runner
MARK="$(dirname "$0")/../logs/last_full_dispatch"
hour=$((10#$(date -u +%H)))
month=$((10#$(date -u +%m)))
season=0
case $month in 11|12|1|2|3) season=1 ;; esac

# Exit 0 when a game in today's or yesterday's live slate (Eastern dates) tipped off 0 to 4 hours ago.
# With a saved score, the game counts until the night ends, at 09:00 UTC.
# The game must also lack a final and a postponement. A final from the clock (clock_end) is read again for 15 minutes.
games_pending() {
  /usr/bin/python3 - <<'PY'
import datetime, json, sys, urllib.request
from zoneinfo import ZoneInfo
now = datetime.datetime.now(datetime.timezone.utc)
today = now.astimezone(ZoneInfo("America/New_York")).date()
for day in (today, today - datetime.timedelta(days=1)):
    try:
        with urllib.request.urlopen(f"https://www.tonightind3wbb.com/slates/{day}.json?t={int(now.timestamp())}", timeout=20) as r:
            games = json.load(r)["games"]
    except Exception:
        continue
    for g in games:
        if (g.get("final") and not g.get("clock_end")) or g.get("off") or not g.get("tip"):
            continue
        tip = datetime.datetime.fromisoformat(g["tip"].replace("Z", "+00:00"))
        night = datetime.datetime.fromisoformat(g["date"] + "T09:00:00+00:00") + datetime.timedelta(days=1) if g.get("snapshot") else None
        if tip <= now <= (night or tip + datetime.timedelta(hours=4)):
            sys.exit(0)
sys.exit(1)
PY
}

[ $READS_ONLY = 0 ] && [ $season = 1 ] && "$(dirname "$0")/start_live_card.sh"
# It reports a live file that lost a value of its card, and a game with no score 20 minutes after tipoff.
[ $READS_ONLY = 0 ] && [ $season = 1 ] && { /usr/bin/python3 "$(dirname "$0")/check_live.py" || true; }

mode=""
slot="$(date -u +%F-%H)"
case $hour in
  11|17|21) mode=full ;;
  7) [ $season = 1 ] && mode=full ;;
esac
if [ "$mode" = full ] && [ -f "$MARK" ] && [ "$(cat "$MARK")" = "$slot" ]; then mode=""; fi
if [ -z "$mode" ] && [ $season = 1 ]; then
  if [ "$hour" -ge 23 ] || [ "$hour" -le 5 ] || games_pending; then mode=finals; fi
fi
[ -z "$mode" ] && exit 0
[ $READS_ONLY = 1 ] && mode=finals

# The workflow takes one run at a time. A queued run checks out the newest main when it starts (`ref: main` in
# update.yml; without it, checkout took the commit from dispatch time, 2026-12-20), so it already gets the
# cache pushed below. Only then is a new dispatch redundant. A run in progress does not block the Presto reads or
# the dispatch. Until 2026-11-24 it skipped the whole cycle. Presto scores then reached the site 29 minutes old.
# A run can stay queued with no job while no other run is going: run 50665168402 sat 10 minutes on 2026-12-20, and
# every dispatch was skipped behind it, so Scranton vs Bethel's card on the site was 12 minutes old at halftime. A
# run queued more than STUCK_SECONDS with none in progress is cancelled, and the cycle dispatches a new one.
STUCK_SECONDS=240
queued() {
  local runs busy stuck id
  runs=$("$GH" run list -R "$REPO" --workflow update.yml --limit 5 --json databaseId,status,createdAt) || return 1
  busy=$(printf '%s' "$runs" | /usr/bin/python3 -c 'import json,sys; print(sum(r["status"] == "in_progress" for r in json.load(sys.stdin)))')
  stuck=$(printf '%s' "$runs" | /usr/bin/python3 -c '
import json, sys, datetime
now = datetime.datetime.now(datetime.timezone.utc)
for r in json.load(sys.stdin):
    if r["status"] in ("queued", "pending", "waiting"):
        age = (now - datetime.datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00"))).total_seconds()
        print(r["databaseId"], "stuck" if age > int(sys.argv[1]) else "new")' "$STUCK_SECONDS")
  [ -n "$stuck" ] || return 1
  if [ "${busy:-0}" -eq 0 ] && ! printf '%s\n' "$stuck" | grep -q " new$"; then
    for id in $(printf '%s\n' "$stuck" | awk '{print $1}'); do
      if out=$("$GH" run cancel -R "$REPO" "$id" 2>&1); then
        echo "$(date -u '+%F %T') cancelled run $id: queued over $STUCK_SECONDS seconds with none in progress"
      else
        # GitHub refused to cancel run 50665168402 ("Cannot cancel a workflow run that is completed") on 2026-12-20.
        # The run is still left out of the check, so the dispatch goes ahead.
        echo "$(date -u '+%F %T') run $id queued over $STUCK_SECONDS seconds and would not cancel ($out); dispatching past it"
      fi
    done
    return 1
  fi
  return 0
}

dispatch() {
  if queued; then
    echo "$(date -u '+%F %T') skipped a $mode dispatch: a run is already queued and gets the new cache"
  elif "$GH" workflow run update.yml -R "$REPO" -f mode=$mode; then
    echo "$(date -u '+%F %T') dispatched a $mode run"
    [ "$mode" = full ] && echo "$slot" > "$MARK"
  fi
}

# Copy the reads from Scott's Chrome into the runner clone. The receiver writes them outside the clone, so a
# write never lands in the middle of a pull.
READS="$(cd "$(dirname "$0")/.." && pwd)/logs/chrome_reads.json"
copy_reads() {
  [ -f "$READS" ] && cp "$READS" data/chrome_reads.json
}

# Push the runner clone's Presto cache and Chrome reads when they changed.
push_cache() {
  copy_reads
  if [ -n "$(git status --porcelain data/presto_cache.json data/chrome_reads.json)" ]; then
    git add data/presto_cache.json
    [ -f data/chrome_reads.json ] && git add data/chrome_reads.json
    git commit -q -m "Presto cache $(date -u '+%F %H:%M UTC')$1"
    git pull -q --rebase origin main && git push -q origin HEAD:main && echo "$(date -u '+%F %T') pushed the Presto cache$1"
  fi
}

# The Mac's copy of the Presto pages that Presto's CloudFront refuses to GitHub's runners. With two passes, no game
# in progress goes more than 18 minutes between updates (Scott, 2026-11-24).
#
# - The live pass reads only the box scores of games under way (up to 20 requests, about 3 minutes). It pushes and
#   dispatches the run at once.
# - The full pass then reads the schedule pages (up to 20 requests, 3.5 minutes). It pushes for the next run.
#
# The worst case for a live game is about 17.5 minutes. That is 3 minutes of live pass, 3.5 of full pass, and 5 to
# the next start. Then come 3 more of live pass and about 3 for the run and the Pages deploy. A cycle without the
# full pass takes about 14.
#
# The `launchd` job starts this every 5 minutes, but it counts the interval from the end of the last run. So a run that took
# 8.5 minutes made an 18.5-minute cycle (2026-11-24). The full pass therefore runs only when the last one ended at
# least 15 minutes ago. The lock directory skips a start while a run is still going.
LOCK="$(dirname "$0")/../logs/dispatch.lock"
FULL_MARK="$(dirname "$0")/../logs/last_presto_full"
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ $READS_ONLY = 0 ] && [ -n "$(find "$LOCK" -maxdepth 0 -mmin +30)" ]; then rmdir "$LOCK"; mkdir "$LOCK"; else exit 0; fi
fi
trap 'rmdir "$LOCK"' EXIT

# Exit 0 when the runner clone's live file for today or yesterday (Eastern) has a game in the hot tier.
hot_game() {
  /usr/bin/python3 - "$RUNNER/docs/live" <<'PY'
import datetime, json, sys
from pathlib import Path
from zoneinfo import ZoneInfo
today = datetime.datetime.now(ZoneInfo("America/New_York")).date()
for day in (today, today - datetime.timedelta(days=1)):
    try:
        games = json.loads((Path(sys.argv[1]) / f"{day}.json").read_text())["games"]
    except Exception:
        continue
    if any(g.get("tier") == "hot" for g in games.values()):
        sys.exit(0)
sys.exit(1)
PY
}

if [ $READS_ONLY = 1 ]; then
  [ -d "$RUNNER/.git" ] || exit 0
  cd "$RUNNER" || exit 1
  git pull -q --rebase origin main || { git rebase --abort 2>/dev/null; exit 0; }
  # Tabs open here too, so a game whose StatBroadcast tab stopped gets a new one within 2 minutes.
  copy_reads
  "$UV" run --quiet --with beautifulsoup4 python3 "$(dirname "$READS")/../tools/open_game_tabs.py" "$RUNNER" 2>&1 | tail -5
  hot_game || exit 0
  push_cache " (reads)" && dispatch
  exit 0
fi
# The reader service imports fetch_data.py once, when it starts. It ran 3 days on old code and reversed the
# Allegheny-Carthage score on 2026-12-18. Restart it when its code is newer than the running process.
restart_stale_reader() {
  local label=com.scottpeterson.tonight-d3wbb-reader repo pid started newest
  repo="$(cd "$(dirname "$0")/.." && pwd)"
  pid=$(launchctl list | awk -v l="$label" '$3 == l && $1 ~ /^[0-9]+$/ {print $1}')
  [ -n "$pid" ] || return 0
  started=$(date -j -f "%a %b %d %T %Y" "$(ps -o lstart= -p "$pid" | sed 's/  */ /g; s/^ //; s/ $//')" +%s 2>/dev/null) || return 0
  newest=$(stat -f %m "$repo/fetch_data.py" "$repo/tools/chrome_receiver.py" | sort -n | tail -1)
  if [ "$newest" -gt "$started" ]; then
    launchctl kickstart -k "gui/$(id -u)/$label" && echo "$(date -u '+%F %T') restarted the reader: its code changed"
  fi
}
restart_stale_reader
if [ -d "$RUNNER/.git" ]; then
  FULL_MARK="$(cd "$(dirname "$FULL_MARK")" && pwd)/$(basename "$FULL_MARK")"
  cd "$RUNNER" || exit 1
  # A failed pull (GitHub down, 2026-12-18 3:04 and 3:09 PM ET) must not stop the tabs: both 3 PM games opened
  # 15 minutes late. The tabs and the Presto pass need only the local slate, so the run goes on with it.
  git pull -q --rebase origin main || { git rebase --abort 2>/dev/null; echo "$(date -u '+%F %T') runner clone: pull failed; using the local slate"; }
  copy_reads
  "$UV" run --quiet --with beautifulsoup4 python3 "$(dirname "$READS")/../tools/open_game_tabs.py" "$RUNNER" 2>&1 | tail -5
  "$UV" run --quiet --with beautifulsoup4 python3 fetch_data.py --presto-live 2>&1 | tail -3
  push_cache " (live)"
  dispatch
  last_full=$(cat "$FULL_MARK" 2>/dev/null || echo 0)
  if [ $(( $(date +%s) - last_full )) -ge 900 ]; then
    "$UV" run --quiet --with beautifulsoup4 python3 fetch_data.py --presto 2>&1 | tail -3
    push_cache ""
    date +%s > "$FULL_MARK"
  fi
else
  dispatch
fi
exit 0
