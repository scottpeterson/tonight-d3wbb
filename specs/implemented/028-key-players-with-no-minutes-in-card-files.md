<!-- ste-allow: HASH, MAIN, WORK, JSON, CSS, II, CCNY, KB -->

# 028: No-minutes players in the card files

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: the work adds a field that another repository reads, and it changes the text of a live page
Fixes a fault: no
Depends on: 027
Checked against commit: 2d8f1384517dde9b599f857e11d286a38128b232
Open doubts: none
Trial: none, a copy of the live page with the change answers the question of the layout
Reviewed at: no code, the text of this spec with `028-data`, and the changed lines again after the corrections

## Outcome

Each finished game in `docs/card/DATE.json` has a list of its key players with no minutes, for the phone app (172 in d3-statlab-app). On the site, a player with no minutes all season has the text `No minutes in 2026-27` in place of four zeros.

## Request

On 2027-01-01, Scott asked for the site's section **Key players with no minutes** on the game cards of the app. Scott set the limit: "I'd say 10_ minutes", which is 10 or more minutes per game. To the question if the app and the site use `No minutes in 2026-27`, Scott answered "yes".

## Scope

- **Included:** the field `noMinutes`, its description, and the text of the site for a player with no minutes all season
- **Excluded:** the list during a live game, which only the browser makes, and the other 15 sports. The site keeps its own list of 35 players, with no limit of 10 minutes
- **Files and components:** `build_site.py`, `README.md`, `tests/test_card_files.py`

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| Emory at Marymount, 2026-12-31 | The command of step 2 | `KeyError: 'noMinutes'` | `['Tatum Olson', 'Riley Allen', 'Ella Morrison', 'Saleema Tinner']` |
| A player with no minutes all season | Open `https://www.tonightind3wbb.com/`, go to December 29, and open **Key players with no minutes** | Caitlin Leyden has `0.0` four times and `2 games in a row with no minutes` | Caitlin Leyden has `No minutes in 2026-27` and no numbers, as in `028-data/site-1200.png` and `028-data/site-390.png` |

## Risks and limits

- **Existing behavior at risk:** the other fields of the card files, and the other rows of the section on the site
- **Not covered, and why:**
  - The list has the values of the night of the game. So `No minutes in 2026-27` stays on an old night after the player returns. That is the case for 3 of the 75 rows with 0 minutes: Skyler Setzer of Meredith on December 16, and Kaylin O'Meara of Emerson on December 17 and 21
  - `players.csv` of d3-bball-npi has 0 minutes for some players who played. One of them is in a saved list: Blessings Joseph-Pascall of CCNY on December 30. The text is wrong for that row, as `0.0` is now. Spec 132 of d3-bball-npi corrects the minutes
  - `mpg` has one decimal. A player with 1 minute in 21 or more games would also have 0.0
  - A game whose box score the site did not read has an empty list
- **Judgment calls:** Scott chose the limit and the text. Claude chose the names and the order of the fields

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| 935 of 2,160 finished games have a player in the list by the rule of this spec, with 1,418 rows | `g["sat"]` of each file in `data/slates/` | All slates to 2026-12-31 |
| `team`, `name`, `class`, `mpg`, `ppg`, `rpg`, `apg`, and `out` are always there. `last` and `honors` can be absent. No value is `null` | The same | All rows |
| 75 rows have `mpg` 0. 73 of them pass the rule | The same | All rows |
| No row has a player of a Division I or II team | The same | All rows |
| The list adds about 274 KB, with the empty lists, to all card files together | The same | All rows |
| `live_card.js` copies each field of a card, and the card of the site has priority after its final | `cardOf()`, and **Live scores on the card file** in `README.md` | Read |
| The released app ignores a field that it does not know | `GatewayAnswer.kt:9` in d3-statlab-app, `ignoreUnknownKeys = true` | Read |

## Data contract

Each game of `docs/card/DATE.json` gets the field `noMinutes`. It is a list, and it is `[]` for a game with no final or no such player.

```json
"noMinutes":[
  {"team":"Illinois Wesleyan","name":"Leah Palmer","class":"SO",
   "averages":{"minutes":28.4,"points":15.9,"rebounds":9.3,"assists":1.0},"honors":[],"last":null,"gamesInRow":1},
  {"team":"Illinois Wesleyan","name":"Caitlin Leyden","class":"SO",
   "averages":null,"honors":[],"last":{"season":"2025-26","minutes":28.2,"points":8.4},"gamesInRow":2}]
```

| Field | Source in `g["sat"]` | Can be empty |
|---|---|---|
| `team` | `team`, equal to the `name` of the away or the home team | No |
| `name`, `class` | `name`, `class` (`FR`, `SO`, `JR`, `SR`, or `GR`) | `class` can be `""` |
| `averages` | `mpg`, `ppg`, `rpg`, `apg` of this season | `null` if `mpg` is 0 |
| `honors` | `honors`, in the same order | `[]` |
| `last` | `last`, with the season before `SEASON_START_YEAR` | `null` |
| `gamesInRow` | `out` plus 1, so this game counts too | No |

- **Who is in the list:** a player of `g["sat"]` with an honor, or with 10.0 or more as the larger of `mpg` and `last.mpg`.
- **Order:** players with an honor first, then the larger of `mpg` and `last.mpg`, then `ppg`, both from high to low. This is the order of `satOrder()` on the site. Players of the two teams can alternate. The app groups them.
- **Omit** a player whose team is in Division I or II. Use `d3_team(g, side)`.

