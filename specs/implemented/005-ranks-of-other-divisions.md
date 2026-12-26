<!-- ste-allow: MAIN, WORK, HASH, JSON, II, III, NPI, CI -->

# 005: No Division III rank for another division

Status: Done
Repository: tonight-d3wbb
Level: Short
Depends on: nothing
Checked against commit: 4ff7821e346299bfeb92875342f43b08dd7afd1f
Trial: none, Short spec

## Outcome

A Division I or II team has no rank, tournament chance, defense factor, record, or newcomers of the Division III school with the same name.

## Scope

- **Included:** two saved games: LaGrange at Union (2026-10-31) and Fredonia St. at Cornell (2026-11-05). Also the daily code that writes into the saved games
- **Excluded:** new games. Since 2026-11-07, the daily code skips each game against a Division I or II team
- **Files and components:** `fetch_data.py`, `build_site.py`, `tests/test_fetch_data.py`, `data/slates/2026-10-31.json`, and `data/slates/2026-11-05.json`

## Acceptance

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The interest score of the two games, with the Team Rating | **Live check** | 4.22 and 5.21 | 2.62 and 3.71 |
| The daily run writes the defense factors and the records again | `test_a_division_ii_team_gets_no_values_of_the_division_iii_team_with_its_name` | Division II Union gets the factor of Division III Union | Division II Union gets none |

## Risks and limits

- **Existing behavior at risk:** the values of a Division III team in each saved game. The new test also checks that Division III Union keeps its values
- **Size of the fault:** 57 of the 2,023 saved games on 2026-12-26 are against a Division I or II team. Two of them have such values
- **Judgment calls:**

| Question | Answer | Source |
|---|---|---|
| The two old games | Correct the saved values. The site does not build an old slate again | Claude |
| The rule | One function, `d3_team`, in place of the same condition at four places in the Python code | Scott's rule: one place for each job |

## Implementation notes

- In `WORK`, run `git apply --3way --index MAIN/specs/unimplemented/005-data/005.patch`. For a conflict, set the status to `Blocked`.
- Then run `python3 MAIN/specs/unimplemented/005-data/fix_slates.py .`. It is a script because the daily run can change the same two files.
- `restamp_defense` writes the factors into each saved game every day. Without the change of the code, the wrong factor comes back.

## Validation

| Check | Fault that it finds | Command, with the number of tests | Expected result |
|---|---|---|---|
| Fetch, card files, and page | A value of the wrong team, or a changed card | `uv run --with pytest --with-requirements requirements.txt python -m pytest -q tests/test_card_files.py tests/test_fetch_data.py tests/test_build_site.py` | 212 tests passed in 14 seconds in the draft, 1 more than on `origin/main` |
| The data | A game that the script did not correct | Run `fix_slates.py` a second time | `changed: []` for both games |

## Steps

Run each block with `bash`. `MAIN` is `~/projects/tonight-d3wbb`. `WORK` is a worktree of `origin/main` on the branch `spec/005-ranks-of-other-divisions`, in a new folder in the scratchpad.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | Step 1 | GitHub rejects 3 pushes |
| Run the workflow `update.yml` one time | Not needed: the documented release | Step 1 | Step 2 | **Live check** fails |

- [x] 1. Push the code and the data
  - Action:
    1. In `WORK`, do **Implementation notes**, run the checks of **Validation**, and commit with the subject `Give no Division III values to a team of another division`.
    2. Run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, then push again. After 3 rejected pushes, or for a conflict, set the status to `Blocked`.
    3. Write the full hash, the result of `git rev-parse HEAD`, under **Results**. It is `HASH`.
  - Check: `git fetch origin` and `git merge-base --is-ancestor HEAD origin/main` exit 0
- [x] 2. Build the site and check the public files
  - Action: run `gh workflow run update.yml -f mode=full`, then the block **Live check** in the background. It tries for 15 minutes.
  - Check: `live check passed`. If it prints `live check failed`, read the log of the full run with `gh run view ID --log`. For a Python traceback, do the **Rollback** and set the status to `Blocked`. For another failure, do step 2 one more time. After a second failure, set the status to `Blocked`.

**Live check:**

```bash
python3 - <<'PY'
import json
import time
import urllib.request

EXPECTED = {"2026-10-31-lagrange-at-union": 2.62, "2026-11-05-fredoniast-at-cornell": 3.71}
for attempt in range(15):
    try:
        seen = {}
        for game_id in EXPECTED:
            url = f"https://www.tonightind3wbb.com/card/{game_id[:10]}.json?t={time.time()}"
            request = urllib.request.Request(url, headers={"User-Agent": "spec-check"})
            games = json.load(urllib.request.urlopen(request, timeout=30))["games"]
            seen[game_id] = round(next(g for g in games if g["id"] == game_id)["interest"]["rating"], 2)
        print(seen)
        if seen == EXPECTED:
            print("live check passed")
            break
    except (OSError, ValueError, KeyError, StopIteration) as error:
        print("request failed:", error)
    time.sleep(60)
else:
    raise SystemExit("live check failed")
PY
```

## Rollback

1. In a worktree of `origin/main`, run `git revert --no-edit HASH` with the hash from **Results**. If git reports a conflict, set the status to `Blocked`. Then run `git push origin HEAD:main`.
2. Run `gh workflow run update.yml -f mode=full`.

## Cleanup

| What the work starts or creates | How to stop or delete it | How to confirm it is gone |
|---|---|---|
| `WORK` and its branch | `git worktree remove WORK`, then `git branch -d spec/005-ranks-of-other-divisions` | `git worktree list` |

## Blocked on

## Results

- `HASH`: `8621b12e297c04ee774229643eba33f847e57546`
- The patch had no conflict. 212 tests passed. The second run of `fix_slates.py` printed `changed: []` for both games
- The workflow run 51956754827 built the site. The live check printed `live check passed` on 2026-12-26, with 2.62 and 3.71

## Lessons
