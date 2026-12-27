<!-- ste-allow: API, JSON, WORK, HASH -->

# 010: Saved finals only from the right game

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: the change decides which scores the site saves as finals
Depends on: nothing
Checked against commit: a2b61e27789c046f2511e14009d43ab2589e5bb2
Open doubts: none
Trial: `trial/010-saved-scores-of-the-right-game` at 91ac0c0aeaa28790015e86279b965e8d14085706
Reviewed at: 71f94969c64e49008dbaaea8044094e7c68fee51
Not reviewed again: `test_a_final_from_the_clock_is_read_again_and_goes_when_play_goes_on` and `test_a_full_run_keeps_the_final_from_the_clock_and_its_state` fail on the reviewed commit and pass now. They cover each line that changed.

## Outcome

A saved final never comes from the feed of another game. If play goes on after a final from a clock at 0:00, the final goes away.

## Scope

- **Included:** `feed_is_game()`, `find_sibling()`, `sidearm_over()`, `line_last()`, and `record_finals()` in `fetch_data.py`. Also `lineLast()` in `build_site.py`, `games_pending()` in `tools/dispatch_finals.sh`, and two sentences of `README.md`
- **Excluded:** the rules of the live scores, which spec 009 changed. Its code is on `main`
- **Files and components:** `README.md`, `build_site.py`, `fetch_data.py`, `tests/test_fetch_data.py`, `tests/test_live_model.py`, `tools/dispatch_finals.sh`

## Acceptance

The five faults are on `origin/main`:

1. `feed_is_game()` accepts a feed if one last name of each team is in the box score.
2. `sidearm_over()` gives a final at the first read with a leader and a last play at 0:00. A corrected shot can still follow.
3. If the last play is above 0:00, `sidearm_over()` waits until the crew closes the feed. Some crews never do.
4. Some Presto pages have the whole name in the field for the last name. `line_last()` then gives `laylaverbit`, which is on no roster. In 154 of 1,956 box scores, no name of one side matches. The rule of 009 alone rejects these games.
5. `find_sibling()` looks for the game on another court's feed. It compares only the team names, and one name is enough.

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The box score of the right game, for the 1,956 women's games of 2026-27 | The function on each box score | 1,817 are accepted | 1,956 are accepted |
| Box scores of other games of the same day | 157,272 pairs | 4,275 are accepted | 0 are accepted |
| Box scores of earlier games of one of the teams | 17,186 pairs | 2,834 are accepted | 0 are accepted |
| The page and the saved finals have the same rule | Both functions on 9,065 of these pairs | The rules are different | 0 different answers |
| Millikin vs Augsburg in the feed of Methodist at Averett | `test_shared_last_names_do_not_make_another_game_ours` | The feed counts | The feed does not count |
| A clock at 0:00 in the last period, with the last play at 0:03 | `test_a_clock_at_zero_is_a_final_in_a_pass_four_minutes_later` | Never a final | A final in a pass at least 4 minutes later |
| 64-38 at 0:00, then 66-38 | `test_a_game_that_goes_on_after_a_clock_at_zero_is_no_final` | The test stops with an error | No final until the score stays the same for 4 minutes |
| A feed stops at 0:00 for 5 minutes, then play goes on until 84-58 | `test_a_final_from_the_clock_is_read_again_and_goes_when_play_goes_on` | No final until 84-58, but also none if the feed stays at 0:00 | 80-58, then no final, then 84-58. If the feed stays at 0:00, 80-58 stays |
| After a final from the clock, the crew adds the end of the game as a play, or starts the host's next game | The same test | The final needs a last play at 0:00 | 80-58 stays |
| A full run after a final from the clock | `test_a_full_run_keeps_the_final_from_the_clock_and_its_state` | The key `clock_end` does not exist | The final and `clock_end` stay |
| The last game of an afternoon has a final from the clock | `test_a_pass_starts_for_a_game_whose_final_came_from_the_clock` | No pass starts | A pass starts, up to 4 hours after tipoff |
| Another court's feed with one of our team names and other players | `test_another_courts_feed_with_other_players_gives_no_final` | 80-58 is saved | No final |
| A feed that says the game is complete | `test_a_complete_feed_is_a_final_at_once` | A final at once. The test itself stops with an error: the function has a new parameter | A final at once |
| A whole name in the field for the last name | `test_a_whole_name_in_the_last_name_field_still_matches_the_roster`, in both test files | The name does not match | The name matches |

## Risks and limits

- **Existing behavior at risk:** a right feed that the new rule rejects. The game then waits for its box score page. The data has no such game.
- **A later final:** a feed that the crew never closes gives its final one pass later. `tools/dispatch_finals.sh` starts a pass about every 5 minutes.
- **A feed that moves on in the 4 minutes:** the final then waits for a score on a schedule page. Without one, it waits for the box score page, 2.5 hours after tipoff. On `origin/main`, a last play at 0:00 gives the final at the first read.
- **A feed that stops at 0:00 for more than 19 minutes:** its final stays, also if play goes on later. `live_card.py` has the same limit.
- **An open page:** it keeps a final that goes away until the reader loads the page again. `refreshSlate()` skips a game with a final, on `origin/main` too.
- **A roster that is missing:** if only one roster is known, an earlier game of that team can count. This limit exists now too.
- **The list of regulars with no minutes:** it also uses `line_last()` and `lineLast()`. A box score line "De La Cruz" now matches a regular with that last name, so the page no longer lists that player.
- **Not covered, and why:** a real feed during a game. The next women's games are on 2026-12-28. The rule for the clock already runs on the page and in `live_card.py`.
- **Judgment calls,** all by Claude: the shares of 40% and 30% and the 4 minutes are the numbers of spec 009. The 15 minutes of new reads are the number of `live_card.js`. A test compares each number with the other file.