## Implementation notes

- **`write_card_files()`:** make the list in a new function beside `card_parts()`. Use `v["final"]`, and not `g["final"]`, for the condition of the final, because the two differ in the first 45 minutes after tipoff.
- **`satRun(x)`:** return `No minutes in 2026-27` if `+x.mpg` is 0.
- **`renderSat()`:** for a row with `+x.mpg` 0, the four number cells are `<td class="n num" data-sort="0"></td>`, and the cell with the class `m` is empty. Do not use the class `gs`, because the CSS for phones adds `minutes per game` to it. Keep all 9 cells, because a click on a heading reads the cell by its position.
- **The definitions of the page:** after `this night included.` in the paragraph that starts `Under each name is her count`, add: `A player with no 2026-27 minutes has the text "No minutes in 2026-27" instead.`
- **`README.md`:** in the table of the fields, add the row ``| `noMinutes` | The key players with no minutes in a finished game: those with an honor, or with 10 or more minutes per game this season or last season. `averages` is `null` for a player with no minutes this season. `gamesInRow` counts this game too |``

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| New test in `tests/test_card_files.py` | A player below the limit, a missing player with an honor, a wrong order, four zeros, a count that is too low by one, a list for a game with no final, or a Division II player | One test with the fixture `site`. `FINISHED` gets players with the larger value of 10.0, 9.9, 9.9 with an honor, and 0 this season with 28.2 last season. `OTHER_HOME` gets one player of Union and one of LaGrange. `FUTURE` gets one player. The lists are literals. `AWAY_WIN` and `OTHER_AWAY` are copies of these games, so give them `"sat": []` | Passes | `write_card_files` |
| One more assertion in `test_a_final_from_the_first_45_minutes_does_not_count` | `g["final"]` in place of `v["final"]`: a game that started 10 minutes ago has the list of an earlier game | `g["noMinutes"] == []`, with the players of `FINISHED` | Passes | `write_card_files` |
| New test beside `page_cards()` | `0.0` or `minutes per game` in the row of a player with no minutes all season, or a row with fewer than 9 cells | One test that runs `renderSat()` in Node for a player with `mpg` 0 and one with 22.9, and compares the two rows with literals | Passes | `renderSat`, `satRun` |
| All tests | `GAME_KEYS` without the new field, or a broken card file | `uv run --with-requirements requirements.txt --with pytest --with beautifulsoup4 --with pillow python -m pytest tests -q` | Pass | The repository. `README.md` asks for all tests after a change of the page script |
| The real data | A wrong count | `uv run --with-requirements requirements.txt python build_site.py` in a copy of `WORK` in the scratchpad. Then count the games with a list, the players, and the players with `averages` `null`, for the files up to 2026-12-31 | 935, 1418, and 73 | The new files |

If a slate up to 2026-12-31 changed after the commit of this spec, the three counts can differ. Then count the same rule in `g["sat"]` of the slates, and compare with that result.

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The started run passes | The run fails because of this change |

`MAIN` is `~/projects/tonight-d3wbb`. `WORK` is the worktree of the `spec/` branch. `HASH` is the pushed commit.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
    4. Run `gh workflow run update.yml -f mode=full` in `MAIN`.
  - Check: `gh workflow run` prints the address of the run that it started, and the number at its end is `ID`. `gh run watch ID --exit-status` exits 0. Do not choose a run from `gh run list`, because game-night runs have the same name
- [x] 2. Check the live file and the live page
  - Action: `curl -s https://www.tonightind3wbb.com/card/2026-12-31.json | python3 -c "import json,sys; print([p['name'] for g in json.load(sys.stdin)['games'] if g['id']=='2026-12-31-emory-at-marymount' for p in g['noMinutes']])"`, and then the second row of **Acceptance**
  - Check: both expected results of **Acceptance**. Repeat each 5 minutes for 15 minutes before a rollback

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the check **All tests**, and `git push origin HEAD:main`. Then start the workflow as in step 1. An app that reads `noMinutes` shows no button without the field.

## Review plan

- **Questions for the reviewer:** the questions of **The review** in `full.md`. Also: does a program that reads the card files fail on the new field?
- **What the reviewer gets:** this spec, its pictures, and spec 172 in d3-statlab-app, which reads the field
- **A second review is necessary if:** a fix changes a rule of the field or a release step

## Pictures read

- `028-data/site-1200.png`: the table of December 29 at 1200 px. Liv Liszt, Kiara Hudgins, Caitlin Leyden, and Chloe Bertrand have `No minutes in 2026-27`, and their four number cells are empty. The toolbar of the page covers a part of the table, because it is fixed at the bottom
- `028-data/site-390.png`: the same section at 390 px. Liv Liszt and Kiara Hudgins have no number at the right and no line with points. The other rows did not change

## Results

- Pushed as `8672e890501f914a519334fd9b644c23673a49cc`. Run 53192968984 ended with `success`
- The live card file has `['Tatum Olson', 'Riley Allen', 'Ella Morrison', 'Saleema Tinner']` for Emory at Marymount
- The live page on December 29 has `No minutes in 2026-27` and empty number cells at 1200 px and at 390 px, with no script error
- All tests: 502 passed, 1 skipped
- The real data: 935 games with a list, 1418 players, and 73 with `averages` `null`, as expected
- The reviewer found no fault

## Lessons

None.
