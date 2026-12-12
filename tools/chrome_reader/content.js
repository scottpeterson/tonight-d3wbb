// Reads the open box score tab every READ_MS and sends it to the receiver through background.js. The receiver
// answers {ok, complete}. Reads stop once it says the game is complete.
//
// - StatBroadcast updates its page itself. Its tab title gives the score and status. The page names the teams as
//   "Visitor vs. Home".
// - On newer Presto templates, the box score page updates during the game. Older templates stay as served. So the
//   script reloads a Presto tab every RELOAD_MS until the game is complete. More than about six Presto requests a
//   minute from one address get a bot challenge, so keep RELOAD_MS at 3 minutes or more.
const READ_MS = 60 * 1000;
const RELOAD_MS = 3 * 60 * 1000;
// If Presto serves its rate-limit page, the script waits BLOCKED_MS before the next reload. Each reload of a
// blocked page counts against the limit.
const BLOCKED_MS = 10 * 60 * 1000;
const STATBROADCAST = location.hostname === 'stats.statbroadcast.com';
// tools/open_game_tabs.py tags the tabs it opens. Those close when the game is complete, or after AUTO_MS.
const AUTO = location.hash === '#tonight-auto';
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

setTimeout(() => {
  read();
  timer = setInterval(read, READ_MS);
  if (!STATBROADCAST) reload = setTimeout(() => location.reload(), RELOAD_MS);
}, 5000);
