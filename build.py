#!/usr/bin/env python3
"""Build the player static site: oz's web media player.

Seed (nothing else):
- 626 SoundCloud downloads (~/workspace/vercel-apps/music/data.json)
- 605 published Suno tracks (suno-explorer data.json + uploaded file lists)

Output: one combined data.json + index + one static page per track + recaps shell.
Run from anywhere; writes into ~/workspace/vercel-apps/player/.
"""
import html
import json
import os
import re
import urllib.parse
from collections import OrderedDict

HOME = os.path.expanduser("~")
SRC = os.path.join(HOME, "workspace/vercel-apps/player")
MUSIC_DATA = os.path.join(HOME, "workspace/vercel-apps/music/data.json")
SUNO_DATA = os.path.join(HOME, "workspace/vercel-apps/suno-explorer/assets/data.json")
V45_LIST = os.path.join(HOME, "workspace/.suno-upload/v45.txt")
PUB_LIST = os.path.join(HOME, "workspace/.suno-upload/published.txt")
AUDIO_HOST = "https://audio.casuconsulto.click"
SITE = "https://tunes.casuconsulto.click"  # custom subdomain, oz's call Dec 7 2026

UUID_RE = re.compile(r"\[([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\]\.mp3$")


def esc(s):
    return html.escape(str(s), quote=True)


def dur(ms):
    s = int(round(ms / 1000.0))
    return f"{s // 60}:{s % 60:02d}"


def plural(n):
    return f"{n} track{'s' if n != 1 else ''}"


def load_suno_files():
    """clip id -> (group, basename) from the uploaded file lists."""
    out = {}
    for path, group in [(V45_LIST, "v45-originals"), (PUB_LIST, "published")]:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                base = os.path.basename(line)
                m = UUID_RE.search(base)
                assert m, f"no clip id in {base}"
                out[m.group(1)] = (group, base)
    return out


# ---- combined index ----------------------------------------------------
music = json.load(open(MUSIC_DATA))
assert len(music) == 626, len(music)

suno_raw = json.load(open(SUNO_DATA))["songs"]
suno_pub = [s for s in suno_raw if s.get("visibility") == "public"]
assert len(suno_pub) == 605, len(suno_pub)

suno_files = load_suno_files()
assert len(suno_files) == 605, len(suno_files)

tracks = []
for t in music:
    tracks.append({
        "id": f"sc:{t['sc_id']}",
        "slug": f"sc-{t['sc_id']}",
        "title": t["title"],
        "artist": t["account"],
        "duration_ms": int(t["duration_ms"]),
        "audio_url": t["audio_url"],
        "source": "soundcloud",
        "suno_group": None,
        "permalink_url": t["permalink_url"],
    })

v45_n = 0
for s in suno_pub:
    clip = s["id"]
    assert clip in suno_files, f"public suno track with no uploaded mp3: {clip}"
    group, base = suno_files[clip]
    if group == "v45-originals":
        v45_n += 1
    tracks.append({
        "id": f"suno:{clip}",
        "slug": f"suno-{clip}",
        "title": s["title"],
        "artist": "suno",
        "duration_ms": int(round(float(s["duration"]) * 1000)),
        "audio_url": f"{AUDIO_HOST}/suno/{group}/{urllib.parse.quote(base)}",
        "source": "suno",
        "suno_group": group,
        "permalink_url": f"https://suno.com/song/{clip}",
        "created_at": s.get("created_at"),
        "model": s.get("model"),
    })
assert v45_n == 71, v45_n
assert len(tracks) == 1231, len(tracks)

# order: soundcloud by account then title, suno newest first (reverse chronological)
sc = sorted([t for t in tracks if t["source"] == "soundcloud"],
            key=lambda t: (t["artist"].lower(), t["title"].lower()))
su_v45 = sorted(sorted([t for t in tracks if t.get("suno_group") == "v45-originals"],
                       key=lambda t: t["title"].lower()),
                key=lambda t: t.get("created_at") or "", reverse=True)
su_pub = sorted(sorted([t for t in tracks if t.get("suno_group") == "published"],
                       key=lambda t: t["title"].lower()),
                key=lambda t: t.get("created_at") or "", reverse=True)
tracks = sc + su_v45 + su_pub

# next/prev links follow data.json order
for i, t in enumerate(tracks):
    t["prev_slug"] = tracks[i - 1]["slug"] if i > 0 else None
    t["next_slug"] = tracks[i + 1]["slug"] if i < len(tracks) - 1 else None

