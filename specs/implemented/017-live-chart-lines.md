<!-- ste-allow: MAIN, WORK, HASH, NYU, OT, UTC -->

# 017: Win probability line during a game

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: the phone app reads the file that this program writes
Depends on: 016
Checked against commit: 644944df9a1e180891c167478aba8e0f3abe9441
Open doubts: none
Reviewed at: 644944df9a1e180891c167478aba8e0f3abe9441
Trial: none, the page already calculates the points, and the change writes them to a file

## Outcome

A file has the win probability line of each game whose Sidearm feed lists its plays, from the first score to the final. The phone app can then draw the chart during the game.

## Scope

- **Included:** the new file `lines/DATE.json` in the output folder of `live_card.py`, for the women's and the men's program
- **Excluded:** a game with only a score, from Presto or StatBroadcast. No feed lists its plays, and the website has no live chart for it
- **Excluded:** the card file and the website. Spec 103 in d3-bball-npi tells the app which games have a line
- **Files and components:** `live_card.py`, `live_card.js`, `README.md`, `tests/test_live_card.py`

## Acceptance

The test game is Brandeis at NYU of `tests/test_live_card.py`, with the night `NIGHT`. Its feed always has the 74 scoring plays of the whole game.

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| 44-41 with 6:40 left in the 3rd quarter | The game in `lines/2026-02-28.json` at minute 75 | No file | `part` is `quarter`, `regulation` 4, `starts` `[0, 600, 1200, 1800]`, `end` 2400, `score` `[44, 41]`, `complete` `false`. 54 points: the first two are `[0, 0.898]` and `[69, 0.925]`, and the last is `[1400, 0.893]` |
| Overtime, 64-66 with 2:30 left | The same file at minute 114 | No file | `starts` ends with 2400, `end` is 2700, and the last point is `[2550, 0]` |
| The final, 66-71 after overtime | The same file at the end | No file | `complete` is `true`, `score` is `[66, 71]`, and the last point is `[2700, 0]` |
| A restart after minute 75, with no answer from the feed | The file after the restart | No file | The line of minute 75 is still there |
| A game with `"modeled": False`, and a game with only a saved score | The file | No file | No entry for the game. With no entry at all, there is no file |
| The folder `lines` cannot be written, because a file has that name | A new test with `out/lines` as a file | No such folder | The card file has the score of minute 75. The log has the error one time |
| A game that goes on after a final from the clock, with the feeds of `test_a_game_that_goes_on_after_a_final_from_the_clock_is_live_again` | At the first card that is `live` with 61-61 after the final: the file | No file | `score` is `[61, 61]` and `complete` is `false` |
| The men's game of the present men's test | The file of the men's program | No file | `part` is `half`, `regulation` 2, `starts` `[0, 1200]`, `end` 2400 |

## Risks and limits

- **Existing behavior at risk:** the card file. The line comes after the read and changes no value of the card. The present tests of `tests/test_live_card.py` read it
- **A fault in the new code or a full disk:** the live scores must not stop for a chart. The program writes the error to the log and then writes the card
- **A play after the clock of the feed:** the line omits it. A stat crew can correct the clock, and the chart must end at the current time
- **Plays in the wrong order:** the program sorts them by time. The app looks for a point by its place
- **A game that the program stops reading before its end:** its line stays with `complete` `false`. Spec 103 in d3-bball-npi does not use such a line for a final
- **Size:** a whole game is about 900 bytes of points. A day with 144 games is about 150 kilobytes
- **Not covered, and why:** a feed that lists its plays and has no score in them. `readFeed()` omits such plays, so the game has no line
- **Judgment calls:** Claude decided these: a separate file, so that the app does not load the lines of all games every 30 seconds, and 3 decimals, as in the files of the other sports

## Data contract

`lines/DATE.json` is an object. The key is the ID of the game. It has the fields of `card/lines/DATE.json` of the other sports, plus `score` and `complete`. Two things differ: a place is in seconds and not in parts of the game, and a point has two numbers and not four. The app reads both forms, because it scales by `starts` and reads the first two numbers.

| Field | Source | Type and unit | Can be empty | Real example |
|---|---|---|---|---|
| `part` | `regulation` of the read | `quarter` for 4, `half` for 2 | No | `quarter` |
| `regulation` | The feed | The number of parts without the overtimes | No | `4` |
| `starts` | `regulation` and the current period | The place where each part starts, in seconds from tipoff. All parts of regulation are there from the start, and each overtime from its start | No | `[0, 600, 1200, 1800]` |
| `end` | The same | The place where the game ends, as far as known: regulation plus each overtime that started | No | `2400` |
| `points` | `wpPoints()` of the page | `[seconds from tipoff, home team's chance]`, in order of time | No, two or more | `[1400, 0.893]` |
| `score` | The same read | The home score, then the away score | No | `[44, 41]` |
| `complete` | The same read | `true` after the final | No | `false` |

