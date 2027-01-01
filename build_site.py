#!/usr/bin/env python3
"""Render `docs/index.html` from `site.json`, `data/data.json`, and `data/slates/*.json`.

Project-specific code is in the section renderers near the bottom
(`sections()`) and in LIVE_JS. The code above them builds the generic page
parts. These are the design tokens, the theme and time zone controls, the
tables, the twisties, and the footer.

The page embeds the default night's slate and fetches other nights from
docs/slates/. In the browser, LIVE_JS reads each game's live stats feed. The
game's interest score sets how often (see PLAN.md and README.md).
"""
import csv
import html
import json
from collections import Counter
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fetch_data import SEASON_START_YEAR, d3_team
from player_names import match_player, name_line

BASE = Path(__file__).resolve().parent
SITE = json.loads((BASE / "site.json").read_text())
DATA = json.loads((BASE / "data" / "data.json").read_text())
SLATES = BASE / "data" / "slates"
LATER = BASE / "data" / "later.json"
PLAYS = BASE / "data" / "plays"
OUT = BASE / SITE.get("output", "docs/index.html")
HOME_TZ = ZoneInfo(SITE["timezones"][0]["id"])


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def stamp(iso, fmt="%B %-d, %Y, %-I:%M %p"):
    """Format an ISO timestamp in the home time zone for footer text: November 12, 2026, 7:14 AM (TERMINOLOGY.md formats)."""
    return datetime.fromisoformat(iso).astimezone(HOME_TZ).strftime(fmt)


def time_tag(iso, fmt="full"):
    """A <time> the page re-renders in the viewer's chosen time zone."""
    return f'<time datetime="{esc(iso)}" data-fmt="{fmt}">{esc(stamp(iso))}</time>'


def link(href, text, cls=""):
    """External links open in a new tab. Same-page anchors do not."""
    if href.startswith("#"):
        return f'<a href="{esc(href)}"{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}>{esc(text)}</a>'
    return f'<a href="{esc(href)}" target="_blank" rel="noopener"{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}>{esc(text)}</a>'


STAR_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linejoin="round" vector-effect="non-scaling-stroke" d="M12 2.5l2.9 6.1 6.6.8-4.9 4.6 1.3 6.6L12 17.3l-5.9 3.3 1.3-6.6-4.9-4.6 6.6-.8z"/></svg>')


# Card symbols: Lucide icons (ISC license, lucide-static 0.468.0). Each one is inline SVG, so it
# renders at the size and height the CSS sets on every platform. Emoji fonts differ: Android's Noto Color Emoji drew
# the TV half a pixel below the text (2026-12-10). "live" is a dot in the --live color.
ICONS = {
    "live": '<circle cx="12" cy="12" r="6" fill="currentColor" stroke="none"/>',
    "upset": "<path d=\"M7 18v-6a5 5 0 1 1 10 0v6\"/><path d=\"M5 21a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-1a2 2 0 0 0-2-2H7a2 2 0 0 0-2 2z\"/><path d=\"M21 12h1\"/><path d=\"M18.5 4.5 18 5\"/><path d=\"M2 12h1\"/><path d=\"M12 2v1\"/><path d=\"m4.929 4.929.707.707\"/><path d=\"M12 12v6\"/>",
    "close": "<path d=\"M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z\"/>",
    "ripple": "<path d=\"M2 6c.6.5 1.2 1 2.5 1C7 7 7 5 9.5 5c2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1\"/><path d=\"M2 12c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1\"/><path d=\"M2 18c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1\"/>",
    "height": "<path d=\"M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z\"/><path d=\"m14.5 12.5 2-2\"/><path d=\"m11.5 9.5 2-2\"/><path d=\"m8.5 6.5 2-2\"/><path d=\"m17.5 15.5 2-2\"/>",
    "watch": "<rect width=\"20\" height=\"15\" x=\"2\" y=\"7\" rx=\"2\" ry=\"2\"/><polyline points=\"17 2 12 7 7 2\"/>",
    # The win probability chart (Lucide chart-line) and its dialog's buttons (Lucide copy, download, check, x).
    "chart": "<path d=\"M3 3v16a2 2 0 0 0 2 2h16\"/><path d=\"m19 9-5 5-4-4-3 3\"/>",
    "copy": "<rect width=\"14\" height=\"14\" x=\"8\" y=\"8\" rx=\"2\" ry=\"2\"/><path d=\"M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2\"/>",
    "download": "<path d=\"M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4\"/><polyline points=\"7 10 12 15 17 10\"/><line x1=\"12\" x2=\"12\" y1=\"15\" y2=\"3\"/>",
    "check": "<path d=\"M20 6 9 17l-5-5\"/>",
    "x": "<path d=\"M18 6 6 18\"/><path d=\"m6 6 12 12\"/>",
}


def icon(name):
    """Return the inline SVG for a card symbol. CSS (.ic) sizes it to the text and centers it on the capitals."""
    return ('<svg class="ic ic-' + name + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"'
            ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + ICONS[name] + '</svg>')


def chevron(path):
    """Return a line chevron for a round step button. CSS sizes it to 55% of the circle."""
    return ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="' + path +
            '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"'
            ' stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>')


def table(headers, rows, lead_cols=1, caption=None, sortable=True, text_cols=()):
    """A table whose first `lead_cols` columns and any `text_cols` (indexes of
    text columns such as dates or opponents) are left-aligned. Every other
    column is numeric and right-aligned, header cells included, so place values
    line up. Headers sort on click unless `sortable=False`. Pass cells as HTML
    strings. A cell given as (html, key) sorts by key, for a cell whose visible text is not
    what should sort (a date, a rank)."""

    def cls(i):
        return " class=lead" if i < lead_cols else (" class=txt" if i in text_cols else " class=num")

    th = "".join(f'<th{cls(i)}{" tabindex=0 aria-sort=none" if sortable else ""}>{h}</th>' for i, h in enumerate(headers))
    body = []
    for row in rows:
        td = "".join(f'<td{cls(i)} data-sort="{esc(c[1])}">{c[0]}</td>' if isinstance(c, tuple) else f"<td{cls(i)}>{c}</td>"
                     for i, c in enumerate(row))
        body.append(f"<tr>{td}</tr>")
    cap = f"<caption>{esc(caption)}</caption>" if caption else ""
    return f'<div class="tablewrap"><table{" class=sortable" if sortable else ""}>{cap}<thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def seg_button(cls, attrs, label):
    """One segmented-control button. data-label holds a hidden bold copy of the label, so the selected button keeps its width."""
    return f'<button type="button" class="{cls}" {attrs} data-label="{esc(label)}"><span>{esc(label)}</span></button>'


def twisty(title, inner, count=None, open_=True, id_=None, hidden=False):
    """A section the reader can collapse. The page script restores each twisty as this browser last left it."""
    badge = f' <span class="count">{esc(count)}</span>' if count is not None else ""
    attrs = (f' id="{esc(id_)}"' if id_ else "") + (" open" if open_ else "") + (" hidden" if hidden else "")
    return f'<details class="group"{attrs}><summary><h2>{esc(title)}{badge}</h2></summary>{inner}</details>'


def opinion_box(title, note, paragraphs):
    """A clearly labeled opinion, set apart from the sourced content."""
    body = "".join(f"<p>{esc(p)}</p>" for p in paragraphs)
    return f'<section class="opinion"><h2>{esc(title)}</h2><p class="note">{esc(note)}</p><blockquote>{body}</blockquote></section>'


CSS = r"""
/* Brand layer: IBM Plex type, type scale, control size.
   Source: ~/.claude/skills/design/assets/brand.css (version 2026-11-08). Rules: references/brand.md. */
/* Color meanings (the Colors entry under Method and definitions shows the same list to readers):
   --pos and --pos-ink: good for a team (winning or leading score, undefeated record badge)
   --neg and --neg-ink: bad for a team (winless record badge)
   --live: a game in progress
   --warn: a result nobody expected (upset, upset alert)
   --accent: a top-25 rank badge and the selected button
   --muted and --faint: information with no judgment (a game label, stats on Presto or StatBroadcast)
   --i-close, --i-ripple, --i-height: the icon of the Close chip, a ripple team, and a height gap, so each stands out.
   They tint the icon only; the tag's word carries the meaning.
   A new tag or badge takes one of these meanings and a word, symbol, or shape beside the color. */
:root{color-scheme:light;--edge:rgba(37,39,59,.1);--chev:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23616873' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");--bg:#f4f3ef;--surface:#ffffff;--surface2:#ecebe5;--line:#d8d5cb;--ink:#1e2229;--muted:#616873;--faint:#616873;--ctl-line:#80868f;--link:#1f4e79;--pos:#2e8b57;--neg:#c0504d;--pos-ink:#1e6b41;--neg-ink:#a33a36;--live:#d6323c;--warn:#9a5b00;--i-close:#c2410c;--i-ripple:#0f766e;--i-height:#7c3aed;--accent:ACCENT_LIGHT;--on-accent:#fff;--chip:#e9e7df;--gray:#ebeae5;--logo-edge:drop-shadow(0 0 .5px rgba(0,0,0,.5));--lift:0 1px 2px rgba(30,34,41,.1),0 3px 8px rgba(30,34,41,.08);
--s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:40px;--pill:36px;--fs-sm:.875rem;--fs-md:1rem;--fs-base:1rem;
--font-sans:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--font-mono:"IBM Plex Mono",ui-monospace,"SF Mono",Menlo,Consolas,monospace;
--fs-caption:.75rem;--fs-small:.875rem;--fs-body:1rem;--fs-h3:1.25rem;--fs-h2:1.5rem;--fs-h1:2rem;--control-h:36px;--control-gap:8px}
:root[data-theme="dark"]{color-scheme:dark;--edge:rgba(255,255,255,.1);--chev:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23a7adb7' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");--bg:#15181d;--surface:#1d2128;--surface2:#252a32;--line:#363c46;--ink:#e7e9ec;--muted:#a7adb7;--faint:#a7adb7;--ctl-line:#6f7682;--link:#8ab8e6;--pos:#5fc08a;--neg:#e2807c;--pos-ink:#8fdcae;--neg-ink:#f2a5a1;--live:#ff6b6b;--warn:#e8b04b;--i-close:#fb923c;--i-ripple:#2dd4bf;--i-height:#a78bfa;--accent:ACCENT_DARK;--on-accent:#15181d;--chip:#2e343d;--gray:#252a32;--logo-edge:drop-shadow(0 0 .6px rgba(255,255,255,.85)) drop-shadow(0 0 .6px rgba(255,255,255,.55));--lift:0 1px 2px rgba(0,0,0,.45),0 4px 10px rgba(0,0,0,.35)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--edge:rgba(255,255,255,.1);--chev:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23a7adb7' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");--bg:#15181d;--surface:#1d2128;--surface2:#252a32;--line:#363c46;--ink:#e7e9ec;--muted:#a7adb7;--faint:#a7adb7;--ctl-line:#6f7682;--link:#8ab8e6;--pos:#5fc08a;--neg:#e2807c;--pos-ink:#8fdcae;--neg-ink:#f2a5a1;--live:#ff6b6b;--warn:#e8b04b;--i-close:#fb923c;--i-ripple:#2dd4bf;--i-height:#a78bfa;--accent:ACCENT_DARK;--on-accent:#15181d;--chip:#2e343d;--gray:#252a32;--logo-edge:drop-shadow(0 0 .6px rgba(255,255,255,.85)) drop-shadow(0 0 .6px rgba(255,255,255,.55));--lift:0 1px 2px rgba(0,0,0,.45),0 4px 10px rgba(0,0,0,.35)}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:400 1rem/1.5 var(--font-sans)}
code,kbd,samp,pre{font-family:var(--font-mono);font-weight:400}:not(pre)>code{font-size:.875em}
h1,h2,h3,h4,strong,b,th{font-weight:600}h1,h2{letter-spacing:-.01em}
a{color:var(--link)}img{max-width:100%}button{font:inherit;cursor:pointer;transition:scale 120ms ease-out}button:active:not(:disabled){scale:.97}.seg button:active:not(.active){color:var(--ink)}.seg button:active{scale:1}.seg button:active>span{scale:.97}.wpbtn:active{scale:1;filter:brightness(.9)}
@media (prefers-reduced-motion:reduce){button{transition:none}button:active:not(:disabled),.seg button:active>span{scale:1;filter:brightness(.9)}}
main{max-width:2200px;margin:0 auto;padding:var(--s3) var(--s4) 64px}
h1{font-size:var(--fs-h2);line-height:1.2;margin:0}
h2{font-size:var(--fs-h3);font-weight:600;line-height:1.2;margin:var(--s4) 0 var(--s2)}
h3{font-size:var(--fs-h3);line-height:1.2;margin:var(--s5) 0 var(--s2)}
p{margin:0 0 var(--s3)}.sub{color:var(--muted);max-width:760px}.small{font-size:var(--fs-sm);color:var(--muted)}
.muted{color:var(--muted)}.pos{color:var(--pos)}.neg{color:var(--neg)}
.top{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap}.top .how{margin-left:auto;font-size:var(--fs-sm)}
.settings summary{list-style:none;cursor:pointer;display:inline-flex;align-items:center;height:var(--control-h);border:1px solid var(--ctl-line);background:var(--surface);color:var(--ink);border-radius:999px;padding:0 var(--s3);font-size:var(--fs-md)}.settings summary::-webkit-details-marker{display:none}.settings[open] summary{background:var(--accent);border-color:var(--accent);color:var(--on-accent);font-weight:600}
.settings-panel{flex-basis:100%;order:3}.top:has(.settings[open]) .settings-panel{display:block}.settings-panel{display:none;padding:var(--s2) 0}
.controls{display:flex;gap:var(--s4);align-items:flex-start;flex-wrap:wrap}.ctl{display:flex;flex-direction:column;gap:var(--s1)}
.seglabel{font-size:var(--fs-caption);letter-spacing:.027em;font-weight:500;color:var(--muted);padding-left:2px}
.seg{display:inline-flex;max-width:100%;align-items:stretch;border:1px solid var(--ctl-line);border-radius:999px;overflow:hidden;background:var(--surface)}
.seg button{border:0;background:transparent;color:var(--muted);min-height:calc(var(--control-h) - 2px);padding:var(--s2) var(--s3);line-height:1.2;font-size:var(--fs-md);min-width:min-content}.seg button+button{border-left:1px solid var(--line)}
.seg button{display:inline-flex;flex-direction:column;align-items:center;justify-content:center}.seg button::after{content:"\2713\00a0" attr(data-label);font-weight:600;height:0;overflow:hidden;visibility:hidden}.seg button.active{background:var(--accent);color:#fff;font-weight:600}.seg button.active>span::before{content:"\2713\00a0"}
:root[data-theme="dark"] .seg button.active{color:#15181d}@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .seg button.active{color:#15181d}}
.toggles{display:flex;gap:var(--s2)}.toggles button{height:var(--pill);border:1px solid var(--ctl-line);background:var(--surface);color:var(--ink);border-radius:999px;padding:0 var(--s4);font-size:var(--fs-md)}
.group summary{list-style:none;cursor:pointer;width:fit-content}.group summary::-webkit-details-marker{display:none}.group summary h2{display:inline-block}
.group summary h2::before{content:"\25BE";display:inline-block;width:1.1em;color:var(--muted)}.group:not([open]) summary h2::before{content:"\25B8"}
.count{font-weight:600;color:var(--muted);margin-left:var(--s1)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:var(--s4)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;corner-shape:squircle;padding:var(--s4)}
.card h3{margin:0 0 var(--s2)}.card .big{font-size:var(--fs-h2);font-weight:600;line-height:1.1}
.chips{display:flex;flex-wrap:wrap;gap:var(--s1) var(--s2)}.chip{display:inline-block;background:var(--chip);border-radius:999px;padding:1px 8px;font-size:var(--fs-sm);color:var(--ink)}
.tablewrap{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:14px;corner-shape:squircle}
table{border-collapse:collapse;width:100%;font-size:var(--fs-md)}caption{text-align:left;padding:var(--s3) var(--s4) 0;font-weight:600}
th,td{padding:var(--s2) var(--s3);border-top:1px solid var(--line);text-align:left;white-space:nowrap}
thead th{border-top:0;background:var(--surface2);font-weight:600;color:var(--muted)}
th.num,td.num{text-align:right}td.lead{font-weight:600}
.tablewrap.fit{width:fit-content;max-width:100%}.fit table{width:auto}
.hopet tr.grp th{text-align:left;background:var(--surface2);color:var(--muted);font-size:var(--fs-caption);letter-spacing:.027em}.hopet td.lead{font-weight:400}.hopet td.now{font-weight:600}.hopet td.better{color:var(--pos-ink);background:color-mix(in srgb,var(--pos) 14%,transparent);font-weight:600}.hopet td.worse{color:var(--neg-ink);background:color-mix(in srgb,var(--neg) 14%,transparent);font-weight:600}.hopet td.num{font-variant-numeric:tabular-nums}
.sortable th{cursor:pointer;user-select:none}.sortable th::after{content:"";display:inline-block;width:.9em;color:var(--faint)}.sortable th[aria-sort="ascending"]::after{content:"\25B4"}.sortable th[aria-sort="descending"]::after{content:"\25BE"}.sortable th.num::before{content:"";display:inline-block;width:.9em;color:var(--faint)}.sortable th.num[aria-sort="ascending"]::before{content:"\25B4"}.sortable th.num[aria-sort="descending"]::before{content:"\25BE"}.sortable th.num::after{content:none}
.opinion{margin-top:var(--s6);padding:var(--s4) var(--s5);border-radius:12px;corner-shape:squircle;background:var(--gray)}
.opinion h2{margin:0 0 var(--s2);border:0;padding:0;font-size:var(--fs-h3)}.opinion .note{margin:0 0 var(--s3);font-size:var(--fs-sm);font-weight:600;color:var(--muted)}
.opinion blockquote{margin:0;padding:0;font-style:italic}.opinion blockquote p::before{content:"\201C"}.opinion blockquote p::after{content:"\201D"}
footer{margin-top:var(--s6);padding-top:var(--s4);border-top:1px solid var(--line);font-size:var(--fs-sm);color:var(--muted)}
.toolbar{position:sticky;top:0;z-index:5;display:flex;flex-wrap:wrap;align-items:center;gap:var(--s2);margin:var(--s2) 0 var(--s3);padding:var(--s2) 0;background:var(--bg);box-shadow:0 1px 0 var(--line)}
.toolbar button{height:var(--pill);border:1px solid var(--ctl-line);background:var(--surface);color:var(--ink);border-radius:999px;padding:0 var(--s3);font-size:var(--fs-md);white-space:nowrap}
.toolbar button:disabled{color:var(--faint);cursor:default}.toolbar .step{padding:0;width:var(--pill);display:inline-flex;align-items:center;justify-content:center}.toolbar .step svg{width:min(calc(var(--pill) * .55),calc(var(--pill) - 18px));height:min(calc(var(--pill) * .55),calc(var(--pill) - 18px))}.toolbar .label{font-weight:600;white-space:nowrap;text-align:center;min-width:5.6em}
.toolbar input{flex:0 1 220px;min-width:7em;width:100%;height:var(--pill);border:1px solid var(--ctl-line);background:var(--surface);color:var(--ink);border-radius:999px;padding:0 var(--s3);font:inherit}.toolbar input::placeholder{color:var(--muted)}
.relrow{display:flex;flex-wrap:wrap;gap:var(--s2);width:100%}.relrow select{-webkit-appearance:none;appearance:none;flex:0 1 300px;text-overflow:ellipsis;min-width:0;height:var(--pill);border:1px solid var(--ctl-line);background:var(--surface) var(--chev) no-repeat right var(--s4) center/12px 8px;color:var(--ink);border-radius:999px;padding:0 calc(var(--s4) + 12px + var(--s3)) 0 var(--s4);font:inherit;font-size:var(--fs-md)}.relrow select:disabled{color:var(--faint)}.relrow button{height:var(--pill);border:1px solid var(--ctl-line);background:var(--surface);color:var(--ink);border-radius:999px;padding:0 var(--s4);font:inherit;font-size:var(--fs-md);white-space:nowrap}.relrow button:disabled{color:var(--faint);cursor:default}
.toolbar .mine{margin-left:auto;display:inline-flex;align-items:center;justify-content:center;gap:.35em}.toolbar .mine svg{width:1.1em;height:1.1em;flex:none}.toolbar .mine[aria-pressed="true"] svg path{fill:currentColor}.toolbar .mine[aria-pressed="true"],.toolbar .flt[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.sortbar{margin:var(--s3) 0;align-items:flex-start;container-type:inline-size}@container (max-width:22rem){.sortbar .seg{flex-wrap:wrap;gap:1px;border-radius:12px;corner-shape:squircle;background:var(--line)}.sortbar .seg button{flex:1 1 auto}.sortbar .seg button+button{border-left:0}.sortbar .seg button:not(.active){background:var(--surface)}}.sortbar .caption{width:100%}.sortbar .caption{display:flex;justify-content:space-between;gap:var(--s3)}.sortbar .checked{font-size:var(--fs-caption);letter-spacing:.027em;color:var(--muted)}
.board{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:var(--s3);padding-bottom:var(--s1)}
.gc{display:grid;grid-template-columns:36px minmax(0,1fr) 32px;grid-template-rows:auto auto 1fr;grid-template-areas:"ix teams teams" ". side star" ". meta meta";gap:0 var(--s1);align-items:start;padding:var(--s2) var(--s2) var(--s1) var(--s2);background:var(--surface);border:1px solid transparent;border-radius:12px;corner-shape:squircle;box-shadow:0 0 0 1px var(--edge),var(--lift);font-size:var(--fs-small);line-height:1.25}
.ix{grid-area:ix;padding-top:2px}.int{display:block;font-variant-numeric:tabular-nums;font-weight:600;font-size:var(--fs-h3);line-height:1.2}.bar{display:block;height:4px;border-radius:2px;background:var(--surface2);margin-top:4px}.bar i{display:block;height:4px;border-radius:2px;background:var(--accent)}
.teams{grid-area:teams;display:flex;flex-direction:column;gap:2px;color:inherit;text-decoration:none}a.teams:hover .team{text-decoration:underline}
.ln{display:flex;flex-wrap:wrap;align-items:center;gap:var(--s1);min-height:22px}.at{flex:0 0 16px;color:var(--muted);font-size:var(--fs-caption);letter-spacing:.027em}
.lg{flex:0 0 20px;width:20px;height:20px;object-fit:contain;filter:var(--logo-edge)}.lg.none{display:flex;align-items:center;justify-content:center;background:var(--chip);border-radius:5px;color:var(--muted);font-size:var(--fs-caption);letter-spacing:.027em;font-weight:600;filter:none}
.nm{flex:1 1 0;min-width:min-content;display:flex;flex-wrap:wrap;align-items:center;gap:4px var(--s1)}.team{font-weight:600;min-width:0;overflow-wrap:break-word}.rk{flex:none;color:var(--muted);font-size:var(--fs-caption);letter-spacing:.027em}.rk.top{display:inline-block;background:var(--accent);color:var(--on-accent);border-radius:4px;padding:0 4px;font-weight:600}
.wl.up{border-color:transparent;background:color-mix(in srgb,var(--pos) 16%,var(--surface));color:var(--pos-ink)}.wl.down{border-color:transparent;background:color-mix(in srgb,var(--neg) 16%,var(--surface));color:var(--neg-ink)}.rk.mid{border:1px solid var(--ctl-line);border-radius:4px;padding:0 4px}
.rp{flex:none;display:inline-flex}.rp .ic{margin:0}
.dv,.wl{flex:none;border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:var(--fs-caption);letter-spacing:.027em;font-weight:600;color:var(--muted);line-height:1.35}.dv{border-color:var(--link);color:var(--link)}.dv.bub{border-style:dashed;border-color:var(--warn);color:var(--warn)}
.pts{flex:none;margin-left:auto;padding-left:var(--s2);font-variant-numeric:tabular-nums;font-weight:600;font-size:var(--fs-h2);line-height:1}
.gc.final .team{font-weight:400;color:var(--muted)}.gc.final .pts{font-weight:400;color:var(--muted)}.gc.final .team.win{font-weight:600;color:var(--ink)}.gc.final .pts.win{font-weight:600;color:var(--pos)}
.side{grid-area:side;display:flex;flex-wrap:wrap;align-items:center;gap:0 var(--s2);min-width:0;min-height:24px;font-size:var(--fs-caption);letter-spacing:.027em;color:var(--muted)}.side>span{white-space:nowrap}.side>.state,.side>.wc{white-space:normal;min-width:0}.side .wc{display:flex;flex-wrap:wrap;gap:0 .3em}.state{font-size:var(--fs-small);font-weight:600;color:var(--ink)}.gc.live .state{color:var(--live);font-weight:600}.gc.final .state{color:var(--muted)}
.star{grid-area:star;align-self:start;margin:-4px -4px -4px 0;border:0;background:transparent;color:var(--muted);width:32px;height:32px;padding:0;font-size:var(--fs-body);line-height:1}.star[aria-pressed="true"]{color:var(--warn)}
.meta{grid-area:meta;display:flex;flex-wrap:wrap;gap:0 var(--s3);font-size:var(--fs-caption);letter-spacing:.027em;color:var(--muted);padding-bottom:var(--s1)}.meta:empty{display:none}.meta .root{flex-basis:100%;color:var(--ink)}
.ic{display:inline-block;width:1.15em;height:1.15em;vertical-align:-0.2em;margin-right:.3em;flex:none}.ic-live{color:var(--live)}.ic-close{color:var(--i-close)}.ic-ripple{color:var(--i-ripple)}.ic-height{color:var(--i-height)}.toolbar .flt{display:inline-flex;align-items:center;justify-content:center;gap:.35em}.toolbar .flt .ic{margin:0;width:1.1em;height:1.1em}.toolbar .ic *{vector-effect:non-scaling-stroke}.tag{white-space:nowrap}.tag.upset{color:var(--warn);font-weight:600}.tag.ripple{color:var(--ink)}.tag.height{color:var(--ink)}.tag.quiet{color:var(--faint)}.watch{color:var(--link);font-weight:600;text-decoration:none}.watch:hover{text-decoration:underline}
.wpbtn{border:0;background:transparent;padding:0;font:inherit;color:var(--link);font-weight:600;cursor:pointer;white-space:nowrap}.wpbtn:hover{text-decoration:underline}
.watch,.wpbtn{position:relative}.watch::before,.wpbtn::before{content:"";position:absolute;inset:-15px -4px}
dialog.wp{border:0;padding:0;background:var(--surface);color:var(--ink);border-radius:14px;corner-shape:squircle;box-shadow:var(--lift);width:min(760px,calc(100vw - 2*var(--s4)));max-width:none;max-height:calc(100dvh - 2*var(--s4))}
dialog.wp::backdrop{background:rgba(10,12,16,.55)}
.wp .wphead{display:flex;align-items:center;gap:var(--s2);padding:var(--s3) var(--s3) 0 var(--s4)}
.wp h2{margin:0;flex:1;font-size:var(--fs-h3);line-height:1.2;font-weight:600}.wp h2:focus{outline:none}
.wp .wpb{flex:none;width:44px;height:44px;border:1px solid var(--line);border-radius:10px;corner-shape:squircle;background:var(--surface);color:var(--muted);display:inline-grid;place-items:center;cursor:pointer;padding:0}
.wp .wpb:hover{color:var(--ink);background:var(--surface2)}.wp .wpb .ic{margin:0;width:20px;height:20px;vertical-align:0}
.wp .wpb.wpx{border-color:transparent}
.wp canvas{display:block;width:100%;margin-top:var(--s2)}.wp canvas[hidden]{display:none}
.wp .wpnow{margin:0;padding:var(--s2) var(--s4) var(--s4);font-size:var(--fs-sm);color:var(--muted)}.wp .wpnow b{color:var(--ink);font-weight:600}
#how{scroll-margin-top:64px}dl.terms{max-width:900px}dl.terms dd p,dl.terms dd li,.group>p{max-width:60ch}
#short td .reason{color:var(--muted)}
.nc td.lead{font-weight:400}.nc td:last-child{white-space:normal;min-width:150px}.nc td.lead:first-child{font-weight:600}.nc td.lead .reason{display:block;font-size:var(--fs-caption);letter-spacing:.027em;color:var(--muted);font-weight:400}
.nc td.m{display:none}.nc .cls{display:none}.nc .times{color:var(--muted);font-weight:400;font-size:var(--fs-sm);white-space:nowrap}
@media (max-width:640px){.nc thead{display:none}.nc,.nc tbody{display:block}
.nc tr{display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"p g" "t g" "m m" "gm gm";column-gap:var(--s3);row-gap:2px;padding:var(--s2) var(--s3);border-top:1px solid var(--line)}
.nc tr:first-child{border-top:0}.nc td,.nc td.gm{padding:0;border:0;white-space:normal;min-width:0;text-align:left}
.nc .cls{display:inline}.nc td.n{display:none}.nc td.p{grid-area:p}.nc td.t{grid-area:t;color:var(--muted);font-size:var(--fs-sm)}
.nc td.m{display:block;grid-area:m;font-variant-numeric:tabular-nums;padding-top:2px}
.nc td.gs{grid-area:g;align-self:center;text-align:right;font-size:var(--fs-h2);font-weight:600;font-variant-numeric:tabular-nums}
.nc.sat td.gs::after{content:"minutes per game"}
.nc td.gs::after{content:"adjusted game score";display:block;font-size:var(--fs-caption);font-weight:400;color:var(--muted);letter-spacing:.02em}
.nc td.gm{grid-area:gm;font-size:var(--fs-caption);letter-spacing:.027em;color:var(--muted)}.nc td.lead.gm .reason{display:inline}.nc td.gm .reason::before{content:" · "}}
.empty{color:var(--muted);padding:var(--s3) var(--s4);margin:0}
dl.terms{display:grid;grid-template-columns:minmax(120px,180px) 1fr;gap:var(--s2) var(--s4);margin:0}dl.terms dt{font-weight:600}dl.terms dd{margin:0;color:var(--muted)}dl.terms dd p{margin:0 0 var(--s2)}dl.terms ul{margin:0 0 var(--s2);padding-left:1.2em}dl.terms li{margin:0 0 var(--s1)}dl.terms dd>:last-child{margin-bottom:0}dl.terms b{font-weight:600;color:var(--ink)}dl.terms .sym{display:inline-block;width:1.7em}dl.terms ul.legend{list-style:none;padding-left:0}dl.terms ul.legend li{padding-left:1.7em;text-indent:-1.7em}dl.terms ul.legend .sym{text-indent:0}
@media (max-width:600px){:root{--pill:44px;--control-h:44px}.seg button{min-height:44px}.toolbar .step{flex:none;min-width:44px}.star{width:44px;height:44px;margin:-12px -12px -12px 0}}
@media (max-width:640px){.board{grid-auto-rows:auto;gap:var(--s2)}main{padding:var(--s2) var(--s4) 48px}h1{font-size:var(--fs-h3)}.controls{width:100%}th,td{padding:var(--s2)}.toolbar .mine span,.toolbar .flt span{display:none}.toolbar{flex-wrap:wrap}.toolbar input{flex:1 1 120px;min-width:120px;order:1;padding:0 var(--s3)}.toolbar .label{flex:none}.toolbar button{padding:0 var(--s2)}.toolbar .step{padding:0}.toolbar .mine{margin-left:auto;flex:none;width:var(--pill);padding:0}.toolbar .mine svg{width:calc(var(--pill) * .5);height:calc(var(--pill) * .5)}.toolbar .flt .ic{width:calc(var(--pill) * .5);height:calc(var(--pill) * .5)}.toolbar .flt{flex:none;width:var(--pill);padding:0;order:2}.toolbar button,.toolbar input,.settings summary{font-size:var(--fs-sm)}dl.terms{grid-template-columns:1fr}dl.terms dd{margin-bottom:var(--s2)}}
@media (max-width:600px){.seg button{padding:var(--s2)}}
@media (max-width:350px){.seg button{font-size:var(--fs-sm)}}
"""

