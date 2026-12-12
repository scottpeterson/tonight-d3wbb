// Reads the open box score tab every READ_MS and sends it to the receiver through background.js. The receiver
// answers {ok, complete}. Reads stop once it says the game is complete.
//
// - StatBroadcast updates its page itself. Its tab title gives the score and status. The page names the teams as
//   "Visitor vs. Home".
// - A StatBroadcast events page (statbroadcast.php?gid=ccmm) lists every sport a school broadcasts. When
//   tools/open_game_tabs.py opens one, its URL carries the game's date and teams. The script finds that game's
//   women's basketball row, sends the receiver the link to its game page, and goes to that page.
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
// tools/open_game_tabs.py tags the tabs it opens. Those close when the game is complete, or after AUTO_MS.
const params = new URLSearchParams(location.hash.slice(1));
const AUTO = params.has('tonight-auto');
const AUTO_MS = 4 * 60 * 60 * 1000;
const opened = Number(sessionStorage.getItem('tonight-opened')) || Date.now();
sessionStorage.setItem('tonight-opened', String(opened));
let timer = null;
let reload = null;
let blocked = false;

function read() {
  const msg = {url: location.href, title: document.title, at: new Date().toISOString()};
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
      if (AUTO) chrome.runtime.sendMessage({close: true});
    }
    if (AUTO && Date.now() - opened > AUTO_MS) chrome.runtime.sendMessage({close: true});
  });
}

// The words of a team name that can appear on an events page row: "Concordia (MN)" gives "concordia".
function words(name) {
  return name.toLowerCase().replace(/\([^)]*\)/g, ' ').split(/[^a-z]+/)
    .filter(w => w.length > 2 && !['college', 'university', 'the', 'and', 'saint'].includes(w));
}

// The game page of the women's basketball row on the game's date that names the most words of its two teams.
function findGame() {
  const day = params.get('date');
  if (!day) return null;
  const [y, m, d] = day.split('-').map(Number);
  const mon = new Date(y, m - 1, d).toLocaleString('en-US', {month: 'short'});
  const onDay = new RegExp('\\b' + mon + '\\s+0?' + d + '\\b');
  const teams = (params.get('teams') || '').split('|').flatMap(words);
  let best = null;
  for (const a of document.querySelectorAll('a[href*="stats.statbroadcast.com/broadcast/"]')) {
    let el = a, text = '';
    for (let i = 0; i < 6 && el; i++, el = el.parentElement) {
      text = el.innerText || '';
      if (/Basketball/i.test(text)) break;
    }
    if (text.length > 400 || !/Women.?s Basketball/i.test(text) || !onDay.test(text)) continue;
    const hits = teams.filter(w => text.toLowerCase().includes(w)).length;
    const id = new URL(a.href).searchParams.get('id');
    if (id && hits > 0 && (!best || hits > best.hits)) best = {hits, href: 'https://stats.statbroadcast.com/broadcast/?id=' + id};
  }
  return best && best.href;
}

function follow(tries) {
  const href = findGame();
  if (href) {
    chrome.runtime.sendMessage({url: location.href, follow: href, date: params.get('date')}, () => {
      location.href = href + (AUTO ? '#tonight-auto' : '');
    });
  } else if (tries > 0) {
    setTimeout(() => follow(tries - 1), 3000);
  } else if (AUTO) {
    console.log('[tonight reader] no game row on', location.href);
    chrome.runtime.sendMessage({close: true});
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