with open(os.path.join(SRC, "data.json"), "w") as f:
    json.dump(tracks, f, indent=1)
    f.write("\n")

ids = sorted(t["id"] for t in tracks)
os.makedirs(os.path.join(SRC, "api/player"), exist_ok=True)
with open(os.path.join(SRC, "api/player/_ids.js"), "w") as f:
    f.write("// known track ids (generated from the combined index: 626 soundcloud + 605 suno).\n")
    f.write("module.exports = new Set(" + json.dumps(ids) + ");\n")

# _meta.js — id -> { title, artist, source } for the play/stats api.
meta = {t["id"]: {"title": t["title"], "artist": t["artist"], "source": t["source"]} for t in tracks}
with open(os.path.join(SRC, "api/player/_meta.js"), "w") as f:
    f.write("// track metadata for the play api (generated from the combined index).\n")
    f.write("module.exports = " + json.dumps(meta) + ";\n")

# ---- css ---------------------------------------------------------------
CSS = """*{box-sizing:border-box}
body{background:#050505;color:#d8ffe9;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;margin:0;padding:0 16px 96px;line-height:1.5}
body::after{content:"";position:fixed;inset:0;pointer-events:none;z-index:50;background:repeating-linear-gradient(0deg,rgba(0,255,102,.014) 0 1px,transparent 1px 4px)}
a{color:#00e5d0;text-decoration:none}
a:hover{color:#00ff66;text-decoration:underline}
h1{color:#00ff66;font-size:clamp(28px,6vw,56px);margin:24px 0 4px;letter-spacing:.04em}
h1.glitch{animation:flick 9s infinite}
@keyframes flick{0%,93%,96%,100%{opacity:1}94%,95%{opacity:.55}}
h2{color:#ff00c8;font-size:20px;margin:32px 0 8px;border-bottom:1px solid #222;padding-bottom:4px}
h2 .count{color:#00e5d0;font-size:14px}
details.group summary.ghead{color:#ff00c8;font-size:20px;margin:32px 0 8px;border-bottom:1px solid #222;padding-bottom:4px;cursor:pointer;list-style:none}
details.group summary.ghead::-webkit-details-marker{display:none}
details.group summary.ghead::before{content:"▸  ";color:#00e5d0}
details.group[open] summary.ghead::before{content:"▾  ";color:#00e5d0}
details.group summary.ghead .count{color:#00e5d0;font-size:14px}
.sub{color:#9aa79f}
.accent{color:#ff00c8}
.cyan{color:#00e5d0}
.green{color:#00ff66}
header{border-bottom:1px dashed #333;padding-bottom:16px}
#filter{width:100%;max-width:560px;background:#0a0a0a;color:#d8ffe9;border:1px solid #00e5d0;padding:10px 12px;font:inherit;margin-top:16px}
#filter:focus{outline:2px solid #00ff66}
ul.tracks{list-style:none;margin:0;padding:0}
ul.tracks li{padding:5px 0;border-bottom:1px solid #111}
ul.tracks li .dur{color:#9aa79f}
ul.tracks li .src{color:#ff00c8;font-size:12px}
ul.tracks li a.t{color:#d8ffe9}
ul.tracks li a.t:hover{color:#00ff66}
.back{margin-top:20px;display:inline-block}
#player{display:none}
.jp{max-width:640px;margin:16px 0}
.jp-row{display:flex;gap:12px;align-items:center}
.jp-play{background:#00ff66;color:#050505;border:0;padding:0 20px;font:inherit;font-weight:700;cursor:pointer;min-height:56px;min-width:96px;font-size:18px}
.jp-play:hover{background:#00e5d0}
.jp-time{color:#9aa79f;white-space:nowrap}
.jp-seek{width:100%;max-width:640px;accent-color:#00ff66;height:36px;margin:8px 0 0;cursor:pointer}
.meta{color:#9aa79f}
.meta b{color:#d8ffe9}
.tag{display:inline-block;border:1px solid #ff00c8;color:#ff00c8;padding:1px 8px;font-size:12px;margin-right:8px}
.tag.cyan{border-color:#00e5d0;color:#00e5d0}
#nowbar{position:fixed;left:0;right:0;bottom:0;background:#0a0a0a;border-top:1px solid #00e5d0;padding:10px 16px;display:flex;gap:16px;align-items:center;z-index:60}
#nowbar .np-title{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#d8ffe9}
#nowbar button{background:#00ff66;color:#050505;border:0;padding:6px 14px;font:inherit;font-weight:700;cursor:pointer;min-height:44px}
#nowbar button:hover{background:#00e5d0}
#nowbar a{color:#00e5d0}
select,input[type=number]{background:#0a0a0a;color:#d8ffe9;border:1px solid #00e5d0;padding:8px 10px;font:inherit}
table.stats{border-collapse:collapse;margin:16px 0;max-width:640px;width:100%}
table.stats td,table.stats th{border-bottom:1px solid #222;padding:6px 8px;text-align:left}
table.stats td.n,table.stats th.n{text-align:right;color:#00e5d0}
.empty{border:1px dashed #333;padding:24px;margin:24px 0;color:#9aa79f;max-width:640px}
footer{margin-top:48px;border-top:1px dashed #333;padding-top:12px;color:#9aa79f}
[hidden]{display:none!important}
#nowbar{flex-wrap:wrap;row-gap:8px}
#nowbar .jp-seek{flex:1 1 100%;max-width:none;margin:0}
#nowbar .jp-time{color:#9aa79f;white-space:nowrap}
#nowbar .np-title a{color:#d8ffe9}
ul.tracks li.playing a.t{color:#00ff66}
ul.tracks li.playing a.t::before{content:"▶ ";color:#00ff66}
.add-btn{background:none;border:1px solid #222;color:#00e5d0;font:inherit;cursor:pointer;padding:0 8px;margin-left:8px;min-height:28px}
.add-btn:hover{border-color:#00ff66;color:#00ff66}
#playlists{margin:24px 0}
#playlists ul{list-style:none;margin:0;padding:0}
#playlists li{padding:6px 0;border-bottom:1px solid #111;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
#playlists .pl-name{flex:1;min-width:0}
#playlists button{background:#0a0a0a;color:#00e5d0;border:1px solid #00e5d0;font:inherit;cursor:pointer;padding:6px 12px;min-height:36px}
#playlists button:hover{border-color:#00ff66;color:#00ff66}
#playlists button.danger{color:#ff00c8;border-color:#ff00c8}
#pl-create{display:flex;gap:8px;margin:8px 0;flex-wrap:wrap}
#pl-create input{flex:1;min-width:180px;background:#0a0a0a;color:#d8ffe9;border:1px solid #00e5d0;padding:10px 12px;font:inherit}
#upnext{margin:24px 0}
#upnext ol{margin:0;padding-left:24px}
#upnext li{padding:4px 0;border-bottom:1px solid #111}
#upnext li .qn{background:none;border:0;color:#d8ffe9;font:inherit;cursor:pointer;padding:0;text-align:left}
#upnext li .qn:hover{color:#00ff66}
#upnext li button{background:none;border:1px solid #222;color:#00e5d0;font:inherit;cursor:pointer;padding:0 8px;margin-left:6px;min-height:28px}
#upnext li button:hover{border-color:#00ff66;color:#00ff66}
#pl-chooser{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);background:#0a0a0a;border:1px solid #00ff66;padding:16px;z-index:70;max-width:90vw;width:360px}
#pl-chooser h3{margin:0 0 12px;color:#00ff66;font-size:16px}
#pl-chooser ul{list-style:none;margin:0 0 12px;padding:0}
#pl-chooser li{padding:6px 0;border-bottom:1px solid #111}
#pl-chooser li button{background:none;border:0;color:#00e5d0;font:inherit;cursor:pointer;padding:4px 0;text-align:left}
#pl-chooser li button:hover{color:#00ff66}
#pl-chooser .row{display:flex;gap:8px}
#pl-chooser input{flex:1;min-width:0;background:#050505;color:#d8ffe9;border:1px solid #00e5d0;padding:8px 10px;font:inherit}
#pl-chooser .close{margin-top:12px;background:#0a0a0a;color:#9aa79f;border:1px solid #333;font:inherit;cursor:pointer;padding:6px 12px}
"""
os.makedirs(os.path.join(SRC, "assets"), exist_ok=True)
with open(os.path.join(SRC, "assets/style.css"), "w") as f:
    f.write(CSS)

