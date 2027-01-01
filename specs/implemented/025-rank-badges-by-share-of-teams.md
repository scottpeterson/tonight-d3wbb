<!-- ste-allow: HASH, MAIN, WORK -->

# 025: Rank badges by share of the teams

Status: Done
Repository: tonight-d3wbb
Level: Short
Fixes a fault: no
Depends on: nothing
Checked against commit: a7b57308de8ddcf7e862d49e27e8508883072ae5
Open doubts: none
Trial: none, Short spec

## Outcome

The number of Division III teams sets which ranks have a filled badge and which have an outlined badge. For the 411 teams of women's basketball, the filled badge ends at 25 and the outlined badge ends at 105.

## Request

Scott, 2026-12-31: "I think that that border should be benchmarked to either a percentage of the teams". Scott then asked to round to the closest 5, and said yes to 6% for the filled badge and 25% for the outlined badge.

## Scope

- **Included:** the two limits of the rank badge, and the sentence in **Method and definitions**
- **Excluded:** the color and the shape of the badges, and the number before each team. The app has its own spec, 162 in d3-statlab-app
- **Files and components:** `build_site.py`, `tests/test_live_model.py`, `tests/test_build_site.py`

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| Rank 25 and rank 26 of 411 teams | `test_live_model.py` | Filled and outlined | The same |
| Rank 105 and rank 106 of 411 teams | The same file | Both plain | Outlined and plain |
| Rank 5, 6, 20, and 21 of 82 teams | The same file | All filled | Filled, outlined, outlined, plain |
| The sentence in **Method and definitions** | `test_build_site.py` | `The top 25 teams have a filled badge. Teams ranked 26 to 100 have an outlined badge.` | `The top 25 teams have a filled badge. Teams ranked 26 to 105 have an outlined badge.` |

## Risks and limits

- **Existing behavior at risk:** the badge of each team on the page. `live_card.py` does not use `rank()`
- With 409 teams or fewer, the outlined badge ends at 100. The page then changes its sentence too, because both use one number
- **Judgment calls:** Scott approved the percentages and the rounding

## Implementation notes

- **The rule:** a limit is the share of the teams, rounded to the nearest 5. A value in the middle goes up. In whole numbers: `(teams * percent + 250) // 500 * 5`
- **Python in `build_site.py`:** `rank_limit(teams, percent)` gives the limit. The sentence uses it with 6 and 25, and with the number of teams in `DATA["conferences"]`
- **`LIVE_JS`:** `const TEAMS=Object.keys(BOOT.conf).length;` on its own line, and `function rankLimit(percent){return Math.floor((TEAMS*percent+250)/500)*5;}`. In `rank()`, `rankLimit(6)` replaces 25 and `rankLimit(25)` replaces 100. Correct the comment above `rank()`
- **The list of colors:** the entry `means a top-25 team` stays, because the filled badge still ends at 25
- **`tests/test_live_model.py`:** `run()` sets `const TEAMS=411;` before the functions, and a parameter can change it. Add `rankLimit` to `FUNCS`. The lines for rank 100 and 101 become 105 and 106

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The two limits and the sentence | A wrong limit, or a sentence that differs from the badges | Add one test with the 82 teams of **Acceptance**, and one for the sentence with 411 teams and with 409 teams. Run `uv run --with pytest --with beautifulsoup4 python -m pytest test_live_model.py test_build_site.py -q` in `tests` | All pass. The new tests fail on the code before the change | `build_site.py` |
| The page | A missing `BOOT.conf`, which stops all scripts of the page | Build the page in `WORK` with `uv run --with-requirements requirements.txt python build_site.py`. Open `docs/index.html` and read a team with a rank from 101 to 105, or run `rank(105)` in the console. Commit no file of `docs` | An outlined badge, and no error in the console | `build_site.py` |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The started run of `update.yml` passes. The live page has the new sentence | The run fails because of this change |

`MAIN` is `~/projects/tonight-d3wbb`. `WORK` is the worktree of the `spec/` branch. `HASH` is the pushed commit.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
    4. Run `gh workflow run update.yml -f mode=finals` in `MAIN`. A push does not start this workflow, which builds the page.
  - Check: the started run in `gh run list --workflow update.yml --limit 3` ends with `success`. Then the live page has `Teams ranked 26 to 105`

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the first check of **Validation**, and `git push origin HEAD:main`. Then start the workflow as in step 1.

## Results

- Pushed as `c25449e7fef35ff45216adb902ebb1c59094e9bf`. A second commit, `ef345af6d033272d528c34cae9f95a65815d85e4`, corrects `tests/test_card_files.py`
- The checks of **Validation** passed: 86 and 14 tests. In Chrome, the ranks 25, 26, 105, and 106 had a filled, an outlined, an outlined, and no badge
- Fault found after the first push: `tests/test_card_files.py` runs the functions of the page without `TEAMS`, and failed. The live page was not affected. The second commit gives the test `TEAMS=411`, and the test passes
- Run 53097338094 of `update.yml` ended with `success`, and the live page has `Teams ranked 26 to 105`

## Lessons

- [x] The search for the tests of the page script named two files and missed `tests/test_card_files.py`, which failed after the push. Goes to: `README.md`, which now says to run all tests after a change of the page script