## Implementation notes

- `live_card.py`: add `wpElapsed` and `wpPoints` to `READ_PARTS`.
- `live_card.js`: keep the last read of each game in the replacement of `readFeed()`. In the replacement of `check()`, clear it before `pageCheck(g)`. After `pageCheck(g)`, make the line if all of these are true: the game is `modeled(g)`, the read has plays, `st.live` or `st.final` is true, and `st.score` is the score of the read. The last rule omits a read that `check()` did not accept.
- The line: take `wpPoints(g,s)`. Its last point is the current state. Sort the other points by time, and drop each one after the current time. For a finished game, the current time is `end`. Round each chance to 3 decimals.
- In the replacement of `readFeed()`, call `pageRead(g,true)` for each read. After a final from the clock, the page asks for the small feed, which has no plays. The line then stays at the old score when the game goes on. Only a game that the program still watches is read after a final.
- `render()`: write `lines/DATE.json` with `save()` if its text changed, **before** the card file. A reader that sees a new score then finds a line that is at least as new. Create the folder `lines` at the first write. Catch an error of the calculation and of the write, and write it to the log one time for each message. Then write the card. A `ReferenceError` calls `stop(e)`, as in the other parts of the program.
- At the start, read the file of the same night. If it is damaged, start with no lines and write that to the log.
- `README.md`: in **Live scores on the card file**, add the table of **Data contract**.
- `tests/test_live_card.py`: `STAGE` records each renamed file that ends with the day. Record a file of the folder `lines` in its own list. Otherwise `at()` reads it as a card file.

## Validation

`git grep -n -e "S.day+'.json'" -e "READ_PARTS" -- tests` finds one line, in `STAGE`.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The tests of the live card | A line of the wrong team, a point after the current time, a lost line after a restart, a changed card file, or a chart that stops the scores | `uv run --with pytest --with beautifulsoup4 --with pillow pytest tests/test_live_card.py -q` | All pass | `live_card.py`, `live_card.js`, `tests/test_live_card.py` |

## Review plan

- **Questions for the reviewer:** can a line belong to another game or an older score than the card? Can the new code stop the program or change the card file? Are the values of **Acceptance** correct?
- **What the reviewer gets:** this spec, spec 103 in d3-bball-npi, and `origin/main`
- **A second review is necessary if:** a fix changes the contract or the rule for a line

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The check of **Validation** passes | Step 1 | |
| Stop the women's and the men's live programs on this Mac. The jobs that run every 5 minutes start them again with the new code | Needed directly before the stop. With no answer, do not stop them. Each program ends by itself after the last game of the night, and the next start has the new code | `MAIN` has the new commit | Step 2 | A program does not run again 10 minutes after the stop |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is the main checkout. The programs run the code of `MAIN`.

- [x] 1. Push the code
  - Action: in `WORK`, run `git fetch origin`, `git rebase origin/main`, and `git push origin HEAD:main`. GitHub Actions pushes to this repository every few minutes, so repeat the three commands after a rejected push. After 3 rejected pushes, set the status to `Blocked`. Write the output of `git rev-parse HEAD` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
  - Check: `grep -c wpPoints live_card.py` in `MAIN` prints 1 or more
- [x] 2. Start the new code
  - Action: do step 2 of spec 016. If 016 and this spec are published on the same day, stop the programs one time for both.
  - Check: the check of that step
- [x] 3. Read the first live game after the programs start with the new code
  - Action: open the newest file in `live-card/card/lines/` and in `../d3-bball-npi/live-card/mbb/live/lines/`.
  - Check: each live game with a Sidearm feed has an entry, and its `score` is the one of the card file. If no game is on, add the line `Final check:` with the time of the next game

## Rollback

`git revert --no-edit HASH`, the check of **Validation**, and the push of step 1. Delete the two `lines` folders, because the upload of spec 103 in d3-bball-npi reads them.

## Results

- Scott approved one stop of the two live programs. They stopped on 2026-12-28 at 7:02 PM ET, and started again with the new code at 7:07 PM (men) and 7:09 PM ET (women).
- Read on 2026-12-28 at 7:10 PM ET: Luther at Dallas (women), UW-La Crosse at Cal Lutheran, and Gustavus Adolphus at UW-Eau Claire (men) had an entry in the lines file, with the score of the card file. Emmanuel at Ramapo had none, because its live stats are on StatBroadcast. Pfeiffer at High Point had none, and the card has no chance for it.

- Published: `194678f8`, 2026-12-28.
- 57 tests passed, and one new test. The reviewer found one small fault: a line stayed after a new score with no plays. `addLine()` and `saveLines()` now delete a line whose score differs, and the new test covers it.