# ---- shared head -------------------------------------------------------
def head(title, desc, url, og_img):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}" />
<meta property="og:type" content="website" />
<meta property="og:url" content="{esc(url)}" />
<meta property="og:site_name" content="player — oz's music, counted" />
<meta property="og:title" content="{esc(title)}" />
<meta property="og:description" content="{esc(desc)}" />
<meta property="og:image" content="{esc(og_img)}" />
<meta property="og:image:width" content="1200" />
<meta property="og:image:height" content="630" />
<meta property="og:image:alt" content="{esc(title)}" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{esc(title)}" />
<meta name="twitter:description" content="{esc(desc)}" />
<meta name="twitter:image" content="{esc(og_img)}" />
<meta name="theme-color" content="#050505" />
<meta name="apple-mobile-web-app-capable" content="yes" />
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
<meta name="apple-mobile-web-app-title" content="player" />
<link rel="apple-touch-icon" href="/apple-touch-icon.png" />
<link rel="manifest" href="/manifest.json" />
<link rel="stylesheet" href="/assets/style.css" />
<link rel="icon" href="/apple-touch-icon.png" />
</head>
"""

OG = SITE + "/assets/og-image.png"

# ---- index -------------------------------------------------------------
def track_li(t, search_extra):
    # data-* attributes feed the index player (assets/index-player.js):
    # the track registry is built from the list, no extra fetch needed.
    src = "soundcloud" if t["source"] == "soundcloud" else "suno"
    return (
        f'<li data-title="{esc(t["title"].lower())} {esc(search_extra.lower())}">'
        f'<a class="t" href="/track/{t["slug"]}/" data-id="{esc(t["id"])}" '
        f'data-url="{esc(t["audio_url"])}" data-dur="{t["duration_ms"]}" data-artist="{esc(t["artist"])}">'
        f'{esc(t["title"])}</a> '
        f'<span class="dur">[{dur(t["duration_ms"])}]</span> '
        f'<span class="src">{src}</span></li>'
    )


accounts = sorted({t["artist"] for t in sc})
sections = []
for a in accounts:
    items = "\n".join(
        track_li(t, a)
        for t in sc if t["artist"] == a
    )
    sections.append(
        f'<details class="group" data-group="{esc(a)}" id="{esc(a)}">\n'
        f'<summary class="ghead">{esc(a)} <span class="count">({plural(sum(1 for t in sc if t["artist"] == a))})</span></summary>\n'
        f'<ul class="tracks">\n{items}\n</ul>\n</details>'
    )

for label, group, lst in [("suno — v45 originals", "v45-originals", su_v45),
                          ("suno — published", "published", su_pub)]:
    items = "\n".join(
        track_li(t, "suno")
        for t in lst
    )
    sections.append(
        f'<details class="group" data-group="suno-{group}" id="suno-{group}">\n'
        f'<summary class="ghead">{label} <span class="count">({plural(len(lst))})</span></summary>\n'
        f'<ul class="tracks">\n{items}\n</ul>\n</details>'
    )

index_desc = "player — oz's own music, every play counted. 626 soundcloud tracks and 605 published suno tracks, with year-end recaps."
index_html = head("player — oz's music, counted", index_desc, SITE + "/", OG) + f"""<body>
<header>
<h1 class="glitch">player<span class="accent">_</span></h1>
<p class="sub">oz's own music, every play counted.<br/>
1231 tracks &middot; 626 soundcloud &middot; 605 suno &middot; <a href="/recaps/">recaps</a> &middot; <span class="cyan">a play counts after 30 seconds of listening</span> &middot; tap a group to open it &middot; tap a track to play it here</p>
<input id="filter" type="search" placeholder="filter tracks / artists &hellip;" aria-label="filter tracks" />
</header>
<section id="playlists" hidden>
<h2>playlists</h2>
<div id="pl-create"><input id="pl-name" type="text" placeholder="new playlist name" maxlength="100" aria-label="new playlist name" /><button id="pl-create-btn" type="button">create</button></div>
<ul id="playlist-list"></ul>
<p class="sub" id="pl-empty">no playlists yet — make one, then tap + on any track to add it.</p>
</section>
<section id="upnext" hidden>
<h2>up next</h2>
<p class="sub" id="np-now">nothing playing — tap a track to start.</p>
<ol id="upnext-list"></ol>
</section>
<main>
{''.join(sections)}
</main>
<footer>
<p>audio served from audio.casuconsulto.click &middot; library works with no javascript &middot; <a href="/data.json">data.json</a> &middot; <a href="/recaps/">recaps</a></p>
</footer>
<div id="nowbar" hidden>
<button id="nb-prev" type="button" aria-label="previous">&larr;</button>
<button id="nb-play" type="button">play</button>
<button id="nb-next" type="button" aria-label="next">&rarr;</button>
<span class="np-title"><a id="nb-title" href="/">nothing playing</a></span>
<span class="jp-time"><span id="nb-elapsed">0:00</span> / <span id="nb-total">0:00</span></span>
<input id="nb-seek" class="jp-seek" type="range" min="0" max="0" step="1" value="0" aria-label="seek" />
</div>
<audio id="player" preload="metadata"></audio>
<script src="/assets/index-player.js"></script>
<script>
(function(){{
  var f=document.getElementById('filter');
  f.addEventListener('input',function(){{
    var q=f.value.trim().toLowerCase();
    document.querySelectorAll('details.group').forEach(function(sec){{
      var hit=false;
      sec.querySelectorAll('li').forEach(function(li){{
        var show=!q || li.getAttribute('data-title').indexOf(q)>-1;
        li.style.display=show?'':'none'; if(show) hit=true;
      }});
      sec.style.display=hit?'':'none';
      sec.open=!!q && hit;
    }});
  }});
}})();
</script>
</body>
</html>
"""
with open(os.path.join(SRC, "index.html"), "w") as f:
    f.write(index_html)

# ---- recaps shell ------------------------------------------------------
recaps_html = head("recaps — player", "year-end recaps: top tracks, top artists, total plays and minutes.", SITE + "/recaps/", OG) + """<body>
<a class="back" href="/">&larr; library</a>
<h1>recaps<span class="accent">_</span></h1>
<p class="sub">every play, counted. pick a year.</p>
<p>
<label for="year">year</label>
<select id="year">
<option value="2026" selected>2026</option>
<option value="all">all time</option>
</select>
</p>
<div id="stats"><p class="sub">loading&hellip;</p></div>
<script src="/assets/recaps.js"></script>
</body>
</html>
"""
os.makedirs(os.path.join(SRC, "recaps"), exist_ok=True)
with open(os.path.join(SRC, "recaps/index.html"), "w") as f:
    f.write(recaps_html)

# ---- track pages -------------------------------------------------------
for t in tracks:
    d = os.path.join(SRC, "track", t["slug"])
    os.makedirs(d, exist_ok=True)
    src_tag = "soundcloud" if t["source"] == "soundcloud" else f"suno / {t['suno_group']}"
    prev_link = f'<a href="/track/{t["prev_slug"]}/">&larr; prev</a>' if t["prev_slug"] else '<span class="sub">&larr; prev</span>'
    next_link = f'<a href="/track/{t["next_slug"]}/">next &rarr;</a>' if t["next_slug"] else '<span class="sub">next &rarr;</span>'
    desc = f"{t['title']} — {t['artist']}. {dur(t['duration_ms'])}. {src_tag}."
    page = head(
        f"{t['title']} — {t['artist']} | player",
        desc,
        f"{SITE}/track/{t['slug']}/",
        OG,
    ) + f"""<body data-track-id="{esc(t['id'])}" data-duration-ms="{t['duration_ms']}">