JS = r"""
(function(){
const root=document.documentElement,KEY='SITE_KEY';
// Theme: the viewer's choice wins. With no choice, the page follows the device. Dark Reader is locked out in <head>.
const savedTheme=(()=>{try{return localStorage.getItem(KEY+'-theme')}catch(e){return null}})();
if(savedTheme==='dark'||savedTheme==='light')root.setAttribute('data-theme',savedTheme);
function isDark(){const t=root.getAttribute('data-theme');return t==='dark'||(!t&&matchMedia('(prefers-color-scheme:dark)').matches)}
function paintTheme(){const dark=isDark();document.querySelectorAll('.th').forEach(b=>b.classList.toggle('active',(b.dataset.theme==='dark')===dark));document.querySelectorAll('meta[name=theme-color]').forEach(m=>{m.removeAttribute('media');m.content=dark?'#15181d':'#f4f3ef'});}
document.querySelectorAll('.th').forEach(b=>b.addEventListener('click',()=>{root.setAttribute('data-theme',b.dataset.theme);try{localStorage.setItem(KEY+'-theme',b.dataset.theme)}catch(e){}paintTheme();}));
matchMedia('(prefers-color-scheme:dark)').addEventListener('change',paintTheme);
paintTheme();
// Times: every <time datetime> renders in the chosen zone. 'local' means the device's zone.
const deviceTz=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';
let tzChoice=(()=>{try{return localStorage.getItem(KEY+'-tz')}catch(e){return null}})()||'local';
function zone(){return tzChoice==='local'?deviceTz:tzChoice}
function renderTimes(){
  const z=zone();
  document.querySelectorAll('time[datetime]').forEach(t=>{
    const d=new Date(t.getAttribute('datetime'));if(isNaN(d))return;
    const opts=t.dataset.fmt==='full'?{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short',timeZone:z}:{hour:'numeric',minute:'2-digit',timeZoneName:'short',timeZone:z};
    t.textContent=new Intl.DateTimeFormat('en-US',opts).format(d);
  });
  document.querySelectorAll('.tz').forEach(b=>b.classList.toggle('active',b.dataset.tz===tzChoice));
}
document.querySelectorAll('.tz').forEach(b=>b.addEventListener('click',()=>{tzChoice=b.dataset.tz;try{localStorage.setItem(KEY+'-tz',tzChoice)}catch(e){}renderTimes();document.dispatchEvent(new Event('tzchange'));}));
window.currentZone=zone;
window.renderTimes=renderTimes;
renderTimes();
// Countdowns: any element with data-until.
function tick(){const now=Date.now();document.querySelectorAll('[data-until]').forEach(el=>{const ms=new Date(el.dataset.until)-now;if(ms<=0){el.textContent='';return}const m=Math.floor(ms/60000),d=Math.floor(m/1440),h=Math.floor((m%1440)/60),mm=m%60;el.textContent='in '+(d?d+'d ':'')+(d||h?h+'h ':'')+(d?'':mm+'m');});}
tick();setInterval(tick,60000);
// Sortable tables: click a header to sort by that column. Click it again to reverse the order.
function cellKey(td){const raw=td.dataset.sort!==undefined?td.dataset.sort:td.textContent.trim();const n=parseFloat(raw.replace(/[,%#$]/g,''));return isNaN(n)||!/^[-+#$]?[\d.,]+%?$/.test(raw.replace(/\s/g,''))?raw.toLowerCase():n;}
// td.m is the stats line of the phone layout. It has no header, so a column number skips it.
function cellAt(row,i){return [...row.cells].filter(c=>!c.classList.contains('m'))[i];}
function bindSort(t){
  if(t.dataset.sortBound)return;t.dataset.sortBound='1';
  const ths=[...t.querySelectorAll('thead th')],body=t.tBodies[0];if(!body)return;
  ths.forEach((th,i)=>{const go=()=>{const dir=th.getAttribute('aria-sort')==='ascending'?'descending':'ascending';ths.forEach(h=>h.setAttribute('aria-sort','none'));th.setAttribute('aria-sort',dir);
    const rows=[...body.rows];rows.sort((a,b)=>{const x=cellKey(cellAt(a,i)),y=cellKey(cellAt(b,i));const r=typeof x==='number'&&typeof y==='number'?x-y:typeof x==='number'?-1:typeof y==='number'?1:String(x).localeCompare(String(y));return dir==='ascending'?r:-r;});
    rows.forEach(r=>body.appendChild(r));};
    th.addEventListener('click',go);th.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go();}});});
}
window.bindSort=bindSort;document.querySelectorAll('table.sortable').forEach(bindSort);
// Expand all / collapse all for the twisties.
window.setAll=function(open){document.querySelectorAll('details.group').forEach(d=>{d.open=open});};
// Each twisty opens or closes as the reader last left it. The key is the twisty's id, else its heading text.
const twistyKey=d=>d.id||((d.querySelector('summary h2')||{}).firstChild||{}).textContent||'';
const openState=(()=>{try{return JSON.parse(localStorage.getItem(KEY+'-open'))||{}}catch(e){return {}}})();
document.querySelectorAll('details.group').forEach(d=>{
  const k=twistyKey(d);if(!k)return;
  if(typeof openState[k]==='boolean')d.open=openState[k];
  d.addEventListener('toggle',()=>{openState[k]=d.open;try{localStorage.setItem(KEY+'-open',JSON.stringify(openState))}catch(e){}});
});
})();
"""


def controls():
    zones = "".join(seg_button("tz", f'data-tz="{esc(z["id"])}"', z["label"]) for z in SITE["timezones"])
    zones += seg_button("tz", 'data-tz="local"', "Device")
    return (f'<div class="controls"><div class="ctl"><span class="seglabel" id="lbl-times">Times</span>'
            f'<div class="seg" role="group" aria-labelledby="lbl-times">{zones}</div></div>'
            f'<div class="ctl"><span class="seglabel" id="lbl-theme">Theme</span>'
            f'<div class="seg" role="group" aria-labelledby="lbl-theme">{seg_button("th", 'data-theme="light"', "Light")}'
            f'{seg_button("th", 'data-theme="dark"', "Dark")}</div></div>'
            f'<div class="ctl"><span class="seglabel">Sections</span><div class="toggles"><button type="button" onclick="setAll(true)">Expand all</button>'
            f'<button type="button" onclick="setAll(false)">Collapse all</button></div></div></div>')


def head():
    gc = SITE.get("goatcounter")
    tag = f'<script data-goatcounter="https://{esc(gc)}.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>\n' if gc else ""
    icon = (f'<link rel="icon" type="image/svg+xml" href="{esc(SITE["favicon"])}">\n'
            '<link rel="apple-touch-icon" href="apple-touch-icon.png">\n') if SITE.get("favicon") else ""
    css = CSS.replace("ACCENT_LIGHT", SITE.get("accent", {}).get("light", "#1f5fbf")).replace("ACCENT_DARK", SITE.get("accent", {}).get("dark", "#7fb0ff"))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="darkreader-lock">
<meta name="ste-keep" content="semicolon &quot;not in 25-26&quot; = Source data">
<meta name="ste-allow" content="AQ,LSU,SW,TX,NYU,TCNJ,UC,VTSU,SUNY,NPI,WBB,D1,D2,D3,OT,NAIA,NCAA,II,III,PTS,REB,AST,STL,BLK,FG,FGM,FGA,FTM,FTA,OREB,DREB,PF,TO,FR,SO,JR,SR,GR,ET">
<meta name="theme-color" content="#f4f3ef" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#15181d" media="(prefers-color-scheme: dark)">
<title>{esc(SITE["title"])}</title>
<meta name="description" content="{esc(SITE["description"])}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:ital,wght@0,400;1,400&family=IBM+Plex+Sans:ital,wght@0,400;0,500;0,600;1,400&display=swap">
{icon}{tag}<style>{css}</style></head><body><main>
<div class="top"><h1>{esc(SITE["title"])}</h1>{link("#how", "Method and definitions", "how")}<details class="settings"><summary>Settings</summary></details><div class="settings-panel">{controls()}</div></div>
"""


def footer():
    # The update line follows the approved format "Updated November 12, 2026, 7:14 AM ET". It reports when the
    # data was fetched. That time is the age of what the reader sees. The build time means nothing to a reader.
    # HOME_TZ is America/New_York (site.json), so the zone is written as ET.
    fetched = stamp(DATA["fetched_at"])
    credit = SITE.get("footer_credit", "")
    return (f'<footer>Updated {esc(fetched)} ET. '
            f'{esc(credit)}</footer></main><script>{JS.replace("SITE_KEY", SITE["slug"])}</script></body></html>')


# ---------------------------------------------------------------------------
# Section renderers. The rows are drawn by LIVE_JS from the embedded slate, so
# the same code renders the first paint, other nights, and every live update.
# ---------------------------------------------------------------------------

def default_night(dates):
    """Return tonight in Eastern time when it has games. Otherwise return the next night with games, else the last one.

    This only picks which slate the page embeds. The browser makes the same choice from the device clock on
    every load, so a page built yesterday still opens on tonight.
    """
    today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    ahead = sorted(d for d in dates if d >= today)
    return ahead[0] if ahead else (max(dates) if dates else today)


def load_slate(day):
    path = SLATES / f"{day}.json"
    return fill_classes(json.loads(path.read_text()), roster_classes()) if path.exists() else None


SEASON_N = 20
NC_HEADERS = ["Player", "Team", "Class", "Points", "Rebounds", "Assists", "Steals plus blocks", "Field goals", "Game score", "Adjusted game score", "Game"]


def team_colors():
    """{team: '#RRGGBB'} from data/team_colors.csv (tools/make_team_data.py). The win probability chart draws each
    team's side in its color."""
    path = BASE / "data" / "team_colors.csv"
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["team"]: r["color"] for r in csv.DictReader(f)}


def roster_classes(rows=None):
    """{team: [{'name', 'class'}]} from data/rosters.csv: the canonical names and class years."""
    if rows is None:
        path, rows = BASE / "data" / "rosters.csv", []
        if path.exists():
            with open(path, newline="", encoding="utf-8") as f:
                rows = [(r["team"], r["player"], r.get("class") or "") for r in csv.DictReader(f)]
    out = {}
    for team, name, cls in rows:
        out.setdefault(team, []).append({"name": name, "class": cls})
    return out


def roster_player(team, name, rosters):
    """(name, class) for a stored line: the roster player's when one fits (the roster name is canonical), else the
    stored spelling with no class."""
    who = match_player(name_line(name), rosters.get(team, []))
    return (who["name"], who.get("class") or "") if who else (name, "")


def fill_classes(slate, rosters):
    """Give every stored line in a slate its roster name and class year. Give every game its rosters with classes.
    Slates built before 2026-11-11 do not have them. The page reads both from the line."""
    for g in slate.get("games", []):
        for key in ("home", "away"):
            if not g.get(f"{key}_classes"):
                g[f"{key}_classes"] = rosters.get(g[key], [])
        for lines in (g.get("top_lines") or [], g.get("newcomer_games") or []):
            for x in lines:
                if not x.get("class"):
                    x["name"], x["class"] = roster_player(x["team"], x["name"], rosters)
    return slate


def season_lines():
    """Return the SEASON_N best stored box lines of the season by adjusted game score, in three lists.

    "top" lists every player, "nc" lists newcomers, and "fr" lists freshmen. The function reads only the lines each slate
    already stores (at most 15 per team per game). It keeps a running cut at the fifteenth score, so a line below
    the cut costs one comparison."""
    lists = {"top": [], "nc": [], "fr": []}

    def offer(key, x):
        lst = lists[key]
        if len(lst) >= SEASON_N and x["adj"] <= lst[-1]["adj"]:
            return
        lst.append(x)
        lst.sort(key=lambda y: (-y["adj"], -y["gmsc"]))
        del lst[SEASON_N:]

    for path in sorted(SLATES.glob("*.json")):
        slate = json.loads(path.read_text())
        for g in slate.get("games", []):
            for key, lines in (("top", g.get("top_lines") or []), ("nc", g.get("newcomer_games") or [])):
                for x in lines:
                    # The opponent's defense factor, as the page applies it: a home player's line meets the away defense.
                    factor = (g.get("away_def") if x["team"] == g["home"] else g.get("home_def")) or 1
                    item = dict(x, adj=round(x["gmsc"] * factor, 1), date=slate["date"], game=g)
                    offer(key, item)
                    if key == "nc" and x.get("reason") in ("Freshman", "First-year"):
                        offer("fr", item)
    rosters = roster_classes()
    for lst in lists.values():
        for x in lst:
            if not x.get("class"):
                x["name"], x["class"] = roster_player(x["team"], x["name"], rosters)
    return lists


def reason_text(reason):
    """Return the newcomer reason as a reader sees it. The newcomer source says "Freshman". Prose uses
    "First-year" (TERMINOLOGY.md formats). LIVE_JS has the same mapping in reasonText()."""
    return "First-year" if reason == "Freshman" else reason


def line_row(x, repeats=None):
    """Return one row of a season list in the shape LIVE_JS draws for the nightly lists.

    td.m is the one-line stats cell of the phone layout. `repeats` counts each (team, name) in the list. A player
    with more than one line shows the count beside her name."""
    l, g, cls = x["line"], x["game"], x.get("class") or ""
    when = datetime.fromisoformat(x["date"]).strftime("%b %-d")
    times = (repeats or {}).get((x["team"], x["name"]), 1)
    reason = (f'<span class="times"> · {times} lines</span>' if times > 1 else "") + \
        (f'<span class="reason">{esc(reason_text(x["reason"]))}</span>' if x.get("reason") else "")
    stats = f'{l["pts"]} PTS · {l["reb"]} REB · {l["ast"]} AST · {l["stl"] + l["blk"]} STL+BLK · {l["fgm"]}-{l["fga"]} FG · {x["gmsc"]:.1f} game score'
    return (f'<tr><td class="lead p">{esc(x["name"])}{reason}</td><td class="lead t">{esc(x["team"])}{f"<span class={chr(34)}cls{chr(34)}> · {esc(cls)}</span>" if cls else ""}</td>'
            f'<td class="n">{esc(cls)}</td><td class="n num">{l["pts"]}</td><td class="n num">{l["reb"]}</td><td class="n num">{l["ast"]}</td><td class="n num">{l["stl"] + l["blk"]}</td>'
            f'<td class="n num">{l["fgm"]}-{l["fga"]}</td><td class="m">{stats}</td><td class="n num">{x["gmsc"]:.1f}</td><td class="gs num">{x["adj"]:.1f}</td>'
            f'<td class="lead gm">{esc(g["away"])} at {esc(g["home"])}<span class="reason">{esc(when)}</span></td></tr>')


def nc_table(rows, empty):
    if not rows:
        return f'<p class="empty">{esc(empty)}</p>'
    th = "".join(f'<th{" class=lead" if i in (0, 1, len(NC_HEADERS) - 1) else "" if i == 2 else " class=num"} tabindex=0 aria-sort=none>{h}</th>' for i, h in enumerate(NC_HEADERS))
    repeats = Counter((x["team"], x["name"]) for x in rows)
    return f'<div class="tablewrap fit"><table class="nc sortable"><thead><tr>{th}</tr></thead><tbody>{"".join(line_row(x, repeats) for x in rows)}</tbody></table></div>'


def season_sections():
    season = season_lines()
    return "\n".join((
        twisty(f"Top {SEASON_N} game scores this season", nc_table(season["top"], "No box score has been recorded yet."), count=len(season["top"]), open_=False, id_="s-top"),
        twisty(f"Top {SEASON_N} newcomer game scores this season", '<p class="small">Newcomers are first-years, transfers, and players with no 2025-26 minutes or under 30 minutes.</p>'
               + nc_table(season["nc"], "No newcomer line has been recorded yet."), count=len(season["nc"]), open_=False, id_="s-nc"),
        twisty(f"Top {SEASON_N} first-year game scores this season", nc_table(season["fr"], "No first-year line has been recorded yet."), count=len(season["fr"]), open_=False, id_="s-fr")))


SHORT_DAYS = 21  # postponed and canceled games count for this many days back
SHORT_OFF = 2  # this many off games puts a team on the short-handed list
SHORT_PLAYERS = 6  # a box score with this many players or fewer puts a team on the list
SHORT_FLOOR = 5  # a team side with fewer played lines lost its lines in the box score


def hand_reports(today=None):
    """{team: [{'date', 'note', 'url'}]} from short_handed in data/extra_games.json, the entries dated in the last
    SHORT_DAYS days. For some teams a school story is the only source. Lakeland postponed Elmhurst on 2026-11-24
    because Lakeland might not have enough players. At that time Lakeland had one off game and 9 or more players
    in every box score."""
    today = today or datetime.now(ZoneInfo("America/New_York")).date()
    path = BASE / "data" / "extra_games.json"
    out = {}
    for e in (json.loads(path.read_text()).get("short_handed", []) if path.exists() else []):
        if 0 <= (today - date.fromisoformat(e["date"])).days <= SHORT_DAYS:
            out.setdefault(e["team"], []).append(e)
    return out


def short_handed(today=None, slates=None, teams=None, reports=None):
    """Return the short-handed teams. A team is on the list when it has one of these:

    - SHORT_OFF or more postponed or canceled games in the last SHORT_DAYS days.
    - SHORT_PLAYERS or fewer players with minutes in either of its last two box scores.
    - `reports` has a school story about it.

    Centenary (NJ) on 2026-12-12 had four games off since November 21, and 6 players in each of its last two games. The players come from the stored lines
    (top_lines keeps up to 15 played lines a team). An off game counts for both teams.
    Returns rows sorted by off games, then by fewest players in the last game."""
    today = today or datetime.now(ZoneInfo("America/New_York")).date()
    reports = hand_reports(today) if reports is None else reports
    if teams is None:
        with open(BASE / "data" / "schools.csv", newline="", encoding="utf-8") as f:
            teams = {r["team"] for r in csv.DictReader(f)}
    if slates is None:
        slates = [(date.fromisoformat(p.stem), json.loads(p.read_text())) for p in sorted(SLATES.glob("*.json"))]
    off, counts = {}, {}
    for day, slate in sorted(slates, key=lambda x: x[0]):
        if day > today:
            continue
        for g in slate.get("games", []):
            for team in (g["home"], g["away"]):
                if team not in teams:
                    continue
                if g.get("off"):
                    if (today - day).days <= SHORT_DAYS:
                        off.setdefault(team, []).append((day, g["off"]))
                elif g.get("box_read") and g.get("final"):
                    n = sum(1 for x in g.get("top_lines") or [] if x.get("team") == team)
                    if n >= SHORT_FLOOR:
                        counts.setdefault(team, []).append((day, n))
    rows = []
    for team in teams | set(reports):
        offs, last2 = off.get(team, []), counts.get(team, [])[-2:][::-1]
        if len(offs) >= SHORT_OFF or any(n <= SHORT_PLAYERS for _, n in last2) or reports.get(team):
            rows.append({"team": team, "off": offs, "players": last2, "reports": reports.get(team, [])})
    return sorted(rows, key=lambda r: (-len(r["off"]), r["players"][0][1] if r["players"] else 99, r["team"]))


def short_section(rows, next_games):
    """The collapsed short-handed list: one row a team, with the dated facts that put it there."""
    fmt = lambda d: d.strftime("%b %-d")
    body = []
    for r in rows:
        players = [(f'{n}<span class="reason"> on {fmt(d)}</span>', n) for d, n in r["players"]]
        players += [("", 99), ("", 99)][len(players):]
        offs = ", ".join(f"{kind} {fmt(d)}" for d, kind in r["off"])
        nxt = next_games.get(r["team"])
        where = {"home": "vs", "away": "at", "neutral": "vs"}.get((nxt or {}).get("site"), "vs")
        nxt_text = f'{fmt(date.fromisoformat(nxt["date"]))} {where} {esc(nxt["opponent"])}' if nxt else ""
        story = " ".join(f'<a href="{esc(e["url"])}" target="_blank" rel="noopener">{esc(e["note"])}</a>'
                         for e in r.get("reports", []))
        body.append([esc(r["team"]), players[0], players[1], str(len(r["off"])), esc(offs),
                     (nxt_text, nxt["date"] if nxt else "9999"), story])
    intro = ('<p class="small">A team appears here when one of these is true:</p><ul class="small">'
             '<li>It had 2 or more games postponed or canceled in the last 21 days.</li>'
             '<li>6 or fewer players logged minutes in either of its last 2 box scores.</li>'
             '<li>A school story in the last 21 days says it may not have enough players. The School story column links the story.</li></ul>'
             '<p class="small">A postponed or canceled game counts for both teams. A schedule page rarely says which team asked for the change.</p>')
    tbl = table(["Team", "Players, last game", "Players, game before", "Off games", "Postponed or canceled", "Next game", "School story"], body,
                text_cols=(4, 5, 6)) if body else '<p class="empty">No team meets either condition.</p>'
    return twisty("Short-handed teams", intro + tbl, count=len(rows), open_=False, id_="short")


def season_results():
    """[winner, loser] for every final between Division III teams in the stored slates. The team filter reads them."""
    out = []
    for path in sorted(SLATES.glob("*.json")):
        for g in json.loads(path.read_text()).get("games", []):
            fin = g.get("final")
            if g.get("division") or g.get("off") or not fin or fin[0] == fin[1]:
                continue
            out.append([g["home"], g["away"]] if fin[0] > fin[1] else [g["away"], g["home"]])
    return out


