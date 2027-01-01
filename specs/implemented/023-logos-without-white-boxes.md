<!-- ste-allow: HASH, MAIN, WORK -->

# 023: Logos without white boxes on the scoreboard

Status: Done
Repository: tonight-d3wbb
Level: Short
Fixes a fault: no
Depends on: 125 in d3-bball-npi
Checked against commit: cebeef9141582451e5c405edd26090d6c9d03a83
Open doubts: none
Trial: none, Short spec

## Outcome

On https://www.tonightind3wbb.com/, the logos of 39 schools have no white box in dark mode.

## Scope

- **Included:** 39 files in `docs/logos`
- **Excluded:** the outline of the logos. The scoreboard already draws it in dark mode (`--logo-edge` in `build_site.py`). Also excluded: the other files that `make_logos.py` writes. It saves 154 more files with a very small difference, and 8 schools that the scoreboard does not have
- **Files and components:** `docs/logos`

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The 39 files | `git show --stat HEAD` in `WORK` | They have a white box | 39 files changed, all in `docs/logos` |
| The live file | Compare `https://www.tonightind3wbb.com/logos/wilson.webp` with the file of the commit | A white box | The files are the same |

## Risks and limits

- **Existing behavior at risk:** the win probability chart draws a logo behind its lines only if the logo has no box (`wpClearLogo`). The 39 logos now appear there, as for the other schools
- **Not covered, and why:** a browser can keep an old file until its cache ends
- **Judgment calls:** none

## Implementation notes

`tools/make_logos.py` reads `logo_thumbs.json` in the main checkout of `d3-bball-npi`, so 125 must be merged there. The script writes into the worktree where it runs. Commit only these 39 files:

```text
alma batten bridgewater-va brooklyn bryn-mawr delaware-valley eastern-connecticut-st franciscan george-fox hilbert keene-st lasell lebanon-valley letourneau linfield lynchburg medgar-evers minnesota-morris mt-aloysius mt-holyoke mt-st-mary oswego-st pitt-bradford pratt ramapo randolph-macon roger-williams salisbury st-john-fisher st-joseph-s-brooklyn suny-oneonta trinity-ct vtsu-johnson vtsu-lyndon wesleyan-ga westminster-mo westminster-pa wilson wooster
```

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The count | 125 is not merged in the main checkout, or a wrong file is in the commit | `git show --stat --format= HEAD`, 39 files | Each file is in the list | The commit |
| The look | A logo that is damaged by the small size | Open 6 of the files on the color `#1D2128`: Alma, Mt. St. Mary, Pitt-Bradford, Trinity (CT), Wilson, and VTSU Johnson | The shape is complete, with no white box | The commit |

No test reads the files, so no test runs.

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The live file is the new one | The next run of `update.yml` fails because of this change |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. It starts from `origin/main`. Do not change the main checkout `~/projects/tonight-d3wbb`, because it is on the branch of another session.

- [x] 1. Write the files
  - Action: in `WORK`, run `uv run --with pillow python tools/make_logos.py`. For each name of the list, run `git add docs/logos/NAME.webp`. Commit with the subject `Use logos without white boxes for 39 schools`. Then run `git restore docs/logos`. Delete each file that `git ls-files --others --exclude-standard docs/logos` prints. They are the 8 schools that the scoreboard does not have.
  - Check: the two checks of **Validation**. `git status --short` prints nothing
- [x] 2. Push
  - Action: in `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`. Write the output of `git rev-parse HEAD` under **Results**.
  - Check: in `WORK`, `curl -s https://www.tonightind3wbb.com/logos/wilson.webp | shasum` and `shasum < docs/logos/wilson.webp` print the same hash. The server can send an old file for 10 minutes, so repeat a failed check each 5 minutes for 15 minutes. Then delete `WORK`

## Rollback

Make a new worktree from `origin/main`. In it, run `git revert --no-edit HASH` and `git push origin HEAD:main`, with the hash of step 2. Delete the worktree.

## Results

- Pushed as `bb9876868401ea859290d683ecc85d7482ad9064`, with the 39 files of the list
- The six logos were drawn on `#1D2128`: each shape is complete, with no white box
- `wilson.webp` on the live site is the same as the file of the commit
- No CI run reads the files. The site deployed with run 53089161336

## Lessons

None.
