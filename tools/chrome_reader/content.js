// Reads the open box score tab every READ_MS and sends it to the receiver through background.js. The receiver
// answers {ok, complete}. Reads stop once it says the game is complete.
//
// - StatBroadcast updates its page itself. Its tab title gives the score and status. The page names the teams as
//   "Visitor vs. Home".
// - A StatBroadcast events page (statbroadcast.php?gid=ccmm) lists every sport a school broadcasts. When
//   tools/open_game_tabs.py opens one, its URL has the game's date and teams. The script finds that game's
//   row of the tab's sport, sends the receiver the link to its game page, and goes to that page.
// - On newer Presto templates, the box score page updates during the game. Older templates stay as served. So the
//   script reloads a Presto tab every RELOAD_MS until the game is complete. More than about six Presto requests a
//   minute from one address get a bot challenge, so keep RELOAD_MS at 3 minutes or more.
const READ_MS = 60 * 1000;
const RELOAD_MS = 3 * 60 * 1000;
// If Presto serves its rate-limit page, the script waits BLOCKED_MS before the next reload. Each reload of a
// blocked page counts against the limit.
const BLOCKED_MS = 10 * 60 * 1000;
const STATBROADCAST = location.hostname === 'stats.statbroadcast.com';
const EVENTS = /(^|\.)statbroadcast\.com$/.test(location.hostname) && location.pathname.startsWith('/events/');
// tools/open_game_tabs.py tags the tabs it opens. Each message says so in `auto`, and background.js records the
// tab by its id and closes it. The tag can drop off the URL later, so only the first message needs it.
const params = new URLSearchParams(location.hash.slice(1));
const AUTO = params.has('tonight-auto');
// tools/read_other_sport.py opens an events page only if the receiver knows a version. Version 1.3 sent none, and it looks
// only for a women's row.
const VERSION = chrome.runtime.getManifest().version;
// tools/read_other_sport.py names its sport in the tag. A tab with no sport is for women's basketball.
const SPORT = params.get('sport');
// A school's calendar page writes a row as "12-29-26 Belhaven 25, MUW 10 MBB" (Millsaps, 2026-12-29). A tournament page
// writes "Dec 29 Emmanuel (MA) vs. Skidmore Men's Basketball".
const ROWS = {mbb: /\bMen.?s Basketball|\bMBB\b/i};
const ROW = SPORT ? ROWS[SPORT] : /Women.?s Basketball|\bWBB\b/i;
// The date of a row in either form. The climb from a link stops at the first element with a sport and any date, so that it
// never takes the date or the sport of another row.
const DATED = /\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d|\b\d\d-\d\d-\d\d\b/;
let timer = null;
let reload = null;
// The receiver answers each read with the reload interval for the game's interest tier: 90 seconds for a hot game,
// 6 minutes for a cold one. The tab keeps RELOAD_MS until the first answer.
let reloadMs = RELOAD_MS;
const loadedAt = Date.now();
let blocked = false;

function read() {
  const msg = {url: location.href, title: document.title, at: new Date().toISOString(), auto: AUTO, version: VERSION};
  if (STATBROADCAST) msg.text = (document.body ? document.body.innerText : '').slice(0, 4000);
  else msg.html = document.documentElement.outerHTML;
  chrome.runtime.sendMessage(msg, answer => {
    if (chrome.runtime.lastError || !answer || !answer.ok) {
      console.log('[tonight reader] not read', chrome.runtime.lastError || answer);
    } else if (answer.blocked && !STATBROADCAST && !blocked) {
      blocked = true;
      clearTimeout(reload);
      reload = setTimeout(() => location.reload(), BLOCKED_MS);
    } else if (answer.complete) {
      clearInterval(timer);
      clearTimeout(reload);
    } else if (!STATBROADCAST && !blocked && answer.reload_ms && answer.reload_ms !== reloadMs) {
      reloadMs = answer.reload_ms;
      clearTimeout(reload);
      reload = setTimeout(() => location.reload(), Math.max(0, loadedAt + reloadMs - Date.now()));
    }
  });
}

// The words of a team name that can appear on an events page row: "Concordia (MN)" gives "concordia".
function words(name) {
  return name.toLowerCase().replace(/\([^)]*\)/g, ' ').split(/[^a-z]+/)
    .filter(w => w.length > 2 && !['college', 'university', 'the', 'and', 'saint'].includes(w));
}

// The game page of the row of the tab's sport on the game's date that names the most words of its two teams.
function findGame() {
  const day = params.get('date');
  if (!day || !ROW) return null;
  const [y, m, d] = day.split('-').map(Number);
  const mon = new Date(y, m - 1, d).toLocaleString('en-US', {month: 'short'});
  const onDay = new RegExp('\\b' + mon + '\\s+0?' + d + '\\b|\\b' + [m, d].map(n => String(n).padStart(2, '0')).join('-') + '-' + y % 100 + '\\b');
  const teams = (params.get('teams') || '').split('|').flatMap(words);
  let best = null;
  for (const a of document.querySelectorAll('a[href*="stats.statbroadcast.com/broadcast/"]')) {
    let el = a, text = '';
    for (let i = 0; i < 6 && el; i++, el = el.parentElement) {
      text = el.innerText || '';
      if (/Basketball|\b[MW]BB\b/i.test(text) && DATED.test(text)) break;
    }
    if (text.length > 400 || !ROW.test(text) || !onDay.test(text)) continue;
    const hits = teams.filter(w => text.toLowerCase().includes(w)).length;
    const id = new URL(a.href).searchParams.get('id');
    if (id && hits > 0 && (!best || hits > best.hits)) best = {hits, href: 'https://stats.statbroadcast.com/broadcast/?id=' + id};
  }
  return best && best.href;
}

function follow(tries) {
  const href = findGame();
  if (href) {
    chrome.runtime.sendMessage({url: location.href, follow: href, date: params.get('date'), sport: SPORT, auto: AUTO, version: VERSION}, () => {
      location.href = href + (AUTO ? '#tonight-auto' + (SPORT ? '&sport=' + SPORT : '') : '');
    });
  } else if (tries > 0) {
    setTimeout(() => follow(tries - 1), 3000);
  } else if (AUTO) {
    console.log('[tonight reader] no game row on', location.href);
    chrome.runtime.sendMessage({close: true, auto: AUTO});
  }
}

if (EVENTS) {
  // The page fills its list after a check by Cloudflare, so the script looks for the row for a minute.
  if (params.get('date')) setTimeout(() => follow(20), 2000);
} else {
  setTimeout(() => {
    read();
    timer = setInterval(read, READ_MS);
    if (!STATBROADCAST) reload = setTimeout(() => location.reload(), RELOAD_MS);
  }, 5000);
}
