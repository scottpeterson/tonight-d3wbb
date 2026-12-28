<!-- ste-allow: API, JSON, CORS -->

# 016: The scoreboard reads its scores from the API

Status: Draft
Repository: tonight-d3wbb
Level: Full
Level because: it changes a contract between two repositories, and the live scores of the website then need the API
Depends on: 015
Checked against commit: 1b47a40e04addb4baf682bdb742b4d792340521a

**Draft because:** Scott chooses what the page does when the API has no new score. The facts, the change of the API in d3-bball-npi, the limits of the Cloudflare plan, and the text are not done yet (Claude).

## Outcome

The website and the phone app show the same score of a game, because both read the same file from the API. One program reads the live feeds of the schools. A wrong score then has one place to look for the cause.

## Request

Scott, 2026-12-28: "we should also transition the website to getting game data from the Cloudflare API", and "makes it easier to debug potential bugs".

## Verified facts

- The page reads each school's feed in the visitor's browser: `readFeed()` in `build_site.py`. The app reads a file that `live_card.py` writes. On 2026-12-28 the two showed 63-59 and 63-56 for one game.
- The API gives a file only to a phone that Apple or Google confirmed. A browser cannot do that, so the scoreboard needs a read address with no token, for its own files only.
- `live_card.py` runs on one computer. If it stops, the file gets no new score.
