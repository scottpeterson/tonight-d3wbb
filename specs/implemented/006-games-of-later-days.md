<!-- ste-allow: MAIN, WORK, HASH, JSON, CI, KB -->

# 006: Card files for later days

Status: Done
Repository: tonight-d3wbb
Level: Short
Depends on: none
Checked against commit: e191c559f9d51e3ec1ea846b651f5c30c7431b0f
Trial: none, Short spec
Open doubts: none

## Outcome

The next 7 days with games each have a card file, as they do for the other sports. A person who opens a later day of women's basketball in the phone app then sees its games.

## Request

Scott, 2026-12-26: "For all non-women's basketball sports, I can tap ahead in the schedule and see all the games. But for women's, if I tap ahead, it says tip-off times appear the day before. We should be treating all the sports the same, right?"

## Scope

- **Included:** the card files of the days after tomorrow. The tipoff time comes from a school's schedule page
- **Excluded:**
  - The website, which still shows today and tomorrow
  - Days after the 7. The files of the other sports stop there too
  - The sentence of the app for a day with no card file. Spec 050 of the app changes "Tipoff times appear the day before"
- **Files and components:** the change is in `specs/unimplemented/006-data/006.patch`

```text
 README.md                |  4 +++-
 build_site.py            |  7 ++++++-
 fetch_data.py            | 49 +++++++++++++++++++++++++++++++++++++++----------
 tests/test_card_files.py | 11 +++++++++++
 tests/test_fetch_data.py | 16 ++++++++++++++++
 5 files changed, 75 insertions(+), 12 deletions(-)
```

| Path | What changes |
|---|---|
| `fetch_data.py` | `write_later()` writes `data/later.json`: one slate for each later day, with no rosters. The full run already reads each school's schedule page, so it makes no new request. `stamp_records()` now calls two new functions, `records_before()` and `season_finals()`. `write_later()` calls them too |
| `build_site.py` | `write_card_files()` also reads `data/later.json`. It skips a day that is not after the newest slate |
| `README.md` | The new file and the new days |

## Acceptance

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A later day | `test_a_later_day_has_a_card_file_until_it_has_a_slate` and **Live check** | No file | The day has a file, and `file` is true in `index.json` |
| A game that only a school's page has | `test_a_later_slate_has_the_games_of_both_sources_with_times_and_records` | | The day includes the game, with no expected margin |
| A game with no time | The same two tests | | `tip` is `null` |
| A later day becomes tomorrow | `test_a_later_day_has_a_card_file_until_it_has_a_slate` | | The day shows the games of the slate |

## Data check

One full fetch and one build on 2026-12-26, in the trial worktree:

| Day | Games | With a tipoff time | With a chance to win |
|---|---|---|---|
| 2026-12-28 | 14 | 14 | 14 |
| 2026-12-29 | 56 | 56 | 56 |
| 2026-12-30 | 84 | 83 | 84 |
| 2026-12-31 | 14 | 14 | 14 |
| 2027-01-01 | 5 | 5 | 4 |
| 2027-01-02 | 92 | 92 | 92 |
| 2027-01-03 | 16 | 16 | 15 |

Each of the 281 games has an interest score and both records. The check looked for a pair of teams with two games on one day and for a final score. It found neither. `docs/slates/` still ends at tomorrow. 2026-12-26 and 2026-12-27 have no games.

## Risks and limits

- **Existing behavior at risk:** the slates of today and tomorrow. `collect()` writes the later days after them, with its own call of `place_games()`. The records of each slate now come from `records_before()`, and `test_stamp_records_counts_finals_before_each_slate_date` covers them
- **A failed fetch:** if The D3 Stat Lab does not answer, `data/later.json` stays as it was
- **Size:** `data/later.json` is 281 KB and the seven card files are 230 KB. The full runs write them. The finals runs do not
- **Judgment calls:**

| Question | Answer | Source |
|---|---|---|
| The number of days | 7 days with games, from today | `NEXT_DAYS` in `myapp/score_cards.py` of d3-bball-npi, for the other sports |
| A file apart from `data/slates/` | `data/later.json`. The website, the finals run, and the records read each file in `data/slates/` | Claude |