def sections():
    dates = sorted(DATA.get("dates", {}))
    night = default_night(dates)
    slate = load_slate(night)
    boot = {"dates": dates, "counts": DATA.get("dates", {}), "night": night, "slate": slate,
            "slates": sorted(p.stem for p in SLATES.glob("*.json")),
            "colors": team_colors(),
            "logos": sorted(p.stem for p in (OUT.parent / "logos").glob("*.webp")),
            "results": season_results(), "conf": DATA.get("conferences", {}), "quality": DATA.get("quality", {}),
            "field": DATA.get("field", {})}
    toolbar = ('<div class="toolbar" role="group" aria-label="Night and filters">'
               f'<button type="button" class="step" id="prev" aria-label="Previous night">{chevron("M15 5l-7 7 7 7")}</button>'
               '<span class="label" id="nightlabel"></span>'
               f'<button type="button" class="step" id="next" aria-label="Next night">{chevron("M9 5l7 7-7 7")}</button>'
               '<button type="button" id="tonight">Tonight</button>'
               '<input type="search" id="find" placeholder="Team" aria-label="Find a team" autocomplete="off">'
               '<button type="button" class="mine" id="mine" aria-pressed="false" aria-label="Show only My Watchlist">' + STAR_SVG + '<span>My Watchlist</span></button>'
               '<button type="button" class="flt" id="closef" aria-pressed="false" aria-label="Show only close games past halftime">' + icon("close") + '<span>Close</span></button>'
               '<button type="button" class="flt" id="upsetf" aria-pressed="false" aria-label="Show only upsets and upset alerts">' + icon("upset") + '<span>Upset</span></button>'
               '<button type="button" class="flt" id="ripplef" aria-pressed="false" aria-label="Show only ripple games">' + icon("ripple") + '<span>Ripple</span></button></div>')
    def rank_bar(list_id):
        # Both lists share one rank cut, so the two button rows stay in step.
        buttons = "".join(seg_button("cut", f'data-cut="{n}"', label)
                          for n, label in ((0, "All teams"), (200, "Top 200"), (100, "Top 100")))
        return (f'<div class="sortbar ctl"><span class="seglabel caption" id="lbl-cut-{list_id}">Teams</span>'
                f'<div class="seg" role="group" aria-labelledby="lbl-cut-{list_id}">{buttons}</div></div>')
    newcomers = twisty("Top 15 newcomer games", '<p class="small">The 15 best adjusted game scores on this night by first-years, transfers, and players with no 2025-26 minutes or under 30 minutes. '
                       'Game score adds points, rebounds, assists, steals, and blocks, and takes away missed shots, turnovers, and fouls. '
                       'Lines arrive when a game ends, or during play when its feed includes box lines (Presto feeds do, Sidearm feeds do not).</p>' + rank_bar("nc") + '<div id="newcomers"></div>', count="", open_=False, id_="nc")
    topgames = twisty("Top 15 game scores", '<p class="small">The 15 best adjusted game scores on this night by any player, in every game with a live stats feed. '
                      'Lines arrive when a game ends, or during play when its feed includes box lines (Presto feeds do, Sidearm feeds do not).</p>' + rank_bar("top") + '<div id="topgames"></div>', count="", open_=False, id_="top")
    sat = twisty("Key players with no minutes", '<p class="small">Players whose box score on this night shows no minutes. All-Americans and All-Region picks come first, then the players with the most 2026-27 minutes per game, up to 35 in all. '
                 'Minutes, points, rebounds, and assists are 2026-27 averages per game from the last stats update before this night. A game joins when it ends, or at halftime when its feed includes box lines.</p>'
                 + rank_bar("sat") + '<div id="satlist"></div>', count="", open_=False, id_="sat")
    hope = twisty("Hope compared to its own seasons", '<p class="small" id="hopegame"></p><p class="small">Now is this game, from the live feed. Vs both is Now minus both seasons together, signed so a positive number is better for Hope. Opp is the opponent.</p><p class="small">A green number on a green fill is 1 point or more better for Hope. A red number on a red fill is 1 point or more worse. '
                  'Method and definitions has the formulas.</p><div id="hopetable"></div>', count=None, open_=False, id_="hope", hidden=True)
    sort = ('<div class="sortbar ctl"><span class="seglabel caption"><span id="lbl-sort">Sort</span><span class="checked" id="checked" aria-live="polite"></span></span>'
            '<div class="seg" role="group" aria-labelledby="lbl-sort">'
            + "".join(seg_button("sorter", f'data-sort="{k}"', label) for k, label in (("interest", "Interest"), ("tipoff", "Tipoff"), ("progress", "Progress")))
            + '</div></div>')
    # The Final group has its own order: the Sort buttons above, or the winner with the lowest pregame chance first.
    final_sort = ('<div class="sortbar ctl"><span class="seglabel caption" id="lbl-fsort">Sort finals</span>'
                  '<div class="seg" role="group" aria-labelledby="lbl-fsort">'
                  + seg_button("fsorter", 'data-fsort="board"', "As above") + seg_button("fsorter", 'data-fsort="upset"', "Largest upset")
                  + '</div></div>')
    groups = "".join(twisty(title, (final_sort if key == "final" else "") + '<div class="board"></div>', count="", id_=f"g-{key}", hidden=True)
                     for key, title in (("mine", "My Watchlist"), ("live", "Live"), ("pre", "Not started"), ("final", "Final")))
    team_filter = ('<div class="sortbar ctl"><span class="seglabel caption" id="lbl-rel">Team filter</span>'
                   '<div class="relrow"><select id="focus" aria-label="Team"><option value="">Pick a team</option></select>'
                   '<select id="rel" aria-label="Games to show" disabled><option value="">All games</option>'
                   '<option value="played">Teams it played</option><option value="oo">Its opponents&#39; opponents</option>'
                   '<option value="conf">Its conference</option></select>'
                   '<button type="button" id="relclear" disabled>Clear</button></div></div>')
    board = f'{team_filter}{sort}<p class="empty" id="boardmsg" hidden></p>{groups}'
    short = short_section(short_handed(), DATA.get("next_games", {}))
    how = twisty("Method and definitions", HOW, open_=False, id_="how")
    data = json.dumps(boot, separators=(",", ":")).replace("</", "<\\/")
    return f'{toolbar}\n{hope}\n{board}\n{newcomers}\n{topgames}\n{sat}\n{season_sections()}\n{short}\n{how}\n<script id="boot" type="application/json">{data}</script><script>{LIVE_JS}</script>'


def rank_limit(teams, percent):
    """The last rank of a badge: a share of the teams, rounded to the nearest 5. rankLimit() in LIVE_JS is the same rule."""
    return (teams * percent + 250) // 500 * 5


def badge_text(teams):
    """The sentences in Method and definitions about the filled and the outlined rank badges."""
    filled, outlined = rank_limit(teams, 6), rank_limit(teams, 25)
    return f"The top {filled} teams have a filled badge. Teams ranked {filled + 1} to {outlined} have an outlined badge."


# At-large bids in the projected field: 64 minus the AQ teams (field_tags() in fetch_data.py).
FIELD_BIDS = DATA.get("field", {}).get("bids") or 21

HOW = f"""<dl class="terms">
<dt>Reading a card</dt><dd>
<p>The number in the left column is the game's interest score.</p>
<p>A number before a team is its season efficiency rank among Division III teams. {badge_text(len(DATA["conferences"]))} The rating starts at the preseason projection and moves in equal steps to the team's box-score rating over its first eight games.</p>
<p>A badge after a team's name shows its place in the projected NCAA Tournament field, from the season simulations.</p>
<ul>
<li><span class="dv">AQ</span> (automatic qualifier): the team with the best chance at its conference's automatic bid.</li>
<li><span class="dv">AL-01</span> to <span class="dv">AL-{FIELD_BIDS:02d}</span> are the {FIELD_BIDS} at-large teams in the field, in order of At Large When You Need It (ALWYNI), highest first.</li>
<li><span class="dv bub">Bubble</span>: a team outside the field with an ALWYNI of 5% or more.</li>
</ul>
<p>ALWYNI is the share of simulations without the automatic bid that end with an at-large bid.</p>
<p>A green record badge, such as <span class="wl up">6-0</span>, means the team had no losses to Division III teams before the game's date. A red record badge, such as <span class="wl down">0-5</span>, means the team had no wins against Division III teams before that date. NPI counts only games between Division III teams. It measures these two kinds of team badly. A winless team's NPI comes from one game: its loss to its weakest opponent. An undefeated team's NPI counts every win until its 15th, so each win over a weak team lowers it.</p>
<p>The line under the teams shows the favorite's win probability.</p>
<p><span class="sym" aria-hidden="true">★</span>Click the star to add a game to My Watchlist at the top of the page. The game also stays in its usual group, starred in both places. This browser remembers your stars.</p>
</dd>
<dt>Colors</dt><dd>
<ul>
<li>A <b>green</b> score or record badge (<span class="wl up">6-0</span>) means good news for that team.</li>
<li>A <b>soft red</b> record badge (<span class="wl down">0-5</span>) means a winless team.</li>
<li>A <b>bright red</b> dot ({icon("live")}) means the game is in progress.</li>
<li>An <b>amber</b> upset tag means the team won after the model gave it 42% or less before tipoff. During play, the team gets the tag when its win probability is more than 20 points above its pregame chance. A game the model has no line for (one the schedule pages added) gets no upset tag.</li>
<li>A <b>blue</b> rank badge, such as <span class="rk top">#5</span>, means a top-25 team. A blue button is the selected one.</li>
<li>A <b>blue</b> outlined badge, such as <span class="dv">AQ</span> or <span class="dv">AL-05</span>, means the team is in the projected field. An <b>amber</b> dashed badge, <span class="dv bub">Bubble</span>, goes to a team outside the field with an ALWYNI of 5% or more.</li>
<li><b>Gray</b> text, such as the tag for no tournament stakes, means neither good nor bad news.</li>
<li>The <b>orange</b> flame, <b>teal</b> waves, and <b>violet</b> ruler show the Close filter, a ripple team, and a height gap. Only the icon has the color.</li>
</ul>
</dd>
<dt>Order</dt><dd>
<p>Games group as live, not started, and final. A game whose score the page read from a box score during play counts as live for two hours after that read.</p>
<p>The Sort buttons set the order inside each group. <b>Progress</b> puts the game furthest along first, then the earliest tipoff.</p>
<p>The Final group has its own Sort finals buttons. <b>As above</b> uses the order of the Sort buttons. <b>Largest upset</b> puts the winner with the lowest pregame win chance first. A game the model has no line for goes last.</p>
</dd>
<dt>Team filter</dt><dd>
<p>Pick a team, then pick which games to show:</p>
<ul>
<li><b>Teams it played</b> shows games with a team the picked team beat or lost to. 80% of each game value is the opponent's NPI, win or lose. So the picked team wants those teams to win. The line on each card says which teams beat the picked team.</li>
<li><b>Its opponents' opponents</b> shows games with a team that one of the picked team's opponents played.</li>
<li><b>Its conference</b> shows games with a team from the picked team's conference.</li>
</ul>
<p>Wins and opponents come from the final scores on this page since opening night. A game with no final score here does not count. This browser remembers your choice.</p>
<p>While a team is picked, each card for a live or upcoming game names the team the picked team wants to win. A team's NPI averages its game values. A game value is 80% of the opponent's NPI. A win also earns a quality bonus of two thirds of each point the opponent ends above 54.</p>
<p>The picked team gains when a team it played wins. It gains more when it beat that team and that team ends above 54. The page takes each team's chance to end above 54 from its simulated final NPI. A team that the picked team's opponents played counts less. The NPI counts only wins and losses, so the game margin does not matter.</p>
<p>When both teams give about the same gain, the card says how each team is connected to the picked team. The card names no team when the picked team plays in the game. It also names none when neither team played the picked team or one of its opponents.</p>
</dd>
<dt>Which games</dt><dd>
<p>A game appears when both teams count for the NCAA Power Index and a schedule page lists it.</p>
<p>These games do not appear:</p>
<ul>
<li>Exhibitions.</li>
<li>Games against Division I, II, NAIA, and two-year opponents.</li>
<li>Games against second-year provisional members or earlier.</li>
</ul>
<p>Sometimes the schedule pages list a game before the NPI data does, such as a tournament's second-day game. That game shows an even win probability until the next NPI update.</p>
</dd>
<dt id="ripple">Ripple games</dt><dd>
<p>A ripple game is a game against a team from another conference and another region. The result changes the NPI of every team on the conference schedule of each team. Regions 1 and 2 count as one region. Their teams play many of the same opponents.</p>
<p>A game gets the tag when one of its teams meets all these conditions:</p>
<ul>
<li>The team's conference averages at least 1.75 bids in the season simulations.</li>
<li>The team ranks in the top 200 by median NPI in the simulations.</li>
<li>The team's pregame win probability is between 10% and 90%.</li>
</ul>
<p>This browser remembers the setting of the {icon("ripple")}Ripple button.</p>
</dd>
<dt>Interest</dt><dd>
<p>The interest score is on a 0 to 100 scale.</p>
<ul>
<li><b>Team quality</b> uses each team's season efficiency rank. The weaker team counts more, so a game needs two good teams to score high. A rank near the top counts far more than one in the middle. The gap between 13th and 39th counts about four times the gap between 213th and 239th. A game gets all of its team quality while the favorite's chance is 85% or less. From 85% to 99%, that share falls in a straight line to half.</li>
<li><b>Closeness:</b> a 50-50 game counts in full and a 90-10 game counts a fifth as much. Late in the game, this counts more. It is weighted by the quality of the two teams, so a close game between two teams ranked near 300 adds little.</li>
<li><b>Upset</b> measures how far an underdog's win probability is above its pregame chance, adjusted for the strength of the favorite. An upset of the 20th team counts far more than an upset of the 254th.</li>
<li><b>Ripple:</b> for a <a href="#ripple">ripple game</a>, the change in the expected tournament bids of the ripple team's conference, from the season simulations. A change of 12 percentage points adds about 9.5 points. A game with two ripple teams adds both changes. The ripple part fades when the result becomes certain.</li>
<li><b>Unbeaten or winless:</b> the chance that the game ends an unbeaten or winless NPI record, up to 10 points. The NPI rates teams better with fewer of these records.</li>
</ul>
<p>Late in a game, a score within reach moves the game toward 100. Within reach means the margin is small for the time left. A lead of 3 points or less counts in full. A 6-point lead with one minute left counts about half. A 10-point lead with one minute left counts for almost nothing.</p>
<p>This late-game boost is small before halftime and largest in the last minutes. The boost counts in full for a game between good teams. It adds little to a game between low-ranked teams or a game that is not close.</p>
<p>Team quality is the largest part of the score. Before tipoff, an even game between two top-ten teams scores 93 or more, and a 60-40 game between the 5th and 12th teams about 87.</p>
<p>The page multiplies every part except Ripple and Unbeaten or winless by the better of the two teams' tournament chances. A game between two teams with almost no chance scores near 0 unless one of those two parts applies.</p>
<p>A finished game gets its own score from three parts:</p>
<ul>
<li><b>Team quality (35%)</b> uses each team's season efficiency rank.</li>
<li><b>Upset (35%)</b> measures how far the underdog beat the pregame spread. A win counts in full. A closer loss than expected counts 60%.</li>
<li><b>Closeness (30%):</b> a one-point game counts almost in full, and a 14-point game counts a seventh as much. Overtime counts as the closest finish.</li>
</ul>
<p>The upset and closeness parts count in full between top teams. Between teams ranked near 400, they count about a third as much. A one-point upset between teams ranked in the middle scores lower than a six-point game between two top-50 teams.</p>
<p>Tournament chances lower a finished game's score by at most half.</p>
</dd>
<dt>Win probability</dt><dd>
<ul>
<li><b>Before tipoff</b>, the win probability comes from the season efficiency margins, plus 3 points for the home team.</li>
<li><b>During the game</b>, it adds the current lead to the expected margin for the time left. The spread around that margin shrinks as the clock runs down. At 0-0 before tipoff, the win probability is the pregame chance on the card. A 35-point favorite that leads by one after a quarter has a chance above 99%.</li>
</ul>
</dd>
<dt>How often a game is checked</dt><dd>
<p>Hover over a card to see its last and next check.</p>
<p>The wait between checks:</p>
<ul>
<li><b>Interest</b> sets the base wait: 1 minute at interest 100, 60 minutes at interest 0.</li>
<li><b>Margin</b> stretches it. The wait grows with the leader's margin. A tie keeps the wait as it is.</li>
<li><b>Decided</b> games stretch it past the end of the game, so the next check reads the final score. A game is decided when the model's win probability, from the pregame line and the score, passes 98%. The score and clock alone must also put the comeback chance under 20%. A 30-point lead at halftime meets both tests.</li>
<li><b>No tournament chance:</b> if neither team has a tournament chance, the page checks the game about twice.</li>
</ul>
<p>Finding the feed:</p>
<ul>
<li>A tournament host runs one Sidearm feed per court. If a feed shows another game after tipoff, the page also tries the host's other feeds and every other feed the schedule pages gave.</li>
<li>If a feed does not show its game yet, the page checks it by its interest score, at least every 5 minutes, for 45 minutes after tipoff. If it still does not show the game, the page checks it every 10 minutes until 4 hours after tipoff, and the game shows "no live stats".</li>
<li>The page cannot read StatBroadcast pages or Presto box score pages. A game whose stats link goes to StatBroadcast shows "stats on StatBroadcast". A game whose only stats link is a Presto box score shows "stats on Presto" until the next rebuild records its score. In both cases the team names link to the stats page.</li>
</ul>
</dd>
<dt>Symbols</dt><dd>
<ul class="legend">
<li><span class="sym" aria-hidden="true">{icon("live")}</span>The game is in progress.</li>
<li><span class="sym" aria-hidden="true">{icon("close")}</span>Close filter: live games past halftime, overtime included, where the trailing team has a 30% chance or better.</li>
<li><span class="sym" aria-hidden="true">{icon("upset")}</span>Upset, or an upset alert during play: see the amber color above.</li>
<li><span class="sym" aria-hidden="true">{icon("ripple")}</span>Ripple team: the waves after a team's name mean its result changes the NPI of every team on its conference schedule. See <a href="#ripple">Ripple games</a>.</li>
<li><span class="sym" aria-hidden="true">{icon("height")}</span>Height gap: the named team is taller by the inches shown. A team's height is the average height of its players, weighted by minutes played. The taller team gets the tag when the gap is 1.75 inches or more.</li>
<li><span class="sym" aria-hidden="true">{icon("watch")}</span>Watch opens the video stream. It appears when the schedule page lists one.</li>
<li><span class="sym" aria-hidden="true">★</span>The game is on My Watchlist.</li>
</ul>
</dd>
<dt>Status words</dt><dd>
<ul>
<li><b>Postponed</b> or <b>Canceled</b> replaces the tipoff time when a schedule page says so.</li>
<li><b>Halftime</b> shows the minutes since halftime began and the minutes left in the 15-minute halftime, the NCAA rule. The live feeds give no time of day for each play. The page starts the count at its first read that shows halftime. It checks every 30 seconds in the last two minutes of the second quarter, so the count runs at most about half a minute long. A page loaded during halftime counts from the site update that read the game at halftime. Site updates run every 5 minutes, so the card says &quot;about&quot;.</li>
<li><b>Final pending</b> means the host's feed moved on to its next game before the host posted a box score. The last score the page read stays on the card. The page looks at the feed every 10 minutes until the next morning in case it shows the game again. The score follows once a schedule page links the box score.</li>
</ul>
<p>The page remembers the last live score it read for each game, so a reload keeps it.</p>
</dd>
<dt>Top 15 lists</dt><dd>
<p><b>Top 200</b> and <b>Top 100</b> show only players whose team has that season efficiency rank or better. The choice applies to both lists. This browser remembers it.</p>
<p><b>Class</b> is the player's class year on this season's roster.</p>
</dd>
<dt>Game score</dt><dd>
<p>Game score adds PTS, 0.4 FGM, 0.7 OREB, 0.3 DREB, STL, 0.7 AST, and 0.7 BLK. It subtracts 0.7 FGA, 0.4 missed free throws (FTA minus FTM), 0.4 PF, and TO.</p>
<p>The lists rank players by <b>adjusted game score</b>: game score times the cube of the Division III average adjusted defense divided by the opponent's. A line against a team that allows 10% more points than average counts about 25% less. Game score is a net stat, so it swings further than points allowed. A fit of this season's lines measured the swing at about three times the plain ratio. The cube matches it. An opponent outside Division III counts as average.</p>
</dd>
<dt>Key players with no minutes</dt><dd>
<p>A team's regulars are its 8 players with the most minutes per game in 2026-27. The page counts a team's games as its players' total minutes divided by 200. A regular joins the list when her team's box score on this night shows her with no minutes or does not list her. The list sorts by minutes per game and shows 35.</p>
<p>These players also count as regulars and always sort first, each with her honors under her name:</p>
<ul>
<li>2026-27 preseason All-Americans</li>
<li>2025-26 preseason and postseason All-Americans</li>
<li>2025-26 All-Region picks</li>
</ul>
<p>An honoree counts even outside her team's top 8 and even with no 2026-27 minutes. A 2025-26 honor follows a player who transferred.</p>
<p>A returner also counts, even with no 2026-27 minutes, when her share of her team's 2025-26 minutes meets her team's threshold. The threshold starts at 50% of a starter's minutes. A team that was stronger in 2025-26 gets up to 20 points off it. A team whose adjEm fell this season gets up to 20 more points off. The threshold never drops below 10%.</p>
<p>Smith, #6 in 2025-26 and down 16.7, has a threshold of 13%. Under her name are her 2025-26 minutes and points per game. She sorts by the larger of her 2025-26 and 2026-27 minutes per game.</p>
<p>Under each name is her count of team games in a row with no minutes, this night included. A player with no 2026-27 minutes has the text "No minutes in 2026-27" instead. The count goes back only through games whose box score this site read, so it can be short.</p>
<p>A box score with fewer than 5 players on the floor for a team lists no one from that team. A box line can spell a regular's name another way. So when a line with her last name matches no roster player, she stays off the list.</p>
</dd>
<dt>Hope compared to its own seasons</dt><dd>
<p>On nights Hope plays, Hope's rates in the game appear beside its season rates. The season numbers come from every Hope box score on athletics.hope.edu. Exhibitions do not count.</p>
<p>Season rates come from the summed box score totals of all games. A game with more possessions therefore counts for more.</p>
<ul>
<li><b>Effective field goal percentage (eFG%)</b> counts a made three as 1.5 field goals.</li>
<li><b>Possessions</b> average both teams. A team's count is its field goal attempts minus offensive rebounds, plus turnovers, plus 0.475 times free throw attempts.</li>
<li><b>Offensive rebound percentage (ORB%)</b> is Hope's part of the rebounds after its own misses.</li>
<li><b>Defensive rebound percentage (DRB%)</b> is Hope's part of the rebounds after opponent misses.</li>
<li><b>Opp 3PA share</b> is the opponent's three-point attempts over all its field goal attempts.</li>
</ul>
<p>Rebounds and turnovers include the team rows of each box score. This game's numbers come from the live feed's team totals, or the sum of its box lines when the feed has no totals. A feed with no team rows can show slightly fewer rebounds and turnovers than the box score.</p>
</dd>
<dt>Season top {SEASON_N} lists</dt><dd>
<p>A player with more than one line in a list shows the count beside her name.</p>
<p>The lists update at each rebuild. Rebuilds run a few times a day, plus every 20 minutes on game nights. A game still going joins after its final is recorded.</p>
</dd>
</dl>"""

