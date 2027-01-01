<!-- ste-allow: HASH, MAIN, WORK -->

# 031: Player tables sort by the wrong column

Status: Done
Repository: tonight-d3wbb
Level: Short
Fixes a fault: yes
Caused by: no spec
Depends on: nothing
Checked against commit: 761286fa4961d003abef0e3131c422077d37eda2
Open doubts: none
Trial: none, Short spec

## Outcome

A click on a header of a player table on tonightind3wbb.com sorts the rows by the column under that header. Today, **Game score**, **Adjusted game score**, and **Game** each sort by the cell to the left.

## Request

Scott, 2027-01-01, said yes to a spec for the sort of the **Game** column.

## Scope

- **Included:** all tables with the class `nc`. These are the newcomers and the top game scores of the night, the three season lists, and **Key players with no minutes**
- **Excluded:** the order of the rows before a click, and the phone layout, which has no headers
- **Files and components:** `build_site.py`, `tests/test_table_sort.py` (new)

## Cause

The code adds a hidden cell, `td.m`, for phones to all rows. That cell has no header. `bindSort` reads `row.cells[i]` with the number of the header, so each header after the hidden cell reads the cell before its own. Commit `424acd16d` (2026-11-06) added the cell, and `51939a001` (2026-11-11) added the sort.

| Table | Headers that sort by the wrong cell |
|---|---|
| Newcomers, top game scores, and the three season lists | **Game score** (reads the hidden text), **Adjusted game score** (reads the game score), **Game** (reads the adjusted game score) |
| **Key players with no minutes** | **Game** (reads the hidden text) |

## Acceptance

The first three rows use the season list of the top game scores in `docs/index.html` of commit `b511c34c8`. Claude clicked each header one time in Chrome. The results are the first 5 rows.

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A click on **Game score** | The values of that column | 20.2, 18.3, 23.1, 18.4, 24.6 | 17.9, 18.3, 18.4, 20.2, 21.4 |
| A click on **Adjusted game score** | The same | 38.9, 41.7, 36.9, 42.7, 40.7 | 36.4, 36.9, 36.9, 37.1, 37.9 |
| A click on **Game** | The first game in the list | `Johnson & Wales Providence at UMass Dartmouth` | `Baldwin Wallace at Marietta` |
| Three players with literal values | `tests/test_table_sort.py` | The test fails for all three headers | The test passes |

## Risks and limits

- **Existing behavior at risk:** the sort of each other table that uses `bindSort`. No other table has a cell with the class `m`, so the same cell is read as before
- **Not covered, and why:** no test clicks a header of **Key players with no minutes**. It uses the same `bindSort` and the same hidden cell
- **Judgment calls:** none

## Implementation notes

- **`JS` in `build_site.py`:** add this function directly before `function bindSort(t){`:

  ```js
  // td.m is the stats line of the phone layout. It has no header, so a column number skips it.
  function cellAt(row,i){return [...row.cells].filter(c=>!c.classList.contains('m'))[i];}
  ```

- In `bindSort`, `const x=cellKey(a.cells[i]),y=cellKey(b.cells[i]);` becomes `const x=cellKey(cellAt(a,i)),y=cellKey(cellAt(b,i));`
- **`tests/test_table_sort.py`:**

  ```python
  """A click on a header sorts the table by the column under that header, in a real browser."""
  import pytest

  import build_site as b

  sync_api = pytest.importorskip("playwright.sync_api")


  def player(name, pts, gmsc, adj, home):
      return {"name": name, "team": "Hope", "class": "SR", "reason": "", "gmsc": gmsc, "adj": adj, "date": "2026-11-06",
              "line": {"min": 30, "pts": pts, "reb": 5, "ast": 3, "stl": 1, "blk": 1, "fgm": 7, "fga": 12},
              "game": {"home": home, "away": "Smith"}}


  def test_each_header_after_the_hidden_phone_cell_sorts_its_own_column():
      table = b.nc_table([player("Ada", 11, 30.0, 21.0, "Trine"), player("Bea", 25, 10.0, 22.0, "Alma"),
                          player("Cyd", 17, 20.0, 9.0, "Calvin")], "")
      with sync_api.sync_playwright() as p:
          browser = p.chromium.launch()
          page = browser.new_page()
          page.set_content(b.head() + table + b.footer())
          order = {}
          for header in ("Game score", "Adjusted game score", "Game"):
              page.get_by_role("columnheader", name=header, exact=True).click()
              order[header] = page.locator("tbody td.p").all_text_contents()
          browser.close()
      assert order == {"Game score": ["Bea", "Cyd", "Ada"], "Adjusted game score": ["Cyd", "Ada", "Bea"],
                       "Game": ["Bea", "Cyd", "Ada"]}
  ```

## Validation

Run each command in `WORK`. `PYTEST` is `uv run --with pytest --with beautifulsoup4 --with pillow --with lxml --with playwright==1.66.0 python -m pytest -q`. That version of Playwright uses a Chromium that is already on this Mac.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| Shift left: the sort of three headers in a real browser | A header that reads another cell | `PYTEST tests/test_table_sort.py` (1 test, 3 seconds). On `origin/main` it fails for **Game score**, **Adjusted game score**, and **Game**. No second place has the fault: no other row of `build_site.py` has a cell without a header | 1 passed | `bindSort`, `cellAt`, `line_row` |
| The page still builds | A syntax error in `JS`, which stops all scripts of the page | `PYTEST tests/test_build_site.py` (14 tests). `git grep -l bindSort -- tests` prints no file | All pass | `build_site.py` |

`tests/test_card_layout.py` fails at a width of 320 pixels on `origin/main` too: the points `101` overlap the star. Leave that test as it is.

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The started run of `update.yml` passes. The live page has `cellAt` | The run fails because of this change |

`MAIN` is `~/projects/tonight-d3wbb`. `WORK` is the worktree of the `spec/` branch. `HASH` is the pushed commit.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
    4. Run `gh workflow run update.yml -f mode=finals` in `MAIN`. A push does not start this workflow, which builds the page.
  - Check: the started run in `gh run list --workflow update.yml --limit 3` ends with `success`. Then `curl -s https://www.tonightind3wbb.com/ | grep -c "function cellAt"` prints 1. The server can send an old copy for 10 minutes

## Rollback

In `WORK`, run `git fetch origin`, `git checkout --detach origin/main`, `git revert --no-edit HASH`, and `git push origin HEAD:main`. Then run `gh workflow run update.yml -f mode=finals` in `MAIN`.

## Results

- Pushed as `2e96e074da461836f5f5f7f4ae0afb87c9baea30` on 2027-01-01. Run 53203665305 passed, and the live page has `function cellAt`
- `tests/test_table_sort.py` failed on the old code for all three headers, and passed after the change. With `tests/test_build_site.py`, 15 tests passed
- The page of commit `b511c34c8` had the wrong orders of **Acceptance** when Claude clicked the headers in Chromium. On the live page, **Game score** starts with 17.9 and 18.3, **Adjusted game score** with 36.4 and 36.9, and **Game** with `Baldwin Wallace at Marietta`. Each header of the 6 tables with a hidden cell reads its own column, also in **Key players with no minutes**

## Lessons

None.
