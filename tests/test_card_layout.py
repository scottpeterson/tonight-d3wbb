"""Game cards in a real browser: no text line runs into another line or a control, and no box cuts text off.

East Texas Baptist vs Lyon, 2026-12-15: the state line "Halftime · about 2 min in · 13 min left" ran under the
watchlist star at phone width. The state is a nowrap span in a grid cell narrower than its text. This test renders
cards with the longest states and names the page can show, at 320, 390, and 1200 px, and measures them with the same
code as the design skill's scripts/check_overlap.py.

Needs Playwright and its Chromium: uv run --with beautifulsoup4 --with pytest --with playwright pytest tests
"""
import functools
import http.server
import threading

import pytest

import build_site

sync_api = pytest.importorskip("playwright.sync_api")

# The same measure as ~/.claude/skills/design/scripts/check_overlap.py, limited to the cards.
MEASURE = """
(root) => {
  const visible = el => { const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0; };
  // checkVisibility also catches the content of a closed <details>, which keeps its layout boxes.
  const shown = el => el.checkVisibility({contentVisibilityAuto: true, opacityProperty: true, visibilityProperty: true}) && visible(el);
  const name = el => el.tagName.toLowerCase() + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\\s+/).join('.') : '');
  const boxes = [];
  for (const scope of document.querySelectorAll(root)) {
  const walk = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const n = walk.currentNode, el = n.parentElement;
    if (!n.textContent.trim() || !shown(el)) continue;
    const range = document.createRange(); range.selectNodeContents(n);
    for (const r of range.getClientRects()) if (r.width > 1 && r.height > 1) boxes.push({ el, kind: 'text', r, text: n.textContent.trim() });
  }
  }
  document.querySelectorAll(root.split(',').map(x => x + ' button, ' + x + ' svg, ' + x + ' img').join(',')).forEach(el => {
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') return;
    // A button with no fill, border, or shadow shows only its label, which the text pass measures. Its tap area is
    // not drawn, so it running past the label is not text running into text.
    const cs = getComputedStyle(el), bare = ['BUTTON', 'A'].includes(el.tagName) && /rgba\\(0, 0, 0, 0\\)|transparent/.test(cs.backgroundColor)
      && !parseFloat(cs.borderTopWidth) && !parseFloat(cs.borderBottomWidth) && cs.boxShadow === 'none';
    if (shown(el) && !bare) boxes.push({ el, kind: 'control', r: el.getBoundingClientRect(), text: name(el) });
  });
  const cut = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2;
  const out = [];
  for (const a of boxes) for (const b of boxes) {
    if (a === b || (a.kind === 'control' && b.kind === 'control') || a.el.contains(b.el) || b.el.contains(a.el) || !cut(a.r, b.r)) continue;
    if (boxes.indexOf(a) < boxes.indexOf(b)) out.push('overlap: ' + name(a.el) + ' "' + a.text + '" / ' + name(b.el) + ' "' + b.text + '"');
  }
  const page = document.documentElement.clientWidth;
  for (const t of boxes) {
    if (t.kind !== 'text') continue;
    if (t.r.right > page + 2) out.push('clipped by the page edge: "' + t.text + '"');
    for (let e = t.el; e && e !== document.body; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (!/hidden|clip|auto|scroll/.test(cs.overflowX + cs.overflowY)) continue;
      const r = e.getBoundingClientRect();
      if (t.r.right > r.right + 2 || t.r.left < r.left - 2 || t.r.bottom > r.bottom + 2 || t.r.top < r.top - 2) out.push('clipped by ' + name(e) + ': "' + t.text + '"');
      break;
    }
  }
  return out;
}
"""

# Cards with the longest states the page shows, on the longest team names. Each replaces the night's games.
STRESS = """
() => {
  const now = Date.now();
  const base = (id, over) => Object.assign({id: '2026-12-15-' + id, date: '2026-12-15', tip: new Date(now - 3600000).toISOString(),
    home: 'Massachusetts College of Liberal Arts', away: 'Wentworth Institute of Technology', home_rank: 42, away_rank: 310,
    neutral: false, feed: null, link: null, alt_feeds: [], final: null, off: null, pregame_wp: 0.99, modeled: true,
    home_lev: 6.1, away_lev: 4.1, ripple: [], newcomer_games: [], top_lines: [], sat: [], newcomers_home: [], newcomers_away: [],
    regulars_home: [], regulars_away: [], home_tourn: 0.6, away_tourn: 0.1, video: 'https://example.com/watch'}, over);
  const half = {live: true, seen: true, status: 'Halftime', period: 2, clock: 0, regulation: 4, score: [35, 23], wp: 0.995, progress: 0.5, interest: 90};
  __test.stop();
  const list = [
    base('a', {feed: {type: 'sidearm', url: 'https://sidearmstats.com/x/wbball/game.json'}, st: Object.assign({}, half, {halfAt: now - 120000})}),
    base('b', {feed: {type: 'sidearm', url: 'https://sidearmstats.com/y/wbball/game.json'}, half_at: new Date(now - 120000).toISOString(), st: Object.assign({}, half)}),
    base('c', {link: 'https://example.com/sports/wbkb/2026-27/boxscores/20261215_abcd.xml', st: {snap: {home: 35, away: 23, status: '00:00 Q2',
      at: new Date(now - 30000).toISOString(), half_at: new Date(now - 120000).toISOString(), half_rough: true}, score: [35, 23], interest: 80}}),
    base('d', {no_stats: 'no live stats link on either schedule page', feed: {type: 'sidearm', url: 'https://sidearmstats.com/z/wbball/game.json'},
      st: {noStats: true, interest: 70}}),
    base('e', {st: {ended: true, score: [61, 59], interest: 60}}),
    base('f', {st: {live: true, seen: true, status: '4:55 OT2', period: 6, clock: 295, regulation: 4, score: [101, 99], wp: 0.6, progress: 1, interest: 99}}),
  ];
  __test.games = list;
  list.forEach(g => { g.st = Object.assign(__test.initState(Object.assign({}, g, {st: undefined})), g.st); });
  __test.stars.add('2026-12-15-a');
  __test.render();
}
"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("site")
    # The page script runs in a closure. The test page adds a hook inside it, so the test can set the games and render.
    live = build_site.LIVE_JS.rstrip()
    assert live.endswith("})();")
    hook = "window.__test={set games(v){games=v},stars,render,initState,stop(){clearInterval(timer)}};"
    original = build_site.LIVE_JS
    build_site.LIVE_JS = live[:-5] + hook + "})();"
    try:
        (root / "index.html").write_text(build_site.head() + build_site.sections() + build_site.footer())
    finally:
        build_site.LIVE_JS = original
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/index.html"
    server.shutdown()


@pytest.mark.parametrize("width", [320, 390, 1200])
def test_card_text_never_runs_into_other_text_or_a_control(site, width):
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 2400})
        page.route("**/slates/*", lambda route: route.fulfill(status=404, body=""))
        page.route("https://**", lambda route: route.fulfill(status=404, body=""))
        page.goto(site)
        page.wait_for_timeout(300)
        page.evaluate(STRESS)
        states = page.evaluate("() => [...document.querySelectorAll('.gc .state')].map(e => e.textContent)")
        found = page.evaluate(MEASURE, ".gc")
        browser.close()
    assert any("about 2 min in" in s for s in states), states
    assert found == [], "\n".join(found)
