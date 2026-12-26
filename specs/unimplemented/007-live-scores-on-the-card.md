# 007: Write live scores to the card files

Status: Draft
Repository: tonight-d3wbb
Level: Full
Level because: It adds a program that runs during games and feeds another product.
Depends on: none

**Draft because:** Claude must finish the trial: read the live feeds of a saved evening with the functions of the page, and measure the time and the number of requests.

## Request

Scott, 2026-12-26: "The app should function just the way the website functions where new data is always being pushed to it, right?"

## Current code

The page reads the live stats feed of each game in the browser. The time between two reads is 60 to 300 seconds, depending on the interest score (`LIVE_POLL_MS`). It then calculates the score, the clock, and the interest score. No file has these values. A game in progress has the values from before tipoff in `docs/card/`.

## Decisions

- One program on the Mac reads the feeds during games. It uses the functions of the page (`LIVE_JS`), so that the page and the card files have the same values.
- The program writes the card file with live values to a folder that git ignores. It does not commit or push.
- If the Mac is off, the card files keep the values from before tipoff.
