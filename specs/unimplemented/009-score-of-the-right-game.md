<!-- ste-allow: API, JSON, ET -->

# 009: Live scores only from the right game

Status: Draft
Repository: tonight-d3wbb
Level: Full
Level because: real data is necessary to choose the rule that accepts a feed, and the web page and the phone app use it
Depends on: 008
Checked against commit: 5d3985b278ad9e07f8a63fef2451a34ae7213bf5
Open doubts: none
Trial: `trial/009-score-of-the-right-game` at 79f9671ca3ab6ed402d48f1567248bed372db7b7

**Draft because:** a reviewer reads the spec and the branch now. Claude then corrects the findings.

## Outcome

A game never shows the score of another game. It becomes final only when it is over.

## Scope

- **Included:** `feedIsGame()`, the rule for a final in `readFeed()`, the final in `live_card.py`, and the text of the notification
- **Excluded:** `feed_is_game()` in `fetch_data.py`. Spec 010 has the same fault there
- **Files and components:** `README.md`, `build_site.py`, `live_card.js`, `live_card.py`, `tools/start_live_card.sh`, `tests/fixtures/shared_last_names.json`, `tests/test_live_card.py`, `tests/test_live_model.py`, `tests/test_start_live_card.py`

## Acceptance

The four faults are on `origin/main`:

1. `feedIsGame()` accepts a feed if one last name of each team is in the box score. Two common last names in another game are enough.
2. `readFeed()` reads a game as over at 0:00 of the last period with a leader. Play can still go on then. `sidearm_over()` in `fetch_data.py` also needs the newest play at 0:00.
3. A shot at the end can be corrected, and overtime follows. `live_card.py` keeps the score before overtime as a final.
4. `tools/start_live_card.sh` always names `logs/live_card.log`, also for a program with another log folder.

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| Box scores of other games, with the 1,956 women's and 1,921 men's games of 2026-27 | The function on three kinds of wrong pairs: games of one day, the same schools in the other sport, and earlier games of a team | 9,403 women's and 21,787 men's pairs are accepted | 0 women's pairs and 1 men's pair |
| The box score of the right game | The same data | 0 are rejected | 0 are rejected |
| Millikin vs Augsburg in the feed of Methodist at Averett | `test_shared_last_names_do_not_make_another_game_ours` | The score counts | The score does not count |
| 0:00 in the 4th quarter, and the newest play is not at 0:00 | `test_a_clock_at_zero_while_play_goes_on_is_not_the_end` | `final` | `live` |
| A shot at the end, a correction, then overtime | `test_a_shot_at_the_end_and_then_overtime_is_no_final` | `final` with 60-61 | `live`, then the score after overtime |
| A fault of a program with another log folder | `test_the_notification_names_the_log_that_has_the_fault` | The text names `logs/live_card.log` | The text names the log of that folder |

## Risks and limits

- **Existing behavior at risk:** a right feed that the new rule rejects. Its game then shows no live score. In the first five players of each side, the rule rejects 2 women's games, and the old rule 1. The next read checks the feed again.
- **A box score with wrong names:** two games of 2026-12-19 listed players of one team under the names of the other. Each passes only if the feed names both teams.
- **The one wrong men's pair:** Monmouth vs Westminster (MO) accepts Illinois College vs Westminster (MO). "Illinois College" fits a name of Monmouth.
- **A roster that is missing:** if only one roster is known, an earlier game of that team can count. 57 home and 57 away rosters are missing or short in 2,023 games. This limit exists now too.
- **The web page:** it reads a game as final at 0:00 with no wait of 4 minutes. A corrected shot can then give a wrong final on an open page. The saved scores of the site correct it.
- **Not covered, and why:** a real feed during a game. The next women's games are on 2026-12-28, and step 2 reads them.
- **Judgment calls,** all by Claude:
  - A side is our team if more than 40% of its players are on our roster. If the feed names both teams, 30% is enough. In the data, a right side has 50% or more, except in the two games with wrong names. A wrong side has 38% at most.
  - A final from the clock needs the same score in a read at least 4 minutes later. A feed that says the game is complete gives a final at once.

## Implementation notes

The code is in the trial branch. It is one commit on the trial of 008. The commit c8606eb1db508f2f1f0a0b9d51dda05d4f1b27dc on `main` has the same change as that trial.

- `readFeed()` returns `byClock` with a final that comes only from the clock. The page ignores it.
- `live_card.js` keeps the time of the first such read in the state file, so a restart does not lose it. After a final from the clock, the program reads the game for 15 more minutes. If the game goes on, its status changes from `final` to `live`.
- A program that sends the card files must accept that change. `tools/api_sync.py` of d3-bball-npi sends each changed file.

## Validation

| Check | Fault that it finds | Command or observation | Expected result | What it reads |
|---|---|---|---|---|
| The rule and the clock on the page | A feed of another game that counts, or a right one that does not | `uv run --with beautifulsoup4 --with pytest --with pillow python3 -m pytest -q tests/test_live_model.py`, 31 seconds | 81 passed | `build_site.py`, `tests/test_live_model.py`, `tests/fixtures/shared_last_names.json` |
| The program and its start script | An early final, a final that stays wrong, or a program that never stops | The same command with `tests/test_live_card.py tests/test_start_live_card.py`, 95 seconds | 53 passed | `live_card.py`, `live_card.js`, `tools/start_live_card.sh`, `tests/test_live_card.py`, `tests/test_start_live_card.py` |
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
| Push the commit of tonight-d3wbb to `main` | Not needed: routine release | The checks of **Validation** pass | `git merge-base --is-ancestor HEAD origin/main` exits 0 | CI fails |

- [ ] 1. Push the code
  - Action: run `git worktree add WORK spec/009-score-of-the-right-game`, with `WORK` as a new folder in the scratchpad. In `WORK`, run `git fetch origin` and `git rebase --onto origin/main 5d3985b278ad9e07f8a63fef2451a34ae7213bf5`. Run the first two checks of **Validation**, then `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`. `tools/dispatch_finals.sh` starts the program from there.
  - Check: `grep -c CLOCK_FINAL_MS live_card.js` in the main checkout prints 3 or more
- [ ] 2. Look at the first night with games
  - Action: 30 minutes after the first tipoff of 2026-12-28, read `live-card/card/2026-12-28.json` and `logs/live_card.log`
  - Check: each game that its school's page shows in progress has the score of that page. The log has no fault

## Rollback

In a worktree of `main`, run `git revert --no-edit HASH` and the first two checks of **Validation**. Then run `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`, then `lsof -t logs/live_card_state.lock | xargs kill`. The next run of `tools/dispatch_finals.sh` starts the old code.
