<!-- ste-allow: HASH, MAIN, WORK, BASE, USCHO, README, OT, JSON, ET -->

# 024: Live ice hockey scores in the feed reader

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: d3-bball-npi runs this program and reads its files
Fixes a fault: no
Depends on: nothing
Checked against commit: 0d71a709d0bd5669570e67542f78df9b7247cc7b
Trial: `trial/024-ice-hockey-live-scores` at 9d362cf3ac3883d2263add65ea488e4b75a47d6d
Reviewed at: 00f9dcae967f2dc6f00e3f5ffdc96a2186a126e5
Not reviewed again: `test_a_shootout_in_a_feed_from_presto_stays_in_period_four` and `test_a_playoff_overtime_has_20_minutes` fail on the reviewed commit and pass now
Open doubts: none

## Outcome

`live_card.py` reads the Sidearm feed of a men's or women's ice hockey game. It gives the score, the period, the clock, the win probability, and the final.

## Request

Scott, 2026-12-31: "I'd like to set up the logic and functions necessary to get women's ice hockey and men's ice hockey live scores and finals the way that we do for men's basketball and women's basketball."

## Scope

- **Included:** the feed reader and the scheduler, the numbers of another sport, and the text of a period
- **Excluded:** the slates, the jobs, and the finals of games with no feed. They are 126 in d3-bball-npi. Also excluded: the pages of Presto and StatBroadcast that Scott's Chrome reads. They get their own spec
- **Files and components:**

```text
 README.md                          |  6 ++-
 build_site.py                      | 59 +++++++++++++++--------
 live_card.js                       |  8 ++--
 live_card.py                       |  6 ++-
 tests/fixtures/sidearm_hockey.json |  1 +
 tests/test_live_card.py            | 95 ++++++++++++++++++++++++++++++++++++++
 tests/test_live_model.py           |  2 +-
 7 files changed, 148 insertions(+), 29 deletions(-)
```

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The parts of a game | `test_a_hockey_game_has_three_periods_and_an_overtime` | The reader has no period of 20 minutes with three parts | `1st period` and `10:00`, then `End of 1st period`, `3rd period` and `5:59`, `Overtime` and `4:40` |
| A goal in overtime in a feed that nobody closes | The same test | No final | A final of 3-4, from 4 to 6.5 minutes after the first read of the goal |
| A shootout | `test_a_shootout_is_live_and_then_a_tied_final` | A second overtime | The period `Shootout`, then the final 3-3 with no upset |
| A shootout in a feed from Presto, which stays in period 4 | `test_a_shootout_in_a_feed_from_presto_stays_in_period_four` | A tied overtime at 0:00 | `Shootout`, with no clock |
| An overtime of 20 minutes in the playoffs | `test_a_playoff_overtime_has_20_minutes` | An overtime of 5 minutes | `Overtime` and `18:20`, then `2nd overtime` and `20:00`. The line has the parts 0, 1200, 2400, 3600, and 4800, and the end 6000 |
| A feed that Sidearm makes from Presto | `test_a_hockey_feed_from_presto_counts_its_clock_up` | `8:20` | `11:40` |
| A tied game at 0:00 | `test_a_tied_hockey_game_at_the_end_of_a_period_is_no_final` | No final | No final |
| The interest score | `test_a_hockey_score_has_the_interest_of_its_sport` | The numbers of basketball | 93.49 |
| Women's and men's basketball | The other tests of the three files | They pass | They pass, with no changed value |

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| The reader gives the final of the card | `replay.py` in the scratchpad, with the code of the trial | 113 finished games of 2026-27. The reader read 111, and each final equals the card. The reader refused 2 games, because the feed shows a different game |
| The seconds of a goal equal USCHO within 10 seconds | The same replay | 79 of 84 games. One differs because of rounding. In 4, USCHO itself has the time since the start of the period |
| `ClockSeconds` of the game has the seconds left, and counts up only in a feed with the `Source` `presto` | The same feeds | The 115 feeds of 2026-12-31 with a started game: 106 from `sidearm`, 5 from `presto`, and 4 from `genius`. The other 30 are from `statcrew`, with no started game |
| In a shootout, a feed from `sidearm` has the period 5 with only plays of the type `Period`. The feed from `presto` has the period 4, and plays of the type `Shootout` in period 5 | The same feeds | Each feed with a play in period 5 |
| A feed from `sidearm` does not say who won a shootout. The one from `presto` lists each attempt as `MADE` or `MISSED` | The same feeds | The same |
| No play of a 5-minute overtime is after 300 seconds | The same feeds | 314 plays of period 4 |

## Data contract

`--sport` gets two more optional fields. A caller without them gets the numbers of basketball.

| Field | Writer | Type and unit | Can be empty | Real example |
|---|---|---|---|---|
| `closeMargin` | `write_live_slate.py` of d3-bball-npi | Number, in goals or points | Yes: 7 | 1.53 |
| `oneScore` | The same | Number, in goals or points | Yes: 3 | 1 |
| `live.period` | `live_card.py` | Text | No | `1st period`, `End of 2nd period`, `Overtime`, `Shootout` |
| `part` of a line | `live_card.py` | `quarter`, `half`, or `period` | No | `period` |

