<!-- ste-allow: API, JSON, CORS -->

# 016: The scoreboard reads its scores from the API

Status: Draft
Repository: tonight-d3wbb
Level: Full
Level because: it changes a contract between two repositories, and the live scores of the website then need the API
Depends on: 015
Checked against commit: 1b47a40e04addb4baf682bdb742b4d792340521a

**Draft because:** Scott chooses the public address of the score file. After that, Claude writes the trial, the spec for the upload in d3-bball-npi, the checks, and the review.

## Outcome

The website and the phone app show the same score of a game, because both read the same file from the API. One program reads the live feeds of the schools. A wrong score then has one place to look for the cause.

## Request

Scott, 2026-12-28: "we should also transition the website to getting game data from the Cloudflare API", and "makes it easier to debug potential bugs".

## Verified facts

- The page reads each school's feed in the visitor's browser: `readFeed()` in `build_site.py`. The app reads a file that `live_card.py` writes. On 2026-12-28 the two showed 63-59 and 63-56 for one game.
- The API gives a file only to a phone that Apple or Google confirmed. A browser cannot do that, so the scoreboard needs a read address with no token, for its own files only.
- `live_card.py` runs on one computer. If it stops, the file gets no new score.
- The card file has no player lines. The page takes its newcomer lines, top lines, and players with no minutes from the box score of each feed: `readBox()`. `live_card.js` replaces that function with an empty one.
- `live_card.py` writes a file only when a value changes. An old file can thus mean "no change" or "the program stopped".
- The free plan of Cloudflare Workers has 100,000 requests a day for the account, and then visitors get an error (developers.cloudflare.com/workers/platform/limits, 2026-12-28). A public storage bucket has 10 million reads a month free, and more reads cost 0.36 dollars a million (developers.cloudflare.com/r2/pricing, 2026-12-28).
- A public bucket does not list its files at its address (developers.cloudflare.com/r2/buckets/public-buckets, 2026-12-28).

## Design

1. `live_card.py` writes a second file for the page, with the state of each game and its player lines. The functions of the page make both files, so the scores are equal. The file has the time of its last write, and the program writes it at least one time a minute.
2. The upload that runs every 15 seconds also sends this file to a public address. Recommended: a separate public bucket with only this file. The API of the app stays private, and visitors of the website cannot use up its daily requests.
3. The page reads that file while games are on. It does not read the feeds of the schools.
4. If the file is too old or does not load, the page reads the feeds of the schools, as it does now. When the file is current again, the page goes back to it. Scott approved this on 2026-12-28.
