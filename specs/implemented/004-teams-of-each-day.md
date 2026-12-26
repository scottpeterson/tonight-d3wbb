<!-- ste-allow: MAIN, WORK, HASH, JSON, README, II, III, KB -->

# 004: Teams of each day in a card file

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: it adds a contract that another repository reads
Depends on: nothing
Checked against commit: 9be53edfa1217972ec7e3f9ac5d3b53df072ceb7
Trial: `trial/004-teams-of-each-day` at dbe80da4538718866c0bbc7b6eec0fed4b06ab50

## Outcome

`docs/card/matchups.json` lists the away and the home team of each game of the season, by date. A program can then count the games of a school or a conference on each day, also on a day with no card file.

## Scope

- **Included:** the new file, its source in `data/data.json`, and its text in `README.md`
- **Excluded:** the other card files, the page, and the count of a day in `index.json`, which stay as they are
- **Files and components:** from `git diff --stat 9be53edf..dbe80da4`

```text
 README.md                |  4 +++-
 build_site.py            |  7 +++++--
 fetch_data.py            | 16 +++++++++++++---
 tests/test_card_files.py | 14 ++++++++++++--
 tests/test_fetch_data.py |  7 +++++++
```

## Acceptance

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The public file exists | `curl -s -o /dev/null -w '%{http_code}' https://www.tonightind3wbb.com/card/matchups.json` | `404` | `200` |
| Each day has as many pairs as `index.json` has games | The block **Live check** | No such file | `live check passed` |

## Risks and limits

- **Existing behavior at risk:** `dates` of `data/data.json`, which the page and `index.json` read for the number of games of a day. The new code counts the pairs in place of the games.
- **Not covered, and why:** no test runs `collect()`. If The D3 Stat Lab does not answer, `collect()` keeps the earlier `matchups`, and no test reads that branch. It is one line, the same as the line of `dates` above it.
- **Judgment calls:** Claude chose a new file. With the names in `index.json`, each user would download about 32 KB in place of 5 KB. Only a user with favorites needs them.

## Implementation notes

- `fetch_data.py` saves the pairs of the schedule in `matchups` of `data/data.json`. A slate also has games that the schedule does not have. For a day with a slate, `build_site.py` uses the games of the slate.
- A Division I or II team is `null`. Union of Division II has the name of a Division III school.
- Until the first full run after the push, `data/data.json` has no `matchups`. The file then has only the days with a card file.

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| The number of pairs is equal to the number of games in `index.json` | The trial code with the live schedule, 2026-12-25 | 104 of 104 days |
| Each name is a team of `index.json` | The same run | 4,940 of 4,940 games |
| The size is 141,496 bytes, and 26,980 with gzip | The same run | One file |

## Data contract

| Field | Source and writer | Type | Can be empty | Real example |
|---|---|---|---|---|
| The date, as a key | The days of `index.json`, `write_card_files()` | Text, `YYYY-MM-DD`, in order | A date with no known pairs is not in the file | `2027-01-02` |
| The pairs of the date | The slate of the day, or `matchups` of `data/data.json` | A list of `[away, home]` | A name is `null` for a Division I or II team | `[["Calvin","Hope"]]` |

## Validation

A search of `tests` for `write_card_files`, `matchups`, `"dates"`, and `results.json` prints one file on `origin/main`, `tests/test_card_files.py`. The trial also adds a test to `tests/test_fetch_data.py`. Results on the trial commit, 2026-12-25:

| Check | Fault that it finds | Command | Expected result | What it reads |
|---|---|---|---|---|
| Card files, 16 tests | A pair from the schedule on a day with a card file. A name of a Division I or II team. A changed card file | `uv run --with pytest --with-requirements requirements.txt python -m pytest -q tests/test_card_files.py` | `16 passed`. It passed in 3 seconds | `build_site.py` |
| Fetch, 173 tests | A wrong pair, or an error when the module loads | The same command with `tests/test_fetch_data.py` | `173 passed`. It passed in 13 seconds | `fetch_data.py` |

## Steps

Run each block with `bash`. `WORK` is `/private/tmp/spec-004-teams`.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | Step 1 | GitHub rejects 3 pushes |
| Run the workflow `update.yml` one time | Not needed: the documented release | Step 1 | Step 2 | **Live check** fails |

