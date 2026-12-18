// Forwards each read from content.js to the receiver on this Mac (tools/chrome_receiver.py) and returns its answer.
// A page script cannot reach 127.0.0.1, but the extension's service worker can, through host_permissions.
//
// This worker also closes the tabs that tools/open_game_tabs.py opened. Until 2026-12-18 the page script closed
// them, and many stayed open overnight:
// - The page script knew a tab was the script's only from #tonight-auto in its URL. StatBroadcast dropped the tag
//   when the tab went from an events page to its game page (Waynesburg at Marietta, 2026-12-18).
// - It checked the 4-hour limit only after a successful read, so a tab that stopped reading never closed.
// - Chrome stops the timers of a background tab that it puts to sleep.
// Now the worker records each such tab by its tab id, which stays the same through navigation and reloads, in
// chrome.storage.local, which outlives the worker. A tab is recorded the first time it reports #tonight-auto. An
// alarm every SWEEP_MINUTES closes a recorded tab when any of these is true:
// - The receiver said its game is complete.
// - It has had no answer from the receiver for STALE_MS.
// - It opened more than AUTO_MS ago.
// Tabs that Scott opens himself never report the tag, so they stay open.
const RECEIVER = 'http://127.0.0.1:8787/read';
const AUTO_MS = 4 * 60 * 60 * 1000;
const STALE_MS = 30 * 60 * 1000;
const SWEEP_MINUTES = 5;

async function tracked() {
  return (await chrome.storage.local.get('auto')).auto || {};
}

async function save(tabs) {
  await chrome.storage.local.set({auto: tabs});
}

// Records a tab the first time it reports #tonight-auto, and stamps each answer from the receiver.
// Returns true when the tab is recorded.
async function note(tabId, read, answer) {
  const tabs = await tracked();
  const key = String(tabId);
  if (!tabs[key] && !read.auto) return false;
  const now = Date.now();
  const t = tabs[key] || {opened: now, answered: now};
  if (answer && answer.ok) t.answered = now;
  if (answer && answer.complete) t.complete = true;
  tabs[key] = t;
  await save(tabs);
  return true;
}

async function close(tabId) {
  const tabs = await tracked();
  delete tabs[String(tabId)];
  await save(tabs);
  try {
    await chrome.tabs.remove(tabId);
  } catch (e) {
    // The tab is already closed.
  }
}

async function sweep() {
  const tabs = await tracked();
  const now = Date.now();
  for (const [key, t] of Object.entries(tabs)) {
    if (t.complete || now - t.answered > STALE_MS || now - t.opened > AUTO_MS) await close(Number(key));
  }
}

function schedule() {
  chrome.alarms.create('sweep', {periodInMinutes: SWEEP_MINUTES});
}

chrome.runtime.onInstalled.addListener(schedule);
chrome.runtime.onStartup.addListener(schedule);
chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === 'sweep') sweep();
});
chrome.tabs.onRemoved.addListener(async tabId => {
  const tabs = await tracked();
  if (tabs[String(tabId)]) {
    delete tabs[String(tabId)];
    await save(tabs);
  }
});

chrome.runtime.onMessage.addListener((read, sender, reply) => {
  const tabId = sender.tab ? sender.tab.id : undefined;
  // content.js asks to close a tab that tools/open_game_tabs.py opened, when an events page has no row for its game.
  if (read.close) {
    if (tabId !== undefined) {
      note(tabId, read, null).then(mine => {
        if (mine) close(tabId);
      });
    }
    return false;
  }
  fetch(RECEIVER, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Tonight-Reader': '1'},
    body: JSON.stringify(read),
  })
    .then(r => r.json())
    .then(async answer => {
      reply(answer);
      if (tabId !== undefined && (await note(tabId, read, answer)) && answer.complete) await close(tabId);
    })
    .catch(async e => {
      reply({ok: false, error: String(e)});
      if (tabId !== undefined) await note(tabId, read, null);
    });
  return true;
});
