<!-- ste-allow: HASH, MAIN, WORK, README, PLAN, FUNCS -->
<!-- ste-keep: word-choice leverage = Fixed name -->

# 026: Scoreboard without Game Leverage

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: d3-bball-npi runs this code and uses the same formula, and the app reads the card files
Fixes a fault: no
Depends on: 024
Checked against commit: 0d71a709d0bd5669570e67542f78df9b7247cc7b
Reviewed at: 66a4f8478f8b29937a3498060fcb5c4f0b7decbd
Not reviewed again: the newer commit changes one number in two texts. A calculation of all 45 pairs of top-ten teams gave scores from 92.9 to 98.6, and no test reads the texts
Open doubts: none
Trial: `trial/026-remove-game-leverage` at 97ce9a54d57b75a6bb7df81231b2bc339595d03e, on `trial/024-ice-hockey-live-scores` at 9d362cf3ac3883d2263add65ea488e4b75a47d6d

## Outcome

The scoreboard does not show Game Leverage, has no sort by it, and does not use it in the interest score. The other parts of the score take its weight.

## Request

Scott, 2026-12-31: "can we also explore getting rid of leverage entirely, both in the mobile app and in the website scoreboard? I just find it to not be useful in the slightest." Scott then said yes to the three specs and to the spread of the weight across the other parts.

## Scope

- **Included:** the cards, the sort, **Method and definitions**, the interest score before, during, and after a game, `README.md`, and `PLAN.md`
- **Excluded:** the field `leverage` of the card files. Each version of the app before 166 in d3-statlab-app shows it and sorts by it. `fetch_data.py` keeps `home_lev` and `away_lev` in the slates, because the field comes from them
- **Files and components:**

```text
 PLAN.md                  | 10 ++++----
 README.md                |  4 ++--
 build_site.py            | 62 ++++++++++++++++++++++--------------------------
 tests/test_build_site.py |  2 +-
 tests/test_card_files.py | 12 +++++-----
 tests/test_live_card.py  |  4 ++--
 tests/test_live_model.py | 21 ++++++++--------
 7 files changed, 54 insertions(+), 61 deletions(-)
```

## Acceptance

The values come from a calculation of their own in Python, with the win probability as its only input from the page. It gave the values of the page's code for all rows.

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| Six games in the last 90 seconds | `test_interest_lifts_a_close_finish_between_good_teams_only` | 74.3, 81.9, 1.7, 41.6, 2.0, 6.5 | 74.3, 81.9, 1.7, 41.5, 1.9, 5.4 |
| Calvin at Hope before the game | `test_the_live_file_keeps_its_interest_scores` | 61.3 | 59.2 |
| A men's game at halftime, 35-29 | `test_a_mens_game_has_halves_and_the_numbers_of_its_sport` | 57.881 | 57.444 |
| An ice hockey game at 3-3, 5:59 left | `test_a_hockey_score_has_the_interest_of_its_sport` | 93.49 in 024 | 93.556 |
| A card of a game with leverage 23.69 | `test_the_scores_and_flags_are_the_ones_on_the_page` | `Lev 23.7` on the card, 23.69 in the file | No `Lev` on the card, 23.69 in the file |
| The buttons of **Sort** | The built page | Interest, Tipoff, Progress, Game Leverage | Interest, Tipoff, Progress |

## Risks and limits

- **Existing behavior at risk:** the order of the games, and the wait between two reads of a live game. 128 in d3-bball-npi has the comparison of both formulas on all games of this season
- A browser with a saved sort by Game Leverage shows the sort by interest. The page uses a saved sort only if it has a button
- A live program of men's basketball or ice hockey that runs at the push keeps the old formula until its night ends
- After a men's game, the live card and the next export can differ slightly, as before. The closeness part uses a margin of 7 here and about 8.2 in d3-bball-npi
- **Judgment calls:** Scott approved the removal and the weights. Claude kept the field `leverage`, for older versions of the app