# How hard the site works on a game whose score comes from a Chrome read (Presto, StatBroadcast). The browser cannot
# read those pages itself, so each new score costs a Chrome reload, a push from the Mac, and a site rebuild. A game at
# HOT_INTEREST or more gets the fastest cadence. A game under COLD_INTEREST gets the slowest (Scott, 2026-12-19: "more
# aggressive the higher the interest score", and much less below a threshold).
HOT_INTEREST, COLD_INTEREST = 40, 15
# The page checks docs/live/<night>.json at these intervals, by the highest tier among the games it is waiting on.
LIVE_POLL_MS = {"hot": 60_000, "warm": 120_000, "cold": 300_000}
LIVE_JS = r"""
(function(){
const BOOT=JSON.parse(document.getElementById('boot').textContent);
const TEAMS=Object.keys(BOOT.conf).length;
const KEY='SITE_KEY';
const BUDGET_PER_MIN=40;           // feed reads per minute for the whole page
const GAME_MS=2*3600000;           // tipoff to expected final
// The card symbols from ICONS in build_site.py. icon() there writes the same markup.
const ICONS=ICONS_JSON;
function icon(n){return '<svg class="ic ic-'+n+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'+ICONS[n]+'</svg>';}
// NCAA women's basketball halftime is 15 minutes (NCAA Women's Basketball Playing Rules History, 2015-16 entry, in
// force through 2026-27). Feed plays have no wall-clock time. So halftime starts at the first read that shows it.
// That read must come within HALF_SEEN_MS of a read with the clock running in the period before halftime. Near the end of that period and at the
// end of halftime, checks come every HALF_POLL_MS.
const HALF_MS=15*60000,HALF_SEEN_MS=3*60000,HALF_POLL_MS=30000,HALF_NEAR_SEC=120;
// The numbers of this sport: the full-game spread of the final margin in points, the last season rank minus 1, and the
// name of the school's own feed folder. live_card.py can give the numbers of another sport.
const SD=11,RANK_SPAN=409,OWN_FOLDER='wbball',CLOSE_MARGIN=7,ONE_SCORE=3;
const $=s=>document.querySelector(s);
const esc=t=>String(t==null?'':t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let night=BOOT.night,games=[],timer=null,sortKey='interest',finalKey='board',onlyMine=false,onlyRipple=false,onlyClose=false,onlyUpset=false,findText='',focusTeam='',relKey='',relTeams=null;
// The Sort, Sort finals, and My Watchlist choices this browser last made. A stored value no button offers is ignored.
const saved=(k,ok)=>{try{const v=JSON.parse(localStorage.getItem(KEY+'-'+k));return ok(v)?v:null}catch(e){return null}};
const save=(k,v)=>{try{localStorage.setItem(KEY+'-'+k,JSON.stringify(v))}catch(e){}};
sortKey=saved('sort',v=>[...document.querySelectorAll('.sorter')].some(b=>b.dataset.sort===v))||sortKey;
finalKey=saved('fsort',v=>[...document.querySelectorAll('.fsorter')].some(b=>b.dataset.fsort===v))||finalKey;
onlyMine=saved('mine',v=>v===true)||false;
onlyRipple=saved('ripple',v=>v===true)||false;
onlyClose=saved('close',v=>v===true)||false;
onlyUpset=saved('upset',v=>v===true)||false;
// The team rank cut for both top 15 lists: 0 shows every team. This browser remembers it.
let rankCut=(()=>{try{const v=+localStorage.getItem(KEY+'-cut');return [0,100,200].includes(v)?v:0}catch(e){return 0}})();
const LOGOS=new Set(BOOT.logos||[]);
const COLORS=BOOT.colors||{};
const stars=new Set((()=>{try{return JSON.parse(localStorage.getItem(KEY+'-stars'))||[]}catch(e){return []}})());
const tokens=[];                   // timestamps of recent feed reads, for the budget

// ---------- model
function phi(z){const t=1/(1+0.2316419*Math.abs(z)),d=0.3989423*Math.exp(-z*z/2);const p=d*t*(0.3193815+t*(-0.3565638+t*(1.781478+t*(-1.821256+t*1.330274))));return z>0?1-p:p;}
// scoreWp() is the home team's chance to win from the score and clock alone, with no pregame line. `lead` is home
// minus away. `progress` is the share of regulation played. "Decided" needs the model (line and score) under 2% and
// scoreWp() under SCORE_DECIDED. Haverford trailed #2 NYU by one after a quarter (2026-11-08), and the line alone
// said 99%.
const SCORE_DECIDED=0.2;
function scoreWp(lead,progress){
  const left=Math.max(0,1-progress);
  if(left<=0)return lead>0?1:lead<0?0:0.5;
  return phi(lead/(SD*Math.sqrt(left)));
}
// Live win probability. The pregame line is the expected final margin, and the rest of the game adds noise in
// proportion to the time left. At 0-0 before tipoff this gives the card's pregame chance, phi(margin / SD), so the
// win probability chart starts at the card's number. The 2026-11-08 version also treated the line as uncertain. At
// tipoff it gave phi(margin / sqrt(2) / SD): 58% for Plattsburgh St., whose card said 61% (2026-12-19).
function winProb(g,lead,progress){
  const left=Math.max(0,1-progress);
  if(left<=0)return lead>0?1:lead<0?0:0.5;
  return phi((lead+g.pregame_margin*left)/(SD*Math.sqrt(left)));
}
// Team quality: a team outside Division III has no season rank, so it counts as an average team. The curve is cubic, so a rank near the top counts far more than one in the middle. 13th against 39th
// is a gap of 0.17, while 213th against 239th is a gap of 0.04. On a linear scale, Concordia (MN) at Wartburg (22 at 13,
// leverage 23) ranked below RIT at Rochester (39 at 54) on 2026-11-07. The second game was a little closer.
// The weaker team counts 60% and the better team 40%, so a game needs two good teams to score high (Scott, 2026-12-20:
// "are both teams good?"). Before that day the better team counted 60%.
function teamQuality(r){return r?Math.pow(1-(r-1)/RANK_SPAN,3):0.125;}
function quality(g){const q1=teamQuality(g.home_rank),q2=teamQuality(g.away_rank);return 0.4*Math.max(q1,q2)+0.6*Math.min(q1,q2);}
// Two terms outside the tournament-chance multiplier (Scott, 2026-12-20). A ripple game moves the chances of the
// ripple teams' conference mates: ripple_swing is that change in expected bids, in percentage points, from the
// simulations (export_scoreboard_inputs.py). A swing of 12 gives 63% of RIPPLE_WEIGHT. The record term is the chance
// the game ends an unbeaten or winless NPI record: NPI works better with fewer of them.
const RIPPLE_WEIGHT=0.15,RECORD_WEIGHT=0.10;
function rippleTerm(g){return RIPPLE_WEIGHT*(1-Math.exp(-(g.ripple_swing||0)/12));}
function recordTerm(g,wp){
  const h=g.home_wl,a=g.away_wl;let b=0;
  if(h&&h[0]>0&&h[1]===0)b+=1-wp;
  if(a&&a[0]>0&&a[1]===0)b+=wp;
  if(h&&h[0]===0&&h[1]>0)b+=wp;
  if(a&&a[0]===0&&a[1]>0)b+=1-wp;
  return RECORD_WEIGHT*Math.min(1,b);
}
// How far the underdog beat the pregame spread, 0 to 1. A win counts in full and a closer-than-expected loss counts 60%.
function dogSurprise(g,score){
  if(g.division||!g.pregame_margin)return 0;
  const homeDog=g.pregame_margin<0,dogMargin=homeDog?score[0]-score[1]:score[1]-score[0];
  const z=Math.max(0,(dogMargin+Math.abs(g.pregame_margin))/SD);
  return (1-Math.exp(-z))*(dogMargin>0?1:0.6);
}
// A finished game scores on team quality, the upset or near upset, and how close it ended. A game
// between two long shots keeps at least half its score, so a good one still ranks above a blowout. The upset and
// closeness terms grow with team quality. Albright, ranked 208th, beat 86th-ranked Rutgers-Camden by one point on
// 2026-11-07. That game scored 53, level with a top-ten game. It now scores 38.
const QUALITY_GATE=0.35;
// Team quality counts in full until the favorite's chance passes ODDS_FROM, then falls in a straight line to
// ODDS_FLOOR of full at ODDS_TO and above. Scott, 2026-12-20: the cut should "only hit for very high win probabilities".
const ODDS_FROM=0.85,ODDS_TO=0.99,ODDS_FLOOR=0.5;
function oddsShare(wp){const p=Math.max(wp,1-wp);return 1-(1-ODDS_FLOOR)*Math.min(1,Math.max(0,(p-ODDS_FROM)/(ODDS_TO-ODDS_FROM)));}
function finalInterest(g,st){
  const T=Math.max(g.home_tourn,g.away_tourn),S=T/(T+0.01),Q=quality(g);
  const ot=/OT/.test(st.status||''),C=ot?1:Math.exp(-Math.abs(st.score[0]-st.score[1])/CLOSE_MARGIN);
  const gate=QUALITY_GATE+(1-QUALITY_GATE)*Q;
  return Math.min(100,100*(0.5+0.5*S)*(0.35*Q+(0.35*dogSurprise(g,st.score)+0.30*C)*gate));
}
function interest(g,st){
  if(g.off)return 0;
  if(st.final&&st.score)return finalInterest(g,st);
  const Q=quality(g);
  const T=Math.max(g.home_tourn,g.away_tourn),S=T/(T+0.01);
  const P=st.progress||0,wp=st.wp;
  const C=1-Math.abs(2*wp-1);
  const homeDog=g.pregame_wp<0.5;
  // A game against a Division I or II team has no pregame model. It also gets no upset term.
  const U=g.division||g.modeled===false?0:Math.max(0,homeDog?wp-g.pregame_wp:(1-wp)-(1-g.pregame_wp));
  // Team quality fades as the result becomes certain: at the final whistle of a blowout it counts for little.
  const settled=1-P*(1-Math.sqrt(C));
  // A close game counts by the quality of the two teams. An upset counts by the quality of the team being upset.
  // #327 Curry led #254 Elmira by 14 in the third quarter on 2026-11-08. The upset term alone gave that game a score
  // of 9. That score was above every decided game between ranked teams.
  const favorite=teamQuality(homeDog?g.away_rank:g.home_rank);
  // Quality is most of the score. So a game between two top teams scores high before tipoff.
  // Until 2027, the change in the two teams' tournament chances (Game Leverage) had 0.10 of the score. Its weight went
  // to the other parts, which is the division by 0.9. Scott: "it doesn't seem to be adding information".
  // Team quality counts in full up to an 85% favorite and half for a 99% one (oddsShare). On 2026-12-20, #13
  // UW-Whitewater (99% vs #233 Whitworth) scored 37 and #28 Drew (99.9% vs #346 St. Elizabeth) 35, above #93 Chapman
  // vs #146 Lawrence (72%) at 33. Scott: overwhelming favorites "should get them a lower score".
  const QC=Q*oddsShare(wp);
  const base=Math.min(100,100*(S*(0.60*QC*settled+(0.30+0.10*P)*C*Q+0.25*U*favorite)/0.9+rippleTerm(g)*settled+recordTerm(g,wp)));
  // The finish: a game within reach late moves toward 100, so it outranks a good game that tipped off minutes ago.
  // "Within reach" compares the margin to the time left, with no pregame line. With the line, #159 Bethany Lutheran,
  // down 2 to #30 St. Mary's (MN) with 3:07 left, had a 23% chance, and the game scored 40 (2026-11-18). The lift
  // grows with the square of the share played and with team quality, in full once quality reaches 0.5. So a blowout, or a game between two low-ranked teams, gains almost nothing in the fourth quarter.
  // A lead of 3 or less is one shot, so it is always within reach. Only the points above 3 count. On 2026-12-28,
  // Ripon led UW-Platteville 63-60 with 30 seconds left, and the game scored 33 (Scott).
  const lead=st.score?st.score[0]-st.score[1]:null,left=Math.max(0.02,1-P);
  const reach=lead==null?C:Math.exp(-Math.pow(Math.max(0,Math.abs(lead)-ONE_SCORE)/(SD*Math.sqrt(left)),2)/4);
  return base+(100-base)*P*P*reach*Math.min(1,2*Q)*S;
}
// Minutes to wait before the next check: LOW_WAIT^((1 - I/100)^WAIT_CURVE). That is 1 at interest 100 and 5 at
// interest 0. The leader's margin stretches the wait by (0.5/p)^MARGIN_STRETCH, where p is the trailing team's chance.
// Below SURE_WP the stretch grows no more, so the longest wait is 11 minutes, at interest 0. The interest score sets
// the wait of every game. Scott rejected a fixed wait of 2 minutes on 2026-12-26, and asked for more checks of
// games with a low score on 2026-12-28.
const LOW_WAIT=5,WAIT_CURVE=2,MARGIN_STRETCH=0.2,SURE_WP=0.01;
function waitMs(g,st){
  const base=Math.pow(LOW_WAIT,Math.pow(1-st.interest/100,WAIT_CURVE));
  const p=Math.max(SURE_WP,Math.min(st.wp,1-st.wp));
  return base*Math.pow(0.5/p,MARGIN_STRETCH)*60000;
}
function tipMs(g){return g.tip?new Date(g.tip).getTime():null;}
// A feed that does not show tonight's game this long after tipoff is not covering it. The crew posts elsewhere
// or not at all. Checks stop there.
const GIVE_UP_MS=45*60000,RETRY_MS=10*60000,EARLY_RETRY_MS=5*60000,EARLY_TIP_MS=10*60000,LAST_LOOK_MS=4*3600000,FINAL_EARLIEST_MS=45*60000;
const SIBLING_FEEDS=2;
// A win by a team given more than this before tipoff is no upset. Scott set 42% on 2026-11-20, so Colby's win over
// Keene St. at 40.2% counts and Bates over Babson at 46.6% does not.
const UPSET_MAX_DOG=0.42;
// A game with a pregame line is one of the Stat Lab's games. A game the schedule pages added has no line and stays at 50%.
function modeled(g){return !g.division&&g.modeled!==false;}
function dogChance(g){return Math.min(g.pregame_wp,1-g.pregame_wp);}
// A tournament host runs its own game on wbball and the other game on wbball2 (Hope, 2026-11-07). Until the crews
// settle which game is on which, the schools' pages can link either folder. When a Sidearm feed shows another
// game after tipoff, the host's other feeds get a look.
function siblingFeeds(f){
  const m=f&&f.type==='sidearm'?/^(https:\/\/sidearmstats\.com\/[^/]+\/)([a-z]+?)(\d*)\/game\.json$/.exec(f.url):null;
  if(!m)return [];
  const folders=[m[2]];for(let n=2;n<=SIBLING_FEEDS+1;n++)folders.push(m[2]+n);
  return folders.filter(x=>x!==m[2]+m[3]).map(x=>({type:'sidearm',url:m[1]+x+'/game.json'}));
}
// Feeds to try when the main feed does not show the game after tipoff. First come the host's other courts, then the
// other feeds the schedule pages gave. For Christopher Newport at Susquehanna (2026-11-07), a school's own idle feed
// was first in the list.
function probeFeeds(g){
  const out=siblingFeeds(g.feed).map(f=>({feed:f,link:siblingLink(g.link,f)}));
  (g.alt_feeds||[]).forEach(a=>{if(a.feed&&a.feed.url!==(g.feed||{}).url&&!out.some(o=>o.feed.url===a.feed.url))out.push({feed:a.feed,link:a.link||g.link});});
  // Last, the same school's wbball feed. TCNJ's page linked sidearmstats/wbb, which showed a 2021 game. The crew ran
  // Montclair St. at TCNJ on wbball (2026-12-12). find_sibling() in fetch_data.py tries the same feed.
  const m=g.feed&&g.feed.type==='sidearm'?/^(https:\/\/sidearmstats\.com\/[^/]+\/)([a-z]+\d*)\/game\.json$/.exec(g.feed.url):null;
  if(m&&m[2]!==OWN_FOLDER){const f={type:'sidearm',url:m[1]+OWN_FOLDER+'/game.json'};if(!out.some(o=>o.feed.url===f.url))out.push({feed:f,link:siblingLink(g.link,f)});}
  return out;
}
function siblingLink(link,f){const m=/\/([a-z]+?\d*)\/game\.json$/.exec(f.url);return link&&m?link.replace(/\/sidearmstats\/[a-z]+?\d*\//,'/sidearmstats/'+m[1]+'/'):link;}
// No game ends within 45 minutes of tipoff, so a final before that is not this game's. Such a final can come from
// the slate, from this browser's memory, or from a feed that shows the host's earlier game.
function canBeFinal(g){const t=tipMs(g);return t?Date.now()>=t+FINAL_EARLIEST_MS:g.date<=todayET();}
// The browser cannot read a StatBroadcast page. Cloudflare blocks scripted requests. The data calls also need
// per-session tokens. A game whose stats link goes there says so from the start. It does not wait 45 minutes to say
// "no live stats" (McMurry at Trinity (TX), 2026-11-08). The team names link to the page.
function statsLabel(g,st){
  if(st.seen||st.final||st.ended||st.snap||g.off)return null;
  if(/statbroadcast\.com/i.test(g.link||''))return 'stats on StatBroadcast';
  // The site has no reader for stat.center. The team names link to the game's page there (Roanoke vs FDU-Florham, 2026-12-19).
  if(/stat\.center\/view\.html/i.test(g.link||''))return 'stats on stat.center';
  // NCAA.com runs the live stats for some neutral-site events, and the site has no reader for it (Albion vs Penn
  // College in Naples, 2026-12-19). The team names link to the game's page there.
  if(/ncaa\.com\/game\/\d+/i.test(g.link||''))return 'stats on NCAA.com';
  // A Presto box score page has no CORS, so the browser cannot read it. The same is true of a Presto short link
  // that the Mac did not resolve yet. The score arrives as a snapshot from the Mac's run, which clears this label.
  // A Presto game with a prestolivestats.com feed has g.feed and is read live, so it never gets here.
  if(!g.feed&&/\/sports\/wbkb\/[^/]+\/boxscores\/|^https?:\/\/[^/]+\/links\/[A-Za-z0-9]+\/?$/i.test(g.link||''))return 'stats on Presto';
  // The Mac's finals pass says why, from both schedule pages and the feed (Piedmont at Spalding, 2026-12-15).
  if(g.no_stats&&!st.live)return g.no_stats;
  return !g.feed||st.noStats?'no live stats':null;
}
// The time after which no read of a game counts. A game that never showed a score stops LAST_LOOK_MS after its tipoff. A game
// with a score can go on for hours after a late start, so it stops when the night ends, at 09:00 UTC (Ramapo at
// Worcester St., men, 2026-12-29).
function lastLook(g,st){const tip=tipMs(g);return tip&&!st.seen&&!st.snap?tip+LAST_LOOK_MS:Date.parse(g.date+'T09:00:00Z')+86400000;}
function nextCheck(g,st,now){
  if(st.final||!g.feed||g.off)return null;
  // A feed that does not show this game by GIVE_UP_MS gets a look every RETRY_MS until lastLook(). A tournament
  // host's feed shows the earlier game first. Some crews also start late. A feed that moved on gets the same looks,
  // so a game ended by one bad read comes back when the feed shows it again.
  if(st.noStats||st.ended)return tipMs(g)&&now+RETRY_MS<lastLook(g,st)?now+RETRY_MS:null;
  // clockFinal() needs one more read after CLOCK_FINAL_MS. If that read fails, there is one each minute, for 4 minutes.
  const over=clockEnds[g.id];
  if(st.live&&over&&now<over.at+2*CLOCK_FINAL_MS)return Math.max(now+60000,over.at+CLOCK_FINAL_MS);
  const tip=tipMs(g);
  if(tip&&now<tip&&!st.live)return tip;
  const end=(tip||now)+GAME_MS;
  // Past the expected end, a game that is still on keeps the wait of its interest score. Any other game gets a look every 15 minutes.
  if(now>=end)return now+(st.live?waitMs(g,st):15*60000);
  // A feed that does not show the game yet gets a look by its interest score, after EARLY_RETRY_MS at the latest, until
  // GIVE_UP_MS. Crews start the feed late (La Verne, UMass Dartmouth, Hollins, Smith: nothing 9 minutes after tipoff, 2026-11-08).
  if(tip&&!st.seen&&now<tip+GIVE_UP_MS)return Math.min(now+Math.min(waitMs(g,st),EARLY_RETRY_MS),tip+GIVE_UP_MS);
  let next=now+waitMs(g,st);
  // At halftime, the next check comes a minute before the 15 minutes end. Late in the period before it, checks come
  // every HALF_POLL_MS, so the first read at halftime is close to when it began.
  if(st.halfAt&&st.status==='Halftime')next=Math.max(now+HALF_POLL_MS,st.halfAt+HALF_MS-60000);
  else if(st.live&&st.period===st.regulation/2&&st.clock>0&&st.clock<=HALF_NEAR_SEC)next=Math.min(next,now+HALF_POLL_MS);
  return Math.min(next,end);
}

// ---------- feeds
function teamTokens(n){return new Set(String(n||'').toLowerCase().match(/[a-z]+/g)||[]);}
function overlap(a,b){const B=teamTokens(b);let n=0;teamTokens(a).forEach(t=>{if(B.has(t)&&!['college','university','of','the','state'].includes(t))n++;});return n;}
// Orienting a feed to the schedule: crews sometimes type the team names on the wrong sides. In Medgar Evers vs
// St. Joseph's Long Island (2026-11-06), the side with team code "MEDGAR" had Medgar Evers' players and score. The
// crew named that side St. Joseph's Long Island. So the box score's players count most, then the team code, then the
// typed name.
function initials(n){return (String(n||'').replace(/['\u2019]/g,'').match(/[A-Za-z]+/g)||[]).map(w=>w[0]).join('').toLowerCase();}
function codeHit(code,team){
  const c=String(code||'').toLowerCase().replace(/[^a-z]/g,''),t=String(team||'').toLowerCase().replace(/[^a-z]/g,'');
  return c.length>=2&&(teamTokens(team).has(c)||initials(team)===c||(c.length>=4&&t.startsWith(c)))?1:0;
}
const GENERIC_WORDS=new Set(['university','college','of','the','at','vs','state','st','saint','s','institute','inst']),MIN_ROSTER=5;
// Distinctive words of a team name: "St. Joseph's (LI)" -> josephs, li.
// A string whose UTF-8 bytes a feed sent as Latin-1 or Windows-1252 characters, decoded correctly (repair() in
// player_names.py). Sidearm sent "Santiago Ded\u00c3\u00b3s" for "Santiago Ded\u00f3s" on 2026-12-14. A correct "Jos\u00e9" stays as it is.
const CP1252={0x20ac:0x80,0x201a:0x82,0x192:0x83,0x201e:0x84,0x2026:0x85,0x2020:0x86,0x2021:0x87,0x2c6:0x88,0x2030:0x89,0x160:0x8a,0x2039:0x8b,0x152:0x8c,0x17d:0x8e,0x2018:0x91,0x2019:0x92,0x201c:0x93,0x201d:0x94,0x2022:0x95,0x2013:0x96,0x2014:0x97,0x2dc:0x98,0x2122:0x99,0x161:0x9a,0x203a:0x9b,0x153:0x9c,0x17e:0x9e,0x178:0x9f};
function repair(s){
  if(typeof s!=='string'||!/[\u00c2-\u00f4]/.test(s))return s;
  const b=[];for(const ch of s){const c=ch.codePointAt(0);if(c<256)b.push(c);else if(CP1252[c]!==undefined)b.push(CP1252[c]);else return s;}
  try{return new TextDecoder('utf-8',{fatal:true}).decode(new Uint8Array(b));}catch(e){return s;}
}
// A feed's JSON with repair() applied to every string.
async function feedJson(r){return JSON.parse(await r.text(),(k,v)=>repair(v));}
// Lowercase with accents removed, so the roster's "Pe\u00f1a" and a box score's "Pena" agree (norm() in player_names.py).
function unaccent(n){return repair(String(n||'')).normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase();}
function nameWords(n){return new Set((unaccent(n).replace(/['\u2019]/g,'').match(/[a-z]+/g)||[]).filter(w=>!GENERIC_WORDS.has(w)));}
// The last word of a line's last name. A feed can have the whole name in `last` ("Layla Verbit"), or a name of two words.
function lineLast(l){const a=String(l.abbr||'').trim(),last=String(l.last||'').trim()||(a.includes(',')?a.split(',')[0]:a);return unaccent(last.trim().split(/\s+/).pop()).replace(/[^a-z]/g,'');}
function rosterOf(g,t){const r=g[t+'_roster']||[];return r.length>=MIN_ROSTER?r:null;}
function rosterHits(lines,roster){const last=new Set((roster||[]).map(n=>unaccent(String(n).trim().split(/\s+/).pop()).replace(/[^a-z]/g,'')));return (lines||[]).filter(l=>last.has(lineLast(l))).length;}
function namesTeam(side,g,t){
  const w=nameWords(side.name);
  return (g[t+'_names']||[g[t]]).some(n=>{const v=nameWords(n);return codeHit(side.id,n)||(w.size&&v.size&&([...w].every(x=>v.has(x))||[...v].every(x=>w.has(x))));});
}
// A host's crew can run one feed for every game of its tournament (St. Joseph's Brooklyn, 2026-11-06). So a feed
// counts only when it shows this game. The players decide it. A listed side is our team when it has two or more last
// names of our roster, and they are more than 40% of its players. If the feed also names both teams, 30% is enough. One
// name from each team was enough before, and Millikin vs Augsburg then counted as Methodist at Averett (2026-11-13).
// In 3,877 box scores of 2026-27, the right side matched 50% or more, except in two that listed players under wrong
// names (36% and 38%). Another game matched 38% at most. Without players, one feed side must match one of our teams by
// name or code.
const OUR_SHARE=0.4,OUR_SHARE_NAMED=0.3;
function feedIsGame(g,s){
  const L=s.lines||{},S=s.sides||{},known=['home','away'].filter(t=>rosterOf(g,t));
  if(known.length&&(L.H||[]).length+(L.V||[]).length>=MIN_ROSTER){
    // Each team is on one side of the feed, and the crew can have them the other way around. A team whose side lists nobody
    // yet says nothing. A team with no player on its side is not playing: Principia's tournament feed showed Aurora vs
    // Westminster, and Aurora's players alone must not make it Aurora at Principia.
    return [['H','V'],['V','H']].some(([h,v])=>{
      const named=!!S[h]&&!!S[v]&&namesTeam(S[h],g,'home')&&namesTeam(S[v],g,'away');
      const seen=known.map(t=>{const lines=L[t==='home'?h:v]||[];return {n:lines.length,hits:rosterHits(lines,rosterOf(g,t))};}).filter(x=>x.n);
      return seen.length>0&&seen.every(x=>x.hits>=Math.min(2,x.n)&&x.hits>(named?OUR_SHARE_NAMED:OUR_SHARE)*x.n);
    });
  }
  if(!Object.values(S).some(x=>x&&(x.name||x.id)))return true;
  return ['H','V'].some(k=>S[k]&&['home','away'].some(t=>namesTeam(S[k],g,t)));
}
// The host's feed moved on to another game only when a feed side names a team that is not ours. A feed that names
// our two teams but lists strangers in the box score is a bad read. The card then keeps its last score and waits.
// York (PA)'s feed alternated between Mary Washington at York and a 97-51 game with other players (2026-11-13).
function otherGame(g,s){
  const S=s.sides||{};
  return ['H','V'].filter(k=>S[k]&&(S[k].name||S[k].id)).some(k=>!['home','away'].some(t=>namesTeam(S[k],g,t)));
}
function sideFit(side,g,t,lines){
  const roster=rosterOf(g,t),names=g[t+'_names']||[g[t]];
  const players=roster?rosterHits(lines,roster):(lines||[]).filter(l=>matchNewcomer(l,g['newcomers_'+t]||[])).length;
  return 4*players+2*(names.some(n=>codeHit(side.id,n))?1:0)+(names.some(n=>overlap(side.name,n)>0)?1:0);
}
function orientFit(g,s,swap){
  const L=s.lines||{},S=s.sides||{},h=swap?'away':'home',a=swap?'home':'away';
  return sideFit(S.H||{},g,h,L.H)+sideFit(S.V||{},g,a,L.V);
}
function mdy(day){const [y,m,d]=day.split('-').map(Number);return m+'/'+d+'/'+y;}
// A stat crew can type the wrong year (Christopher Newport's feed said 12/19/1926 on 2026-12-19). The feed's date
// then counts when the month and day match and both of its teams are the game's two teams.
function feedDateOk(feedDate,day,bothTeams){const want=mdy(day);if(feedDate===want)return true;
  const md=x=>String(x||'').replace(/\/\d+$/,'');return !!bothTeams&&md(feedDate)===md(want);}
// Seconds in a period: quarters of 10 minutes, halves of 20 minutes, and the three 20-minute periods of ice hockey.
function partSeconds(regulation){return regulation===4?600:1200;}
function progressOf(period,clockSec,regulation){
  const len=partSeconds(regulation),total=regulation*len;
  if(period<=regulation)return((period-1)*len+(len-clockSec))/total;
  return 1;                                        // overtime: the regulation clock has run out
}
function clockToSec(t){const m=/^(\d+):(\d+)/.exec(t||'');return m?(+m[1])*60+(+m[2]):0;}
function periodName(period,regulation){
  if(period>regulation)return 'OT'+(period-regulation>1?period-regulation:'');
  return regulation===2?['','1st half','2nd half'][period]:regulation===3?['','1st period','2nd period','3rd period'][period]:'Q'+period;
}
function statusText(period,clockSec,regulation){
  if(clockSec===0&&period===regulation/2)return 'Halftime';
  if(clockSec===0&&period<regulation)return 'End '+periodName(period,regulation);
  return Math.floor(clockSec/60)+':'+String(clockSec%60).padStart(2,'0')+' '+periodName(period,regulation);
}
function num(v){const n=parseFloat(v);return isNaN(n)?0:n;}
function ma(v){const m=/(\d+)\s*-\s*(\d+)/.exec(v||'');return m?[+m[1],+m[2]]:[0,0];}
function sidearmLines(full){
  const out={};
  [['H','HomeTeam'],['V','VisitingTeam']].forEach(([side,key])=>{
    const t=(full.Stats||{})[key]||{},people={};(t.Players||[]).forEach(p=>{people[p.PersonId||('#'+p.UniformNumber)]=p;});
    const groups=t.PlayerGroups||{},listed=groups.Players?groups.Players.Values||[]:['Skaters','Goalies'].flatMap(k=>(groups[k]||{}).Values||[]);
    out[side]=listed.map(v=>{const p=people[v.PersonId]||people['#'+v.Uni]||{};const fg=ma(v.Fgam),fg3=ma(v.Tpam),ft=ma(v.Ftma);
      return {first:p.FirstName||'',last:p.LastName||'',abbr:v.Name||'',min:num(v.Minutes),pts:num(v.Points),fgm:fg[0],fga:fg[1],fg3m:fg3[0],fg3a:fg3[1],ftm:ft[0],fta:ft[1],
        oreb:num(v.OffensiveRebounds),dreb:num(v.DefensiveRebounds),reb:num(v.TotalRebounds),ast:num(v.Assists),to:num(v.Turnovers),stl:num(v.Steals),blk:num(v.Blocks),pf:num(v.PersonalFouls)};});
  });
  return out;
}
// Ice hockey in a Sidearm feed: {period, clock, plays, sudden, shootout, ot}, with the seconds left in the period, as in the other
// sports. Each play has the seconds since the period began. The game clock has the seconds left, except in a feed that Sidearm
// makes from Presto. The goal that ends an overtime can have the clock -1. It then gets the game clock. An overtime has 5 minutes,
// and a shootout follows it. In the playoffs, each one has 20 minutes, with no shootout. The feed does not name the length, so a
// play or a clock above 5 minutes shows it. Sidearm gives a shootout the period 5. A feed from Presto can stay in period 4, and
// lists the attempts. A shootout changes no score.
function hockeyState(j){
  const G=j.Game,all=(j.Plays||[]).filter(p=>p),period=num(G.Period),presto=G.Source==='presto';
  const ot=period===4&&num(G.ClockSeconds)>300||all.some(p=>num(p.Period)===4&&p.Type!=='Period'&&num(p.ClockSeconds)>300)?1200:300;
  const len=p=>p>3?ot:1200,left=(p,up)=>Math.max(0,len(p)-up);
  const shootout=all.some(p=>p.Type==='Shootout')||period>4&&ot===300&&!all.some(p=>num(p.Period)>4&&!['Period',''].includes(p.Type||''));
  const clock=shootout?0:presto?left(period,num(G.ClockSeconds)):num(G.ClockSeconds);
  const plays=all.filter(p=>p.Score).map(p=>{const at=num(p.Period),up=num(p.ClockSeconds);
    return [at,up>=0?left(at,up):at===period?clock:0,num(p.Score.HomeTeam),num(p.Score.VisitingTeam)];});
  return {period:shootout?4:period,clock,plays,shootout,ot,sudden:period>3&&num(G.HomeTeam.Score)!==num(G.VisitingTeam.Score)};
}
// A Sidearm full feed's team Totals, keyed 'H' and 'V', in the shape of teamTotals().
function sidearmTotals(full){
  const out={};
  [['H','HomeTeam'],['V','VisitingTeam']].forEach(([side,key])=>{
    const v=((((full.Stats||{})[key]||{}).Totals)||{}).Values;if(!v)return;
    const fg=ma(v.Fgam),fg3=ma(v.Tpam),ft=ma(v.Ftma);
    out[side]={fgm:fg[0],fga:fg[1],fg3m:fg3[0],fg3a:fg3[1],ftm:ft[0],fta:ft[1],orb:num(v.OffensiveRebounds),drb:num(v.DefensiveRebounds),
      to:num(v.Turnovers),stl:num(v.Steals),pts:num(v.Points)};
  });
  return out.H&&out.V?out:null;
}
function prestoLines(x){
  const out={};
  x.querySelectorAll('team').forEach(t=>{out[t.getAttribute('vh')]=[...t.querySelectorAll('player')].filter(p=>p.getAttribute('code')!=='TM'&&p.querySelector('stats')).map(p=>{
    const a=p.querySelector('stats'),g=k=>num(a.getAttribute(k)),name=p.getAttribute('name')||p.getAttribute('checkname')||'';
    const [last,first]=name.includes(',')?name.split(',').map(s=>s.trim()):[name.split(' ').slice(-1)[0],name.split(' ').slice(0,-1).join(' ')];
    return {first,last,abbr:name,min:g('min'),pts:g('tp'),fgm:g('fgm'),fga:g('fga'),fg3m:g('fgm3'),fg3a:g('fga3'),ftm:g('ftm'),fta:g('fta'),oreb:g('oreb'),dreb:g('dreb'),reb:g('treb'),ast:g('ast'),to:g('to'),stl:g('stl'),blk:g('blk'),pf:g('pf')};
  });});
  return out;
}
// ESPN's light feed (one scoreboard event) and its summary (header plus player box scores) share these fields.
// The event id names one game, so no date check is needed.
function espnState(j){
  const c=(j.header||j).competitions[0],st=c.status||j.status||{},type=st.type||{};
  if(type.state==='pre'||/POSTPONED|CANCELED/.test(type.name||'')||(type.state==='post'&&!type.completed))return null;
  // The summary has only displayClock. The light feed has clock in seconds.
  const side=h=>c.competitors.find(x=>x.homeAway===h)||{},regulation=4,period=num(st.period),
    clock=typeof st.clock==='number'?Math.round(st.clock):clockToSec(st.displayClock||'0:00');
  const complete=!!type.completed;
  const tm=h=>({name:(side(h).team||{}).location,id:(side(h).team||{}).abbreviation});
  return {home:num(side('home').score),away:num(side('away').score),sides:{H:tm('home'),V:tm('away')},complete,period,regulation,clock,
    progress:complete?1:progressOf(period,clock,regulation),status:statusText(period,clock,regulation),lines:j.boxscore?espnLines(j):null};
}
function espnLines(j){
  const side={},out={};
  j.header.competitions[0].competitors.forEach(c=>{side[c.team.id]=c.homeAway==='home'?'H':'V';});
  ((j.boxscore||{}).players||[]).forEach(t=>{
    const b=(t.statistics||[])[0]||{},names=b.names||b.labels||[];
    out[side[t.team.id]||'V']=(b.athletes||[]).filter(a=>(a.stats||[]).length).map(a=>{
      const v={};names.forEach((n,i)=>{v[n]=a.stats[i];});const fg=ma(v.FG),fg3=ma(v['3PT']),ft=ma(v.FT),full=a.athlete.displayName||'',sp=full.indexOf(' ');
      return {first:sp>0?full.slice(0,sp):full,last:sp>0?full.slice(sp+1):'',abbr:a.athlete.shortName||full,min:num(v.MIN),pts:num(v.PTS),fgm:fg[0],fga:fg[1],fg3m:fg3[0],fg3a:fg3[1],ftm:ft[0],fta:ft[1],
        oreb:num(v.OREB),dreb:num(v.DREB),reb:num(v.REB),ast:num(v.AST),to:num(v.TO),stl:num(v.STL),blk:num(v.BLK),pf:num(v.PF)};});
  });
  return out;
}
// One read of a game's feed. Returns null when the feed shows a different game or did not start yet.
// A game that reads as over from the clock alone (`byClock`) is final when a read shows the same score and the same newest
// play CLOCK_FINAL_MS later. Until then it is live. The clock can read 0:00 while play goes on (Goucher at St. Mary's (MD),
// 2026-12-19), and a crew can correct the last shot before overtime. The newest play can stay above 0:00 after the end.
const CLOCK_FINAL_MS=4*60000,clockEnds={};   // by game id: the first read of that score and play
function clockFinal(g,s,now){
  if(g.st.final)return s;
  if(!s.byClock){delete clockEnds[g.id];return s;}
  if(!canBeFinal(g))return null;   // too early for an end: the feed still shows the host's last game
  const end=clockEnds[g.id],same=end&&end.home===s.home&&end.away===s.away&&end.period===s.period&&end.newest===s.newest;
  if(same&&now-end.at>=CLOCK_FINAL_MS)return s;
  if(!same)clockEnds[g.id]={home:s.home,away:s.away,period:s.period,newest:s.newest,at:now};
  s.complete=false;return s;
}
async function readFeed(g,full){
  const f=g.feed;tokens.push(Date.now());
  const url=f.type==='espn'?(full?f.full:f.url):f.type==='sidearm'&&full?f.url+'?detail=full':f.url;
  const r=await fetch(url,{cache:'no-store'});if(!r.ok)return null;
  let s;
  if(f.type==='espn'){
    s=espnState(await feedJson(r));if(!s)return null;
  }else if(f.type==='sidearm'){
    const j=await feedJson(r),G=j.Game;
    if(!G)return null;
    // Stat crews sometimes leave the feed's date unset or stale (1/1/0001). Then the feed counts when one of its teams
    // is ours and the game is not over. It also counts when this browser already read it live.
    const ours=overlap(G.HomeTeam.Name,g.home)+overlap(G.HomeTeam.Name,g.away)+overlap(G.VisitingTeam.Name,g.home)+overlap(G.VisitingTeam.Name,g.away)>0;
    // A host's feed already configured for its next game today (Susquehanna's doubleheader, 2026-11-07) says ours is over.
    const both=(overlap(G.HomeTeam.Name,g.home)>0&&overlap(G.VisitingTeam.Name,g.away)>0)||(overlap(G.HomeTeam.Name,g.away)>0&&overlap(G.VisitingTeam.Name,g.home)>0);
    const dated=feedDateOk(G.Date,g.date,both);
    if(dated&&!ours)g.st.other=true;
    if(!G.HasStarted)return null;
    if(!dated&&!(ours&&(!G.IsComplete||g.st.live)))return null;
    const ice=G.Type==='IceHockeyGame'?hockeyState(j):null,regulation=ice?3:num((G.Rules||{}).PeriodMinutes)>=20?2:4,period=ice?ice.period:num(G.Period),clock=ice?ice.clock:num(G.ClockSeconds);
    // A feed with another date can still have the host's last game, which nobody closed. The game clock never runs faster
    // than time. So a whole game is not possible at tipoff. A game can start EARLY_TIP_MS early.
    if(!dated&&tipMs(g)&&progressOf(period,clock,regulation)*regulation*partSeconds(regulation)*1000>Date.now()-tipMs(g)+EARLY_TIP_MS)return null;
    // Some crews never set IsComplete (Butler, 2026-10-28). The clock at 0:00 in the last period with a leader can then be the
    // end. clockFinal() decides it. LastPlays lists the newest play first. A play of an earlier period: this one did not start.
    const newest=(G.LastPlays||[])[0]||{},byClock=!G.IsComplete&&period>=regulation&&((ice?clock===0:G.ClockSeconds===0)||!!ice&&ice.sudden)&&(newest.Period==null||num(newest.Period)===num(G.Period))&&num(G.HomeTeam.Score)!==num(G.VisitingTeam.Score);
    const complete=!!G.IsComplete||byClock;
    s={home:num(G.HomeTeam.Score),away:num(G.VisitingTeam.Score),sides:{H:{name:G.HomeTeam.Name,id:G.HomeTeam.Id},V:{name:G.VisitingTeam.Name,id:G.VisitingTeam.Id}},complete,byClock,newest:JSON.stringify(newest),period,regulation,clock,
       ot:ice?ice.ot:300,progress:complete?1:progressOf(period,clock,regulation),status:ice&&ice.shootout?'Shootout':statusText(period,clock,regulation),lines:full?sidearmLines(j):null,totals:full?sidearmTotals(j):null};
    // The full feed lists every play. A scoring play gives the score after it: [period, clock seconds, home, away].
    if(full){s.plays=ice?ice.plays:(j.Plays||[]).filter(p=>p&&p.Score).map(p=>[num(p.Period),num(p.ClockSeconds),num(p.Score.HomeTeam),num(p.Score.VisitingTeam)]);}
  }else{
    const x=new DOMParser().parseFromString(repair(await r.text()),'application/xml');
    const venue=x.querySelector('venue'),st=x.querySelector('status'),rules=x.querySelector('rules');
    if(!venue||!st||venue.getAttribute('date')!==mdy(g.date)||!x.querySelector('play'))return null;
    const regulation=+(rules&&rules.getAttribute('prds'))||4,period=num(st.getAttribute('period')),clock=clockToSec(st.getAttribute('clock'));
    const sc={},sides={H:{name:venue.getAttribute('homename')},V:{name:venue.getAttribute('visname')}};
    x.querySelectorAll('team').forEach(t=>{const ls=t.querySelector('linescore'),vh=t.getAttribute('vh');sc[vh]=num(ls&&ls.getAttribute('score'));
      if(sides[vh])sides[vh]={name:t.getAttribute('name')||sides[vh].name,id:t.getAttribute('id')};});
    const complete=st.getAttribute('complete')==='Y';
    s={home:sc.H||0,away:sc.V||0,sides,complete,period,regulation,clock,
       progress:complete?1:progressOf(period,clock,regulation),status:statusText(period,clock,regulation),lines:prestoLines(x)};
  }
  if(f.type!=='espn'&&!feedIsGame(g,s)){if(otherGame(g,s))g.st.other=true;return null;}
  // The stat crew's home side can differ from the schedule's, and so can its labels. Flip the sides when the evidence says so.
  if(orientFit(g,s,true)>orientFit(g,s,false)){[s.home,s.away]=[s.away,s.home];if(s.lines)s.lines={H:s.lines.V||[],V:s.lines.H||[]};if(s.totals)s.totals={H:s.totals.V,V:s.totals.H};
    if(s.plays)s.plays=s.plays.map(([p,c,h,a])=>[p,c,a,h]);}
  return clockFinal(g,s,Date.now());
}

// ---------- newcomers
function gameScore(l){return l.pts+0.4*l.fgm-0.7*l.fga-0.4*(l.fta-l.ftm)+0.7*l.oreb+0.3*l.dreb+l.stl+0.7*l.ast+0.7*l.blk-0.4*l.pf-l.to;}
// True for a newcomer who saw the floor. Some crews leave minutes blank, so any counting stat also counts.
function played(l){return (+l.min||0)>0||['pts','reb','ast','stl','blk','fga','fta','to','pf'].some(k=>(+l[k]||0)>0);}
const TOP_N=15;
const boxLine=l=>({min:l.min,pts:l.pts,reb:l.reb,ast:l.ast,stl:l.stl,blk:l.blk,fgm:l.fgm,fga:l.fga});
// Feeds name players "First Last", "LAST,FIRST", or "Last, First". Show "First Last" and soften all-caps words.
function lineName(l){
  const n=l.first&&l.last?l.first+' '+l.last:String(l.abbr||'').replace(/^\s*(.+?),\s*(.+)$/,'$2 $1');
  return n.trim().split(/\s+/).map(w=>w.length>1&&w===w.toUpperCase()?w.charAt(0)+w.slice(1).toLowerCase():w).join(' ');
}
// The best TOP_N lines of each team in one game. The rank filter can hide one team, so each team keeps its own.
function topLines(g,s,when){
  const out=[];
  [['H',g.home,g.home_classes],['V',g.away,g.away_classes]].forEach(([side,team,classes])=>{
    const mine=((s.lines||{})[side]||[]).filter(played).map(l=>{const who=matchNewcomer(l,classes||[]);
      return {team,name:who?who.name:lineName(l),reason:'',gmsc:Math.round(gameScore(l)*10)/10,when,line:boxLine(l),class:(who&&who.class)||''};});
    out.push(...mine.sort((a,b)=>b.gmsc-a.gmsc).slice(0,TOP_N));
  });
  return out.sort((a,b)=>b.gmsc-a.gmsc);
}
// A line's team rank, for the rank filter. A team with no rank (Division I or II) is outside every cut.
function lineRank(x){return (x.team===x.game.home?x.game.home_rank:x.team===x.game.away?x.game.away_rank:null)||Infinity;}
const norm=n=>unaccent(n).replace(/[^a-z]/g,'');
const words=n=>String(n||'').split(/\s+/).map(norm).filter(Boolean);
// A box line's name words when the feed gives a first name. For an initial ("F. Last") it returns [], and the
// line goes by initial and last name.
function lineWords(l){
  if(l.first&&l.last)return words(l.first+' '+l.last);
  const a=String(l.abbr||'');
  if(a.includes(',')){const i=a.indexOf(','),found=words(a.slice(i+1)).concat(words(a.slice(0,i)));return found.length&&found[0].length>1?found:[];}
  const found=words(a);return found.length&&found[0].length>1?found:[];
}
// The roster player a box line belongs to (player_names.py has the same steps): the roster name is canonical.
function matchNewcomer(l,roster){
  const w=lineWords(l);
  if(w.length){
    const full=w.join('');let hit=roster.find(p=>norm(p.name)===full);if(hit)return hit;
    const key=w.slice().sort().join(' ');let hits=roster.filter(p=>words(p.name).sort().join(' ')===key);if(hits.length===1)return hits[0];
    if(w.length>=2){const mine=new Set(w);hits=roster.filter(p=>{const t=words(p.name);return t.length>=2&&(t.every(x=>mine.has(x))||w.every(x=>t.includes(x)));});if(hits.length===1)return hits[0];}
  }
  let m=/^\s*([A-Za-z])[a-z]*\.?\s+(.+)$/.exec(l.abbr),initial,last;
  if(l.abbr.includes(',')){const k=/^\s*(.+?),\s*([A-Za-z])/.exec(l.abbr);if(!k)return null;last=k[1];initial=k[2];}
  else if(m){initial=m[1];last=m[2];}else return null;
  const hits=roster.filter(p=>norm(p.name.split(' ').slice(-1)[0])===norm(last)&&norm(p.name)[0]===initial.toLowerCase());
  return hits.length===1?hits[0]:null;
}
// The class year of the roster player a box line belongs to, or '' when no one fits.
function classOf(l,roster){const who=matchNewcomer(l,roster||[]);return (who&&who.class)||'';}
// The newcomer a line belongs to. The match runs against the whole roster first, so a teammate who is not a
// newcomer still counts as a candidate. Jaydn Pingree's 34 points went to her sister Jazmine, the only newcomer named
// Pingree (2026-11-14).
function newcomerOf(l,newcomers,roster){
  if(roster&&roster.length){const who=matchNewcomer(l,roster);if(who)return newcomers.find(n=>norm(n.name)===norm(who.name))||null;}
  return matchNewcomer(l,newcomers);
}
function newcomerLines(g,s,when){
  const out=[];
  [['H',g.home,g.newcomers_home,g.home_classes],['V',g.away,g.newcomers_away,g.away_classes]].forEach(([side,team,roster,classes])=>{
    ((s.lines||{})[side]||[]).forEach(l=>{const who=newcomerOf(l,roster||[],classes||[]);if(who&&played(l))out.push({team,name:who.name,reason:who.reason,gmsc:Math.round(gameScore(l)*10)/10,when,
      line:boxLine(l),class:who.class||classOf(l,classes)});});
  });
  return out;
}

// ---------- state
function initState(g){
  const st={wp:g.pregame_wp,progress:0,live:false,final:false,score:null,status:null,finalRead:!!g.box_read,nc:(g.newcomer_games||[]).map(x=>Object.assign({when:'final'},x)),
    top:(g.top_lines||[]).map(x=>Object.assign({when:'final'},x)),sat:(g.sat||[]).map(x=>Object.assign({when:'final'},x)),hope:null};
  // A final this browser read from the feed counts until the slate has one. The feed moves on to the host's next
  // game. After a reload, a finished game must not go back under Not started.
  const possible=canBeFinal(g),slateFinal=possible?g.final:null,seenFinal=slateFinal||!possible?null:remembered()[g.id];
  if(seenFinal)st.status=seenFinal.status;
  const fin=slateFinal||(seenFinal&&seenFinal.score);
  if(fin){st.final=true;st.score=fin;const lead=fin[0]-fin[1];st.wp=lead>0?1:lead<0?0:0.5;st.progress=1;}
  // Use the score the fetcher read from a box score page during the game. If this browser read a newer score from
  // the feed before a reload, use that one. Without it, a reload forgot a game this browser saw live. Then the host's
  // crew reset the feed for its next game, and the card said "no live stats" (Hardin-Simmons vs CMS at UCSC,
  // 2026-11-08).
  else{const snap=newerSnap(g.snapshot,possible?liveSeen()[g.id]:null);if(snap)snapState(g,st,snap);}
  if(!fin&&st.status==='Halftime')st.halfAt=halfSeen()[g.id]||null;
  st.interest=interest(g,st);
  return st;
}
function newerSnap(a,b){if(!a||!b)return a||b||null;return Date.parse(b.at)>Date.parse(a.at)?b:a;}
// The last live score this browser read from a feed, by game id. Like finals, it stays in localStorage for 4 days.
function liveSeen(){try{return JSON.parse(localStorage.getItem(KEY+'-live'))||{}}catch(e){return {}}}
function rememberLive(id,snap){
  try{
    const cut=new Date(Date.now()-4*86400000).toISOString().slice(0,10),all=liveSeen(),keep={};
    Object.keys(all).forEach(k=>{if(k.slice(0,10)>=cut)keep[k]=all[k];});
    keep[id]=snap;localStorage.setItem(KEY+'-live',JSON.stringify(keep));
  }catch(e){}
}
// When this browser saw each game reach halftime (halfUpdate()). Like live scores, it stays in localStorage for 4 days.
function halfSeen(){try{return JSON.parse(localStorage.getItem(KEY+'-half'))||{}}catch(e){return {}}}
function rememberHalf(id,at){
  try{
    const cut=new Date(Date.now()-4*86400000).toISOString().slice(0,10),all=halfSeen(),keep={};
    Object.keys(all).forEach(k=>{if(k.slice(0,10)>=cut)keep[k]=all[k];});
    keep[id]=at;localStorage.setItem(KEY+'-half',JSON.stringify(keep));
  }catch(e){}
}
// st.q2At is the last read with the clock running in the period before halftime. st.halfAt is the first read at
// halftime. It is set only when q2At is within HALF_SEEN_MS of it. Any read past halftime clears both.
function halfUpdate(st,s,now){
  st.period=s.period;st.clock=s.clock;st.regulation=s.regulation;
  if(s.complete){st.halfAt=null;st.q2At=null;return;}
  if(s.status==='Halftime'){if(!st.halfAt&&st.q2At&&now-st.q2At<=HALF_SEEN_MS)st.halfAt=now;return;}
  st.halfAt=null;st.q2At=s.period===s.regulation/2?now:null;
}
// A snapshot from the Mac's Chrome reads (Presto, StatBroadcast) shows halftime as "00:00 Q2".
function atHalf(st){return st.live?st.status==='Halftime':!!(st.snap&&/^0?0:00\s+(?:Q2|1st half)$|^half/i.test((st.snap.status||'').trim()));}
// When halftime began. This browser's own read comes first. Then the Mac's Chrome read, which is exact when it saw the
// second quarter a few minutes before. Then the first finals pass that read the feed at halftime, up to 5 minutes late.
function halfStart(g,st){
  if(st.halfAt)return {at:st.halfAt,rough:false};
  const s=st.snap;if(!st.live&&s&&s.half_at)return {at:Date.parse(s.half_at),rough:!!s.half_rough};
  if(g.half_at)return {at:Date.parse(g.half_at),rough:true};
  return null;
}
// "6 min in · 9 min left", rounded so the two add up to 15. "about" when the start can be minutes late. After the
// 15 minutes, only the minutes in.
function halfText(g,st,now){
  if(!atHalf(st))return '';const h=halfStart(g,st);if(!h||isNaN(h.at))return '';
  const gone=Math.max(0,Math.floor((now-h.at)/60000)),left=15-gone;
  return (h.rough?'about ':'')+gone+' min in'+(left>0?' \u00b7 '+left+' min left':'');
}
// Finals this browser read from feeds, by game id. Ids start with the date, so entries older than 4 days drop out.
function remembered(){try{return JSON.parse(localStorage.getItem(KEY+'-finals'))||{}}catch(e){return {}}}
function remember(id,score,status){
  try{
    const cut=new Date(Date.now()-4*86400000).toISOString().slice(0,10),all=remembered(),keep={};
    Object.keys(all).forEach(k=>{if(k.slice(0,10)>=cut)keep[k]=all[k];});
    keep[id]={score,status};localStorage.setItem(KEY+'-finals',JSON.stringify(keep));
  }catch(e){}
}
// The regulars with no minutes in one team's box lines (sat_out() in fetch_data.py has the same steps). A side with
// fewer than MIN_ROSTER players on the floor lists no one. A played line that fits no one keeps a regular with its
// last name off the list. The line may be hers under another spelling.
function satOut(team,regulars,lines,roster,when){
  const on=(lines||[]).filter(played);if(on.length<MIN_ROSTER)return [];
  const seen=new Set(),loose=new Set();
  on.forEach(l=>{const who=(roster&&roster.length?matchNewcomer(l,roster):null)||matchNewcomer(l,regulars);if(who)seen.add(norm(who.name));else loose.add(lineLast(l));});
  return regulars.filter(r=>!seen.has(norm(r.name))&&!loose.has(norm(r.name.trim().split(/\s+/).pop()))).map(r=>Object.assign({team,when},r));
}
// Every box read feeds both top 15 lists. A live box joins the sat-out list after halftime, when a regular with no
// minutes is unlikely to be waiting for her first shift.
function readBox(g,s,when){
  addNewcomers(g,newcomerLines(g,s,when));g.st.top=topLines(g,s,when);
  if(when==='live'&&g.st.progress<0.5)return;
  g.st.sat=[['H',g.home,g.regulars_home,g.home_classes],['V',g.away,g.regulars_away,g.away_classes]]
    .flatMap(([side,team,regs,classes])=>satOut(team,regs||[],(s.lines||{})[side],classes,when));
}
// The host's feed moved on to another game today. Our game is over when this browser saw it live (before or since
// a reload), or once its expected end passed. The box score comes later through the slate.
function feedMovedOn(g,st,now){const tip=tipMs(g);return !!st.other&&canBeFinal(g)&&((st.seen&&st.live)||snapLive(st,now)||(!!tip&&now>=tip+GAME_MS));}
async function check(g){
  const st=g.st;let s=null;st.other=false;
  // A check of an unfinished game reads the full box. Both top 15 lists then change with the score.
  try{s=await readFeed(g,!st.final);}catch(e){s=null;}
  const other=st.other;
  // After tipoff, when a feed never showed this game, try the host's other courts at each check until
  // GIVE_UP_MS, and then every RETRY_MS. A crew often starts its feed some minutes after tipoff. These reads use only the
  // rest of the budget of the minute.
  if(!s&&!st.seen&&tipMs(g)&&Date.now()>=tipMs(g)&&!(st.probed&&Date.now()>=tipMs(g)+GIVE_UP_MS&&Date.now()-st.probed<RETRY_MS)){
    st.probed=Date.now();
    for(const p of probeFeeds(g)){
      if(tokens.length>=BUDGET_PER_MIN)break;
      let t=null;try{t=await readFeed(Object.assign({},g,{feed:p.feed}),!st.final);}catch(e){}
      if(t){g.link=p.link;g.feed=p.feed;s=t;break;}
    }
    st.other=other;
  }
  if(s&&s.complete&&!canBeFinal(g))s=null;
  const now=Date.now();
  if(!s&&feedMovedOn(g,st,now)){st.ended=true;st.live=false;st.noStats=false;st.status='Final pending';}
  if(!s&&!st.seen&&!st.ended&&tipMs(g)&&now>=tipMs(g)+GIVE_UP_MS){st.noStats=true;st.nextAt=null;}
  if(s){
    st.noStats=false;st.snap=null;st.ended=false;
    st.seen=true;st.live=!s.complete;st.score=[s.home,s.away];st.progress=s.progress;
    if(!s.complete)rememberLive(g.id,{home:s.home,away:s.away,status:s.status,at:new Date().toISOString()});
    const lead=s.home-s.away;
    st.wp=s.complete?(lead>0?1:lead<0?0:0.5):winProb(g,lead,s.progress);
    st.status=s.complete?'Final'+(s.period>s.regulation?' (OT)':''):s.status;
    halfUpdate(st,s,now);if(st.halfAt)rememberHalf(g.id,st.halfAt);
    if(g.hope&&(s.totals||s.lines))st.hope=gameTotals(s);
    if(s.lines&&!s.complete)readBox(g,s,'live');
    if(s.complete){
      st.final=true;st.live=false;remember(g.id,st.score,st.status);
      if(!st.finalRead){
        let full=s;if(g.feed.type!=='presto'&&!s.lines){try{full=await readFeed(g,true)||s;}catch(e){}}
        st.finalRead=true;readBox(g,full,'final');
        if(g.hope&&(full.totals||full.lines))st.hope=gameTotals(full);
      }
    }
  }
  st.interest=interest(g,st);
  st.checked=now;
  if(!st.nextAt||st.nextAt<=now)st.nextAt=nextCheck(g,st,now);
}
function addNewcomers(g,list){
  const keep=g.st.nc.filter(x=>!list.some(y=>y.name===x.name&&y.team===x.team));
  g.st.nc=keep.concat(list);
}

// ---------- scheduler: the most interesting due games first, within the per-minute budget
function todayET(){return new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York'}).format(new Date());}
function isToday(){const t=todayET();return night===t||night===prevDay(t);}
function prevDay(d){const x=new Date(d+'T12:00:00Z');x.setUTCDate(x.getUTCDate()-1);return x.toISOString().slice(0,10);}
// The fetcher reads box score pages every 20 minutes on game nights. So an open page rereads its slate for finals,
// box score lines, and the scores it cannot read itself.
const SLATE_MS=10*60000;let slateAt=Date.now();
// A Presto or StatBroadcast game gets its score from a read in Scott's Chrome, through the site build. The page checks
// the small live file for it at the interval of the game's interest tier: every minute for a hot game, every 5 for a
// cold one. LIVE_POLL and the two thresholds come from build_site.py.
const LIVE_POLL=LIVE_POLL_JSON,HOT=HOT_INTEREST_N,COLD=COLD_INTEREST_N;let liveAt=Date.now();
function liveTier(I){return I>=HOT?'hot':I<COLD?'cold':'warm';}
function liveWait(now){
  let best=null;
  games.forEach(g=>{
    if(g.off||g.st.final||!(g.link||g.boxscore))return;
    // The Chrome read shows until the feed of a StatBroadcast game has a score.
    if(g.feed&&(g.st.live||!(g.link||'').includes('statbroadcast.com')))return;
    const t=tipMs(g);if(!t||now<t)return;
    const ms=LIVE_POLL[liveTier(g.st.interest||0)];best=best==null?ms:Math.min(best,ms);
  });
  return best;
}
async function refreshLive(){
  liveAt=Date.now();
  let x;try{const r=await fetch('live/'+night+'.json',{cache:'no-store'});if(!r.ok)return;x=await r.json();}catch(e){return;}
  if(x.date!==night)return;
  // A final brings box score lines and newcomer lines that only the slate has.
  if(games.some(g=>!g.st.final&&(x.finals||[]).includes(g.id))){refreshSlate();return;}
  let changed=false;
  games.forEach(g=>{
    const y=(x.games||{})[g.id];if(!y||!y.snapshot||g.st.final)return;
    const snap=newerSnap(g.snapshot,y.snapshot);if(snap===g.snapshot)return;
    g.snapshot=snap;changed=true;
    if(!g.st.live){snapState(g,g.st,snap);g.st.interest=interest(g,g.st);}
  });
  if(changed)render();
}
async function refreshSlate(){
  slateAt=Date.now();
  let fresh;try{const r=await fetch('slates/'+night+'.json',{cache:'no-store'});if(!r.ok)return;fresh=await r.json();}catch(e){return;}
  if(fresh.date!==night)return;
  const byId=new Map(fresh.games.map(x=>[x.id,x]));
  games.forEach(g=>{
    const x=byId.get(g.id);if(!x||g.st.final)return;
    // Keep a feed that showed this game in this browser, even when the slate still names the host's other court.
    // A link can come after the first score, so a game with no link takes it then too.
    ['feed','link','alt_feeds'].forEach(k=>{if(x[k]&&(!g.st.seen||(k==='link'&&!g.link)))g[k]=x[k];});
    ['boxscore','snapshot'].forEach(k=>{if(x[k])g[k]=x[k];});
    // A tipoff the fetcher learned after this page loaded (Capital at Wooster went from TBA to 6 PM on 2026-11-24)
    // replaces "Time TBA" without a reload. The fetcher never clears a known tip, so only a set tip is copied.
    if(x.tip&&x.tip!==g.tip){g.tip=x.tip;g.tbd=false;}
    if(x.off&&!g.off){g.off=x.off;g.st=initState(g);g.st.nextAt=null;}
    if(x.final){
      Object.assign(g,{final:x.final,box_read:x.box_read,top_lines:x.top_lines||[],newcomer_games:x.newcomer_games||[],sat:x.sat||[]});
      const st=initState(g);st.nextAt=null;g.st=st;
    }else if(x.snapshot&&!g.st.live){snapState(g,g.st,x.snapshot);g.st.interest=interest(g,g.st);}
    if(x.feed&&!g.st.nextAt&&!g.st.final&&!g.off&&Date.now()+RETRY_MS<lastLook(g,g.st))g.st.nextAt=Date.now();
  });
  renderNewcomers();render();
}
// A game with no read yet comes first, then by interest. On 2026-12-12 at 2 PM, 60 games were on and the page reads
// BUDGET_PER_MIN feeds a minute. Live games with high interest took the reads again and again, and 2 PM games
// stayed under "Not started" for minutes after tipoff.
function dueOrder(a,b){return (a.st.seen?1:0)-(b.st.seen?1:0)||b.st.interest-a.st.interest;}
async function tick(){
  if(document.hidden||!isToday())return;
  const now=Date.now();
  if(now-slateAt>=SLATE_MS)refreshSlate();
  const lw=liveWait(now);if(lw!=null&&now-liveAt>=lw)refreshLive();
  while(tokens.length&&tokens[0]<now-60000)tokens.shift();
  const due=games.filter(g=>g.feed&&g.st.nextAt&&g.st.nextAt<=now).sort(dueOrder);
  const room=Math.max(0,BUDGET_PER_MIN-tokens.length);
  const batch=due.slice(0,room);
  if(!batch.length){if(games.some(g=>halfText(g,g.st,now)))render();else renderNext();return;}
  await Promise.all(batch.map(check));
  render();
}

// ---------- render
// Rank tiers: the top 6% of the teams are filled. The rest of the top 25% are outlined. Other ranks are plain.
// Shape and color both show the tier. rank_limit() is the same rule in Python.
function rankLimit(percent){return Math.floor((TEAMS*percent+250)/500)*5;}
function rank(r){return r?'<span class="rk'+(r<=rankLimit(6)?' top':r<=rankLimit(25)?' mid':'')+'">#'+r+'</span>':'';}
// A Division I or II opponent gets its division badge where a D3 team shows its season rank.
function sideTag(g,side){return g.division&&g[side]!==g.d3?'<span class="dv">D'+g.division+'</span>':rank(g[side+'_rank']);}
// The projected field from the published simulations (field_tags() in fetch_data.py): AQ, the at-large place, or Bubble.
function fieldTag(g,side){const t=((BOOT.field||{}).tags||{})[g[side]];if(!t||(g.division&&g[side]!==g.d3))return '';
  return '<span class="dv'+(t==='Bubble'?' bub':'')+'">'+esc(t)+'</span>';}
// A team that is unbeaten or winless against Division III teams before the game's date (stamp_records() in fetch_data.py).
function wlTag(g,side){const r=g[side+'_wl'];if(!r||(g.division&&g[side]!==g.d3))return '';
  const rec=r[0]+'-'+r[1];
  return r[1]===0&&r[0]>0?'<span class="wl up" title="Undefeated">'+rec+'</span>':r[0]===0&&r[1]>0?'<span class="wl down" title="Winless">'+rec+'</span>':'';}
// The waves after a team's name: its result changes the NPI of every team on its conference schedule (ripple in fetch_data.py).
function rippleTag(g,side){return (g.ripple||[]).includes(g[side])?'<span class="rp" role="img" aria-label="Ripple team" title="Ripple team">'+icon('ripple')+'</span>':'';}
// tools/make_logos.py writes the files. Its slug() must match this one.
function logoSlug(n){return String(n||'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');}
function logo(n){const f=logoSlug(n);return LOGOS.has(f)?'<img class="lg" src="logos/'+f+'.webp" alt="" width="20" height="20" loading="lazy" decoding="async">':'<span class="lg none" aria-hidden="true">'+esc(String(n||'?')[0])+'</span>';}
function fmtTime(iso){return '<time datetime="'+esc(iso)+'" data-fmt="short"></time>';}
// The newcomer source says "Freshman". Prose uses "First-year". reason_text() in build_site.py matches.
function reasonText(r){return r==='Freshman'?'First-year':r;}
function ago(ms){const m=Math.max(0,Math.round((Date.now()-ms)/60000));return m<1?'just now':m<60?m+'m ago':Math.floor(m/60)+'h '+(m%60)+'m ago';}
function inMin(ms){const m=Math.max(0,Math.round((ms-Date.now())/60000));return m<1?'now':m<60?'in '+m+'m':'in '+Math.floor(m/60)+'h '+(m%60)+'m';}
function winCell(g,st){
  if(st.final||g.division)return '-';
  const home=st.wp>=0.5,p=home?st.wp:1-st.wp,team=home?g.home:g.away;
  // p is at least 0.5 here. A chance that rounds to 100 shows as >99% because the game is not over.
  return esc(team)+' '+(p>=0.995?'>99':Math.round(p*100))+'%';
}
// The taller team and the gap, from the slate's height_gap (height_gap() in fetch_data.py decides it).
function heightGap(g){return g.height_gap||null;}
// An upset: a pregame underdog (42% or less) whose chance is now more than 20 points above its pregame chance.
function isUpset(g,st){
  const dogWp=g.pregame_wp<0.5?st.wp-g.pregame_wp:(1-st.wp)-(1-g.pregame_wp);
  return modeled(g)&&dogChance(g)<=UPSET_MAX_DOG&&(st.live||st.final)&&dogWp>0.2;
}
// A close game for the Close chip: live, in the second half or later, and the trailing team has a 30% chance or
// better. Earlier in the game a 30% chance says little about the finish.
const CLOSE_WP=0.3,CLOSE_FROM=0.5;
function isClose(g,st){return (st.live||snapLive(st))&&!st.final&&(st.progress||0)>=CLOSE_FROM&&Math.min(st.wp,1-st.wp)>=CLOSE_WP;}
function tags(g,st){
  // Each tag: [class, symbol, words]. A tag states a fact the card's numbers do not show (2026-12-19). A ripple team has the waves after its own name (rippleTag). The win
  // percentage already shows a close game and a decided one, so neither has a tag. The Close chip finds close games.
  const out=g.label?[['quiet','',g.label.toLowerCase()]]:[];
  if(isUpset(g,st))out.push(['upset','upset',st.final?'upset':'upset alert']);
  const hg=heightGap(g);if(hg)out.push(['height','height',hg.team+' +'+hg.inches.toFixed(1)+' in']);
  return out.map(t=>'<span class="tag '+t[0]+'">'+(t[1]?icon(t[1]):'')+esc(t[2])+'</span>').join('');
}
// A score the fetcher read from a Presto box score page counts as live while it is fresh (SNAP_LIVE_MS). Before
// this rule, those games showed under Not started with a score on the card (Bryn Mawr at SUNY Delhi, 2026-11-08).
const SNAP_LIVE_MS=2*3600000;
function snapLive(st,now){return !!st.snap&&!st.final&&!st.ended&&(now||Date.now())-Date.parse(st.snap.at)<SNAP_LIVE_MS;}
// Take a snapshot into the state: the score, and the win probability from the clock when the status reads like "04:55 Q4".
function snapState(g,st,snap){
  st.snap=snap;st.score=[snap.home,snap.away];
  // A sport with halves has "15:46 2nd half" (tools/read_other_sport.py).
  const m=/^(\d+:\d+)\s+(?:Q(\d+)|OT(\d*)|([12])(?:st|nd) half|([123])(?:st|nd|rd) period)$/.exec(snap.status||'');
  if(m){st.progress=m[5]?progressOf(+m[5],clockToSec(m[1]),3):m[4]?progressOf(+m[4],clockToSec(m[1]),2):progressOf(m[2]?+m[2]:4+(+m[3]||1),clockToSec(m[1]),4);if(modeled(g))st.wp=winProb(g,snap.home-snap.away,st.progress);}
}
function groupOf(st){return st.live||snapLive(st)?0:(st.final||st.ended)?2:1;}
function line(g,side,i){
  const st=g.st,other=st.score?st.score[1-i]:0,mine=st.score?st.score[i]:0,won=st.final&&st.score&&mine>other,ahead=st.score&&mine>other;
  const at=side==='home'?(g.neutral?'vs':'at'):'';
  return '<div class="ln"><span class="at">'+at+'</span>'+logo(g[side])+sideTag(g,side)+'<span class="nm"><span class="team'+(won?' win':'')+'">'+esc(g[side])+'</span>'+rippleTag(g,side)+fieldTag(g,side)+wlTag(g,side)+'</span>'+
    (st.score?'<span class="pts'+(won?' win':ahead?' ahead':'')+'">'+mine+'</span>':'')+'</div>';
}
function card(g){
  const st=g.st,I=Math.round(st.interest),starred=stars.has(g.id);
  let state;
  if(g.off)state=esc(g.off);
  else if(st.final)state=esc(st.status||'Final');
  else if(st.ended)state='Final pending';
  else if(st.live){const half=halfText(g,st,Date.now());state=icon('live')+esc(st.status)+(half?' \u00b7 '+half:'');}
  else if(st.snap&&atHalf(st)){const half=halfText(g,st,Date.now());state=(snapLive(st)?icon('live'):'')+'Halftime \u00b7 '+(half||ago(Date.parse(st.snap.at)));}
  else if(st.snap)state=(snapLive(st)?icon('live'):'')+esc(st.snap.status)+' \u00b7 '+ago(Date.parse(st.snap.at));
  else state=g.tip?fmtTime(g.tip):'Time TBA';
  const teams=line(g,'away',1)+line(g,'home',0);
  const wc=winCell(g,st),side=['<span class="state">'+state+'</span>'],meta=[];
  if(wc!=='-'){const m=/^(.*) (\S+%)$/.exec(wc);side.push('<span class="wc" title="'+wc+'"><span class="who">'+m[1]+'</span><span class="pct">'+m[2]+'</span></span>');};
  // The meta line puts the controls first, so Watch and Win probability stay in one place as tags come and go.
  // Then the tags that depend on the game's state (2026-12-19).
  if(g.video&&!st.final)meta.push('<a class="watch" href="'+esc(g.video)+'" target="_blank" rel="noopener">'+icon('watch')+'Watch</a>');
  if(wpChartable(g))meta.push('<button type="button" class="wpbtn">'+icon('chart')+'Win probability</button>');
  const w=tags(g,st);if(w)meta.push(w);
  const label=statsLabel(g,st);if(label)meta.push('<span class="tag quiet">'+esc(label)+'</span>');
  const root=st.final?null:rootFor(focusTeam,g,BOOT.results||[],BOOT.quality||{});
  if(root)meta.push('<span class="root">'+esc(root)+'</span>');
  return '<article class="gc '+(st.live||snapLive(st)?'live':st.final?'final':'pre')+'" data-id="'+esc(g.id)+'">'+
    '<div class="ix" title="Interest score" aria-label="Interest score '+I+'"><span class="int">'+I+'</span><span class="bar"><i style="width:'+I+'%"></i></span></div>'+
    (g.link?'<a class="teams" href="'+esc(g.link)+'" target="_blank" rel="noopener">'+teams+'</a>':'<div class="teams">'+teams+'</div>')+
    '<div class="side">'+side.join('')+'</div><button type="button" class="star" aria-pressed="'+starred+'" aria-label="'+(starred?'Remove this game from My Watchlist':'Add this game to My Watchlist')+'" title="'+(starred?'Remove from My Watchlist':'Add to My Watchlist')+'">'+(starred?'\u2605':'\u2606')+'</button>'+
    '<div class="meta">'+meta.join('')+'</div></article>';
}
// The winner's pregame chance: the lower, the larger the upset. A game the model has no line for sorts last.
function winnerChance(g,st){if(!modeled(g)||!st.score||st.score[0]===st.score[1])return Infinity;return st.score[0]>st.score[1]?g.pregame_wp:1-g.pregame_wp;}
const SORTS={
  interest:(a,b)=>b.st.interest-a.st.interest,
  upset:(a,b)=>winnerChance(a,a.st)-winnerChance(b,b.st),
  tipoff:(a,b)=>(tipMs(a)||Infinity)-(tipMs(b)||Infinity),
  progress:(a,b)=>(b.st.progress||0)-(a.st.progress||0)||(tipMs(a)||Infinity)-(tipMs(b)||Infinity),
};
const plain=t=>String(t||'').toLowerCase().replace(/[^a-z0-9]/g,'');
// The teams a team filter keeps, from the season's finals ([winner, loser]) and the conference map. Null shows every game.
function relSet(team,rel,results,conf){
  if(!team||!rel)return null;
  if(rel==='conf'){const c=conf[team];return new Set(c?Object.keys(conf).filter(t=>conf[t]===c):[team]);}
  if(rel==='played'||rel==='beat')return new Set(results.filter(r=>r.includes(team)).map(r=>r[0]===team?r[1]:r[0]));
  const opp=t=>results.filter(r=>r[0]===t||r[1]===t).map(r=>r[0]===t?r[1]:r[0]),out=new Set();
  opp(team).forEach(o=>opp(o).forEach(x=>{if(x!==team)out.add(x);}));
  return out;
}
// rootFor returns the team in a game that the picked team wants to win. A team's NPI averages its game values.
// A game value is 80% of the opponent's NPI. A win adds a quality bonus of 2/3 of each point the opponent ends
// above 54.
//
// So the picked team gains 0.8 per point that a team it played rises. After a win, it also gains 2/3 times that
// team's chance (BOOT.quality) to end above 54. A team its opponents played counts through those opponents, divided
// by ROOT_SEASON_GAMES.
//
// The comparison is for the final NPI, when both teams have about the same game count. rootFor returns null when the
// picked team plays in the game, or when neither team ties to it.
const ROOT_SEASON_GAMES=25,ROOT_EVEN=0.02,QWB=2/3;
function rootFor(team,g,results,q){
  if(!team||g.home===team||g.away===team)return null;
  q=q||{};
  const games=t=>results.filter(r=>r[0]===t||r[1]===t),opp=t=>games(t).map(r=>r[0]===t?r[1]:r[0]),mine=[...new Set(opp(team))];
  const per=(a,x)=>games(a).filter(r=>r.includes(x)).reduce((s,r)=>s+0.8+(r[0]===a?QWB*(q[x]||0):0),0);
  const weight=x=>per(team,x)+mine.reduce((w,o)=>w+per(team,o)*per(o,x)/ROOT_SEASON_GAMES,0);
  const wh=weight(g.home),wa=weight(g.away);
  if(!wh&&!wa)return null;
  const why=x=>{
    if(mine.includes(x)){const g2=games(team).filter(r=>r.includes(x)),w=g2.filter(r=>r[0]===team).length;
      return w&&w<g2.length?team+' and '+x+' split their games.':w?team+' beat '+x+'.':x+' beat '+team+'.';}
    const via=mine.filter(o=>opp(o).includes(x));
    return x+' played '+(via.length<=2?via.join(' and '):via.slice(0,2).join(', ')+', and '+(via.length-2)+' more')+'.';
  };
  const both=wh>0&&wa>0,beat=team+' beat ',a=why(g.away),h=why(g.home);
  const ties=!both?(wh>0?h:a):a.startsWith(beat)&&h.startsWith(beat)?beat+g.away+' and '+g.home+'.':a+' '+h;
  if(both&&Math.abs(wh-wa)<=ROOT_EVEN*Math.max(wh,wa))return ties+' '+team+' gains about the same from either result.';
  const pick=wh>wa?g.home:g.away,other=pick===g.home?g.away:g.home;
  const bonus=both&&ties.startsWith(beat)&&(q[pick]||0)-(q[other]||0)>=0.05?' '+pick+' is more likely to end above 54 NPI, where a win over it earns a quality bonus.':'';
  return team+' wants '+pick+' to win. '+ties+bonus;
}
function shown(g){
  if(onlyMine&&!stars.has(g.id))return false;
  if(onlyRipple&&!(g.ripple||[]).length)return false;
  if(onlyClose&&!isClose(g,g.st))return false;
  if(onlyUpset&&!isUpset(g,g.st))return false;
  if(relTeams&&!relTeams.has(g.home)&&!relTeams.has(g.away))return false;
  const q=plain(findText);
  return !q||plain(g.home).includes(q)||plain(g.away).includes(q);
}
// Update one group's cards in place, so logos do not reload and the reader's focus stays put when a score changes.
function paint(grid,list){
  const have=new Map([...grid.children].map(el=>[el.dataset.id,el]));
  list.forEach((g,i)=>{
    const h=card(g);let el=have.get(g.id);
    if(!el||el._h!==h){const t=document.createElement('template');t.innerHTML=h;const fresh=t.content.firstChild;fresh._h=h;if(el)el.replaceWith(fresh);el=fresh;}
    have.delete(g.id);
    if(grid.children[i]!==el)grid.insertBefore(el,grid.children[i]||null);
  });
  have.forEach(el=>el.remove());
}
function message(text){const m=$('#boardmsg');m.textContent=text||'';m.hidden=!text;}
function clearBoard(text){GROUPS.forEach(name=>{const d=$('#g-'+name);d.hidden=true;d.querySelector('.board').replaceChildren();});message(text);}
const GROUPS=['mine','live','pre','final'],STATES=['live','pre','final'];
function render(){
  const list=games.filter(shown).sort((a,b)=>groupOf(a.st)-groupOf(b.st)||SORTS[sortKey](a,b)||b.st.interest-a.st.interest);
  // A starred game appears in My Watchlist and stays in its status group. The My Watchlist button shows the watchlist alone.
  GROUPS.forEach(name=>{
    const d=$('#g-'+name);let part=name==='mine'?list.filter(g=>stars.has(g.id)):onlyMine?[]:list.filter(g=>groupOf(g.st)===STATES.indexOf(name));
    if(name==='final'&&finalKey!=='board')part=part.slice().sort((a,b)=>SORTS[finalKey](a,b)||b.st.interest-a.st.interest);
    d.hidden=!part.length;d.querySelector('.count').textContent=part.length;
    paint(d.querySelector('.board'),part);
  });
  message(!games.length?'No NPI games on this night.':list.length?'':onlyMine&&!findText?'You have no starred games on this night.':onlyRipple&&!findText?'No ripple games on this night.':onlyClose&&!findText?'No close game past halftime right now.':onlyUpset&&!findText?'No upset or upset alert on this night.':'No game on this night matches.');
  document.querySelectorAll('.sorter').forEach(b=>b.classList.toggle('active',b.dataset.sort===sortKey));
  document.querySelectorAll('.fsorter').forEach(b=>b.classList.toggle('active',b.dataset.fsort===finalKey));
  renderNewcomers();
  renderNext();
  if(window.renderTimes)window.renderTimes();
}
function renderNext(){
  let latest=0;
  document.querySelectorAll('.gc').forEach(el=>{
    const g=games.find(x=>x.id===el.dataset.id);if(!g)return;
    const parts=[];if(g.st.checked)parts.push('Checked '+ago(g.st.checked)+'.');
    if(!g.st.final&&g.feed&&g.st.nextAt&&isToday())parts.push('Next check '+inMin(g.st.nextAt)+'.');
    el.title=parts.join(' ');
  });
  games.forEach(g=>{if(g.st.checked>latest)latest=g.st.checked;});
  $('#checked').textContent=latest?'Latest check '+ago(latest):'';
}
// The opponent's defense factor (D3 average adjusted defense / the opponent's). An opponent outside Division III counts as average.
function defFactor(x){const g=x.game,f=x.team===g.home?g.away_def:x.team===g.away?g.home_def:null;return f||1;}
// The same columns as the season lists build_site.py renders (NC_HEADERS). A test keeps the two in step.
const NC_HEAD='<thead><tr>'+['Player','Team','Class','Points','Rebounds','Assists','Steals plus blocks','Field goals','Game score','Adjusted game score','Game'].map((h,i)=>'<th'+(i<2||i===10?' class="lead"':i===2?'':' class="num"')+' tabindex="0" aria-sort="none">'+h+'</th>').join('')+'</tr></thead>';
function renderLines(id,box,list,empty){
  if(rankCut){list=list.filter(x=>lineRank(x)<=rankCut);if(list.length===0)empty='No player from a top '+rankCut+' team has a line on this night yet.';}
  list.forEach(x=>{x.adj=Math.round(x.gmsc*defFactor(x)*10)/10;});
  list.sort((a,b)=>b.adj-a.adj||b.gmsc-a.gmsc);list.splice(TOP_N);
  const sec=$('#'+id);sec.querySelector('.count').textContent=list.length;
  if(!list.length){$(box).innerHTML='<p class="empty">'+empty+'</p>';return;}
  const rows=list.map(x=>{const l=x.line,g=x.game;
    // td.m repeats the five stat cells as one line. The phone layout shows it in their place.
    return '<tr><td class="lead p">'+esc(x.name)+(x.reason?'<span class="reason">'+esc(reasonText(x.reason))+'</span>':'')+'</td><td class="lead t">'+esc(x.team)+(x.class?'<span class="cls"> · '+esc(x.class)+'</span>':'')+'</td><td class="n">'+esc(x.class||'')+'</td>'+
      '<td class="n num">'+l.pts+'</td><td class="n num">'+l.reb+'</td><td class="n num">'+l.ast+'</td><td class="n num">'+(l.stl+l.blk)+'</td><td class="n num">'+l.fgm+'-'+l.fga+'</td>'+
      `<td class="m">${l.pts} PTS · ${l.reb} REB · ${l.ast} AST · ${l.stl+l.blk} STL+BLK · ${l.fgm}-${l.fga} FG · ${x.gmsc.toFixed(1)} game score</td>`+
      '<td class="n num">'+x.gmsc.toFixed(1)+'</td><td class="gs num">'+x.adj.toFixed(1)+'</td><td class="lead gm">'+esc(g.away)+' at '+esc(g.home)+'<span class="reason">'+(x.when==='live'?'Live, '+esc(g.st.status||''):'Final')+'</span></td></tr>';}).join('');
  $(box).innerHTML='<div class="tablewrap fit"><table class="nc sortable">'+NC_HEAD+'<tbody>'+rows+'</tbody></table></div>';
  if(window.bindSort)$(box).querySelectorAll('table.sortable').forEach(window.bindSort);
}
function renderNewcomers(){
  document.querySelectorAll('.cut').forEach(b=>b.classList.toggle('active',+b.dataset.cut===rankCut));
  const nc=[],top=[];
  games.forEach(g=>{g.st.nc.forEach(x=>nc.push(Object.assign({game:g},x)));g.st.top.forEach(x=>top.push(Object.assign({game:g},x)));});
  renderLines('nc','#newcomers',nc,'Newcomer lines appear here once box scores for this night come in.');
  renderLines('top','#topgames',top,'The best game scores appear here once box scores for this night come in.');
  renderSat();
  renderHope();
}
// The SAT_N regulars with the most minutes per game who did not play on this night, under the same rank cut.
const SAT_N=35;
// Games in a row with no minutes, this night included: `out` counts the earlier ones (with_streaks() in fetch_data.py).
function satRun(x){if(!+x.mpg)return 'No minutes in 2026-27';const n=(+x.out||0)+1;return n===1?'1 game with no minutes':n+' games in a row with no minutes';}
const SAT_HEAD='<thead><tr>'+['Player','Team','Class','Minutes','Points','Rebounds','Assists','Game'].map((h,i)=>'<th'+(i<2||i===7?' class="lead"':i===2?'':' class="num"')+' tabindex="0" aria-sort="none">'+h+'</th>').join('')+'</tr></thead>';
// A returning 2025-26 regular sorts by the larger of her 2026-27 and 2025-26 minutes per game (`last`).
function satMpg(x){return Math.max(+x.mpg||0,x.last?+x.last.mpg||0:0);}
function satLast(x){return x.last?'<span class="reason">2025-26: '+(+x.last.mpg).toFixed(1)+' minutes, '+(+x.last.ppg).toFixed(1)+' points per game</span>':'';}
// Honorees (All-Americans and All-Region picks) come first, and none of them drop off. The list then adds other players up to SAT_N.
function satOrder(list){
  const out=list.slice().sort((a,b)=>(b.honors?1:0)-(a.honors?1:0)||satMpg(b)-satMpg(a)||b.ppg-a.ppg);
  return out.slice(0,Math.max(SAT_N,out.filter(x=>x.honors).length));
}
function renderSat(){
  let list=[],empty='Players appear here once box scores for this night come in.';
  games.forEach(g=>g.st.sat.forEach(x=>list.push(Object.assign({game:g},x))));
  if(rankCut){list=list.filter(x=>lineRank(x)<=rankCut);if(list.length===0)empty='No regular from a top '+rankCut+' team has sat out on this night yet.';}
  list=satOrder(list);
  $('#sat').querySelector('.count').textContent=list.length;
  if(!list.length){$('#satlist').innerHTML='<p class="empty">'+empty+'</p>';return;}
  const f=v=>(+v).toFixed(1);
  // A player with no minutes all season has no numbers. Her cells stay, because a sort reads a cell by its place.
  const num=(x,v,c)=>+x.mpg?'<td class="'+c+' num">'+f(v)+'</td>':'<td class="n num" data-sort="0"></td>';
  const rows=list.map(x=>{const g=x.game;
    return '<tr><td class="lead p">'+esc(x.name)+(x.honors||[]).map(h=>'<span class="reason honor">'+esc(h)+'</span>').join('')+satLast(x)+'<span class="reason">'+satRun(x)+'</span></td><td class="lead t">'+esc(x.team)+(x.class?'<span class="cls"> · '+esc(x.class)+'</span>':'')+'</td><td class="n">'+esc(x.class||'')+'</td>'+num(x,x.mpg,'gs')+num(x,x.ppg,'n')+num(x,x.rpg,'n')+num(x,x.apg,'n')+
      `<td class="m">${+x.mpg?`${f(x.ppg)} PTS · ${f(x.rpg)} REB · ${f(x.apg)} AST per game`:''}</td>`+
      '<td class="lead gm">'+esc(g.away)+' at '+esc(g.home)+'<span class="reason">'+(x.when==='live'?'Live, '+esc(g.st.status||''):'Final')+'</span></td></tr>';}).join('');
  $('#satlist').innerHTML='<div class="tablewrap fit"><table class="nc sat sortable">'+SAT_HEAD+'<tbody>'+rows+'</tbody></table></div>';
  if(window.bindSort)$('#satlist').querySelectorAll('table.sortable').forEach(window.bindSort);
}

// ---------- Hope compared to its own seasons.
// The function hope_section() in fetch_data.py sends Hope's summed box score totals for 2025-26, for 2026-27 before this night,
// and for both. This game's totals come from its feed, or from its box score.
const HOPE='Hope',FTA_COEF=0.475;
function teamTotals(lines){
  const t={fgm:0,fga:0,fg3m:0,fg3a:0,ftm:0,fta:0,orb:0,drb:0,to:0,stl:0,pts:0};
  (lines||[]).forEach(p=>{t.fgm+=p.fgm;t.fga+=p.fga;t.fg3m+=p.fg3m||0;t.fg3a+=p.fg3a||0;t.ftm+=p.ftm;t.fta+=p.fta;
    t.orb+=p.oreb;t.drb+=p.dreb;t.to+=p.to;t.stl+=p.stl;t.pts+=p.pts;});
  return t;
}
// {H, V} team totals from one feed read: the feed's team Totals when it has them, else the sum of its box lines.
function gameTotals(s){return s.totals||{H:teamTotals((s.lines||{}).H),V:teamTotals((s.lines||{}).V)};}
// Each row: label, rate from Hope's (h) and the opponent's (o) totals, and +1 when a higher rate is better for Hope.
const pct=(a,b)=>b>0?a/b*100:null;  // a share of b, out of 100; null when b is 0
// The first three rows are Hope's offense and the rest its defense.
const HOPE_ROWS=[
  ['eFG%',(h)=>pct(h.fgm+0.5*h.fg3m,h.fga),1],
  ['Turnovers per 100',(h,o,p)=>pct(h.to,p),-1],
  ['ORB%',(h,o)=>pct(h.orb,h.orb+o.drb),1],
  ['Opp eFG%',(h,o)=>pct(o.fgm+0.5*o.fg3m,o.fga),-1],
  ['Opp turnovers per 100',(h,o,p)=>pct(o.to,p),1],
  ['DRB%',(h,o)=>pct(h.drb,h.drb+o.orb),1],
  ['Opp 3P%',(h,o)=>pct(o.fg3m,o.fg3a),-1],
  ['Opp 3PA share',(h,o)=>pct(o.fg3a,o.fga),-1],
  ['Steals per 100',(h,o,p)=>pct(h.stl,p),1],
];
// Possessions average both teams: FGA minus ORB plus turnovers plus 0.475 times FTA.
function hopeRates(h,o){
  const poss=(h.fga-h.orb+h.to+FTA_COEF*h.fta+o.fga-o.orb+o.to+FTA_COEF*o.fta)/2;
  return HOPE_ROWS.map(([label,f,dir])=>{const v=f(h,o,poss);return {label,dir,v:v==null||isNaN(v)?null:v};});
}
const HOPE_COLS=[['2025-26','2025-26'],['2026-27','2026-27'],['both','Both']];
// Vs both turns green or red only from 1 point, so a gap of a few tenths stays neutral.
const HOPE_TONE_MIN=1;
function hopeTone(d){return d==null||Math.abs(d)<HOPE_TONE_MIN?'':d>0?'better':'worse';}
function renderHope(){
  const d=$('#hope'),g=games.find(x=>x.hope&&(x.home===HOPE||x.away===HOPE));
  d.hidden=!g;if(!g)return;
  const side=g.home===HOPE?'H':'V',other=side==='H'?'V':'H',base=g.hope.base||{};
  const now=g.st.hope?{hope:g.st.hope[side],opp:g.st.hope[other]}:g.hope.game;
  const cols=HOPE_COLS.filter(([k])=>base[k]).map(([k,label])=>({label,rates:hopeRates(base[k].hope,base[k].opp)}));
  const n=k=>base[k]?base[k].n:0;
  const live=now&&now.hope.fga>0?hopeRates(now.hope,now.opp):null,ref=base.both?hopeRates(base.both.hope,base.both.opp):null;
  const f=v=>v==null?'-':v.toFixed(1),signed=v=>v==null?'-':(v>0?'+':v<0?'\u2212':'')+Math.abs(v).toFixed(1);
  const opp=side==='H'?g.away:g.home,state=g.st.final?'final':g.st.live?(g.st.status||'live'):'not started';
  $('#hopegame').textContent=(side==='H'?opp+' at Hope':'Hope at '+opp)+', '+state+'. The season columns hold '+n('2025-26')+' games in 2025-26 and '+n('2026-27')+' in 2026-27 before this game.';
  const head='<thead><tr><th class="lead">Stat</th><th class="num">Now</th><th class="num">Vs both</th>'+
    cols.map(c=>'<th class="num">'+esc(c.label)+'</th>').join('')+'</tr></thead>';
  const span=cols.length+3,group=t=>'<tr class="grp"><th class="lead" colspan="'+span+'" scope="colgroup">'+t+'</th></tr>';
  const rows=HOPE_ROWS.map((r,i)=>{
    const v=live?live[i].v:null,diff=v!=null&&ref&&ref[i].v!=null?(v-ref[i].v)*r[2]:null;
    return '<tr><td class="lead">'+esc(r[0])+'</td><td class="num now">'+f(v)+'</td><td class="num '+hopeTone(diff)+'">'+signed(diff)+'</td>'+
      cols.map(c=>'<td class="num">'+f(c.rates[i].v)+'</td>').join('')+'</tr>';});
  rows.splice(3,0,group('Defense'));rows.unshift(group('Offense'));
  $('#hopetable').innerHTML='<div class="tablewrap fit"><table class="hopet">'+head+'<tbody>'+rows.join('')+'</tbody></table></div>';
}

// ---------- nights
const fmtNight=d=>new Intl.DateTimeFormat('en-US',{weekday:'short',month:'short',day:'numeric',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
function showNight(slate){
  night=slate.date;
  games=slate.games.map(g=>Object.assign(g,{st:initState(g)}));
  const now=Date.now();
  games.forEach(g=>{g.st.nextAt=isToday()?firstCheck(g,now):null;});
  $('#nightlabel').textContent=fmtNight(night);
  const i=BOOT.dates.indexOf(night);
  $('#prev').disabled=i<=0;$('#next').disabled=i<0||i>=BOOT.dates.length-1;
  render();
}
function firstCheck(g,now){
  if(g.st.final||!g.feed||g.off)return null;
  const tip=tipMs(g);
  if(!tip)return now;                               // time TBA: look now, then by interest
  if(now<tip)return tip;
  return now;                                       // in progress or past: read it on the first tick
}
async function go(d){
  if(BOOT.slate&&d===BOOT.slate.date){showNight(BOOT.slate);return;}
  if(!BOOT.slates.includes(d)){
    // A future night beyond the slate window has no slate yet: show its game count only.
    night=d;games=[];$('#nightlabel').textContent=fmtNight(d);
    const i=BOOT.dates.indexOf(d);$('#prev').disabled=i<=0;$('#next').disabled=i>=BOOT.dates.length-1;
    clearBoard((BOOT.counts[d]||0)+' NPI games. Tipoff times and live feeds appear the day before.');
    renderNewcomers();return;
  }
  try{const r=await fetch('slates/'+d+'.json',{cache:'no-store'});showNight(await r.json());}
  catch(e){clearBoard('This night did not load. Try again.');}
}
$('#prev').addEventListener('click',()=>{const i=BOOT.dates.indexOf(night);if(i>0)go(BOOT.dates[i-1]);});
$('#next').addEventListener('click',()=>{const i=BOOT.dates.indexOf(night);if(i<BOOT.dates.length-1)go(BOOT.dates[i+1]);});
// The site rebuilds the page a few times a day, so BOOT.night can be stale by morning. Pick tonight from the device clock.
function defaultNight(){const t=todayET(),ahead=BOOT.dates.filter(d=>d>=t);return ahead[0]||(BOOT.dates.length?BOOT.dates[BOOT.dates.length-1]:BOOT.night);}
$('#tonight').addEventListener('click',()=>go(defaultNight()));
document.querySelectorAll('.sorter').forEach(b=>b.addEventListener('click',()=>{sortKey=b.dataset.sort;save('sort',sortKey);render();}));
document.querySelectorAll('.fsorter').forEach(b=>b.addEventListener('click',()=>{finalKey=b.dataset.fsort;save('fsort',finalKey);render();}));
$('#find').addEventListener('input',e=>{findText=e.target.value;render();});
// The team filter: the option labels name the picked team and its conference.
function setFilter(team,rel){
  const conf=BOOT.conf||{};focusTeam=conf[team]||(BOOT.results||[]).some(r=>r.includes(team))?team:'';relKey=focusTeam?rel:'';
  $('#focus').value=focusTeam;const sel=$('#rel');sel.disabled=!focusTeam;sel.value=relKey;
  // The first select names the team, so these labels stay short enough for a phone.
  const labels={'':'All games',played:'Teams it played',oo:'Its opponents\u2019 opponents',conf:focusTeam&&conf[focusTeam]?conf[focusTeam]+' teams':'Its conference'};
  [...sel.options].forEach(o=>{o.textContent=labels[o.value];});
  $('#relclear').disabled=!focusTeam;
  relTeams=relSet(focusTeam,relKey,BOOT.results||[],conf);
  try{localStorage.setItem(KEY+'-focus',JSON.stringify([focusTeam,relKey]))}catch(err){}
}
{const teams=new Set(Object.keys(BOOT.conf||{}));(BOOT.results||[]).forEach(r=>r.forEach(t=>teams.add(t)));
 [...teams].sort((a,b)=>a.localeCompare(b)).forEach(t=>{const o=document.createElement('option');o.value=t;o.textContent=t;$('#focus').append(o);});
 let saved=['',''];try{saved=JSON.parse(localStorage.getItem(KEY+'-focus'))||saved}catch(err){}
 setFilter(saved[0]||'',saved[1]==='beat'?'played':saved[1]||'');}
$('#focus').addEventListener('change',e=>{setFilter(e.target.value,relKey);render();});
$('#rel').addEventListener('change',e=>{setFilter(focusTeam,e.target.value);render();});
$('#relclear').addEventListener('click',()=>{setFilter('','');render();});
document.querySelectorAll('.cut').forEach(b=>b.addEventListener('click',()=>{rankCut=+b.dataset.cut;try{localStorage.setItem(KEY+'-cut',rankCut)}catch(err){}renderNewcomers();}));
$('#mine').setAttribute('aria-pressed',onlyMine);
$('#mine').addEventListener('click',()=>{onlyMine=!onlyMine;save('mine',onlyMine);$('#mine').setAttribute('aria-pressed',onlyMine);render();});
$('#ripplef').setAttribute('aria-pressed',onlyRipple);
$('#ripplef').addEventListener('click',()=>{onlyRipple=!onlyRipple;save('ripple',onlyRipple);$('#ripplef').setAttribute('aria-pressed',onlyRipple);render();});
$('#closef').setAttribute('aria-pressed',onlyClose);
$('#closef').addEventListener('click',()=>{onlyClose=!onlyClose;save('close',onlyClose);$('#closef').setAttribute('aria-pressed',onlyClose);render();});
$('#upsetf').setAttribute('aria-pressed',onlyUpset);
$('#upsetf').addEventListener('click',()=>{onlyUpset=!onlyUpset;save('upset',onlyUpset);$('#upsetf').setAttribute('aria-pressed',onlyUpset);render();});

// ---------- win probability chart
// A card with a Sidearm feed past tipoff opens a dialog with the game's win probability after every scoring play.
// The full feed (?detail=full) lists every play, so the chart covers the whole game from one read. The chart is a
// canvas so that Copy and Download give the same picture the reader sees.
function wpChartable(g){const st=g.st;return !!(modeled(g)&&!g.division&&((g.plays&&st.final)||(g.feed&&g.feed.type==='sidearm'&&(st.live||st.final||st.ended||st.seen))));}
// A finished game's chart comes from the plays saved from its box score page (plays/<day>.json), because the host's
// feed goes on to its next game. The result has the fields of a feed read.
const wpSaved={};
function wpFromSaved(g,e){
  const last=e.plays[e.plays.length-1],[home,away]=g.final||[last[2],last[3]];
  return {plays:e.plays,regulation:e.regulation,home,away,complete:true,period:last[0],clock:0,progress:1,status:'Final'};
}
async function wpSavedPlays(g){
  if(!g.plays||!g.st.final)return null;
  if(!wpSaved[g.date]){const r=await fetch('plays/'+g.date+'.json');if(!r.ok)return null;wpSaved[g.date]=await r.json();}
  const e=wpSaved[g.date][g.id];return e&&e.plays&&e.plays.length?wpFromSaved(g,e):null;
}
// Seconds from tipoff at a period and clock. An overtime has `ot` seconds.
function wpElapsed(period,clock,regulation,ot=300){const len=partSeconds(regulation);return period<=regulation?(period-1)*len+(len-clock):regulation*len+(period-regulation-1)*ot+(ot-clock);}
// The points of the chart: [seconds from tipoff, home team's chance]. The first is the chance at tipoff, the last the feed's current state.
function wpPoints(g,s){
  const pts=[[0,winProb(g,0,0)]];
  (s.plays||[]).forEach(([p,c,h,a])=>pts.push([wpElapsed(p,c,s.regulation,s.ot),winProb(g,h-a,progressOf(p,c,s.regulation))]));
  const lead=s.home-s.away;
  pts.push([wpElapsed(s.period,s.clock,s.regulation,s.ot),s.complete?(lead>0?1:lead<0?0:0.5):winProb(g,lead,s.progress)]);
  return pts;
}
// The line that the chart draws from the points of wpPoints. Each point is an average of the chances near it, weighted by
// a normal distribution, so the line has fewer small jumps. The average gets shorter as the game goes on. The last eighth
// of regulation (5 of 40 minutes) and the overtimes stay exact, because the large swings are there. During a game, the
// last eighth of the time played stays exact. smoothed() of the phone app is the same calculation. Scott, 2026-12-26.
function wpSmooth(pts,regulation){
  const end=Math.min(pts[pts.length-1][0],regulation),exact=end*.875,samples=150,steps=12;
  if(!(end>0))return pts;
  // Two plays can have one time. The chance there is the one after them.
  const at=t=>{let i=pts.findIndex(p=>p[0]>t);if(i<0)return pts[pts.length-1][1];const a=pts[Math.max(0,i-1)],b=pts[i];return a[1]+(b[1]-a[1])*(t-a[0])/(b[0]-a[0]);};
  const average=(t,spread)=>{let sum=0,total=0;for(let k=-steps;k<=steps;k++){const w=Math.exp(-((k/4)**2)/2);total+=w;sum+=w*at(Math.max(0,t+spread*k/4));}return sum/total;};
  const out=[pts[0]];
  for(let i=1;i<samples;i++){const t=exact*i/samples;out.push([t,average(t,Math.min(end/48*Math.min(1,(exact-t)/(end*.3)),t/2))]);}
  out.push([exact,at(exact)]);
  return out.concat(pts.filter(p=>p[0]>exact));
}
// A team's color for its side of the chart. On a dark surface, a color under 3:1 contrast (the WCAG minimum for graphics)
// gets lighter in OKLCH, so it keeps the school's hue. On a light surface the school's exact color stays, because a gold
// dark enough for 3:1 turns olive. There the ink line and the dot's ink outline give the fill its 3:1 edge. A color under
// 1.3:1 on a light surface, such as white, gets darker until it shows. Only a team with no listed color gets the fallback.
function wpLum(hex){const m=/^#?([0-9a-f]{6})$/i.exec(String(hex||'').trim());if(!m)return null;const n=parseInt(m[1],16),f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4);};return .2126*f(n>>16)+.7152*f(n>>8&255)+.0722*f(n&255);}
function wpRatio(a,b){a=wpLum(a);b=wpLum(b);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);}
function wpLch(hex){
  const n=parseInt(hex.slice(1),16),[r,g,b]=[n>>16,n>>8&255,n&255].map(v=>{v/=255;return v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4);});
  const l=Math.cbrt(.4122214708*r+.5363325363*g+.0514459929*b),m=Math.cbrt(.2119034982*r+.6806995451*g+.1073969566*b),s=Math.cbrt(.0883024619*r+.2817188376*g+.6299787005*b);
  const A=1.9779984951*l-2.428592205*m+.4505937099*s,B=.0259040371*l+.7827717662*m-.808675766*s;
  return [.2104542553*l+.793617785*m-.0040720468*s,Math.hypot(A,B),Math.atan2(B,A)];
}
// The hex color at one lightness and hue. Where the screen cannot show the chroma, the chroma drops until it can.
function wpHex(L,C,h){
  for(;;C=Math.max(0,C-.004)){
    const A=C*Math.cos(h),B=C*Math.sin(h),l=(L+.3963377774*A+.2158037573*B)**3,m=(L-.1055613458*A-.0638541728*B)**3,s=(L-.0894841775*A-1.291485548*B)**3;
    const rgb=[4.0767416621*l-3.3077115913*m+.2309699292*s,-1.2684380046*l+2.6097574011*m-.3413193965*s,-.0041960863*l-.7034186147*m+1.707614701*s];
    if(C===0||rgb.every(v=>v>=-.0005&&v<=1.0005))return '#'+rgb.map(v=>{v=Math.min(1,Math.max(0,v));return Math.round(255*(v<=.0031308?12.92*v:1.055*Math.pow(v,1/2.4)-.055)).toString(16).padStart(2,'0');}).join('');
  }
}
function wpColor(hex,surface,fallback){
  if(wpLum(hex)==null||wpLum(surface)==null)return fallback;
  hex='#'+/([0-9a-f]{6})$/i.exec(hex.trim())[1];
  const dark=wpLum(surface)<.18,min=dark?3:1.3,step=dark?.005:-.005,[L0,C,h]=wpLch(hex);let out=hex;
  for(let L=L0+step;L>0&&L<1&&wpRatio(out,surface)<min;L+=step)out=wpHex(L,C,h);
  return out;
}
const wpImgs={};
function wpLogo(name){const f=logoSlug(name);if(!LOGOS.has(f))return null;if(!wpImgs[f]){const i=new Image();i.src='logos/'+f+'.webp';wpImgs[f]=i;i.onload=()=>{if(wp.g)wpDraw();};}return wpImgs[f].complete&&wpImgs[f].naturalWidth?wpImgs[f]:null;}
// The logo at a size in CSS pixels with the thin edge the cards give it (--logo-edge): light on the dark theme, so a navy
// logo stands off the surface, and dark on the light theme for a white one. Canvas filters do not run in every Safari, so
// the edge is a canvas shadow.
function wpEdged(im,size,dpr,dark){
  const r=Math.min(size/im.naturalWidth,size/im.naturalHeight),pad=4,w=im.naturalWidth*r,h=im.naturalHeight*r,c=document.createElement('canvas');
  c.width=Math.ceil((w+2*pad)*dpr);c.height=Math.ceil((h+2*pad)*dpr);
  const x=c.getContext('2d');x.scale(dpr,dpr);x.imageSmoothingQuality='high';
  x.shadowColor=dark?'rgba(255,255,255,.9)':'rgba(0,0,0,.5)';x.shadowBlur=(dark?2:1)*dpr;
  for(let i=0;i<(dark?3:1);i++)x.drawImage(im,pad,pad,w,h);
  return {c,w:w+2*pad,h:h+2*pad};
}
// Which time labels fit. Each label is [left, right, priority], and a lower priority number is placed first. A label
// within 6px of a placed one is left out, and its dashed line stays.
function wpFit(boxes){
  const on=[];
  boxes.map((b,i)=>[b,i]).sort((a,b)=>a[0][2]-b[0][2]||a[1]-b[1]).forEach(([b,i])=>{if(on.every(j=>b[0]>=boxes[j][1]+6||b[1]<=boxes[j][0]-6))on.push(i);});
  return on.sort((a,b)=>a-b);
}
// A logo on a filled rectangle, often white, shows as a pale box when faded behind the chart, so it is not drawn there. Its
// pixels fill its own bounds. Any other shape leaves part of its bounds clear. a has the RGBA bytes of an n by n image.
function wpBoxed(a,n){
  let x0=n,x1=-1,y0=n,y1=-1,on=0;
  for(let y=0;y<n;y++)for(let x=0;x<n;x++)if(a[(y*n+x)*4+3]>127){on++;x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);}
  return !on||on/((x1-x0+1)*(y1-y0+1))>=.95;
}
const wpClear={};
function wpClearLogo(im){const k=im.src;if(k in wpClear)return wpClear[k];let ok=false;
  try{const c=document.createElement('canvas');c.width=c.height=64;const x=c.getContext('2d');x.drawImage(im,0,0,64,64);ok=!wpBoxed(x.getImageData(0,0,64,64).data,64);}catch(e){ok=false;}
  return wpClear[k]=ok;}
function wpDateText(day){const [y,m,d]=day.split('-').map(Number);return new Date(Date.UTC(y,m-1,d,12)).toLocaleDateString('en-US',{month:'long',day:'numeric',year:'numeric',timeZone:'UTC'});}
// Draw the chart into canvas c at width W (CSS pixels). The top half is the away team's side, the bottom half the home team's.
function wpPaint(c,W,g,s){
  const css=getComputedStyle(document.documentElement),v=n=>css.getPropertyValue(n).trim(),font=v('--font-sans');
  // The first line names the sport, so that a copied picture says what the chart is.
  const title=22,narrow=W<520,H=title+Math.round(W*(narrow?0.95:0.6)),dpr=Math.max(2,window.devicePixelRatio||1);
  c.width=Math.round(W*dpr);c.height=Math.round(H*dpr);c.style.height=H+'px';
  const x=c.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);
  const surface=v('--surface'),ink=v('--ink'),muted=v('--muted'),line=v('--line'),ctl=v('--ctl-line');
  x.fillStyle=surface;x.fillRect(0,0,W,H);
  const dark=wpLum(surface)<.18;
  const colA=wpColor(COLORS[g.away],surface,v('--neg')),colH=wpColor(COLORS[g.home],surface,v('--link'));
  // Header: logo, score, score, logo. Then the status and the date.
  const ls=narrow?28:34,scoreF=narrow?26:32,cy=title+(narrow?30:36);
  x.textBaseline='middle';x.font='600 '+scoreF+'px '+font;
  const sa=String(s.away),sh=String(s.home),dash='–',gap=narrow?10:14;
  const wa=x.measureText(sa).width,wh=x.measureText(sh).width;x.font='400 '+scoreF+'px '+font;const wd=x.measureText(dash).width;
  const total=ls+gap+wa+gap+wd+gap+wh+gap+ls;let hx=(W-total)/2;
  const logoAt=(name,px)=>{const im=wpLogo(name);if(im){const e=wpEdged(im,ls,dpr,dark);x.drawImage(e.c,px+(ls-e.w)/2,cy-e.h/2,e.w,e.h);}};
  const lead=s.home-s.away;
  logoAt(g.away,hx);hx+=ls+gap;
  x.font='600 '+scoreF+'px '+font;x.fillStyle=lead<0||!s.complete?ink:muted;x.textAlign='left';x.fillText(sa,hx,cy);hx+=wa+gap;
  x.font='400 '+scoreF+'px '+font;x.fillStyle=muted;x.fillText(dash,hx,cy);hx+=wd+gap;
  x.font='600 '+scoreF+'px '+font;x.fillStyle=lead>0||!s.complete?ink:muted;x.fillText(sh,hx,cy);hx+=wh+gap;
  logoAt(g.home,hx);
  x.textAlign='center';x.font='600 14px '+font;x.fillStyle=ink;x.fillText("Women's Basketball win probability",W/2,title-6);
  x.font='600 14px '+font;x.fillStyle=s.complete?muted:v('--live');
  x.fillText(s.complete?'Final'+(s.period>s.regulation?' (OT)':''):s.status,W/2,cy+(narrow?28:32));
  x.font='400 13px '+font;x.fillStyle=muted;x.fillText(wpDateText(g.date),W/2,cy+(narrow?47:52));
  // Plot area
  const L=narrow?40:48,R=narrow?12:20,T=cy+(narrow?70:80),B=narrow?28:32,pw=W-L-R,ph=H-T-B;
  const pts=wpPoints(g,s),reg=s.regulation,len=partSeconds(reg),ot=Math.max(0,s.period-reg),end=reg*len+ot*300;
  const X=t=>L+pw*Math.min(1,t/end),Y=p=>T+ph*p;   // p is the home team's chance: 0 at the top, 1 at the bottom
  // A faint logo in each team's half
  [[g.away,T+ph*0.25],[g.home,T+ph*0.75]].forEach(([name,yy])=>{
    const im=wpLogo(name),sz=Math.min(ph*0.3,narrow?64:96);
    if(im&&wpClearLogo(im)){const e=wpEdged(im,sz,dpr,dark);x.globalAlpha=.16;x.drawImage(e.c,L+pw*0.25-e.w/2,yy-e.h/2,e.w,e.h);x.globalAlpha=1;}
  });
  // Fill between the line and 50%: the away color above, the home color below.
  // A smooth curve through the points of wpSmooth. Plays at the same second keep the last one. The curve is a monotone cubic
  // (Fritsch-Carlson), so it never swings past a real value between two points.
  const P=[];wpSmooth(pts,reg*len).forEach(([t,p])=>{const q=[X(t),Y(p)];if(P.length&&Math.abs(P[P.length-1][0]-q[0])<0.01)P[P.length-1]=q;else P.push(q);});
  const path=()=>{x.beginPath();x.moveTo(P[0][0],P[0][1]);wpCurve(P).forEach(c=>x.bezierCurveTo(...c));};
  [[colA,T,T+ph/2],[colH,T+ph/2,T+ph]].forEach(([col,y0,y1])=>{
    x.save();x.beginPath();x.rect(L,y0,pw,y1-y0);x.clip();
    path();const last=pts[pts.length-1];x.lineTo(X(last[0]),Y(0.5));x.lineTo(X(0),Y(0.5));x.closePath();
    const gr=x.createLinearGradient(0,y0===T?T:T+ph,0,T+ph/2);gr.addColorStop(0,col+'cc');gr.addColorStop(1,col+'14');x.fillStyle=gr;x.fill();x.restore();
  });
  // Grid: 100% at both edges and 50% in the middle, 75% faint, and the period ends dashed.
  x.lineWidth=1;
  [[0,ctl],[0.25,line],[0.5,ctl],[0.75,line],[1,ctl]].forEach(([p,col])=>{x.strokeStyle=col;x.beginPath();x.moveTo(L,Math.round(Y(p))+.5);x.lineTo(L+pw,Math.round(Y(p))+.5);x.stroke();});
  x.font='400 12px '+font;x.fillStyle=muted;x.textAlign='right';x.textBaseline='middle';
  [[0,'100%'],[0.25,'75%'],[0.5,'50%'],[0.75,'75%'],[1,'100%']].forEach(([p,t])=>x.fillText(t,L-6,Y(p)));
  const marks=[[0,'Start']];
  if(reg===2)marks.push([len,'Half']);else{marks.push([len,'End Q1'],[2*len,'Half'],[3*len,'End Q3']);}
  marks.push([reg*len,ot?'End Reg':'End']);for(let k=1;k<=ot;k++)marks.push([reg*len+k*300,(narrow?'OT':'End OT')+(k>1?k:'')]);
  x.setLineDash([3,4]);x.strokeStyle=line;
  marks.forEach(([t],i)=>{if(i===0||i===marks.length-1)return;x.beginPath();x.moveTo(Math.round(X(t))+.5,T);x.lineTo(Math.round(X(t))+.5,T+ph);x.stroke();});
  x.setLineDash([]);x.textBaseline='top';x.fillStyle=muted;
  // On a phone, "End Reg" ends at its dashed line, which leaves room for the overtime label.
  const labels=marks.map(([t,label],i)=>[label,X(t),i===0?'left':i===marks.length-1||(narrow&&label==='End Reg')?'right':'center',i===0||i===marks.length-1?0:/Half|Reg/.test(label)?1:2]).filter(l=>!(narrow&&ot&&/Q/.test(l[0])));
  wpFit(labels.map(([label,at,al,pr])=>{const w=x.measureText(label).width,l=al==='left'?at:al==='right'?at-w:at-w/2;return [l,l+w,pr];})).forEach(i=>{const [label,at,al]=labels[i];x.textAlign=al;x.fillText(label,at,T+ph+8);});
  // The line, and a dot at the latest point in the leader's color with an ink outline.
  path();x.strokeStyle=ink;x.lineWidth=2;x.lineJoin='round';x.stroke();
  const last=pts[pts.length-1];x.beginPath();x.arc(X(last[0]),Y(last[1]),5,0,2*Math.PI);x.fillStyle=last[1]>=0.5?colH:colA;x.fill();x.lineWidth=2;x.strokeStyle=ink;x.stroke();
  // Each team's name in its half, drawn last with a ring of the surface color so the line never hides it.
  x.font='600 13px '+font;x.textAlign='left';x.lineWidth=4;x.lineJoin='round';x.strokeStyle=surface;x.fillStyle=ink;
  [[g.away,T+6,'top'],[g.home,T+ph-6,'bottom']].forEach(([name,yy,base])=>{x.textBaseline=base;x.strokeText(name,L+8,yy);x.fillText(name,L+8,yy);});
  return pts;
}
// Bezier control points for a monotone cubic through P ([x, y] pairs with x increasing): one [c1x, c1y, c2x, c2y, x, y] per segment.
function wpCurve(P){
  const n=P.length;if(n<2)return [];
  const d=[],m=new Array(n);
  for(let i=0;i<n-1;i++)d.push((P[i+1][1]-P[i][1])/(P[i+1][0]-P[i][0]));
  m[0]=d[0];m[n-1]=d[n-2];
  for(let i=1;i<n-1;i++)m[i]=d[i-1]*d[i]<=0?0:(d[i-1]+d[i])/2;
  for(let i=0;i<n-1;i++){
    if(d[i]===0){m[i]=0;m[i+1]=0;continue;}
    const a=m[i]/d[i],b=m[i+1]/d[i],h=a*a+b*b;
    if(h>9){const t=3/Math.sqrt(h);m[i]=t*a*d[i];m[i+1]=t*b*d[i];}
  }
  const out=[];
  for(let i=0;i<n-1;i++){const h=(P[i+1][0]-P[i][0])/3;out.push([P[i][0]+h,P[i][1]+m[i]*h,P[i+1][0]-h,P[i+1][1]-m[i+1]*h,P[i+1][0],P[i+1][1]]);}
  return out;
}
const wp={g:null,s:null,timer:null};
function wpDialog(){
  let d=document.getElementById('wpdlg');if(d)return d;
  d=document.createElement('dialog');d.id='wpdlg';d.className='wp';d.setAttribute('aria-labelledby','wpt');
  d.innerHTML='<div class="wphead"><h2 id="wpt" tabindex="-1" autofocus>Win probability</h2>'+
    '<button type="button" class="wpb wpcopy" aria-label="Copy the chart as an image" title="Copy">'+icon('copy')+'</button>'+
    '<button type="button" class="wpb wpdl" aria-label="Download the chart" title="Download">'+icon('download')+'</button>'+
    '<button type="button" class="wpb wpx" aria-label="Close" title="Close">'+icon('x')+'</button></div>'+
    '<canvas role="img" aria-describedby="wpnow"></canvas><p class="wpnow" id="wpnow" aria-live="polite"></p>';
  document.body.appendChild(d);
  d.querySelector('.wpx').addEventListener('click',()=>d.close());
  d.addEventListener('close',()=>{clearInterval(wp.timer);wp.timer=null;wp.g=null;wp.s=null;});
  d.addEventListener('click',e=>{if(e.target===d)d.close();});
  d.querySelector('.wpcopy').addEventListener('click',wpCopy);
  d.querySelector('.wpdl').addEventListener('click',wpDownload);
  addEventListener('resize',()=>{if(wp.g)wpDraw();});
  new MutationObserver(()=>{if(wp.g)wpDraw();}).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
  return d;
}
function wpDraw(){
  const d=wpDialog(),c=d.querySelector('canvas'),now=d.querySelector('#wpnow'),g=wp.g,s=wp.s;
  if(!s){c.hidden=true;return;}
  c.hidden=false;const pts=wpPaint(c,c.parentNode.clientWidth,g,s),p=pts[pts.length-1][1];
  const lead=s.home-s.away;
  if(s.complete){const w=lead>0?g.home:lead<0?g.away:null;now.textContent=w?w+' won '+Math.max(s.home,s.away)+'-'+Math.min(s.home,s.away)+'.':'';}
  else{const home=p>=0.5,q=home?p:1-p;now.innerHTML='<b>'+esc(home?g.home:g.away)+' '+(q>=0.995?'>99':Math.round(q*100))+'%</b> to win at '+esc(s.status)+'.';}
  c.setAttribute('aria-label','Win probability chart, '+g.away+' at '+g.home);
  d.querySelector('#wpt').textContent=g.away+(g.neutral?' vs ':' at ')+g.home;
}
async function wpLoad(){
  const g=wp.g;if(!g)return;
  let s=null;try{s=await wpSavedPlays(g);}catch(e){s=null;}
  if(!s&&g.feed){try{s=await readFeed(g,true);}catch(e){s=null;}}
  if(wp.g!==g)return;
  if(s&&s.plays&&s.plays.length){wp.s=s;wpDraw();if(s.complete){clearInterval(wp.timer);wp.timer=null;}}
  else if(!wp.s){const d=wpDialog();d.querySelector('canvas').hidden=true;d.querySelector('#wpnow').textContent="This game has no play-by-play to chart.";}
}
function wpOpen(g){
  const d=wpDialog();wp.g=g;wp.s=null;d.querySelector('canvas').hidden=true;d.querySelector('#wpnow').textContent='Loading the play-by-play.';
  d.querySelector('#wpt').textContent=g.away+(g.neutral?' vs ':' at ')+g.home;
  if(!d.open)d.showModal();
  wpLoad();clearInterval(wp.timer);wp.timer=setInterval(wpLoad,60000);
}
function wpFile(){const g=wp.g;return logoSlug(g.away)+'-at-'+logoSlug(g.home)+'-'+g.date+'-win-probability.png';}
// Copy and Download draw the chart at 1200 pixels wide, whatever the screen, so a shared picture is the same everywhere.
function wpBlob(){return new Promise(res=>{const c=document.createElement('canvas');wpPaint(c,1200,wp.g,wp.s);c.toBlob(res,'image/png');});}
function wpFlash(b,name){const old=b.innerHTML;b.innerHTML=icon(name);setTimeout(()=>{b.innerHTML=old;},1500);}
async function wpCopy(e){
  const b=e.currentTarget;if(!wp.s)return;
  try{await navigator.clipboard.write([new ClipboardItem({'image/png':wpBlob()})]);wpFlash(b,'check');document.getElementById('wpnow').dataset.msg='';}
  catch(err){wpDownload();}
}
async function wpDownload(){if(!wp.s)return;const blob=await wpBlob(),a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=wpFile();a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);}
// Cards come and go as scores change, so one listener on <main> handles every star.
document.querySelector('main').addEventListener('click',e=>{
  const w=e.target.closest('.wpbtn');if(w){const g=games.find(x=>x.id===w.closest('.gc').dataset.id);if(g)wpOpen(g);return;}
  const b=e.target.closest('.star');if(!b)return;
  const id=b.closest('.gc').dataset.id;
  if(stars.has(id))stars.delete(id);else stars.add(id);
  try{localStorage.setItem(KEY+'-stars',JSON.stringify([...stars]))}catch(err){}
  render();
});
$('.top a.how').addEventListener('click',()=>{$('#how').open=true;});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)tick();});
document.addEventListener('tzchange',render);
go(defaultNight());
tick();timer=setInterval(tick,5000);
})();
""".replace("SITE_KEY", SITE["slug"]).replace("ICONS_JSON", json.dumps(ICONS)).replace(
    "LIVE_POLL_JSON", json.dumps(LIVE_POLL_MS)).replace("HOT_INTEREST_N", str(HOT_INTEREST)).replace(
    "COLD_INTEREST_N", str(COLD_INTEREST))


