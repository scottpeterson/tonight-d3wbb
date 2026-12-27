<!-- ste-allow: HASH, SUNY -->

# 012: Smooth win probability line

Status: Done
Repository: tonight-d3wbb
Level: Short
Depends on: none
Checked against commit: 040138656c9d39b558b8cf9b7206253c4678ac04
Open doubts: none
Trial: none, Short spec

## Outcome

The win probability line of the website has fewer small jumps in the first 35 minutes. The last 5 minutes and the overtimes show each change exactly. The phone app draws a finished game with the same rule.

## Request

Scott, 2026-12-26: "Should we smooth the win probability graph line? I know the actual win prob jumps at discrete events but visually I think it would look better if some of the current jaggedness was smoothed?" Scott then chose line C from three pictures: "C is great".

## Scope

- **Included:** `wpSmooth()`, new, and its call in `wpPaint()` of `build_site.py`. `wpPaint()` draws the chart of the dialog and of the shared picture
- **Excluded:** the values. `wpPoints()` does not change, so the sentence below the chart and the dot have the exact chance
- **Files and components:**

```text
 build_site.py            | 19 +++++++++++++++++--
 tests/test_live_model.py | 24 +++++++++++++++++++++++-
```

## Acceptance

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A chance that jumps between 40% and 60% each 15 seconds | `test_drawn_line_has_no_small_jumps_early_and_stays_exact_at_the_end` | `wpSmooth` does not exist | From minute 5 to minute 21, the line is within 1 point of 50%. From minute 35 on, and in overtime, each point is exact |
| A game in progress after 20 minutes | `test_drawn_line_of_a_game_in_progress_ends_at_the_latest_chance` | `wpSmooth` does not exist | The points of the last 2.5 minutes are exact. The line ends at the latest chance |
| A game at tipoff | Same test | `wpSmooth` does not exist | The line is the one point at tipoff |
| A reader opens the chart of Emory vs DePauw, 2026-12-20 | The dialog in Chrome at 390 pixels, in light and in dark | Small jumps before halftime | A smooth line before halftime. Both large swings of the end and the overtime stay |

## Implementation notes

Apply `012-data/012.patch` with `git apply`.

- `smoothed()` in `SmoothLine.kt` of the phone app is the source of the rule. Each of 149 points is an average of the chances near it, with a normal distribution. Its spread is 50 seconds of a 40-minute game. The spread shrinks to 0 in the 12 minutes before the exact part.
- The app draws only finished games with this rule. The website also draws a game in progress. There, the time played replaces the 40 minutes, so the last eighth of the time played is exact. The line then always ends at the dot. This is Claude's choice.

## Risks and limits

- **A game in progress:** the exact part moves with the game. The line of an earlier minute can get smoother at the next read of the score.
- **No automated check of the drawing:** no test draws the chart. Claude read the pictures.
- Claude ran the rule on 120 finished games of 2026-12-18 to 2026-12-22, all that have plays and a chance. In each game, the last 5 minutes are exact, the times are in order, and no point is outside the range of the real chances. The longest calculation took 0.5 milliseconds.

## Validation

| Check | Fault that it finds | Command, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The rule, and the exact points that it starts from | A changed end of the line, or a chance that moved from its time | `uv run --with beautifulsoup4 --with pytest --with pillow python3 -m pytest -q tests/test_build_site.py tests/test_live_model.py`, 98 tests, 47 seconds | All pass | `build_site.py` and `tests/test_live_model.py` |

`git grep -l -e wpPoints -e wpPaint -e wpCurve -- tests` prints one file, `tests/test_live_model.py`.

## Pictures read

- `012-data/chart.png`: seven dialogs from left to right. Emory vs DePauw before and after, Messiah vs SUNY Cortland before and after, Emory vs DePauw in progress before and after, and the first game after the change in dark. In each new chart, the line has no small jumps before halftime. The dot is at the end of the line. The sentence below each pair is equal

## Steps

Do not start them while `lsof -t logs/live_card_state.lock` prints a process.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push the commit of tonight-d3wbb to `main` | Not needed: routine release | The check of **Validation** passes | `git merge-base --is-ancestor HEAD origin/main` exits 0 | The run of `update.yml` fails |

- [x] 1. Push the code and build the page
  - Action: in a worktree of `spec/012-smooth-win-probability-line`, apply the patch and run the check of **Validation**. A local build also changes files in `docs/`. Commit `build_site.py` and `tests/test_live_model.py` only. Run `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`. Then run `gh workflow run update.yml -R scottpeterson/tonight-d3wbb -f mode=finals` and wait for the run
  - Check: the run passes. After `git fetch`, `git show origin/main:docs/index.html | grep -cF "wpSmooth(pts,reg*len)"` prints 1

## Rollback

In a worktree of `main`, run `git revert --no-edit HASH` and `git push origin HEAD:main`. `HASH` is the commit of step 1. If the revert has a conflict in `docs/`, keep the version of `main`. Then run `gh workflow run update.yml -R scottpeterson/tonight-d3wbb -f mode=finals`.

## Results

`HASH` is `09d689fc8a642283b09b568d293d5b001ab0b0fe`.

- The patch applied with no conflict. The commit has the 2 files of **Scope**.
- 98 tests passed in 31 seconds.
- Run 52080949183 of `update.yml` passed. The built page and the live page each have `wpSmooth(pts,reg*len)` one time.
