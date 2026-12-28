<!-- ste-allow: SD -->

# 015: Give a close finish a high interest score

Status: Draft
Repository: tonight-d3wbb
Level: Full
Level because: the size of the change is a product decision
Depends on: nothing
Checked against commit: 1b47a40e04addb4baf682bdb742b4d792340521a

**Draft because:** Scott chooses the size of the change. The other sections of the spec are not written yet (Claude).

## Outcome

A game that one shot can tie late in the fourth quarter has a high interest score when a good team plays. The website, the phone app, and the time between two checks use the same score.

## Request

Scott, 2026-12-28, on Ripon and UW-Platteville at 63-60: "A highly ranked team (Ripon), and a game within a few points late. I bet the Win Probability is close to Decided but that can change fast on one shot. 34 interest score seems low for those inputs?"

## Acceptance

The cause is `reach` in `interest()` of `build_site.py`. It compares the lead with the time left, so a lead of 3 points with 30 seconds left counts as mostly out of reach. The proposed rule counts only the points above 3: `Math.max(0,Math.abs(lead)-3)` in place of `lead`.

| Ripon (22) and UW-Platteville (200) | Now | Proposed |
|---|---|---|
| 63-56 with 3:19 left | 23 | 49 |
| 63-59 with 1:29 left | 34 | 74 |
| 63-60 with 0:30 left | 33 | 82 |
| 63-53 with 1:00 left | 0 | 2 |

In 413 saved games at 1:00 left (2026-11-21, 2026-12-05, and 2026-12-12), 64 scores go up by 5 or more. Games above 50 go from 13 to 32. A close game of two low teams stays low: 200 and 220 at 63-60 with 0:30 left goes from 9 to 23.