# The functions of LIVE_JS that work out a game's interest from its slate entry, run in Node at build time.
INTEREST_PARTS = ["SD", "QUALITY_GATE", "ODDS_FROM", "oddsShare", "RIPPLE_WEIGHT", "rippleTerm", "recordTerm", "phi", "winProb", "teamQuality", "quality", "dogSurprise",
                  "finalInterest", "interest", "modeled", "partSeconds", "progressOf", "clockToSec", "snapState"]


def js_part(name):
    """One top-level function or one-line const statement of LIVE_JS."""
    m = re.search(r"^(?:async )?function " + name + r"\(", LIVE_JS, re.M) or \
        re.search(r"^const (?:[A-Z_]+=[^,;]+,)*" + name + r"\b", LIVE_JS, re.M)
    if not m:
        raise KeyError(name)
    if LIVE_JS[m.start():].startswith("const"):
        return LIVE_JS[m.start():LIVE_JS.index("\n", m.start())]
    depth, i = 0, LIVE_JS.index("{", m.start())
    while True:
        depth += {"{": 1, "}": -1}.get(LIVE_JS[i], 0)
        i += 1
        if depth == 0:
            return LIVE_JS[m.start():i]


def tier(score):
    """hot, warm, or cold for an interest score."""
    return "hot" if score >= HOT_INTEREST else "cold" if score < COLD_INTEREST else "warm"


