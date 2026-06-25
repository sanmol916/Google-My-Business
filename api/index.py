#!/usr/bin/env python3
"""
Private worldwide lead-finder dashboard (single-user).

WHAT IT DOES
  Pick a country, then one or more states/regions (cascading dropdown), add
  keywords, and get back two lists of local businesses: those WITHOUT a website
  (your prospects) and those WITH a website - each with a CSV download.
  Uses the official Google Places API (New) - not scraping.

AUTH
  Protected by a single login (set GMB_USER / GMB_PASS env vars to override the
  built-in defaults). Session is a signed cookie (set GMB_SECRET in prod).

API KEY
  Always read from the server env var GOOGLE_MAPS_API_KEY. There is no key box
  in the UI - this app is meant for one private owner who configured the key
  in the backend.

LIMITS
  No per-run cap by default. Set GMB_MAX_QUERIES=<n> to cap (e.g. on Vercel's
  ~60s serverless limit). Deploy on Render for truly unlimited runs.
"""

from __future__ import annotations

import os
import sys
import csv
import io
import json
import base64
import functools

from flask import (Flask, request, render_template_string, session,
                   redirect, url_for, jsonify)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import find_leads as fl  # noqa: E402

app = Flask(__name__)
app.secret_key = os.environ.get("GMB_SECRET", "gmb-leadfinder-prafull-2000-secret")

# --- single-user credentials (override via env in production) ---------------
APP_USER = os.environ.get("GMB_USER", "thisisprafullsharma")
APP_PASS = os.environ.get("GMB_PASS", "Prafull_2000")

DEFAULT_CATEGORIES = ["beauty salon", "dental clinic", "real estate agency",
                      "gym / fitness center", "cafe", "boutique"]

# --- worldwide country -> states data ---------------------------------------
_DATA_PATH = os.path.join(ROOT, "data", "countries_states.json")
try:
    with open(_DATA_PATH, encoding="utf-8") as _f:
        COUNTRY_DATA = json.load(_f)  # { "IN": {"name": "...", "states": [...]}, ... }
except Exception:  # noqa: BLE001
    COUNTRY_DATA = {}

# countries sorted by name for the dropdown: [(code, name), ...]
COUNTRY_LIST = sorted(((c, d["name"]) for c, d in COUNTRY_DATA.items()),
                      key=lambda x: x[1])


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _query_cap():
    override = os.environ.get("GMB_MAX_QUERIES", "")
    if override.isdigit() and int(override) > 0:
        return int(override)
    return None


def _parse_lines(text: str) -> list[str]:
    out, seen = [], set()
    for line in (text or "").replace("\r", "").split("\n"):
        line = line.strip().strip(",").strip()
        if line and line.lower() not in seen:
            seen.add(line.lower())
            out.append(line)
    return out


def _csv_b64(rows: list) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fl.COLUMNS)
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in fl.COLUMNS})
    return base64.b64encode(buf.getvalue().encode("utf-8")).decode("ascii")


def _chip_categories():
    try:
        cats = fl.load_presets().get("categories", [])
    except Exception:  # noqa: BLE001
        cats = []
    base = ["beauty salon", "dental clinic", "web design agency", "cafe",
            "restaurant", "gym / fitness center", "real estate agency",
            "car repair", "boutique", "law firm", "plumber", "electrician"]
    seen, out = set(), []
    for c in base + cats:
        if c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out[:14]


def login_required(view):
    @functools.wraps(view)
    def wrapped(*a, **kw):
        if not session.get("auth"):
            return redirect(url_for("login", next=request.path))
        return view(*a, **kw)
    return wrapped


# ---------------------------------------------------------------------------
# templates
# ---------------------------------------------------------------------------
THEME = """
 :root{
   --green:#25D366; --green-d:#1da851; --teal:#128C7E; --teal-d:#075E54;
   --ink:#0b141a; --muted:#667781; --line:#e6ebe9; --bg:#f0f3f4; --card:#ffffff;
   --chat:#dcf8c6; --warn:#b35900; --warnbg:#fff4e5; --good:#0a7a3d; --sb:#0b3b35;
 }
 *{box-sizing:border-box}
 body{margin:0;background:var(--bg);color:var(--ink);
   font:15.5px/1.55 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
 a{color:var(--teal)}
"""

LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in - LeadFinder</title><style>""" + THEME + """
 body{min-height:100vh;display:grid;place-items:center;
   background:linear-gradient(135deg,#075E54,#128C7E 60%,#25D366);padding:20px}
 .box{width:100%;max-width:390px;background:#fff;border-radius:20px;padding:34px 30px;
   box-shadow:0 24px 60px rgba(0,0,0,.3)}
 .logo{width:58px;height:58px;border-radius:16px;background:var(--green);display:grid;
   place-items:center;margin:0 auto 14px;box-shadow:0 8px 20px rgba(37,211,102,.4)}
 .logo svg{width:32px;height:32px}
 h1{font-size:22px;font-weight:800;text-align:center;margin:0 0 4px}
 .sub{text-align:center;color:var(--muted);font-size:13.5px;margin:0 0 22px}
 label{display:block;font-size:12px;font-weight:700;color:var(--teal-d);
   text-transform:uppercase;letter-spacing:.05em;margin:14px 0 6px}
 input{width:100%;background:#f7faf9;border:1.5px solid var(--line);border-radius:12px;
   padding:13px 14px;font-size:15.5px}
 input:focus{outline:0;border-color:var(--green);box-shadow:0 0 0 3px rgba(37,211,102,.2)}
 .btn{margin-top:22px;width:100%;background:var(--green);color:#06281a;border:0;border-radius:13px;
   padding:14px;font-size:16px;font-weight:800;cursor:pointer;box-shadow:0 8px 20px rgba(37,211,102,.35)}
 .btn:hover{background:var(--green-d);color:#fff}
 .err{background:var(--warnbg);border:1px solid #f0c992;color:var(--warn);border-radius:11px;
   padding:11px 14px;font-size:13.5px;margin-bottom:6px}
</style></head><body>
 <form class="box" method="post">
   <div class="logo"><svg viewBox="0 0 24 24" fill="none"><path d="M12 2C8.1 2 5 5.1 5 9c0 5 7 13 7 13s7-8 7-13c0-3.9-3.1-7-7-7Z" fill="#06281a"/><circle cx="12" cy="9" r="2.6" fill="#25D366"/></svg></div>
   <h1>LeadFinder</h1>
   <p class="sub">Private dashboard - please sign in</p>
   {% if error %}<div class="err">{{ error }}</div>{% endif %}
   <label for="u">Username</label>
   <input id="u" name="username" autocomplete="username" autofocus>
   <label for="p">Password</label>
   <input id="p" name="password" type="password" autocomplete="current-password">
   <button class="btn" type="submit">Sign in &rarr;</button>
 </form>
</body></html>"""

APP_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LeadFinder - dashboard</title><style>""" + THEME + """
 .layout{display:grid;grid-template-columns:248px 1fr;min-height:100vh}
 /* sidebar */
 .sidebar{background:var(--sb);color:#cfe9e2;padding:18px 14px;position:sticky;top:0;height:100vh;
   display:flex;flex-direction:column;gap:4px}
 .sb-brand{display:flex;align-items:center;gap:11px;padding:8px 8px 16px;margin-bottom:6px;
   border-bottom:1px solid rgba(255,255,255,.08)}
 .sb-logo{width:40px;height:40px;border-radius:12px;background:var(--green);display:grid;place-items:center;flex:none}
 .sb-logo svg{width:23px;height:23px}
 .sb-brand b{color:#fff;font-size:17px;font-weight:800;letter-spacing:-.3px;display:block}
 .sb-brand span{font-size:11px;color:#7fb8ac}
 .nav{display:flex;flex-direction:column;gap:2px;margin-top:6px}
 .nav a{display:flex;align-items:center;gap:11px;color:#bfe0d8;text-decoration:none;
   padding:11px 12px;border-radius:11px;font-size:14.5px;font-weight:600;cursor:pointer}
 .nav a svg{width:18px;height:18px;opacity:.85;flex:none}
 .nav a:hover{background:rgba(255,255,255,.07);color:#fff}
 .nav a.active{background:var(--green);color:#06281a}
 .nav a.active svg{opacity:1}
 .nav .grp{font-size:10.5px;text-transform:uppercase;letter-spacing:.08em;color:#5f9a8e;
   padding:14px 12px 5px;font-weight:700}
 .sb-foot{margin-top:auto;padding:10px 8px;border-top:1px solid rgba(255,255,255,.08);font-size:12.5px}
 .sb-foot .user{color:#fff;font-weight:700}
 .sb-foot a{color:#9fd3c7;text-decoration:none}
 /* main */
 .main{display:flex;flex-direction:column;min-width:0}
 .topbar{background:#fff;border-bottom:1px solid var(--line);padding:14px 26px;display:flex;
   align-items:center;justify-content:space-between;position:sticky;top:0;z-index:5}
 .topbar h2{margin:0;font-size:19px;font-weight:800}
 .topbar .sub{color:var(--muted);font-size:12.5px;margin-top:2px}
 .pill{display:inline-flex;align-items:center;gap:7px;background:#e7f8ee;border:1px solid #b7e6c9;
   color:var(--good);border-radius:999px;padding:6px 13px;font-size:12.5px;font-weight:700}
 .pill.bad{background:var(--warnbg);border-color:#f0c992;color:var(--warn)}
 .dot{width:8px;height:8px;border-radius:50%;background:var(--good)}
 .pill.bad .dot{background:var(--warn)}
 .content{padding:24px 26px 80px;max-width:1120px;width:100%}
 .view{display:none}.view.active{display:block}
 /* stat cards */
 .stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:8px}
 .stat{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 17px;
   box-shadow:0 4px 14px rgba(7,94,84,.06)}
 .stat .ic{width:38px;height:38px;border-radius:11px;display:grid;place-items:center;margin-bottom:10px}
 .stat .ic svg{width:20px;height:20px}
 .stat .n{font-size:26px;font-weight:800;line-height:1}
 .stat .l{font-size:12px;color:var(--muted);margin-top:5px;font-weight:600}
 .ic.g{background:#e7f8ee;color:var(--green-d)} .ic.t{background:#e2f1ee;color:var(--teal)}
 .ic.d{background:#e8f0fe;color:#1a56db} .ic.o{background:#fff1e6;color:#b35900}
 @media(max-width:900px){.stats{grid-template-columns:repeat(2,1fr)}}
 /* card + form */
 .card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:22px;
   box-shadow:0 8px 26px rgba(7,94,84,.08);margin-top:16px}
 .card h3{margin:0 0 3px;font-size:17px;font-weight:800}
 .card .desc{color:var(--muted);font-size:13px;margin:0 0 14px}
 .row{margin-top:15px}
 label{display:block;font-size:12px;font-weight:700;color:var(--teal-d);
   text-transform:uppercase;letter-spacing:.05em;margin:0 0 7px}
 input,select,textarea{width:100%;background:#f7faf9;border:1.5px solid var(--line);color:var(--ink);
   border-radius:12px;padding:12px 14px;font-size:15px;font-family:inherit;
   transition:border-color .15s,box-shadow .15s}
 textarea{resize:vertical;min-height:70px;line-height:1.5}
 input:focus,select:focus,textarea:focus{outline:0;border-color:var(--green);box-shadow:0 0 0 3px rgba(37,211,102,.18)}
 .grid2{display:grid;grid-template-columns:1fr 1fr;gap:15px}
 @media(max-width:760px){.grid2{grid-template-columns:1fr}.layout{grid-template-columns:1fr}
   .sidebar{position:fixed;left:-260px;transition:left .2s;z-index:30;width:248px}
   .sidebar.open{left:0} .menu-btn{display:grid!important}}
 .hint{font-size:12px;color:var(--muted);margin-top:7px}
 /* states picker */
 .picker{border:1.5px solid var(--line);border-radius:12px;background:#f7faf9;overflow:hidden}
 .picker .pbar{display:flex;gap:8px;align-items:center;padding:9px 10px;border-bottom:1px solid var(--line);background:#fff}
 .picker .pbar input{flex:1;padding:8px 11px;font-size:13.5px;background:#f7faf9}
 .picker .pbtn{background:#e7f8ee;border:1px solid #b7e6c9;color:var(--green-d);border-radius:8px;
   padding:7px 11px;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}
 .picker .pbtn:hover{background:#d5f2e0}
 .plist{max-height:230px;overflow-y:auto;padding:6px}
 .plist label{display:flex;align-items:center;gap:9px;text-transform:none;letter-spacing:0;
   color:var(--ink);font-weight:500;font-size:14px;padding:8px 10px;border-radius:9px;cursor:pointer;margin:0}
 .plist label:hover{background:#eef6f3}
 .plist input{width:auto;margin:0}
 .pcount{font-size:12px;color:var(--muted);padding:8px 12px;border-top:1px solid var(--line);background:#fff}
 .pempty{padding:20px;text-align:center;color:var(--muted);font-size:13.5px}
 .chips{display:flex;flex-wrap:wrap;gap:7px;margin-top:9px}
 .chip{background:var(--chat);border:1px solid #bfe6a8;color:#1f5e1f;border-radius:999px;
   padding:5px 12px;font-size:12.5px;cursor:pointer;font-weight:600}
 .chip:hover{background:#cdeeb0}
 .btn{margin-top:20px;width:100%;background:var(--green);color:#06281a;border:0;border-radius:13px;
   padding:15px;font-size:16px;font-weight:800;cursor:pointer;box-shadow:0 8px 20px rgba(37,211,102,.35)}
 .btn:hover{background:var(--green-d);color:#fff}
 .btn:disabled{opacity:.6;cursor:default}
 .alert{border-radius:13px;padding:13px 16px;margin:16px 0;font-size:14px}
 .err{background:var(--warnbg);border:1px solid #f0c992;color:var(--warn)}
 .ok{background:#e7f8ee;border:1px solid #b7e6c9;color:var(--good);font-weight:600}
 .tabs{display:flex;gap:6px;margin:22px 0 0;border-bottom:2px solid var(--line)}
 .tab{appearance:none;background:none;border:0;border-bottom:3px solid transparent;padding:11px 16px;
   font-size:14px;font-weight:700;color:var(--muted);cursor:pointer;margin-bottom:-2px}
 .tab.active{color:var(--teal-d);border-bottom-color:var(--green)}
 .panel{display:none}.panel.active{display:block}
 .dlbar{margin:16px 0 4px}
 .dl{display:inline-flex;align-items:center;gap:8px;background:var(--teal);color:#fff;padding:11px 18px;
   border-radius:12px;font-weight:700;text-decoration:none;font-size:14px;box-shadow:0 6px 16px rgba(18,140,126,.3)}
 .dl:hover{background:var(--teal-d)}
 .dl.alt{background:var(--green);color:#06281a}.dl.alt:hover{background:var(--green-d);color:#fff}
 .tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:14px;margin-top:14px;background:var(--card)}
 table{width:100%;border-collapse:collapse;font-size:13.5px;min-width:780px}
 th,td{text-align:left;padding:11px 13px;border-bottom:1px solid var(--line);vertical-align:top}
 th{background:#f3f7f6;color:var(--teal-d);font-weight:700;position:sticky;top:0}
 tr:last-child td{border-bottom:0} tr:hover td{background:#fafdfc}
 a.maps{color:var(--teal);font-weight:600;text-decoration:none}
 a.site{color:var(--green-d);font-weight:600;text-decoration:none;word-break:break-all}
 a.photo{display:inline-block;min-width:20px;text-align:center;margin:1px;padding:1px 6px;border:1px solid var(--teal);border-radius:6px;color:var(--teal);font-weight:700;font-size:12px;text-decoration:none}
 a.photo:hover{background:var(--teal);color:#fff}
 .muted{color:var(--muted)}
 .empty{padding:26px;text-align:center;color:var(--muted)}
 .menu-btn{display:none;width:38px;height:38px;border-radius:10px;border:1px solid var(--line);
   background:#fff;cursor:pointer;place-items:center}
 .info-li{display:flex;gap:11px;align-items:flex-start;padding:9px 0;border-bottom:1px solid var(--line)}
 .info-li b{color:var(--teal-d)} .info-li:last-child{border:0}
 .num{width:26px;height:26px;border-radius:50%;background:#e7f8ee;color:var(--green-d);font-weight:800;
   display:grid;place-items:center;font-size:13px;flex:none}
 .spin{display:none;width:18px;height:18px;border:3px solid rgba(6,40,26,.25);border-top-color:#06281a;
   border-radius:50%;animation:sp .7s linear infinite;vertical-align:middle;margin-right:8px}
 @keyframes sp{to{transform:rotate(360deg)}}
</style></head><body>
<div class="layout">
  <aside class="sidebar" id="sidebar">
    <div class="sb-brand">
      <span class="sb-logo"><svg viewBox="0 0 24 24" fill="none"><path d="M12 2C8.1 2 5 5.1 5 9c0 5 7 13 7 13s7-8 7-13c0-3.9-3.1-7-7-7Z" fill="#06281a"/><circle cx="12" cy="9" r="2.6" fill="#25D366"/></svg></span>
      <div><b>LeadFinder</b><span>Business prospecting</span></div>
    </div>
    <nav class="nav">
      <a data-view="overview"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>Overview</a>
      <a data-view="finder" class="active"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>Lead Finder</a>
      <a data-view="results"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 3v18h18"/><rect x="7" y="10" width="3" height="7"/><rect x="13" y="6" width="3" height="11"/></svg>Results &amp; Export</a>
      <div class="grp">Resources</div>
      <a data-view="help"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.8.4-1 .9-1 1.7"/><path d="M12 17h.01"/></svg>How it works</a>
    </nav>
    <div class="sb-foot">
      <div class="user">{{ user }}</div>
      <a href="{{ url_for('logout') }}">Sign out</a>
    </div>
  </aside>

  <div class="main">
    <div class="topbar">
      <div style="display:flex;align-items:center;gap:12px">
        <button class="menu-btn" id="menuBtn" aria-label="menu"><svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path d="M3 6h18M3 12h18M3 18h18"/></svg></button>
        <div><h2 id="topTitle">Lead Finder</h2><div class="sub" id="topSub">Find businesses with &amp; without a website, anywhere in the world</div></div>
      </div>
      {% if server_key %}<span class="pill"><span class="dot"></span>API key active</span>
      {% else %}<span class="pill bad"><span class="dot"></span>No API key on server</span>{% endif %}
    </div>

    <div class="content">

      <!-- OVERVIEW -->
      <section class="view" id="view-overview">
        <div class="stats">
          <div class="stat"><div class="ic t"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Z"/><path d="M2 12h20M12 2c3 3 3 17 0 20M12 2c-3 3-3 17 0 20"/></svg></div><div class="n">{{ countries|length }}</div><div class="l">Countries available</div></div>
          <div class="stat"><div class="ic g"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 6 9 17l-5-5"/></svg></div><div class="n">{{ last.no if last else 0 }}</div><div class="l">No-website leads (last run)</div></div>
          <div class="stat"><div class="ic d"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M2 12h20"/></svg></div><div class="n">{{ last.yes if last else 0 }}</div><div class="l">With-website (last run)</div></div>
          <div class="stat"><div class="ic o"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 4h16v4H4zM4 10h16v10H4z"/></svg></div><div class="n">{{ last.total if last else 0 }}</div><div class="l">Total found (last run)</div></div>
        </div>
        <div class="card">
          <h3>Welcome back, {{ user }} &#128075;</h3>
          <p class="desc">Generate fresh B2B prospect lists in three steps. Your Google API key is configured on the server, so just pick where to search and what to look for.</p>
          <div class="info-li"><span class="num">1</span><div><b>Pick a country</b>, then tick one or more states/regions (or add specific cities).</div></div>
          <div class="info-li"><span class="num">2</span><div><b>Add keywords</b> - the kinds of businesses you want (e.g. dental clinic, gym, salon).</div></div>
          <div class="info-li"><span class="num">3</span><div><b>Run it</b> and download two CSVs: businesses <b>without</b> a website and <b>with</b> one.</div></div>
          <button class="btn" type="button" data-go="finder" style="max-width:240px">Start finding leads &rarr;</button>
        </div>
      </section>

      <!-- LEAD FINDER -->
      <section class="view active" id="view-finder">
        {% if error %}<div class="alert err">{{ error }}</div>{% endif %}
        {% if trimmed %}<div class="alert err">Selection was large - trimmed to the first {{ cap }} searches. Run another batch or deploy on Render for unlimited runs.</div>{% endif %}
        <form method="post" action="{{ url_for('index') }}" id="searchForm">
        <div class="card">
          <h3>Where do you want leads?</h3>
          <p class="desc">Choose a country, then select the states/regions to scan. You can also add specific cities.</p>
          <div class="grid2">
            <div>
              <label for="country">Country</label>
              <select id="country" name="country">
                <option value="">- Select a country -</option>
                {% for code,name in countries %}<option value="{{ code }}" {{ 'selected' if country==code else '' }}>{{ name }}</option>{% endfor %}
              </select>
            </div>
            <div>
              <label for="max_pages">Results depth per search</label>
              <select id="max_pages" name="max_pages">
                <option value="1" {{ 'selected' if pages==1 else '' }}>Top 20 (fastest)</option>
                <option value="2" {{ 'selected' if pages==2 else '' }}>Top 40</option>
                <option value="3" {{ 'selected' if pages==3 else '' }}>Top 60 (deepest)</option>
              </select>
              <div class="hint">Google returns up to ~60 results per search.</div>
            </div>
          </div>

          <div class="row">
            <label>States / regions <span id="stCount" style="color:var(--muted);font-weight:600;text-transform:none;letter-spacing:0"></span></label>
            <div class="picker">
              <div class="pbar">
                <input type="text" id="stSearch" placeholder="Filter states..." autocomplete="off">
                <button type="button" class="pbtn" id="stAll">Select all</button>
                <button type="button" class="pbtn" id="stNone">Clear</button>
              </div>
              <div class="plist" id="stList"><div class="pempty">Select a country first to see its states/regions.</div></div>
              <div class="pcount" id="stStatus">No states loaded.</div>
            </div>
            <div class="hint">Tick the regions to scan. Leave all unticked to search the whole country.</div>
          </div>

          <div class="row">
            <label for="cities">Specific cities / areas (optional, one per line)</label>
            <textarea id="cities" name="cities" placeholder="e.g. Bandra, Mumbai&#10;Koramangala, Bengaluru">{{ cities_text|e }}</textarea>
          </div>
        </div>

        <div class="card">
          <h3>What businesses?</h3>
          <p class="desc">Add keywords / business types. Each keyword is searched in every selected place.</p>
          <input type="text" id="categories" name="categories" value="{{ cats_text|e }}"
                 placeholder="beauty salon, dental clinic, web design agency, cafe, gym">
          <div class="chips">{% for c in chip_cats %}<span class="chip" data-cat="{{ c|e }}">{{ c }}</span>{% endfor %}</div>
          <div class="grid2" style="margin-top:16px">
            <div>
              <label for="min_rating">Minimum rating</label>
              <select id="min_rating" name="min_rating">
                <option value="0" {{ 'selected' if min_rating==0 else '' }}>Any rating</option>
                <option value="3" {{ 'selected' if min_rating==3 else '' }}>3.0+ stars</option>
                <option value="3.5" {{ 'selected' if min_rating==3.5 else '' }}>3.5+ stars</option>
                <option value="4" {{ 'selected' if min_rating==4 else '' }}>4.0+ stars</option>
                <option value="4.5" {{ 'selected' if min_rating==4.5 else '' }}>4.5+ stars</option>
              </select>
              <div class="hint">Filters out low-rated (and, if set, unrated) businesses.</div>
            </div>
            <div>
              <label for="min_reviews">Minimum number of reviews</label>
              <input type="number" id="min_reviews" name="min_reviews" min="0" step="1"
                     value="{{ min_reviews }}" placeholder="0">
              <div class="hint">e.g. 10 to skip brand-new places with few reviews.</div>
            </div>
          </div>
          <input type="hidden" name="run" value="1">
          <button class="btn" type="submit" id="runBtn">
            <span class="spin" id="spin"></span>Find leads &rarr;</button>
          <div class="hint">{% if cap %}Capped to {{ cap }} searches per run. {% else %}No per-run limit. {% endif %}Each place &times; keyword uses Google quota. Big runs may take a while.</div>
        </div>
        </form>
      </section>

      <!-- RESULTS -->
      <section class="view" id="view-results">
        {% if ran %}
          <div class="alert ok">Scanned {{ total }} businesses across {{ nqueries }} searches - {{ no_website|length }} have no website, {{ with_website|length }} have a website.</div>
          <div class="stats">
            <div class="stat"><div class="ic o"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 4h16v16H4z"/></svg></div><div class="n">{{ total }}</div><div class="l">Businesses found</div></div>
            <div class="stat"><div class="ic g"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 6 9 17l-5-5"/></svg></div><div class="n">{{ no_website|length }}</div><div class="l">No website (prospects)</div></div>
            <div class="stat"><div class="ic d"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/></svg></div><div class="n">{{ with_website|length }}</div><div class="l">With a website</div></div>
            <div class="stat"><div class="ic t"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m21 21-4.3-4.3"/><circle cx="11" cy="11" r="7"/></svg></div><div class="n">{{ nqueries }}</div><div class="l">Searches run</div></div>
          </div>
          <div class="card">
            <div class="tabs">
              <button class="tab active" type="button" data-panel="no">No website ({{ no_website|length }})</button>
              <button class="tab" type="button" data-panel="yes">With website ({{ with_website|length }})</button>
            </div>
            <div class="panel active" id="panel-no">
              <div class="dlbar">{% if csv_no %}<a class="dl alt" download="leads_NO_website.csv" href="data:text/csv;base64,{{ csv_no }}">&darr; Download CSV (no website)</a>{% endif %}</div>
              {% if no_website %}<div class="tablewrap"><table>
                <tr><th>Business</th><th>Type</th><th>Location</th><th>Phone</th><th>Address</th><th>Rating</th><th>Opening hours</th><th>Photos</th><th>Maps</th></tr>
                {% for r in no_website %}<tr><td>{{ r.business_name }}</td><td>{{ r.primary_type or r.category }}</td><td>{{ r.location }}</td><td>{{ r.phone }}</td><td>{{ r.address }}</td><td>{{ r.rating }}{% if r.reviews %} ({{ r.reviews }}){% endif %}</td><td style="max-width:240px;white-space:normal">{{ r.opening_hours }}</td><td style="white-space:nowrap">{% if r.photo_urls %}{% for u in r.photo_urls.split(' | ') %}<a class="photo" href="{{ u }}" target="_blank" rel="noopener" title="Photo {{ loop.index }}">{{ loop.index }}</a>{% endfor %}{% else %}<span class="muted">none</span>{% endif %}</td><td>{% if r.maps_url %}<a class="maps" href="{{ r.maps_url }}" target="_blank" rel="noopener">open</a>{% endif %}</td></tr>{% endfor %}
              </table></div>{% else %}<div class="empty">No no-website businesses found. Try other places/keywords.</div>{% endif %}
            </div>
            <div class="panel" id="panel-yes">
              <div class="dlbar">{% if csv_yes %}<a class="dl" download="leads_WITH_website.csv" href="data:text/csv;base64,{{ csv_yes }}">&darr; Download CSV (with website)</a>{% endif %}</div>
              {% if with_website %}<div class="tablewrap"><table>
                <tr><th>Business</th><th>Type</th><th>Location</th><th>Phone</th><th>Website</th><th>Rating</th><th>Opening hours</th><th>Photos</th><th>Maps</th></tr>
                {% for r in with_website %}<tr><td>{{ r.business_name }}</td><td>{{ r.primary_type or r.category }}</td><td>{{ r.location }}</td><td>{{ r.phone }}</td><td>{% if r.website %}<a class="site" href="{{ r.website }}" target="_blank" rel="noopener">{{ r.website }}</a>{% endif %}</td><td>{{ r.rating }}{% if r.reviews %} ({{ r.reviews }}){% endif %}</td><td style="max-width:240px;white-space:normal">{{ r.opening_hours }}</td><td style="white-space:nowrap">{% if r.photo_urls %}{% for u in r.photo_urls.split(' | ') %}<a class="photo" href="{{ u }}" target="_blank" rel="noopener" title="Photo {{ loop.index }}">{{ loop.index }}</a>{% endfor %}{% else %}<span class="muted">none</span>{% endif %}</td><td>{% if r.maps_url %}<a class="maps" href="{{ r.maps_url }}" target="_blank" rel="noopener">open</a>{% endif %}</td></tr>{% endfor %}
              </table></div>{% else %}<div class="empty">No businesses with a website found.</div>{% endif %}
            </div>
          </div>
        {% else %}
          <div class="card"><div class="empty">No results yet. Head to <a href="#" data-go="finder">Lead Finder</a> and run a search.</div></div>
        {% endif %}
      </section>

      <!-- HELP -->
      <section class="view" id="view-help">
        <div class="card">
          <h3>How it works</h3>
          <p class="desc">This dashboard uses the official Google Places API (New) - it does not scrape Google Maps.</p>
          <div class="info-li"><span class="num">&#9733;</span><div><b>Two lists every run.</b> Businesses are split by whether Google has a website on file - the <b>no-website</b> list is your outreach target.</div></div>
          <div class="info-li"><span class="num">&#9733;</span><div><b>Worldwide.</b> {{ countries|length }} countries with cascading state/region selection.</div></div>
          <div class="info-li"><span class="num">&#9733;</span><div><b>Cost.</b> Each place &times; keyword is a billable Places API call. Keep an eye on your Google Cloud budget.</div></div>
          <div class="info-li"><span class="num">&#9733;</span><div><b>Unlimited runs.</b> No per-run cap unless GMB_MAX_QUERIES is set. For very large sweeps, deploy on an always-on host (Render).</div></div>
        </div>
      </section>

    </div>
  </div>
</div>

<script>
 var COUNTRY_STATES = {{ states_json|safe }};
 var preStates = {{ sel_states_json|safe }};

 // sidebar nav / view switching
 var titles = {overview:["Overview","Your prospecting dashboard"],
   finder:["Lead Finder","Find businesses with & without a website, anywhere in the world"],
   results:["Results & Export","Download your generated lead lists"],
   help:["How it works","About this tool"]};
 function showView(v){
   document.querySelectorAll('.view').forEach(function(s){s.classList.remove('active')});
   var el=document.getElementById('view-'+v); if(el)el.classList.add('active');
   document.querySelectorAll('.nav a').forEach(function(a){a.classList.toggle('active',a.getAttribute('data-view')===v)});
   if(titles[v]){document.getElementById('topTitle').textContent=titles[v][0];document.getElementById('topSub').textContent=titles[v][1];}
   document.getElementById('sidebar').classList.remove('open');
   window.scrollTo(0,0);
 }
 document.querySelectorAll('[data-view]').forEach(function(a){a.addEventListener('click',function(e){e.preventDefault();showView(a.getAttribute('data-view'))})});
 document.querySelectorAll('[data-go]').forEach(function(b){b.addEventListener('click',function(e){e.preventDefault();showView(b.getAttribute('data-go'))})});
 document.getElementById('menuBtn').addEventListener('click',function(){document.getElementById('sidebar').classList.toggle('open')});

 // states cascade
 var stList=document.getElementById('stList'), stStatus=document.getElementById('stStatus'),
     stCount=document.getElementById('stCount'), stSearch=document.getElementById('stSearch');
 function updateCount(){
   var n=stList.querySelectorAll('input[name="states"]:checked').length;
   var t=stList.querySelectorAll('input[name="states"]').length;
   stCount.textContent=n?('- '+n+' selected'):'';
   stStatus.textContent=t?(n+' of '+t+' selected'):'No states loaded.';
 }
 function renderStates(list){
   stList.innerHTML='';
   if(!list||!list.length){stList.innerHTML='<div class="pempty">This country has no sub-regions listed. Leave blank to search the whole country, or add cities below.</div>';updateCount();return;}
   list.forEach(function(name){
     var lab=document.createElement('label');
     var cb=document.createElement('input');cb.type='checkbox';cb.name='states';cb.value=name;
     if(preStates.indexOf(name)>-1)cb.checked=true;
     cb.addEventListener('change',updateCount);
     lab.appendChild(cb);lab.appendChild(document.createTextNode(' '+name));
     stList.appendChild(lab);
   });
   updateCount();
 }
 function loadStates(code){
   if(!code){renderStates([]);stStatus.textContent='Select a country first.';return;}
   var data=COUNTRY_STATES[code];
   renderStates(data?data.states:[]);
 }
 document.getElementById('country').addEventListener('change',function(){loadStates(this.value)});
 stSearch.addEventListener('input',function(){
   var q=this.value.toLowerCase();
   stList.querySelectorAll('label').forEach(function(l){l.style.display=l.textContent.toLowerCase().indexOf(q)>-1?'flex':'none'});
 });
 document.getElementById('stAll').addEventListener('click',function(){stList.querySelectorAll('label').forEach(function(l){if(l.style.display!=='none'){var c=l.querySelector('input');if(c)c.checked=true}});updateCount()});
 document.getElementById('stNone').addEventListener('click',function(){stList.querySelectorAll('input[name="states"]').forEach(function(c){c.checked=false});updateCount()});

 // keyword chips
 document.querySelectorAll('.chip').forEach(function(ch){ch.addEventListener('click',function(){
   var inp=document.getElementById('categories');
   var cur=inp.value.split(',').map(function(s){return s.trim()}).filter(Boolean);
   var v=ch.getAttribute('data-cat'); if(cur.indexOf(v)===-1){cur.push(v);inp.value=cur.join(', ');}
 })});

 // result tabs
 document.querySelectorAll('.tab').forEach(function(t){t.addEventListener('click',function(){
   document.querySelectorAll('.tab').forEach(function(x){x.classList.remove('active')});
   document.querySelectorAll('.panel').forEach(function(x){x.classList.remove('active')});
   t.classList.add('active');document.getElementById('panel-'+t.getAttribute('data-panel')).classList.add('active');
 })});

 // submit spinner
 document.getElementById('searchForm').addEventListener('submit',function(){
   document.getElementById('spin').style.display='inline-block';
   document.getElementById('runBtn').disabled=true;
 });

 // init
 (function(){
   var c=document.getElementById('country').value; if(c)loadStates(c);
   {% if ran %}showView('results');{% endif %}
 })();
</script>
</body></html>"""


# ---------------------------------------------------------------------------
# routes
# ---------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("auth"):
        return redirect(url_for("index"))
    error = None
    if request.method == "POST":
        u = (request.form.get("username") or "").strip()
        p = request.form.get("password") or ""
        if u == APP_USER and p == APP_PASS:
            session["auth"] = True
            session["user"] = u
            nxt = request.args.get("next") or url_for("index")
            return redirect(nxt)
        error = "Incorrect username or password."
    return render_template_string(LOGIN_PAGE, error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/api/states")
@login_required
def api_states():
    code = request.args.get("country", "")
    data = COUNTRY_DATA.get(code)
    return jsonify({"states": data["states"] if data else []})


@app.route("/", methods=["GET", "POST"])
@login_required
def index():
    server_key = bool(os.environ.get("GOOGLE_MAPS_API_KEY"))
    src = request.form if request.method == "POST" else request.args
    pages = max(1, min(3, int(src.get("max_pages", 1) or 1)))
    cap = _query_cap()
    sel_states = request.form.getlist("states") if request.method == "POST" else []

    # rating / review filters (default 0 = keep everything)
    try:
        min_rating = float(src.get("min_rating", 0) or 0)
    except ValueError:
        min_rating = 0.0
    try:
        min_reviews = int(float(src.get("min_reviews", 0) or 0))
    except ValueError:
        min_reviews = 0

    ctx = {
        "user": session.get("user", APP_USER),
        "countries": COUNTRY_LIST, "chip_cats": _chip_categories(), "server_key": server_key,
        "country": src.get("country", ""),
        "cities_text": src.get("cities", ""),
        "cats_text": src.get("categories", ", ".join(DEFAULT_CATEGORIES)),
        "pages": pages, "cap": cap,
        "min_rating": min_rating, "min_reviews": min_reviews,
        "states_json": json.dumps(COUNTRY_DATA),
        "sel_states_json": json.dumps(sel_states),
        "ran": False, "error": None, "trimmed": False, "last": session.get("last"),
        "no_website": [], "with_website": [], "total": 0, "nqueries": 0,
        "csv_no": "", "csv_yes": "",
    }

    if src.get("run") != "1":
        return render_template_string(APP_PAGE, **ctx)

    api_key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not api_key:
        ctx["error"] = ("No API key configured on the server. Set the GOOGLE_MAPS_API_KEY "
                        "environment variable on your host (Vercel/Render) and redeploy.")
        return render_template_string(APP_PAGE, **ctx)

    country_code = ctx["country"]
    country_name = COUNTRY_DATA.get(country_code, {}).get("name", "")

    # build the list of places to search
    locations: list[str] = []
    for st in sel_states:
        locations.append(f"{st}, {country_name}" if country_name else st)
    for city in _parse_lines(ctx["cities_text"]):
        if country_name and "," not in city:
            locations.append(f"{city}, {country_name}")
        else:
            locations.append(city)
    if not locations and country_name:  # whole-country search
        locations.append(country_name)

    # de-dupe, keep order
    _seen, _locs = set(), []
    for l in locations:
        if l.lower() not in _seen:
            _seen.add(l.lower())
            _locs.append(l)
    locations = _locs

    if not locations:
        ctx["error"] = "Pick a country (and optionally states/cities) to search."
        return render_template_string(APP_PAGE, **ctx)

    cats = [c.strip() for c in ctx["cats_text"].replace("\n", ",").split(",") if c.strip()] or DEFAULT_CATEGORIES
    region = country_code or None

    queries = [(loc, cat) for loc in locations for cat in cats]
    if cap is not None and len(queries) > cap:
        queries = queries[:cap]
        ctx["trimmed"] = True

    seen, all_rows = set(), []
    for loc, cat in queries:
        q = f"{cat} in {loc}"
        try:
            places = fl.search_text(api_key, q, region_code=region, max_pages=pages)
        except Exception as exc:  # noqa: BLE001
            ctx["error"] = f"Search failed: {exc}"
            break
        for row in fl.extract_rows(places, location=loc, category=cat, api_key=api_key):
            pid = row["place_id"]
            if pid and pid in seen:
                continue
            if pid:
                seen.add(pid)
            all_rows.append(row)

    if min_rating or min_reviews:
        all_rows = fl.filter_rows(all_rows, min_rating=min_rating, min_reviews=min_reviews)

    no_website, with_website = fl.split_leads(all_rows)
    session["last"] = {"no": len(no_website), "yes": len(with_website), "total": len(all_rows)}
    ctx.update(ran=True, no_website=no_website, with_website=with_website,
               total=len(all_rows), nqueries=len(queries), last=session["last"],
               csv_no=_csv_b64(no_website) if no_website else "",
               csv_yes=_csv_b64(with_website) if with_website else "")
    return render_template_string(APP_PAGE, **ctx)


@app.route("/healthz")
def healthz():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