<a class="back" href="/">&larr; library</a> &middot; <a href="/recaps/">recaps</a>
<h1>{esc(t['title'])}</h1>
<p class="meta"><span class="tag">{esc(src_tag)}</span> artist <b>{esc(t['artist'])}</b> &middot; duration <b>{dur(t['duration_ms'])}</b> &middot; <a href="{esc(t['permalink_url'])}">{"soundcloud permalink" if t['source'] == 'soundcloud' else 'suno page'}</a></p>
<audio id="player" preload="metadata" src="{esc(t['audio_url'])}"></audio>
<div class="jp">
<div class="jp-row"><button id="jp-play" type="button">play</button><span class="jp-time"><span id="jp-elapsed">0:00</span> / <span id="jp-total">{dur(t['duration_ms'])}</span></span></div>
<input id="jp-seek" type="range" min="0" max="{t['duration_ms'] // 1000}" step="1" value="0" aria-label="seek" />
</div>
<p class="meta"><a href="{esc(t['audio_url'])}">download / open the mp3 directly</a></p>
<p class="sub" id="play-note">a play counts once you've listened for 30 seconds{" (or heard it through, for tracks under 30 seconds)" if t['duration_ms'] < 30000 else ""} — every second you listen is counted too.</p>
<div id="nowbar">
<button id="pp" type="button">play</button>
<span class="np-title">{esc(t['title'])} — {esc(t['artist'])}</span>
<span>{prev_link}</span>
<span>{next_link}</span>
</div>
<script src="/assets/player.js"></script>
</body>
</html>
"""
    with open(os.path.join(d, "index.html"), "w") as f:
        f.write(page)

print(f"built: {len(tracks)} tracks ({len(sc)} soundcloud, {len(su_v45)} suno v45, {len(su_pub)} suno published)")
print("files:", sum(len(fs) for _, _, fs in os.walk(SRC)))