def run_page_js(parts, body, games):
    """Run `body`, the body of a JavaScript function of one game `g`, for each game in Node, with the named parts of
    LIVE_JS. None for every game when Node is missing, fails, or takes more than 60 seconds."""
    if not games or not shutil.which("node"):
        return [None] * len(games)
    js = "\n".join(js_part(n) for n in parts) + """
const games=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(games.map(g=>{""" + body + "})));"
    try:
        out = subprocess.run(["node", "-e", js], input=json.dumps(games), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        print("interest: node took more than 60 seconds")
        return [None] * len(games)
    if out.returncode:
        print(f"interest: node failed: {out.stderr.strip()[:300]}")
        return [None] * len(games)
    return json.loads(out.stdout)


def interests(games):
    """Each game's interest, as the page works it out from the slate: the pregame score before a read, the score of
    the last read after. None for every game when Node is missing."""
    return run_page_js(INTEREST_PARTS, """const st={wp:g.pregame_wp,progress:0,final:false,score:null};
  if(g.snapshot)snapState(g,st,g.snapshot);return Math.round(interest(g,st)*10)/10;""", games)


def write_live(slate, dest):
    """docs/live/<date>.json: the Chrome-read scores of a slate's games that are not final, with each game's
    interest tier. A game with a feed is on it only if it has a StatBroadcast link: its crew can start the feed late, and
    until then the card shows the Chrome read. The page polls it, the Mac's reader sets each tab's reload interval from it, and the Mac pushes
    reads every 2 minutes only while a hot game is on it. It is a few KB; the slate is 400 KB."""
    games = [g for g in slate.get("games", []) if not g.get("final") and not g.get("off")
             and ("statbroadcast.com" in (g.get("link") or "") if g.get("feed") else g.get("link") or g.get("boxscore"))]
    scores = interests(games)
    out = {"date": slate["date"], "at": datetime.now(ZoneInfo("UTC")).isoformat(timespec="seconds"),
           "games": {g["id"]: {"snapshot": g.get("snapshot"), "interest": i, "tier": "warm" if i is None else tier(i),
                               "link": g.get("link"), "boxscore": g.get("boxscore")} for g, i in zip(games, scores)},
           "finals": [g["id"] for g in slate.get("games", []) if g.get("final")]}
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f'{slate["date"]}.json').write_text(json.dumps(out, separators=(",", ":")) + "\n")


