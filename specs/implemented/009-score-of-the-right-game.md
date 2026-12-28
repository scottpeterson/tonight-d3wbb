<!-- ste-allow: API, JSON, ET -->

# 009: Live scores only from the right game

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: real data is necessary to choose the rule that accepts a feed, and the web page and the phone app use it
Depends on: nothing
Checked against commit: 5d3985b278ad9e07f8a63fef2451a34ae7213bf5
Open doubts: none
Trial: `trial/009-score-of-the-right-game` at 2db303a4a8e80a83a0013d6187bc2c240aa0092a
Reviewed at: bfff39c0fe8c9a1b7f65cbfa38942eeee7fa9443
Not reviewed again: test_an_old_feed_gives_no_score_when_a_roster_is_missing fails on the reviewed code and passes now. The other change is in a test

## Outcome

A live game does not show the score of another game. It becomes final a few minutes after its end, and not before its end. The program reads each game as often as the page does, but during a game it waits 30 minutes at most.

## Scope

- **Included:** `feedIsGame()`, the rule for a final in `readFeed()`, the time between two reads in `live_card.py`, and the text of the notification
- **Excluded:** `feed_is_game()` in `fetch_data.py`. Spec 010 has the same fault there. It also has the wait of 4 minutes for the saved finals
- **Files and components:** `README.md`, `build_site.py`, `live_card.js`, `live_card.py`, `tools/start_live_card.sh`, `tests/fixtures/shared_last_names.json`, `tests/test_live_card.py`, `tests/test_live_model.py`, `tests/test_start_live_card.py`

## Acceptance

The five faults are on `origin/main`:

1. `feedIsGame()` accepts a feed if one last name of each team is in the box score. Two common last names in another game are enough.
2. `readFeed()` reads a game as over at 0:00 of the last period with a leader. Play can still go on then. `sidearm_over()` in `fetch_data.py` also needs the newest play at 0:00.
3. A shot at the end can be corrected, and overtime follows. `live_card.py` keeps the score before overtime as a final.
4. `live_card.js` reads each game in progress every 2 minutes (`MAX_WAIT_MS`). Scott decided on 2026-12-26 that the interest score sets that time, as on the page.
5. `tools/start_live_card.sh` always names `logs/live_card.log`, also for a program with another log folder.

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| Box scores of other games, with the 1,956 women's and 1,921 men's games of 2026-27 | The function on wrong pairs: games of one day, the same schools in the other sport, earlier games of a team | 9,403 women's and 21,787 men's pairs are accepted | 0 women's pairs and 1 men's pair |
| The box score of the right game | The same data | 0 are rejected | 0 are rejected |
| Millikin vs Augsburg in the feed of Methodist at Averett | `test_shared_last_names_do_not_make_another_game_ours` | The score counts | The score does not count |
| 0:00 in the 4th quarter, and new plays still come | `test_a_clock_at_zero_while_play_goes_on_is_not_the_end` | `final` | `live` |
| A shot at the end, a correction, then overtime | `test_a_shot_at_the_end_and_then_overtime_is_no_final` | `final` with 60-61 | `live`, then the score after overtime |
| The crew never closes the feed, and the last play is at 0:03 | `test_an_unclosed_game_is_final_when_its_last_play_was_before_the_end` | `final` at the first read | `live`, then `final` after 4 minutes |
| An old feed at 0:00 in the first 45 minutes, for a game with a missing roster | `test_an_old_feed_gives_no_score_when_a_roster_is_missing` | No score | No score |
| Two reads of a game with a low interest score | `test_the_interest_of_a_game_sets_the_time_between_its_reads` | 2 minutes apart | 29 to 31 minutes apart. A game with a high score: 3 to 5 minutes |
| A fault of a program with another log folder | `test_the_notification_names_the_log_that_has_the_fault` | The text names `logs/live_card.log` | The text names the log of that folder |

## Risks and limits

- **Existing behavior at risk:** a right feed that the new rule rejects. Its game then shows no live score. In the first five players of each side, the rule rejects 2 women's games, and the old rule 1. The next read checks the feed again.
- **A box score with wrong names:** two games of 2026-12-19 listed players of one team under the names of the other. Each passes only if the feed names both teams.
- **The one wrong men's pair:** Monmouth vs Westminster (MO) accepts Illinois College vs Westminster (MO). "Illinois College" fits a name of Monmouth.
- **A roster that is missing:** if only one roster is known, an earlier game of that team can count. 57 home and 57 away rosters are missing or short in 2,023 games. This limit exists now too.
- **The saved finals of the site:** `sidearm_over()` in `fetch_data.py` accepts 0:00 with no wait until spec 010 is `Done`. The page and the program take a saved final, so a corrected shot can still give a wrong final from there.
- **A late correction:** the program reads a game for 15 more minutes after a final from the clock. The page does not. A correction after that time comes only from the saved final, and an open page shows it after a reload.
- **A feed that moves on in the 4 minutes:** the game says "Final pending" until the site saves its final.
- **A game with a low interest score:** up to 30 minutes can pass between two reads. The final then also comes later: up to 15 minutes later after the expected end. Until spec 086 in d3-bball-npi is `Done`, the API deletes a live score that is an hour old.
- **Names:** `rosterHits()` uses the last word of a name. "Jr.", "III", and "De La Cruz" never match. With one or two listed players, a right game can wait for its next read.
- **Not covered, and why:** a real feed during a game. The next women's games are on 2026-12-28, and step 2 reads them.
- **Judgment calls,** all by Claude:
  - A side is our team if more than 40% of its players are on our roster. If the feed names both teams, 30% is enough. In the data, a right side has 50% or more, except in the two games with wrong names. A wrong side has 38% at most.
  - A final from the clock needs the same score and the same newest play in a read at least 4 minutes later. In 1,561 of 1,827 women's box scores, the last play is above 0:00, so a play at 0:00 is not necessary. A feed that says the game is complete gives a final at once.