## Implementation notes

The code is in the trial branch, in three commits on `main`. The slate's game has the new key `clock_end` from the first read at 0:00 until its box score is final. The key can stay in a game that got its final from a schedule page. No page reads it.

## Validation

| Check | Fault that it finds | Command or observation | Expected result | What it reads |
|---|---|---|---|---|
| The saved finals | A final of another game, an early final, or a right game with no final | `uv run --with beautifulsoup4 --with pytest --with pillow python3 -m pytest -q tests/test_fetch_data.py`, 12 seconds | 191 passed | `fetch_data.py`, `tools/dispatch_finals.sh`, `tests/test_fetch_data.py` |
| The page | A right feed that the page rejects | The same command with `tests/test_live_model.py`, 30 seconds | 83 passed | `build_site.py`, `tests/test_live_model.py` |
| The live score program, which uses `lineLast()` | A live score that disappears | The same command with `tests/test_live_card.py`, 95 seconds | All pass | `build_site.py` |
| The start of the live program | `tools/dispatch_finals.sh` stops with an error | The same command with `tests/test_start_live_card.py`, 6 seconds | 8 passed | `tools/dispatch_finals.sh` |
| The text of the README | The README still says that a live score counts for 1 hour | `grep -c "for 1 hour with no new read" README.md` | 0 | `README.md` |

A search for the changed functions and scripts in the 11 test files finds these files. The other test files read none of them.

## Trial plan

- **Question that the trial answers:** Does the rule of spec 009 work with the names that `fetch_data.py` reads?
- **Decision that the answer changes:** the rule of `feed_is_game()`
- **Answer:** only with the last word of each last name. Without it, the rule rejects 154 right games

## Review plan

- **Questions for the reviewer:**
  - Can a game stay without a saved final that it gets now?
  - Can a wrong final still be saved from a Sidearm feed?
  - Can the new key `clock_end` stop a pass or break the page?
- **What the reviewer gets:** this spec, the trial branch, and the output of the comparison
- **A second review is necessary if:** a fix changes the rule or the time of a final

## Steps

Do not start them while `lsof -t logs/live_card_state.lock` prints a process.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push the commit of tonight-d3wbb to `main` | Not needed: routine release | The checks of **Validation** pass | `git merge-base --is-ancestor HEAD origin/main` exits 0 | The run of `update.yml` fails |

- [x] 1. Push the code
  - Action: `WORK` is the worktree of `spec/010-saved-scores-of-the-right-game`. In `WORK`, run `git fetch origin` and `git rebase --onto origin/main a2b61e27789c046f2511e14009d43ab2589e5bb2`. Run the first two checks of **Validation**, then `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`. Then build the page again: `gh workflow run update.yml -R scottpeterson/tonight-d3wbb -f mode=finals`, and wait for the run
  - Check: the run passes. It also passes if `fetch_data.py` stops with an error. For that reason, read `data/data.json` of `origin/main`. `fetched_at` is after the push, and `errors` has no `TypeError`, `KeyError`, `AttributeError`, or `ValueError`. After `git fetch`, `git show origin/main:fetch_data.py | grep -c OUR_SHARE_NAMED` prints 2. `python3 -B specs/unimplemented/010-data/compare_finals.py HASH origin/main` exits 0: the run changed no saved final. `HASH` is the commit of the push. If a final changed, compare it with the box score page of the school. If the new final is wrong, do **Rollback**

## Rollback

In a worktree of `main`, run `git revert --no-edit HASH` and the first two checks of **Validation**. Then run `git push origin HEAD:main` and the `gh workflow run` command of step 1. In the main checkout, run `git merge --ff-only origin/main`.

## Cleanup

| What the work starts or creates | How to stop or delete it | How to confirm it is gone |
|---|---|---|
| `WORK` and its branch | `git worktree remove WORK`, then `git branch -d spec/010-saved-scores-of-the-right-game` | `git worktree list` |

## Results

- `HASH`: `ec949d999d52d46cde3397c040b951189ecc436b`
- The rebase changed no line of the code. The checks gave 191, 83, 49, and 8 passed. The README has the old sentence 0 times
- The run 52038364497 of `update.yml` passed. In `data/data.json`, `fetched_at` is 20 seconds after the start of the run, and `errors` is empty
- `fetch_data.py` of `origin/main` has `OUR_SHARE_NAMED` in 2 lines
- `compare_finals.py` exits 0: 1,990 finals before, 1,990 after, and 0 changed

## Lessons

None.