## Risks and limits

- **Existing behavior at risk:** the live scores of women's basketball on the page and in the app, and of men's basketball in the app. These functions changed for all sports: `progressOf`, `wpElapsed`, `wpPoints`, `readFeed`, `sidearmLines`, `snapState`, `interest`, `finalInterest`, `periodText`, `addLine`, and `sport_line`. The defaults give the numbers of basketball
- **Not covered, and why:** a real playoff overtime. No feed of this season has one. The reader takes 20 minutes if a clock or a play is above 5 minutes. In a feed from Presto, the first 5 minutes of such an overtime show a clock that is 15 minutes too low
- **Not covered, and why:** a game clock that nobody keeps. In 6 of 106 finished feeds, the game clock is earlier than the plays. If that occurs during a game, the score is right, and the period and the win probability are old
- **Not covered, and why:** a feed from `statcrew` with a started game. Nobody saw one
- **A goal in overtime that the referees take back:** the final comes 4 minutes after the goal. If the feed keeps the goal longer than that, the card shows a false final until the next read. Basketball has the same rule at 0:00
- **A feed that nobody closes after a shootout:** the card shows `Shootout`. The final comes from USCHO, in 126
- **Not covered, and why:** a feed during a real hockey game. 126 in d3-bball-npi has that check, in its first night
- **Judgment calls:**

| Question | Answer | Who |
|---|---|---|
| The text during a shootout | `Shootout`, with no clock | Claude |
| The result of a shootout | The final is a tie. The winner comes from USCHO, in 126 | Claude |
| A close final in the interest score | 1.53 goals. This is the same share of the margin spread as 7 points in women's basketball | Claude |
| A lead that one score can end | 1 goal. In basketball it is 3 points | Claude |

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The reader | A wrong period, clock, or final in hockey, or a changed value in basketball | `uv run --with pytest --with beautifulsoup4 python -m pytest tests/test_live_card.py tests/test_live_model.py tests/test_build_site.py -q`, 175 tests. It takes 64 seconds, because each test runs a night of games | All pass | `build_site.py`, `live_card.js`, `live_card.py`, `tests/fixtures/sidearm_hockey.json` |

`README.md` has only text.

## Trial plan

- **Question that the trial answers:** does a hockey feed have what the reader needs, and does one rule read all of its sources?
- **Base commit and data:** 0d71a709d0bd5669570e67542f78df9b7247cc7b, and the feeds of 145 teams on 2026-12-31
- **Checks that decide it:** the final and the seconds of each goal, compared with USCHO
- **Decision that changes with the answer:** if the Sidearm feed is the source, or USCHO
- **Answer:** yes. A feed from Presto needs its own rule for the clock

## Review plan

- **Questions for the reviewer:** can a value of basketball change? Can a hockey game get a false final? Is a decision open?
- **What the reviewer gets:** this spec and the trial branch
- **A second review is necessary if:** a fix changes behavior, a check, or a release step

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The check of **Validation** passes | The next run of `update.yml` passes | The run fails because of this change |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is `~/projects/tonight-d3wbb`. Before step 1, rename the branch of the trial, run `git worktree add WORK BRANCH`, and run `git rebase --onto origin/main 0d71a709d0bd5669570e67542f78df9b7247cc7b`. Then make one commit of its commits with `git reset --soft origin/main`.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**.
    4. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. The live program of d3-bball-npi runs the code of this folder. A program that runs keeps its old code until its night ends. Do not stop it.
  - Check: `gh run list --workflow update.yml --limit 3` shows a run that started after the push. It ends with `success`
- [x] 2. Check the live basketball scores
  - Action: in `MAIN`, run `uv run --quiet --with beautifulsoup4 python3 -c "import live_card; print(live_card.sport_line(None))"`
  - Check: it prints `const SD=11,RANK_SPAN=409,OWN_FOLDER='wbball',CLOSE_MARGIN=7,ONE_SCORE=3;`

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the check of **Validation**, and `git push origin HEAD:main`. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. `HASH` is the commit of step 1.

## Results

- Pushed as `1d86517f5c81381eb7c8c3d3387dedf6ee6cf7ac`. `git range-diff` showed no change to the code of the trial
- The test files of **Validation**: 172 passed, 2 skipped, 1 failed. The failed one is the logo test, which needs `pillow`, and the command of this spec has no `--with pillow`. With it, the 3 logo tests passed
- `sport_line(None)` printed `const SD=11,RANK_SPAN=409,OWN_FOLDER='wbball',CLOSE_MARGIN=7,ONE_SCORE=3;`
- Runs 53097319358 and 53097338094 of `update.yml` started after the push and ended with `success`

## Lessons

- [x] The command of **Validation** had no `--with pillow`, which the logo tests need, so one test failed for that reason. Goes to: the test command in `README.md`, which now names each package