def copy_slates():
    """Publish each slate after fill_classes() adds every line's class year."""
    dest, rosters = OUT.parent / "slates", roster_classes()
    dest.mkdir(parents=True, exist_ok=True)
    plays_dest = OUT.parent / "plays"
    plays_dest.mkdir(parents=True, exist_ok=True)
    for path in SLATES.glob("*.json"):
        slate = fill_classes(json.loads(path.read_text()), rosters)
        # The scoring plays fetch_data.py saved from box score pages. The chart reads the day's file when it opens.
        saved = PLAYS / path.name
        plays = {k: v for k, v in (json.loads(saved.read_text()) if saved.exists() else {}).items() if v.get("plays")}
        if plays:
            (plays_dest / path.name).write_text(json.dumps(plays, separators=(",", ":")) + "\n")
        for g in slate["games"]:
            g["plays"] = g.get("id") in plays
        (dest / path.name).write_text(json.dumps(slate, separators=(",", ":")) + "\n")
        # Today's slate and last night's: a game that tipped late last night can still be going after midnight.
        today = datetime.now(ZoneInfo("America/New_York")).date()
        if slate.get("date") in (today.isoformat(), (today - timedelta(days=1)).isoformat()):
            write_live(slate, OUT.parent / "live")


# The functions of LIVE_JS that give a card its state, on top of the ones for the interest score.
CARD_PARTS = INTEREST_PARTS + ["KEY", "FINAL_EARLIEST_MS", "UPSET_MAX_DOG", "tipMs", "todayET", "canBeFinal", "remembered", "liveSeen", "halfSeen", "newerSnap", "initState",
                               "dogChance", "isUpset", "winnerChance", "statsLabel", "logoSlug"]
