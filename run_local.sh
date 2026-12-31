#!/bin/bash
# Entry point for `launchd` on the Mac.
# With a GitHub remote, the Actions workflow fetches, builds, and commits, so this
# job only pulls the latest build. Without a remote, it fetches and builds here.
set -u
cd "$(dirname "$0")" || exit 1
PY=/opt/homebrew/bin/python3
mkdir -p logs

rebase_in_progress() {
  local state_dir
  for state_dir in rebase-merge rebase-apply; do
    state_dir=$(git rev-parse --git-path "$state_dir") || return 1
    if [[ -e "$state_dir" ]]; then
      return 0
    fi
  done
  return 1
}

if git rev-parse --is-inside-work-tree >/dev/null 2>&1 && git remote get-url origin >/dev/null 2>&1; then
  if rebase_in_progress; then
    echo "[$(date '+%F %T')] pull not started; a rebase is already in progress" >&2
    exit 1
  fi
  if git pull -q --rebase origin main; then
    :
  else
    pull_status=$?
    if rebase_in_progress; then
      git rebase --abort || exit $?
    fi
    echo "[$(date '+%F %T')] pull failed; keeping local state" >&2
    exit "$pull_status"
  fi
else
  fetch_status=0
  "$PY" fetch_data.py || fetch_status=$?
  if [[ "$fetch_status" -ne 0 && "$fetch_status" -ne 3 ]]; then
    echo "[$(date '+%F %T')] fetch_data.py failed with status $fetch_status" >&2
    exit "$fetch_status"
  fi
  "$PY" build_site.py
fi