## Validation

| Check | Fault that it finds | Command, with the number of tests | Expected result |
|---|---|---|---|
| Fetch, card files, and page. It covers `fetch_data.py`, `build_site.py`, `test_card_files.py`, and `test_fetch_data.py` | A wrong day, team, or record, or a changed page | `uv run --with pytest --with-requirements requirements.txt python -m pytest -q tests/test_card_files.py tests/test_fetch_data.py tests/test_build_site.py` | 214 tests passed in 14 seconds in the draft, 2 more than on `origin/main` |
| The public files | A day with no file, a game two times, or a time on another day | **Live check** | `live check passed` |

## Steps

Run each block with `bash`. `MAIN` is `~/projects/tonight-d3wbb`. `WORK` is a worktree of `origin/main` on the branch `spec/006-games-of-later-days`, in a new folder in the scratchpad.

- [x] 1. Push the code
  - Action:
    1. In `WORK`, run `git apply --3way --index MAIN/specs/unimplemented/006-data/006.patch`. For a conflict, set the status to `Blocked`.
    2. Run the first check of **Validation**, and commit with the subject `Write card files for the next 7 days with games`.
    3. Run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, then push again. After 3 rejected pushes, set the status to `Blocked`.
    4. Write the result of `git rev-parse HEAD` under **Results**. It is `HASH`.
  - Check: `git fetch origin` and `git merge-base --is-ancestor HEAD origin/main` exit 0
- [x] 2. Build the site and check the public files
  - Action: run `gh workflow run update.yml -f mode=full`, then the block **Live check** in the background. It tries for 15 minutes. The five runs of 2026-12-26 took 23 to 48 seconds.
  - Check: `live check passed`. If it prints `live check failed`, read the log of the full run with `gh run view ID --log`. For a Python traceback, do the **Rollback** and set the status to `Blocked`. For another failure, do step 2 one more time. After a second failure, set the status to `Blocked`.
- [x] 3. Run `git worktree remove WORK`, then `git branch -d spec/006-games-of-later-days`
  - Check: `git worktree list` does not list `WORK`

**Live check:**

```bash
python3 - <<'PY'
import datetime
import json
import time
import urllib.request


def read(name):
    url = f"https://www.tonightind3wbb.com/card/{name}.json?t={time.time()}"
    request = urllib.request.Request(url, headers={"User-Agent": "spec-check"})
    return json.load(urllib.request.urlopen(request, timeout=30))


today = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()
tomorrow = (today + datetime.timedelta(days=1)).isoformat()
for attempt in range(15):
    try:
        days = [d for d in read("index")["days"] if d["date"] >= today.isoformat()][:7]
        late = [d for d in days if d["date"] > tomorrow]
        faults = [d["date"] for d in late if not d["file"]]
        for day in late if not faults else []:
            games = read(day["date"])["games"]
            pairs = {frozenset((g["home"]["name"], g["away"]["name"])) for g in games}
            if not games or len(pairs) != len(games) or any(g["final"] for g in games):
                faults.append(day["date"])
            print(day["date"], len(games), "games,", sum(bool(g["tip"]) for g in games), "with a time")
        print("faults:", faults)
        if late and not faults:
            print("live check passed")
            break
    except (OSError, ValueError, KeyError) as error:
        print("request failed:", error)
    time.sleep(60)
else:
    raise SystemExit("live check failed")
PY
```

## Rollback

1. In a worktree of `origin/main`, run `git revert --no-edit HASH`. If git reports a conflict, set the status to `Blocked`. Then run `git push origin HEAD:main`.
2. Run `gh workflow run update.yml -f mode=full`. The build deletes the card files of the later days.

## Blocked on

## Results

- `HASH`: `6a1662d691be07cd76834575c8e88f2d76670dae`
- The patch applied with no conflict, and 214 tests passed
- The full run 51992453923 built the site
- On 2026-12-26 at 13:52, the live check passed. The files of 7 later days, 2026-12-28 to 2027-01-03, have 281 games, and 280 of them have a tipoff time

## Lessons
