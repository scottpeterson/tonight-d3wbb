#!/bin/bash
# Start live_card.py in the background, if a game is on or tips off in the next 20 minutes. tools/dispatch_finals.sh
# calls this every 5 minutes. live_card.py stops at once if no game is due, or if a copy of it runs already.
#
# The live card files go to live-card/card/, which git ignores. The log is logs/live_card.log. At each start, a log of
# more than 1 MB is cut to its last 500 KB.
#
# If the program ends with a fault, the next call starts it again. logs/live_card.faults counts the faults. The second
# fault gives a notification, and then each twelfth one. A run that ends well deletes the count.
#
# LIVE_CARD_PROGRAM is a program to start in place of live_card.py, and LIVE_CARD_LOGS is another log folder. The
# notification names the log of that folder. For a test, LIVE_CARD_NOTIFY is a program that gets its text.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="${LIVE_CARD_LOGS:-$ROOT/logs}"
LOG="$LOGS/live_card.log"
FAULTS="$LOGS/live_card.faults"
UV=/Users/scottpeterson/.local/bin/uv
# launchd gives a job a PATH without Homebrew, where `node` is.
export PATH="$PATH:/opt/homebrew/bin"

if [ "${1:-}" != --wait ]; then
  # When a launchd job ends, launchd stops each process of its process group. A new session has its own group.
  /usr/bin/perl -MPOSIX=setsid -e 'exit 0 if fork; setsid(); exec @ARGV' /bin/bash "$0" --wait < /dev/null > /dev/null 2>&1
  exit 0
fi

mkdir -p "$LOGS"
if [ -f "$LOG" ] && [ "$(stat -f %z "$LOG")" -gt 1000000 ]; then
  tail -c 500000 "$LOG" > "$LOG.cut" && cat "$LOG.cut" > "$LOG"
  rm -f "$LOG.cut"
fi

if [ -n "${LIVE_CARD_PROGRAM:-}" ]; then
  "$LIVE_CARD_PROGRAM" >> "$LOG" 2>&1
else
  "$UV" run --quiet --with beautifulsoup4 python3 "$ROOT/live_card.py" --out "$ROOT/live-card/card" --if-due >> "$LOG" 2>&1
fi
code=$?
# 75 is TRY_LATER in live_card.py: a copy runs already, or the site did not answer.
[ $code = 75 ] && exit 0
if [ $code = 0 ]; then rm -f "$FAULTS"; exit 0; fi
count=$(( $(cat "$FAULTS" 2>/dev/null || echo 0) + 1 ))
echo "$count" > "$FAULTS"
echo "$(date -u '+%F %T') fault $count: exit code $code" >> "$LOG"
if [ $count = 2 ] || [ $(( count % 12 )) = 0 ]; then
  text="The live scores for the app stopped $count times. See $LOG."
  if [ -n "${LIVE_CARD_NOTIFY:-}" ]; then
    "$LIVE_CARD_NOTIFY" "$text"
  else
    /usr/bin/osascript -e "display notification \"$text\" with title \"Live scores\""
  fi
fi
exit 0