## Implementation notes

The code is in the trial branch. It is three commits on the trial of 008. The commit c8606eb1db508f2f1f0a0b9d51dda05d4f1b27dc on `main` has the same change as that trial.

- `clockFinal()` is in the script of the page, and `live_card.js` uses the same function. The page keeps the time of the first read in memory. The program keeps it in the state file, so a restart does not lose it.
- `nextCheck()` reads the game again after the 4 minutes.
- `afterFinal()` in `live_card.js` reads the game for 15 more minutes. If the game goes on, its status changes from `final` to `live`.
- A program that sends the card files must accept that change. `tools/api_sync.py` of d3-bball-npi sends each changed file.

## Validation

| Check | Fault that it finds | Command or observation | Expected result | What it reads |
|---|---|---|---|---|
| The rule and the clock on the page | A feed of another game that counts, or a right one that does not | `uv run --with beautifulsoup4 --with pytest --with pillow python3 -m pytest -q tests/test_live_model.py`, 29 seconds | 82 passed | `build_site.py`, `tests/test_live_model.py`, `tests/fixtures/shared_last_names.json` |
| The program and its start script | An early final, a final that stays wrong, or a program that never stops | The same command with `tests/test_live_card.py tests/test_start_live_card.py`, 95 seconds | 57 passed | `live_card.py`, `live_card.js`, `tools/start_live_card.sh`, `tests/test_live_card.py`, `tests/test_start_live_card.py` |
| The text of the README | The README has the old rule | `grep -c "at least 4 minutes apart" README.md` | 1 | `README.md` |

## Trial plan

- **Question that the trial answers:** Which rule rejects the box scores of other games and accepts each right one?
- **Decision that the answer changes:** the rule of `feedIsGame()`
- **Answer:** a share of the players. A count of names is not enough: with 3 names, 72 earlier men's games still count

## Review plan

- **Questions for the reviewer:**
  - Can a right game stay without a score, or stay `live` after its end?
  - Can a wrong final stay in the card file?
  - Does the program still stop at the end of the night?
- **What the reviewer gets:** this spec, the trial branch, and the tables of the trial
- **A second review is necessary if:** a fix changes the rule or the time of a final

## Steps

Do not start them while `lsof -t logs/live_card_state.lock` prints a process. That program keeps the old code until its night ends.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push the commit of tonight-d3wbb to `main` | Not needed: routine release | The checks of **Validation** pass | `git merge-base --is-ancestor HEAD origin/main` exits 0 | The run of `update.yml` fails |

- [x] 1. Push the code
  - Action: `WORK` is the worktree of `spec/009-score-of-the-right-game`, which step 2 of the implementation made. In `WORK`, run `git fetch origin` and `git rebase --onto origin/main 5d3985b278ad9e07f8a63fef2451a34ae7213bf5`. Run the first two checks of **Validation**, then `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`. `tools/dispatch_finals.sh` starts the program from there. Then build the page again: `gh workflow run update.yml -R scottpeterson/tonight-d3wbb -f mode=finals`, and wait for the run
  - Check: `grep -c afterFinal live_card.js` in the main checkout prints 2 or more. After `git fetch`, `git show origin/main:docs/index.html | grep -c OUR_SHARE` prints 1 or more (now 0)
- [x] 2. Look at the first night with games
  - Action: 30 minutes after the first tipoff of 2026-12-28, read `live-card/card/2026-12-28.json` and `logs/live_card.log`
  - Check: each game that its school's page shows in progress has the score of that page. The log has no fault

## Rollback

In a worktree of `main`, run `git revert --no-edit HASH` and the first two checks of **Validation**. Then run `git push origin HEAD:main` and the `gh workflow run` command of step 1. In the main checkout, run `git merge --ff-only origin/main`, then `lsof -t logs/live_card_state.lock | xargs kill`. The next run of `tools/dispatch_finals.sh` starts the old code.

## Results

- `HASH`: `a4d559bf1dcced0f734144ab20e6ccd561f00664`
- The code of spec 008 was on `main`, and only its look at the games of 2026-12-28 was open. Scott, 2026-12-26: "We don't need to wait for Dec 28! We can't wait." For that reason, this spec started before 008 was `Done`, and its **Depends on** line changed
- The rebase changed no line of the code. The first check gave 82 passed, the second gave 57 passed, and the third gave 1
- The run 52036290474 of `update.yml` passed. `docs/index.html` has `OUR_SHARE` in 2 lines, and `live_card.js` of the main checkout has `afterFinal` in 2 lines
- No live program ran during the push
- Scott, 2026-12-27: "Can we keep most of the current logic but reduce some of the longest potential time durations between updates just a little?" Claude chose 30 minutes. Commit `4d22cfbcb008d67700240657d8a8635f4f288cc0` added the limit: `test_live_card.py` gave 49 passed, and the changed test failed on the old code. Before it, the longest wait was 60 minutes or more
- Step 2, 2026-12-28: three games had the score of their feeds. At 18:41:47 UTC, Amherst 27, LaGrange 12 on `www.tonightind3wbb.com` was the score of the school's feed. At 19:03:13 UTC, Ripon 36, UW-Platteville 33 (7:00, 3rd quarter) in the live card file was the score of the feed at 19:03:15. At 19:05:03 UTC, DePauw 7, Mount St. Joseph 2 was the score of the feed at 19:05:04, with a clock of 6:08. `logs/live_card.log` has 0 lines with `fault` and 0 with `TypeError`