- [x] 1. Push the code
  - Action:

    ```bash
    cd ~/projects/tonight-d3wbb && git fetch origin || exit 1
    git branch -m trial/004-teams-of-each-day spec/004-teams-of-each-day
    git worktree add /private/tmp/spec-004-teams spec/004-teams-of-each-day || exit 1
    cd /private/tmp/spec-004-teams && git rebase origin/main || exit 1
    git diff --stat 9be53edf origin/main -- build_site.py fetch_data.py tests/test_card_files.py tests/test_fetch_data.py
    ```

    If the last command prints a file, run the two commands of **Validation** in `WORK`. Then push:

    ```bash
    cd /private/tmp/spec-004-teams && git push origin HEAD:main && echo "HASH $(git rev-parse HEAD)"
    ```
  - If GitHub rejects the push, run `git fetch origin`, `git rebase origin/main`, and the push again. After 3 rejected pushes, set the status to `Blocked`.
  - Check: the block prints `HASH`. Write the value under **Results**
- [x] 2. Build the site and check the public file
  - Action: run `gh workflow run update.yml -f mode=full`, then the block **Live check** in the background. A full run and the server of the site need some minutes, so the block tries for 15 minutes.
  - Check: `live check passed`. If it prints `live check failed`, find the full run with `gh run list --workflow update.yml -L 10`, and read its log with `gh run view ID --log`. A fault of `fetch_data.py` does not make the run fail, so the log is the only place that shows it.
    - If the log has a Python traceback, do the **Rollback** and set the status to `Blocked`.
    - If the run was cancelled, or the log has an error of The D3 Stat Lab, do step 2 one more time. After a second failure, set the status to `Blocked`.

```bash
python3 - <<'PY'
import json
import time
import urllib.request

SITE = "https://www.tonightind3wbb.com/card/"


def read(name):
    request = urllib.request.Request(f"{SITE}{name}.json?t={time.time()}", headers={"User-Agent": "spec-check"})
    return json.load(urllib.request.urlopen(request, timeout=30))


for attempt in range(15):
    try:
        days, pairs = read("index")["days"], read("matchups")
        wrong = [d["date"] for d in days if d["games"] != len(pairs.get(d["date"], []))]
        if len(days) > 100 and not wrong:
            print("live check passed")
            break
        print("days with another number:", len(wrong))
    except (OSError, ValueError, KeyError) as error:
        print("request failed:", error)
    time.sleep(60)
else:
    raise SystemExit("live check failed")
PY
```

## Rollback

`HASH` is the value of step 1.

```bash
cd ~/projects/tonight-d3wbb && git fetch origin || exit 1
git worktree add --detach /private/tmp/spec-004-rollback origin/main || exit 1
cd /private/tmp/spec-004-rollback && git revert --no-edit HASH || exit 1
for attempt in 1 2 3 4 5; do
  git push origin HEAD:main && pushed=yes && break
  git fetch origin && git rebase origin/main || exit 1
done
[ "$pushed" = yes ] || exit 1
gh workflow run update.yml -f mode=full
git -C ~/projects/tonight-d3wbb worktree remove /private/tmp/spec-004-rollback
echo "rollback done"
```

The old file `docs/card/matchups.json` can stay. No program reads it before spec 025 of `d3-statlab-app`.

## Trial plan

- **Question that the trial answers:** does each day have the same number of pairs as `index.json` has games, and how large is the file?
- **Answer:** yes, for 104 of 104 days. The size is 27 KB with gzip.

## Review plan

- **Questions for the reviewer:** look for a change of `dates` for a caller, a day with the wrong pairs, and a step that fails. Read a day with a slate, and a run in which The D3 Stat Lab does not answer.
- **What the reviewer gets:** the spec and the trial branch
- **A second review is necessary if:** a fix changes the code or a step

## Cleanup

| What the work starts or creates | How to stop or delete it | How to confirm it is gone |
|---|---|---|
| `/private/tmp/spec-004-teams` and its branch | `git worktree remove /private/tmp/spec-004-teams`, then `git branch -d spec/004-teams-of-each-day` after the push | `git worktree list` |

## Results

- `HASH`: `0570ad5dc7d20409e7053fbe9d8283a425a683a1`. The rebase had no conflict, and none of the four code and test files had changed on `main`
- The full run 51878583779 succeeded in 46 seconds. The live check then printed `live check passed` on the first try
- `https://www.tonightind3wbb.com/card/matchups.json` has 104 days and 4,950 games

## Lessons