# The state of a game in a card file. The browser does not use it. live_card.js calls the same function with the live values.
CARD_STATUS_JS = "const cardStatus=(final,live)=>final?'final':live?'live':'scheduled';"
NO_CARD_VALUES = {"interest": None, "poll": None, "npi": None, "upset": False, "winnerChance": None, "statsLabel": None, "away": None, "home": None}


def ranks_of(g, ranking):
    """{"home", "away"}: the number of each team in one ranking of data.json. A Division I or II team has none, even when
    a Division III team has its name."""
    numbers = (DATA.get("rankings") or {}).get(ranking) or {}
    return {side: numbers.get(d3_team(g, side)) for side in ("home", "away")}


def card_values(games):
    """What the page's own functions give for each game: finished, or before tipoff. A score read during a game is
    left out: a card file has no live scores. JSON.stringify writes the Infinity of winnerChance() as null."""
    ranked = [{**g, "other_ranks": {r: ranks_of(g, r) for r in ("poll", "npi")}} for g in games]
    values = run_page_js(CARD_PARTS, CARD_STATUS_JS + """g.snapshot=null;const st=initState(g);
  const by=r=>r.home||r.away?interest({...g,home_rank:r.home,away_rank:r.away},st):null;
  return {final:st.final?st.score:null,status:cardStatus(st.final,null),interest:st.interest,poll:by(g.other_ranks.poll),npi:by(g.other_ranks.npi),upset:isUpset(g,st),
    winnerChance:winnerChance(g,st),statsLabel:statsLabel(g,st),away:logoSlug(g.away),home:logoSlug(g.home)};""", ranked)
    return [v or dict(NO_CARD_VALUES, final=g.get("final"), status="final" if g.get("final") else "scheduled") for g, v in zip(games, values)]


def card_leverage(g):
    """The change in the two teams' tournament chances, in percentage points. Only older versions of the phone app show it."""
    return None if g.get("division") else abs(g["home_lev"]) + abs(g["away_lev"])


def card_side(g, side, slug, logos):
    """One team of a card. A Division I or II team has no season rank or record, even when a Division III team has its name."""
    d3 = d3_team(g, side) is not None
    return {"name": g[side], "division": 3 if d3 else g["division"], "logo": f"{slug}.webp" if slug in logos else None,
            "ranks": {"rating": g.get(f"{side}_rank") if d3 else None, **{r: ranks_of(g, r)[side] for r in ("poll", "npi")}}, "record": g.get(f"{side}_wl") if d3 else None}


def card_chart(g, has_plays, colors):
    """The values of a game's win probability chart. As modeled() of the page, a game with a Division I or II team or with
    `modeled` false has no margin. A Division I or II team has no color, even when a Division III team has its name."""
    is_modeled = not g.get("division") and g.get("modeled") is not False
    color = {side: colors.get(d3_team(g, side)) for side in ("away", "home")}
    return {"margin": g.get("pregame_margin") if is_modeled else None, "plays": has_plays,
            "awayColor": color["away"], "homeColor": color["home"]}


def card_parts(entry, final):
    """The points of each quarter, with overtime, as [[home, away], ...]. `entry` is the game's part of
    data/plays/DATE.json. None if there are no plays, or if the last play does not have the final score."""
    plays = (entry or {}).get("plays")
    if not plays or not final or plays[-1][2:] != list(final):
        return None
    ends = {period: (home, away) for period, _, home, away in plays}
    scores, before = [], (0, 0)
    for period in range(1, max(entry["regulation"], *ends) + 1):
        end = ends.get(period, before)
        scores.append([end[0] - before[0], end[1] - before[1]])
        before = end
    if min(n for part in scores for n in part) < 0:
        return None
    return {"part": "half" if entry["regulation"] == 2 else "quarter", "regulation": entry["regulation"], "scores": scores}


CARD_MINUTES = 10.0  # Scott's limit for the cards, 2027-01-01. The list on the page has none.


def card_no_minutes(g, final):
    """The key players of a finished game with no minutes, in the order of satOrder(). A player without honors needs
    CARD_MINUTES minutes per game, this season or last season."""
    def minutes(x):
        return max(x["mpg"], (x.get("last") or {}).get("mpg", 0))

    ours = {d3_team(g, side) for side in ("away", "home")}
    players = [x for x in g.get("sat") or [] if x["team"] in ours and (x.get("honors") or minutes(x) >= CARD_MINUTES)]
    before = f"{SEASON_START_YEAR - 1}-{SEASON_START_YEAR % 100:02d}"
    return [{"team": x["team"], "name": x["name"], "class": x["class"],
             "averages": {"minutes": x["mpg"], "points": x["ppg"], "rebounds": x["rpg"], "assists": x["apg"]} if x["mpg"] else None,
             "honors": x.get("honors") or [],
             "last": {"season": before, "minutes": x["last"]["mpg"], "points": x["last"]["ppg"]} if x.get("last") else None,
             "gamesInRow": x["out"] + 1}
            for x in sorted(players, key=lambda x: (not x.get("honors"), -minutes(x), -x["ppg"]))] if final else []


def upcoming_row(card, is_modeled):
    """The row of an open card in upcoming.json. A key is absent when it has no value. A game without ratings
    (`is_modeled` false) has a placeholder as its chance, so it gets none."""
    row = {"away": card["away"]["name"], "home": card["home"]["name"]}
    row |= {f"{side}Division": card[side]["division"] for side in ("away", "home") if card[side]["division"] != 3}
    if is_modeled and card["homeChance"] is not None:
        row["homeChance"] = round(card["homeChance"], 3)
    if card["neutral"]:
        row["neutral"] = True
    if card["tip"]:
        row["tip"] = card["tip"]
    return row | {"card": card["id"]}


def write_card_files():
    """docs/card/: the facts of each game card, without the player data of the slates. One file for each slate and for
    each day of data/later.json, plus
    index.json (the nights and the teams), results.json (season_results()), matchups.json (the teams of each night), and
    upcoming.json (the remaining games). README.md describes the fields."""
    dest = OUT.parent / "card"
    dest.mkdir(parents=True, exist_ok=True)
    slates = [json.loads(path.read_text()) for path in sorted(SLATES.glob("*.json"))]
    # A day that has a slate now can still be in later.json, if the last fetch had no ratings.
    newest = max((s["date"] for s in slates), default="")
    slates += [s for s in (json.loads(LATER.read_text()) if LATER.exists() else []) if s["date"] > newest]
    logos = {p.stem for p in (OUT.parent / "logos").glob("*.webp")}
    colors = team_colors()
    values = iter(card_values([g for s in slates for g in s["games"]]))

    def write(name, content):
        (dest / f"{name}.json").write_text(json.dumps(content, separators=(",", ":")) + "\n")

    counts, matchups, upcoming = {}, {}, {}
    for slate in slates:
        games, remaining = [], []
        # The games that plays/DATE.json has, as copy_slates() writes that file.
        saved = PLAYS / f'{slate["date"]}.json'
        plays = json.loads(saved.read_text()) if saved.exists() else {}
        for g in slate["games"]:
            v = next(values)
            games.append({
                "id": g["id"], "tip": g.get("tip"), "neutral": bool(g.get("neutral")),
                "away": card_side(g, "away", v["away"], logos), "home": card_side(g, "home", v["home"], logos),
                "status": v["status"], "final": v["final"], "off": g.get("off"), "label": g.get("label"),
                "homeChance": None if g.get("division") else g["pregame_wp"], "winnerChance": v["winnerChance"],
                "interest": {"rating": v["interest"], "poll": v["poll"], "npi": v["npi"]}, "leverage": card_leverage(g), "upset": v["upset"],
                "ripple": g.get("ripple") or [], "heightGap": g.get("height_gap"),
                "watch": g.get("video"), "stats": g.get("link"), "statsLabel": v["statsLabel"],
                "chart": card_chart(g, bool((plays.get(g["id"]) or {}).get("plays")), colors),
                "parts": card_parts(plays.get(g["id"]), v["final"]),
                "noMinutes": card_no_minutes(g, v["final"])})
            if games[-1]["status"] == "scheduled" and not games[-1]["off"]:
                remaining.append(upcoming_row(games[-1], g.get("modeled") is not False))
        upcoming[slate["date"]] = remaining
        write(slate["date"], {"date": slate["date"], "built": slate["built"], "games": games})
        counts[slate["date"]] = len(games)
        matchups[slate["date"]] = [[t["name"] if t["division"] == 3 else None for t in (g["away"], g["home"])] for g in games]
    for path in dest.glob("????-??-??.json"):
        if path.stem not in counts:
            path.unlink()
    dates, tags, quality = DATA.get("dates", {}), DATA.get("field", {}).get("tags", {}), DATA.get("quality", {})
    season = f"{SEASON_START_YEAR}-{(SEASON_START_YEAR + 1) % 100:02d}"
    write("index", {"season": season,
                    "poll": (DATA.get("rankings") or {}).get("source"),
                    "days": [{"date": d, "games": counts.get(d, dates[d]), "file": d in counts} for d in sorted(dates)],
                    "teams": {t: {"conference": c, "field": tags.get(t), "above54": quality.get(t)}
                              for t, c in DATA.get("conferences", {}).items()}})
    write("results", season_results())
    planned = DATA.get("matchups", {})
    write("matchups", {d: matchups.get(d, planned.get(d)) for d in sorted(dates) if d in matchups or d in planned})
    today = datetime.fromisoformat(DATA["fetched_at"]).astimezone(ZoneInfo("America/New_York")).date().isoformat()
    upcoming = {**DATA.get("upcoming", {}), **upcoming}
    write("upcoming", {"season": season, "days": {
        d: sorted(upcoming[d], key=lambda row: ("tip" not in row, row.get("tip", ""), row["home"], row["away"]))
        for d in sorted(upcoming) if d >= today and upcoming[d]}})


def main():
    copy_slates()
    write_card_files()
    page = head() + sections() + footer()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page)
    print(f"wrote {OUT} ({len(page)} bytes)")


if __name__ == "__main__":
    main()
