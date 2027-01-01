# Tonight in D3 WBB

<!-- ste-allow: WBB, NPI, III, II, TBA, KB, MB, AWS, VTSU, ESPN, CORS, WAF, UTC, NC, SUNY -->
<!-- ste-keep: word-choice leverage = Fixed name -->
<!-- ste-keep: synonym-rotation directory folder = Two concepts -->

This repository builds [www.tonightind3wbb.com](https://www.tonightind3wbb.com/), live scores for Division III women's basketball games that count for the NCAA Power Index (NPI). The page sorts games by how interesting each one is right now. `PLAN.md` describes the interest score, the win probability model, the check schedule, and the newcomer rules.

## Files

| File | Purpose |
|------|---------|
| `site.json` | Name, domain, analytics code, time zones, accent colors |
| `fetch_data.py` | Builds `data/slates/YYYY-MM-DD.json` for today and tomorrow and writes `data/data.json`. `data/later.json` has the slates of the days after tomorrow, for `docs/card/` only. The rules are under [Slates](#slates) |
| `player_names.py` | Maps a box line to its roster player for the fetcher, the builder, and the page (as `matchNewcomer()`). The rules are under [Player names](#player-names) |
| `build_site.py` season lists | Three lists under the games, from `season_lines()`. The rules are under [Season lists](#season-lists) |
| `build_site.py` | Renders `docs/index.html`, embeds the default night's slate, and copies the slates to `docs/slates/`. `LIVE_JS` is the browser model and scheduler |
| `data/schools.csv` | One row per school, with its schedule page, page type (Sidearm or Presto), and time zone. Written by `tools/make_schools.py` |
| `data/ncaa_members.csv` | One row per NCAA school with women's basketball, with its name, division, conference, and athletics site. Written by `tools/make_ncaa_members.py` |
| `tools/make_ncaa_members.py` | Rebuilds `data/ncaa_members.csv` from the NCAA directory |
| `data/extra_games.json` | Games the schedule pages miss, such as a D3 exhibition at a Division I school on a page the reader cannot parse. Its `short_handed` list adds a team to **Short-handed teams** from a school story, for 21 days after the story's date. The file's `note` lists the fields |
| `data/team_names.csv`, `data/rosters.csv` | Every name a source uses for each D3 team, and each team's 2026-27 roster. The feed rules that use them are under [Live stats feeds](#live-stats-feeds). Written by `tools/make_team_data.py`. Rerun it after a roster update |
| `data/other_d3_names.csv` | The names of Division III teams that play this season but do not count (Johnson & Wales Charlotte, Regent, St. Francis, Azusa Pacific). A schedule row whose name also fits one of them, such as a bare "Johnson & Wales University", names no opponent. Written by `tools/make_team_data.py` |
| `tools/make_team_data.py` | Rebuilds `data/team_names.csv` and `data/other_d3_names.csv` from `D3 Schools Name Mapping.csv` and `data/rosters.csv` from `2027/players.csv` in `~/projects/d3-bball-npi` |
| `data/team_colors.csv` | `tools/make_team_data.py` writes each team's color here, from the `bg` value in `team_colors.json` in `~/projects/d3-bball-npi`. Every win probability chart draws each team's side in this color. On the dark theme, `wpColor()` lightens a color under 3:1 contrast and keeps its hue |
| `data/team_heights.csv` | Each team's average player height in inches, weighted by minutes played. A game card shows the 📏 height tag when the two teams differ by `HEIGHT_GAP_INCHES` in `fetch_data.py` (1.75 inches) or more. Written by `tools/make_team_data.py` from `2027/players.csv`. Rerun it each week so the minutes stay current |
| `tools/make_schools.py` | Rebuilds `data/schools.csv` from `~/projects/d3-bball-npi` (`team_base_websites.csv`, `school_demographics.csv`) |
| `tools/dispatch_finals.sh`, `tools/com.scottpeterson.tonight-d3wbb-finals.plist` | Start the site's runs by dispatch from the Mac. The schedule is under [Refresh](#refresh). Install with `cp tools/com.scottpeterson.tonight-d3wbb-finals.plist ~/Library/LaunchAgents/ && launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.scottpeterson.tonight-d3wbb-finals.plist`. Log in `logs/dispatch.log` |
| `tools/check_live.py` | `tools/dispatch_finals.sh` runs it at each start, for the live files of the women's and the men's games. It reports a value of the scheduled card that the live file lost, a game with no score 20 minutes to 4 hours after tipoff, and a live score that did not change for 45 minutes. Each is reported one time each night, with a notification on this Mac, except a late game with no stats link. Log in `logs/check_live.log` |
| `tools/make_logos.py` | Writes `docs/logos/<slug>.webp` from `logo_thumbs.json` in `~/projects/d3-bball-npi`. GitHub Actions cannot read that repository, so the logos are committed. It enlarges a small logo to fill the file. Rerun it with `uv run --with pillow python tools/make_logos.py` when a school changes its logo or a team joins. A team with no file, such as a D1 or D2 opponent, shows its first letter |
| `data/plays/YYYY-MM-DD.json` | The scoring plays of each finished game, read from its box score page. Each play has the period, the clock in seconds, the home score, and the away score. The finals pass reads the last four days. `python fetch_data.py --plays` reads every earlier day once. `build_site.py` copies the files to `docs/plays/`, and the win probability chart of a finished game reads them |
| `data/hope_boxes.json` | Team totals from every Hope box score on athletics.hope.edu for 2025-26 and 2026-27, keyed by box score URL. `hope_games()` in `fetch_data.py` reads each box score once and adds new ones on nights Hope plays |
| `data/presto_cache.json` | The Mac's copy of Presto data, written by `fetch_data.py --presto` from the runner clone. It has every Presto school's schedule rows and the Presto box score pages of games still without a final. It also records where each Presto short link (`<site>/links/<id>`) redirects. The GitHub runner reads it when a Presto page answers 405. The runner always reads the short links through it |
| `tools/chrome_reader/`, `tools/chrome_receiver.py`, `tools/com.scottpeterson.tonight-d3wbb-reader.plist` | The Chrome extension and the receiver on the Mac that read Presto and StatBroadcast tabs open in Scott's Chrome. The rules are under [Reads from Chrome](#reads-from-chrome) |
| `data/chrome_reads.json` | The newest read of each Presto or StatBroadcast tab from the last 4 days, keyed by page address without scheme, `www`, or query (`page_key()`). One StatBroadcast events page can list two games in a day. So `follow` stores the game page that the extension found on an events page, keyed by the events page and the game's teams (`follow_key()`). `tools/dispatch_finals.sh` copies it from `logs/chrome_reads.json` in the main clone and pushes it from the runner clone |
| `tools/probe.py`, `.github/workflows/probe.yml` | Print what a GitHub runner gets from a URL with the site's user agent and a browser's: `gh workflow run probe.yml -f urls="URL URL"` |
| `requirements.txt` | BeautifulSoup, for the Presto schedule templates |
| `tests/` | Parser tests against saved pages and feeds in `tests/fixtures/`, and browser model tests that run `LIVE_JS` functions in Node |
| `docs/` | The published page and slates. With a custom domain, `docs/CNAME` contains the domain name |
| `docs/card/` | Small files for another program that draws the game cards. The fields are under [Card files](#card-files) |
| `.github/workflows/update.yml` | Scheduled fetch, build, commit |

## Build

```bash
pip install -r requirements.txt
python3 fetch_data.py
python3 build_site.py
python3 ~/.claude/skills/html-report/scripts/check_page.py docs/index.html
python3 -m http.server 8000 --directory docs   # the page fetches other nights' slates, so open it over HTTP
```

Two environment variables help with testing:

- `TONIGHT_STATLAB_DIR=../scottpeterson.github.io/data` reads The D3 Stat Lab files from the local checkout instead of thed3statlab.com.
- `TONIGHT_TODAY=2026-11-07` builds slates as if that date were today.

Edit the generator, never `docs/index.html`.

`measure_consistency.py` in the design skill reports one warning that the page keeps. The `icon-fill` warning names the Symbols list in Method and definitions. The live marker is a filled red dot. The other symbols are outline icons. A red dot is the usual sign of a live broadcast. The game cards draw the same dot.

## Card files

`write_card_files()` in `build_site.py` writes five kinds of files to `docs/card/`, with only the facts that a game card shows. An empty value is `null`.

A card file exists for each slate, and for each later day in the next 7 days with games. A game of a later day can have no `tip`, because its schools add the time later.

`YYYY-MM-DD.json` has the `date` of the slate, the time `built` of the slate, and its `games`. Each game has these fields:

| Field | Content |
|-------|---------|
| `id`, `tip`, `neutral` | The game's ID, its tipoff in UTC, and true for a neutral site |
| `away`, `home` | The team's `name`, `division` (1, 2, or 3), and `logo` (a file in `docs/logos/`). `ranks` has its number in three rankings. `rating` is its season rank when the slate was built. `poll` and `npi` are its numbers in the newest `teamRanks.json`, for each date. In `poll`, the teams with no votes come after the teams with votes, by season rank. `record` has its wins and losses. A Division I or II team has no rank or record |
| `final` | The home score and the away score |
| `off`, `label` | Postponed or canceled, and a label such as Exhibition |
| `homeChance`, `winnerChance` | The chance to win before tipoff, from 0 to 1, of the home team and of the winner |
| `interest` | The interest score, from 0 to 100, with the team quality of each ranking: `rating`, `poll`, and `npi`. The page shows `rating` |
| `leverage`, `upset` | Game Leverage for older versions of the phone app, and true for an upset |
| `ripple`, `heightGap` | The ripple teams, and the taller `team` with the gap in `inches` |
| `status` | `scheduled` or `final`. A postponed or canceled game is `scheduled`, and `off` has the word. A file with live scores also has `live` |
| `watch`, `stats`, `statsLabel` | The video link, the stats link, and the note that the page cannot read the stats |
| `parts` | The points of each quarter and overtime. `part` is `quarter`, or `half` for a game of two periods. `regulation` is the number of parts without overtime, and each entry of `scores` has the points of the home and the away team. It is `null` if `data/plays/` has no plays of the game, or if they do not end at the final score |
| `noMinutes` | The key players with no minutes in a finished game: those with an honor, or with 10 or more minutes per game this season or last season. `averages` is `null` for a player with no minutes this season. `gamesInRow` counts this game too |
| `chart` | The values of the win probability chart. `margin` is the expected final margin of the home team before tipoff, in points. A game that the page does not model has none. `plays` is true if `docs/plays/` has the scoring plays of the game. `awayColor` and `homeColor` are the team colors of `data/team_colors.csv`. A Division I or II team has none |

`index.json` has the `season`, the `poll`, the `days`, and the `teams`. `poll` has the `name`, `edition`, and `url` of the poll. `ranked` is the number of teams with a rank in it, and `voted` is the number of teams with votes. A day has a `date` and a number of `games`. Its `file` is true for a day with a card file. `teams` has only Division III teams. `conference` is the team's conference, and `field` is its place in the projected field. `above54` is its chance to end with an NPI above 54.

`matchups.json` has the away and the home team of each game, by date, for each day of `index.json`. It lets a program count the games of a team on a day with no card file. A Division I or II team is `null`, because it can have the name of a Division III team.

`upcoming.json` has the remaining games of the season, by date, with the home team's chance to win. `card` is the ID of the game's card, and only a game of a day with a card file has it. The School view of the phone app reads the file. `d3-bball-npi` writes the same file for the other sports. No value is `null`: a key is absent when it has no value. `awayDivision` and `homeDivision` are 1 or 2, and absent for a Division III team. `homeChance` is absent for a game with a Division I or II team, and for a game that the ratings do not include. `neutral` is true or absent. `tip` is the time in UTC, and absent when nobody knows it.

`results.json` lists the winner and the loser of each finished game between Division III teams. It uses the `final` of the slate. In the first 45 minutes after tipoff, the page ignores a final, and a card file omits it. Thus the two files can differ during that time.

The page's own functions calculate the interest score and the upset flag in Node. Thus a change to `LIVE_JS` also changes these files. A number that is rounded two times can differ from the one on the card. For that reason, the numbers in these files are not rounded.

A game in progress has the values from before tipoff, and no live score. `docs/live/` has the live scores of the games without a `feed` in the slate. It also has the scores that Chrome reads for the games with a `feed` and a StatBroadcast link, because a feed can start late. For any other game with a `feed`, the browser reads the score from the feed, and no small published file has it.

### Live scores on the card file

`live_card.py` writes the card file of the night while games are on, to `live-card/card/<date>.json`. Git ignores that folder. `tools/dispatch_finals.sh` starts it through `tools/start_live_card.sh` when a game is on or tips off in the next 20 minutes. The log is `logs/live_card.log`. The file has the fields above, and a game in progress has the `status` `live` and one more field, `live`:

| Field of `live` | Content |
|---|---|
| `score` | The points of the home and the away team |
| `period`, `clock` | Text such as `3rd quarter` and `6:40`. `clock` is `null` between periods |
| `over` | True for a game that ended with no confirmed final. Its `period` is `Final pending` |
| `updated` | The UTC time of the read that first gave these values |
| `interest` | The interest score of this moment, with the three values of the card |
| `homeChance` | The home team's win probability at this moment, from 0 to 1. `null` for a game that the ratings do not include, and for a saved score with no readable clock |

`live_card.py` also writes `live-card/card/lines/<date>.json` with the win probability line of each game whose Sidearm feed lists its plays. The key is the ID of the game. A game that the ratings do not include has no line.

| Field of a line | Content |
|---|---|
| `part` | `quarter`, `half`, or `period` |
| `regulation` | The number of parts without the overtimes |
| `starts` | The place where each part starts, in seconds from tipoff. An overtime is there from its start |
| `end` | The place where the game ends, as far as known: regulation plus each overtime that started |
| `points` | `[seconds from tipoff, home team's chance]` for each score, in order of time. The last point is the current state |
| `score` | The home score, then the away score |
| `complete` | True after the final |

`live_card.py` runs the feed reader and the scheduler of `LIVE_JS` in Node. The interest score sets the time between two reads of a game, as on the page: from 1 minute to 11 minutes. It reads a game with no tipoff time every 5 minutes until its first score. The limit is 40 requests a minute, as on the page. Until a feed shows a game, each check also looks at the other feeds of the two schools, if the limit has room. With more than 80 games on, the game that is due the longest comes first, so all games wait about the same time. `--sport` gives the program the numbers of another sport, which needs its own `--source`, `--out`, and `--state`. `closeMargin` and `oneScore` are optional there: the points of a close final in the interest score (7), and the largest lead that one score can end (3). With a `--source` folder on this Mac, it reads the slate again each minute. It sends no request to Presto. `docs/live/` has the scores that the Mac's jobs read, only for games with no `feed` in the slate and games with a StatBroadcast link. The score of a feed replaces the score of `docs/live/` when the feed starts. A game with a Presto `feed` is `scheduled` until its final. The program stops when no game of the night can be live. A game that never shows a score can be live until 4 hours after its tipoff. A game with a score can be live until its final, or until the night ends at 09:00 UTC.

Some stat crews never close a feed. A feed at 0:00 of the last period with a leader then also gives a final, on the page and in `live_card.py`. Two reads at least 4 minutes apart must have the same score and the same newest play. Until then the game is `live`. `live_card.py` then reads the game for 15 more minutes. If the game goes on, for example in overtime after a corrected shot, its `status` changes from `final` back to `live`. A feed that says the game is complete gives a final at once. The finals pass of `fetch_data.py` has the same rule for its saved finals. Its second read is the next pass. For 15 minutes after such a final, each pass reads the feed again. If the game goes on, the final goes away.

The feed of an ice hockey game has the `Type` `IceHockeyGame`. It has three periods of 20 minutes, and its plays have the seconds since the period began. The game clock has the seconds left, but in a feed with the `Source` `presto` it counts up too. A goal in overtime ends the game. In a shootout, `period` is `Shootout`. A game that a shootout decides has a tied final, because the feed does not say who won the shootout.

`tools/read_other_sport.py` gives another sport the scores of the Presto and StatBroadcast pages in Scott's Chrome. The program that writes the sport's slate runs it each minute, and puts each score into the slate as `final` or `snapshot`. The slate then has no `feed` for that game. It reads a game as two halves. For an events page, the extension goes to the game page of the sport. For a short link, the output has the address behind it as `link`.

A tool that publishes the card files chooses game by game. If the site's card file has a final, that game wins. If not, the game of `live-card/card/` counts.

## Tests

```bash
pip install pytest beautifulsoup4 pillow
python3 -m pytest tests -q
```

After a change of the page script (`LIVE_JS`), run all tests. Several test files run its functions with their own constants.

The browser model tests need `node` on the path and skip without it.

## Slates

- `fetch_data.py` builds `data/slates/YYYY-MM-DD.json` for today and tomorrow. Each slate records finals, newcomer lines, and top lines for the last three days.
- The lines come from the live feed first. They switch to the Box Score link on either team's schedule page at one of two points. One is 2.5 hours after tipoff. The other is when a schedule page posts its final score.
- A game cannot end before 45 minutes after tipoff. The fetcher drops a stored final in that window, so a wrong score cannot stay from build to build.
- `data/data.json` has the fetch time, the errors, the game count per date, and each team's conference for the team filter.
- On each run, `restamp_defense()` gives every stored slate the day's defense factors from `gameLeverages.json`. The season lists then rank every line by the current ratings.
- A schedule page can list a D3 game before the Stat Lab's `gameLeverages.json` does. An example is a tournament's second-day game, which the pages show as TBA until the first day ends. That game joins the slate with an even win chance, no leverage, and `modeled: false`. The page never calls its result an upset.
- A Stat Lab game that both schedule pages contradict stays out. On each team's page, a different D3 opponent appears that day, and that opponent's page lists the team too. Such a game is a projected tournament pairing (Salisbury at Marywood, 2026-11-07). The run prints it as a note.
- A Stat Lab game that neither page lists on its day moves to the day the pages agree on, within three days. If the pair is already on that day, the fetcher drops the game. La Verne vs Pacific was listed on 2026-11-07 and 11-08 and played on the 8th.
- A Stat Lab game that neither page lists at all stays out when both pages were read and neither shows a game that day. Buena Vista at North Central (MN) on 2026-11-10 is an example. Massey listed it, and both pages showed only Nov 7 and Nov 14.
- A game that a page adds stays out when either page calls it a scrimmage (Merchant Marine at Lehman, 2026-11-07).
- The fetcher resolves a page opponent by its link's site first, then by a name that fits one D3 school.
- The fetcher trusts a link to another NCAA member's site over the name. On 2026-11-15, NC Wesleyan's "Johnson & Wales (N.C.)" linked charlotte.jwuathletics.com. By name alone, the fetcher would have read it as Johnson & Wales Providence.
- A name that also fits a Division III team that does not count names no opponent (Hollins's "Johnson & Wales University", 2026-11-21).
- Games against Division I and II teams do not appear.

## Player names

- The roster name is canonical. `player_names.py` maps a box score spelling that differs to it in these cases, each only when one player fits:
  - the same words in another order
  - one name's words inside the other's
  - first initial plus last name
- A name that the roster lacks stays as written until the roster lists it.
- `newcomer_of()` and `newcomerOf()` match a newcomer line against the whole roster first. So a teammate who is not a newcomer stays a candidate. On 2026-11-14, Jaydn Pingree scored 34 points for Maine Farmington. A match against the newcomer list alone gave the points to her sister Jazmine, the only newcomer named Pingree.

## Season lists

- `season_lines()` builds three lists under the games. Each list shows the 20 best adjusted game scores since opening night. One list covers any player, one covers newcomers, and one covers freshmen.
- The lists read only the lines each slate stores, at most 15 per team per game. They keep a running cut at the fifteenth score.
- A player with more than one line in a list shows the count beside her name (`line_row()`, keyed by team and name).
- The class year in the line tables comes from `data/rosters.csv`. `tools/make_team_data.py` writes that file from `players.csv`. A line stored before the slates had a class gets it by name at build time.

## Hope compared to its own seasons

On a night Hope plays, the slate's Hope game has a `hope` field (`hope_section()` in `fetch_data.py`). The field lists the summed box score totals for 2025-26, for 2026-27 before that night, and for both. It adds the night's own totals once the box score is posted.

The page script computes the rates (`hopeRates()`). It fills the Now column from each feed read. A Sidearm full feed gives its team `Totals`. For Presto and ESPN feeds, the script sums the box lines. On other nights the page hides the Hope section. **Method and definitions** on the page gives the formulas.

## Data sources

| Source | What it gives |
|---|---|
| `thed3statlab.com/data/gameLeverages.json` | Every scheduled game between two NPI teams, with date, home, away, neutral, season efficiency ranks, pregame margin, home win chance, and each team's leverage. It also has `defense`, each team's factor for opposing players' game scores |
| `thed3statlab.com/data/newcomers.json` | Freshmen, incoming transfers, players with no 2025-26 minutes, and players under 30 minutes in 2025-26 |
| `thed3statlab.com/data/regulars.json` | Each team's 8 players with the most 2026-27 minutes per game, plus its All-American and All-Region honorees with an `honors` list. Each player has points, rebounds, and assists per game |
| `thed3statlab.com/data/seasonSimulations.json` | The tournament chance (`Tourn%`) and conference (`Conf`, for the team filter) of each team |
| Sidearm schedule pages | Tipoff, home or away, live stats link |
| Presto schedule pages (47 schools) | Tipoff, home or away, live stats link |
| NCAA directory `web3.ncaa.org/directory/api/directory/memberList?type=12&sportCode=WBB` | Each NCAA school with women's basketball, with its division, conference, and athletics site |
| Sidearm feed `sidearmstats.com/<client>/wbball/game.json` | Score, period, clock, and `IsComplete` (about 4 KB) |
| Presto feed `data.prestolivestats.com/xml/<site>/events/<event>.xml` | StatCrew XML with player stats |
| Presto box score page `<site>/sports/wbkb/<season>/boxscores/<YYYYMMDD>_<id>.xml` | Linescore (period or Final, visitor row first), then a player table per team |
| Sidearm hub feed `aggregation-service.sidearmsports.com/services/games.ashx?start_date=…&end_date=…` (behind sidearmstats.com/hub) | Every game a Sidearm school lists. Each listing has the tipoff in UTC, both teams' names and sites, the division, and the live stats link |
| ESPN `site.api.espn.com/apis/site/v2/sports/basketball/womens-college-basketball` | `scoreboard?dates=YYYYMMDD&groups=50&limit=500` gives Division I regular-season games, including games against D3 teams. `scoreboard/<id>` (about 14 KB) gives the live score. `summary?event=<id>` (about 500 KB) gives player box scores |
| StatBroadcast | Nothing a script can read. A game page open in Scott's Chrome gives the score and status (see [Reads from Chrome](#reads-from-chrome)) |

### The D3 Stat Lab files

- `export_scoreboard_inputs.py` in `d3-bball-npi` writes all four files.
- `gameLeverages.json` comes from `games.txt`, `game_leverages.csv`, and `eff.txt`. `eff.txt` blends the preseason projection into the box-score rating over each team's first eight games. Raw efficiency margins stay out.
- The `defense` factor is the cube of the D3 average adjusted defense divided by the team's. `DEFENSE_EXPONENT` in `export_scoreboard_inputs.py` sets the power, from a fit of this season's lines.
- A game added to a schedule after the last export is missing until the next export.
- `newcomers.json` comes from `players.csv` for 2027 and 2026. `regulars.json` comes from `players.csv` for 2027.
- The finals pass and the page list the regulars with no minutes in a game (`sat_out()`, `satOut()`). Team games are the team's total minutes divided by 200. A missing `regulars.json` leaves the list empty.
- `seasonSimulations.json` is published with the simulations.

### Sidearm schedule pages

- Times often print with no zone, so each school's zone comes from `data/schools.csv`. A page prints an away game's time in the host's zone. So a time with no zone is read in the home team's zone, except at a neutral site (`at_venue()`). "Noon" and "Midnight" count as times.
- At a neutral site, the site reads each page in that school's own zone and takes the earlier tip (`first_tip()`). The site uses a page that names its zone before a page that does not. On 2026-12-20, UMass Boston's page listed its game with Concordia (WI) in San Juan at "1:30 PM", Eastern time. Concordia's page listed "2:30 PM", Puerto Rico time, and the site read that as 3:30 PM Eastern time.
- After a tipoff time passes, the site keeps it when a page shows a later time or none. It takes an earlier time (`kept_tip()`).
- The home page sometimes lists a game with no time while the away page has it.
- Conference-hosted pages (Penn St. Brandywine on gounitedeast.com) use the older table layout with no live stats links. `sidearm_table_rows()` reads them.
- Many Division I sites use a newer layout of game cards. `sidearm_card_rows()` reads these cards. Their parts are a "vs" or "at" stamp, a date such as "Oct 28 (Wed) 7:00 PM", the opponent linked as "<name> Website", and a Live stats or Stats link.
- A D1 or D2 host's page supplies a tipoff or link that the D3 page omits. Its times print without a zone, so the D3 team's zone applies.
- Hosts label exhibitions differently from their guests (Green Bay: "UW-Stevens Point (Exh.)"). So D1 and D2 games match rows whatever the label. Some hosts do not list an exhibition at all (Cal State Fullerton, Binghamton).
- Rhodes (rhodeslynx.com, 2026-11-14) uses a component layout. It embeds the season's first 20 games as JSON in `var obj = {"type":"events", ...}` script blocks. The browser draws the list, so the list reader finds nothing. `sidearm_component_rows()` reads the JSON (links, results, tipoffs). It fills the rest of the season from the site's plain-text schedule, `/services/schedule_txt.ashx?schedule=<id>`. That schedule has no links and shows "Postponed" in the result column.
- A Sidearm row's result column reads "Postponed" or "Canceled" when the game is off. Such a game shows that word in place of its tipoff, gets no checks, and keeps no final.
- The regex must stop at the class name. The row also has a `sidearm-schedule-game-result-final` element that says "Final" (Hendrix vs Rhodes, 2026-11-07).

### Presto schedule pages

- Presto sites use at least three templates. They are cards, newer cards, and tables. Every template puts "Women's Basketball event: November 14 02:00 PM: ..." in each link's `aria-label`.
- Source URLs name the 2025-26 season. `season_url()` swaps in 2026-27.
- Some sites sometimes return a 200 page with no games. The fetcher then reads the page a second time.
- On 2026-10-26, 45 of the 47 Presto sites answered scripted requests with an AWS WAF bot challenge. Austin returned 403 and VTSU Johnson returned 404. Their games took tipoff and feed from the opponent's page.
- On 2026-10-28, 23 Presto sites answered 405 (CloudFront "Request blocked").
- On 2026-11-07, every Presto schedule and box score page answered 405 to the runner with any user agent, and answered the Mac. Finals for Presto-only matchups (La Roche at Carnegie Mellon, Thomas at Elms) never arrived.
- The Mac now reads those pages into `data/presto_cache.json` before each dispatched run (`fetch_data.py --presto`). When a Presto page refuses the runner, `schedule_rows()` and `read_presto_page()` use that copy. A cached in-progress box score counts as a snapshot for 2 hours. A cached final counts at any age.
- Their D1 and D2 games come from the Sidearm hub (same day) and ESPN (regular season).
- Huntingdon uses a template the reader does not parse.

### NCAA directory

- The directory is open JSON, about 1.3 MB.
- Sidearm schedule rows link the opponent's athletics site, which matches the directory's `athleticWebUrl`. Presto rows have no such link, so those rows match by name, and only when one school fits.
- National Association of Intercollegiate Athletics (NAIA) and two-year schools are not in it.

### Live stats feeds

A live stats feed counts for a game only when it shows that game:

- Two of our teams' players in its box score make the feed ours.
- If none of our players appear, the feed belongs to another game. A host's crew can run one feed for its whole tournament.
- Without players, one feed side has to match a team name or code.

Sidearm feeds:

- CORS is open. The feed has only the client's latest game, so the page checks `Game.Date`.
- A crew can reuse the feed for its next game. The earlier box score is then gone from the feed. So the fetcher reads finals from the schedule page's Box Score link (`/sports/womens-basketball/stats/<season>/<opponent>/boxscore/<id>`). That page lists the visiting team first, writes names as "Last,First", and has the date in the title.
- Player box scores come only with `?detail=full` (about 300 KB).
- A crew's box score page can name one team's players after the other team's. Rhodes's page for Babson at Dallas (2026-11-14) gave six Babson players the names of Rhodes players with the same jersey numbers. `crew_named()` drops a line whose name fits the other roster and not its own. Those players' lines then appear under neither team.
- Every Sidearm site has a stats page that names a client.
- A women's schedule page can link the host's men's folder. On 2026-11-11, Alvernia's page sent its game at Ursinus to `ursinusathletics.com/sidearmstats/mbball`. The card said "no live stats" while `wbball` had the final. `womens()` maps an `mbball` folder to `wbball` in every link read.
- A client's feed answers 404 until its first game of the season starts. A school whose crews use StatBroadcast may never have one. So a 404 before tipoff gives no information. `house_feed()` uses the host's feed without reading it first.
- A tournament host runs its own game on `wbball` and the other game on `wbball2` (Hope, 2026-11-07). The schools' pages can link either folder until the hour before tipoff. When a feed shows another game after tipoff, the page and the finals pass try the host's other folders (`sibling_feeds()`, `siblingFeeds()`). They adopt the folder that shows the game.
- A neutral game at a third school takes that school's listing of it first ("SUNY Cobleskill vs. Christopher Newport" on Susquehanna's page, `host_listings()`). Next comes a page link to a site that is neither team's own, then either team's own link. On 2026-11-07, Christopher Newport's page linked its own idle feed for its game at Susquehanna.
- Every other feed the pages gave is kept as `alt_feeds`. The page and the finals pass try those after the host's other folders.
- Newer sites also serve one game at `<site>/api/livestats?game_id=<n>`, with CORS on some sites and not others. `LIVE_JS` does not use it.

Presto feeds:

- The fetcher uses a Presto feed only when the live stats link points at prestolivestats.com. The school-hosted `boxscores/*.xml` links are HTML pages without CORS.
- Many Presto rows link a short link on the school's own site that redirects to the stats page (`gocobbers.com/links/rsensu`, Concordia (MN) vs Minnesota Morris, 2026-11-11).
- The Mac's run resolves each short link of a game in its window once (`short_target()`). That takes one paced request and does not follow the redirect. The run stores the target in the cache's `links` map. Every link reader checks that map (`unshorten()`). Until the Mac resolves the short link, the game has neither a feed nor a box score page.

### Presto box score pages

- The page serves HTML despite the `.xml` name, with no CORS, so only the fetcher reads it. It updates during the game.
- Until the Mac's copy of the page gives a score, the card says "stats on Presto" (`statsLabel()`).
- The date line can run a day ahead (UTC), so the date comes from the link.
- Player cells come as `F 5 Marissa Nudd` or `25 - Long,Caroline - F`. Most mark the name with `.player-name`.
- Every Presto site answers 405 to the runner since 2026-11-07. The Mac's copy in `data/presto_cache.json` replaces the live page.
- A link can return 404 (Fitchburg St., 2026-11-06). The opponent's page link is then the fallback.

### Sidearm hub feed

- The hub is open JSON with CORS open. It answers only for about yesterday through tomorrow.
- Team sites do not always match ours. SUNY Geneseo uses knights.geneseo.edu. Binghamton uses binghamtonbearcats.com, while the NCAA directory has bubearcats.com.
- So `hub_teams()` falls back to the live stats link's site, which belongs to the school that posted the listing (`location.han` "A" means the away team). Then it falls back to the name. Games added from the hub use sites only.
- D3 pages often omit an exhibition at a Division I school (Spalding at Bellarmine, 2026-10-29). So the hub can add a game for any D3 team.
- A listing can name the wrong opponent. On 2026-10-28 Indiana listed "Marian" with the site and school ID of Marian of Wisconsin. Marian of Indiana (NAIA) listed the same game.
- A team that the hub puts against two different `school_global_id` values that day adds no game.
- Exhibition labels are in `game_promotion_name` ("Exhibition", "Scrimmage") or on a team name.
- The hub skips listings with status "C".
- A TBA game shows midnight UTC on its date.
- A stat crew can leave a template's team name in the feed. Butler's feed named Columbia as the visitor for the Franklin game. The visitor ID was `FRA`.

### ESPN

- CORS is open. The scoreboard has no exhibitions.
- A team outside Division I has `conferenceId` null and `isActive` false.
- Names are ESPN's ("Rose Hulman", "Colby Sawyer"), so a match needs an exact name.
- ESPN adds a game only for a D3 team whose page could not be read. The host's schedule page must also link that D3 team's site that day.
- ESPN gives a feed to a D1 game with no other feed (hosts that use StatBroadcast).

### StatBroadcast

- Cloudflare blocks scripted requests, the data calls need per-session tokens, and there is no CORS.
- Rows show the link only. From tipoff the card says "stats on StatBroadcast" (`statsLabel()`). Without it, the card would say "no live stats" 45 minutes after tipoff.
- The final comes from the Sidearm box score page afterward.
- A game page open in Scott's Chrome gives the score from tipoff. Its tab title reads "Visitor score, Home score - status", visitor first, with short names ("UNT 38, UTSA 39 - FINAL", 2026-12-05). The page names the teams in full as "Visitor vs. Home". Before the game the title has no score.

## Refresh chores

- After each simulation rerun or roster update, run `uv run python export_scoreboard_inputs.py` in `~/projects/d3-bball-npi`. Then commit and push The D3 Stat Lab.
- When a school changes its site or a team joins, update `team_base_websites.csv` in `d3-bball-npi`. Then run `python3 tools/make_schools.py` here.
- Schools change divisions, so run `python3 tools/make_ncaa_members.py` each fall.
- A known D1 or D2 game can be missing. No page lists it, it is an exhibition on a blocked team's schedule, or the hub does not list it yet. Then add it to `data/extra_games.json` with `division`, `d3`, and `tip`.
- `make_schools.py` keeps only the teams in `2027/teams_mapping.txt`. Change `SEASON` there each fall.

## Refresh

### Schedule

- GitHub Actions runs `fetch_data.py` and `build_site.py` at 6 a.m., noon, and 4 p.m. Eastern standard time (`7 11,17,21 * * *`).
- If `fetch_data.py` crashes, the run still builds and pushes the site, and then fails. If only some pages do not answer, the program ends with exit 3 and the run passes. The log lists those pages.
- It also runs them at 2:37 a.m. from November through March to record finals (`37 7 * 11,12,1,2,3 *`).
- On game nights in that season it runs `fetch_data.py --finals` every 20 minutes from 6 p.m. to 1 a.m. Eastern standard time. On weekends the finals pass also runs in the afternoon from noon.
- The finals pass records finals, box score lines, and live score snapshots from Presto box score pages. It reads only the schedule pages those games need, in about 80 seconds.
- The pass also takes a live stats link that a schedule page added or changed after the last full run (`refresh_feed()`). Schools post the link on game day. A new link counts when the game had no feed, or when the new link is on the same site as the old one.

### Dispatch from the Mac

- GitHub started the 4 p.m. run 3 hours 44 minutes late on 2026-11-06 and never started the 20-minute runs. It started the 6 a.m. run at 9:17 a.m. on 2026-11-07.
- So the Mac starts every run by dispatch. `tools/dispatch_finals.sh` runs through launchd every 5 minutes, and with `--reads` every 2 minutes while a hot game is on.
- A queued run fetches the newest `main` when it starts. So the script skips a dispatch while another run is queued. A run queued more than 4 minutes with none in progress is stuck: the script cancels it and dispatches a new one.
- The script dispatches a full run once in each daily hour: 6 a.m., noon, and 4 p.m. Eastern standard time, plus 2 a.m. in season.
- It dispatches a finals pass every 20 minutes on game nights. It also dispatches one when a game in the live slates tipped off 0 to 4 hours ago without a final (Saturday afternoon tournaments). A game with a saved score counts until the night ends at 09:00 UTC.
- Before each run, the script pulls the runner clone `~/projects/tonight-d3wbb-runner`, runs `fetch_data.py --presto` there, and pushes `data/presto_cache.json`.
- The cron stays as a backup for when the Mac sleeps.
- When two runs write at once, the later run's generated files win the rebase.

### Presto reads

- The Mac's `fetch_data.py --presto` reads Presto pages one at a time, 10 seconds apart, and at most 45 a run (`PRESTO_PACE`, `PRESTO_BUDGET`).
- It reads in this order:
  1. the schedule pages of Presto schools with a game in the window
  2. those games' box score pages
  3. the other schools
- Presto's AWS WAF answers a JavaScript challenge after about six requests a minute from one address. On 2026-11-08, twelve parallel reads got a challenge on every box score page.
- `get()` raises on a challenge. A challenge shows as status 202, an `x-amzn-waf-action` header, or a short page that loads `challenge.js`. The cache keeps the last copy of a page that fails.
- Presto's newer page template (SUNY Delhi, Curry, Eureka, 2026-11-08) serves empty tables. It loads the box from the school's own `/action/sports/liveupdate?e=<event>&h=<hash>` JSON. That JSON is the "Basketball LiveStats In-Arena Tool" export with status, linescore, and player lines. It has no CORS, so the browser cannot read it.
- `pt3_source()` finds the hash in the page's `conf` block. `pt3_box()` turns the JSON into the same box dict, as a second paced request.

### Reads from Chrome

Presto and StatBroadcast refuse scripted requests but serve Scott's own Chrome. So an extension in Scott's Chrome sends each open box score tab to a receiver on the Mac.

1. `tools/chrome_reader/content.js` runs on Presto box score pages (`*/sports/wbkb/*/boxscores/*`) and StatBroadcast game pages (`stats.statbroadcast.com/broadcast/?id=<event>`). Every minute it sends the tab's address and title. It adds the page HTML for Presto and the page text for StatBroadcast. Older Presto templates do not update in place, so it reloads a Presto tab every 3 minutes. It stops once the receiver says the game is complete.
2. `tools/chrome_receiver.py` listens on `127.0.0.1:8787`. It parses Presto pages with `presto_box()`, or with `presto_live_box()` while Presto serves its live view, and StatBroadcast pages with `statbroadcast_box()`. Then it writes `logs/chrome_reads.json`. It takes a read only with the `X-Tonight-Reader` header and a JSON body. A web page cannot send both to another address. launchd runs the receiver at login. Log in `logs/reader.log`. The last page that gave no box is in `logs/last_no_box.html`.
3. Every 5 minutes, and every 2 minutes in the `--reads` job, `tools/dispatch_finals.sh` runs `tools/open_game_tabs.py`. That script opens a Chrome tab for a game in progress with no score from the last 10 minutes. For a StatBroadcast game, whose tab posts each minute, the limit is 3 minutes. The game tipped off less than 4 hours ago, or it has a saved score and the night did not end (09:00 UTC). Its card links a Presto box score or a StatBroadcast game page. It opens each page once a night. Those tabs end in `#tonight-auto`, and the extension closes them when the game is complete or after 4 hours. `logs/opened_tabs.json` lists the pages it opened.
4. `tools/dispatch_finals.sh` copies the file into the runner clone and pushes it with the Presto cache every 5 minutes.
5. `cached_box()` takes a final first, then the newer of the Mac's copy and the Chrome read of a Presto page. `statbroadcast_read()` finds the read of a StatBroadcast game by its event id. A card can link a StatBroadcast events page. Then the function uses the game page stored for that game's teams, or a read that names both teams. A snapshot from a Chrome read has the read's time. So a read from a closed tab does not look new. The finals pass turns a read in progress into a snapshot and a final into the game's score. The box score page still gives the player lines later.
6. A read in progress counts for 15 minutes (`CHROME_LIVE`), and a final at any age. With no read, a game shows what it showed before: the Mac's Presto copy, or "stats on StatBroadcast".
7. The Mac's Presto passes skip a box score that Chrome read with player lines in the last 5 minutes. A read of Presto's live view has the score only, so the passes still read that page.

Setup, once:

1. In Chrome, open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, and pick `tools/chrome_reader`.
2. Install the receiver: `cp tools/com.scottpeterson.tonight-d3wbb-reader.plist ~/Library/LaunchAgents/ && launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.scottpeterson.tonight-d3wbb-reader.plist`.

The Presto tabs of all sports share six requests a minute (`PER_MINUTE` in `tools/chrome_receiver.py`). If the open tabs need more, each reload time gets longer by the same factor, so a game with more interest still reloads more often.

On a game night, keep Chrome running. When a tab that `open_game_tabs.py` opened shows a challenge, pass it. After a change to `tools/chrome_reader`, click the reload button on the extension's card in `chrome://extensions`.

### In the browser

- Live scores do not come from the cron. The page reads each game's feed in the viewer's browser.
- An open page rereads tonight's slate every 10 minutes to get new finals and links.
- Crews start feeds late. On 2026-11-08, La Verne, UMass Dartmouth, Hollins, and Smith showed nothing 9 minutes after tipoff. A card whose feed does not show its game yet checks by its interest score, at least every 5 minutes, for 45 minutes after tipoff.
- After that the card checks every 10 minutes until 4 hours after tipoff. A tournament host's feed shows the earlier game first.
- The host's feed can move on to another game that day (Susquehanna's doubleheader, 2026-11-07). Then the card goes to Final as "Final pending". It does so at once if this browser saw the game live, and otherwise 2 hours after tipoff. It takes its score from the slate once a schedule page links the box score. Sidearm keeps no copy of the earlier game, so nothing else can supply it sooner.
- Only a feed side that names a team other than ours means the feed moved on.
- A feed that names both our teams but lists other players in the box score is a bad read. The card keeps its last score. An ended game that showed a score keeps checking every 10 minutes until the night ends at 09:00 UTC, so it comes back when the feed shows it again.
- On 2026-11-13, York (PA)'s feed alternated between Mary Washington at York and a 97-51 game with other players. An ended game stopped checking then, so one such read froze the card at "Final pending". That case led to the rule above.
- A final that the browser reads from a feed stays in that browser for 4 days. So a reload keeps the game final after the feed moves on to the host's next game.

## Design check notes

- `measure_consistency.py` reports `icon-fill` on the legend: 6 outline icons and 1 filled icon. The filled icon is the dot for a game in progress. The legend shows each symbol as it appears on a card. A card shows a live game with a filled dot in the `--live` color.
