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
const STATBROADCAST = location.hostname === 'stats.statbroadcast.com';
let timer = null;
let reload = null;

function read() {
  const msg = {url: location.href, title: document.title, at: new Date().toISOString()};
  if (STATBROADCAST) msg.text = (document.body ? document.body.innerText : '').slice(0, 4000);
  else msg.html = document.documentElement.outerHTML;
  chrome.runtime.sendMessage(msg, answer => {
    if (chrome.runtime.lastError || !answer || !answer.ok) {
      console.log('[tonight reader] not read', chrome.runtime.lastError || answer);
    } else if (answer.complete) {
      clearInterval(timer);
      clearTimeout(reload);
    }
  });
}

setTimeout(() => {
  read();
  timer = setInterval(read, READ_MS);
  if (!STATBROADCAST) reload = setTimeout(() => location.reload(), RELOAD_MS);
}, 5000);