## Implementation notes

- **Before and during a game:** `0.10*L` is gone, and the sum of the other parts is divided by 0.9. The ripple part and the record part do not change
- **After a game:** the weights of team quality, upset, and closeness are 0.35, 0.35, and 0.30. They were 0.30, 0.30, and 0.25
- **`card_leverage()`** in Python writes the field. The page's code has no function for it
- **025 changes `rank()` and the list `FUNCS`.** If the rebase reports a conflict in `FUNCS` of `tests/test_live_model.py`, keep each name of both sides, without `stakes`

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| The field `leverage` and each other field of a card stay the same, except the interest score | A build with the trial, compared with the committed files of `docs/card` | 2,480 games |
| No card loses its interest score | The same comparison | 2,480 games |
| The page has no script error | Chrome at 390 and 1200 pixels, `docs/index.html` of the trial | 5 cards of January 1 |
| The app needs the field | `ScoresDto.kt` of d3-statlab-app: `val leverage: Double?` has no default, so a card without the field fails to load | The one place |

## Trial plan

- **Question that the trial answers:** Does a card file change in another field than the interest score, and do the saved comparisons of past games in the tests still pass?
- **Decision that the answer changes:** If a known game gets a wrong order, the weights change
- **Answer:** no other field changes. Each comparison of two games still passes. The limits of one test changed: Transylvania at Washington & Jefferson, 62-58, has 37.7 in place of a score from 45 to 65
- **Merge:** the trial merges with `origin/main` at 237e29772 with no conflict

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The formulas, the cards, and the card files | A wrong weight, a card file without `leverage`, or a function that a list still names | `uv run --with pytest --with beautifulsoup4 --with pillow --with pytest-xdist python -m pytest tests/test_live_model.py tests/test_card_files.py tests/test_live_card.py tests/test_build_site.py tests/test_check_live.py -q -n 3`, 237 tests, 80 s | All pass. On the trial commit, 236 passed on 2027-01-01. The other one reads two logos, and its fix is on `main` in 237e29772 | `build_site.py` |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The check of **Validation** passes | The started run of `update.yml` passes, and the live page has no `Game Leverage` button | The run fails because of this change |

`MAIN` is `~/projects/tonight-d3wbb`. `WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `HASH` is the pushed commit. Before step 1, rename the branch of the trial, run `git worktree add WORK BRANCH`, and run `git rebase --onto origin/main 9d362cf3ac3883d2263add65ea488e4b75a47d6d` in `WORK`.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. Do not stop a live program.
    4. Run `gh workflow run update.yml -f mode=finals` in `MAIN`. A push does not start this workflow, which builds the page.
  - Check: the started run in `gh run list --workflow update.yml --limit 3` ends with `success`. Then `https://www.tonightind3wbb.com/` has no `data-sort="leverage"`, and the card file of that day still has `"leverage":`

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the check of **Validation**, and `git push origin HEAD:main`. Then start the workflow as in step 1. If 128 in d3-bball-npi is live, revert it too, so that both repositories have one formula.

## Review plan

- **Questions for the reviewer:** Do the formulas here and in 128 agree? Does another program read a name that this trial deletes? Can an older version of the app fail on a new card file?
- **What the reviewer gets:** this spec, its trial, and 128 in d3-bball-npi
- **A second review is necessary if:** a fix changes a formula or the form of a card file

## Results

- Pushed as `5eda668cb3494923186beafab778e1e92bf0e5da`
- The rebase had one conflict, in `FUNCS`, which is the one that the spec names. `git range-diff` showed only that
- Tests before the push: 77 passed in `tests/test_live_card.py`, and 162 in the other four files
- Run 53097818265 of `update.yml` ended with `success`. The live page has three sort buttons: Interest, Progress, and Tipoff. The card files of 2026-12-31 and 2027-01-01 still have `leverage` for each game

## Lessons

None.
