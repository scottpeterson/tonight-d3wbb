// Forwards each read from content.js to the receiver on this Mac (tools/chrome_receiver.py) and returns its answer.
// A page script cannot reach 127.0.0.1, but the extension's service worker can, through host_permissions.
const RECEIVER = 'http://127.0.0.1:8787/read';

chrome.runtime.onMessage.addListener((read, sender, reply) => {
  // content.js asks to close a tab that tools/open_game_tabs.py opened, once its game is over.
  if (read.close) {
    if (sender.tab) chrome.tabs.remove(sender.tab.id);
    return false;
  }
  fetch(RECEIVER, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Tonight-Reader': '1'},
    body: JSON.stringify(read),
  })
    .then(r => r.json())
    .then(answer => reply(answer))
    .catch(e => reply({ok: false, error: String(e)}));
  return true;
});
