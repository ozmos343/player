#!/usr/bin/env python3
"""la.playa themes — generate assets/themes.css from tools/schemes.json.

Terminal schemes: mbadolato/iTerm2-Color-Schemes, one .itermcolors file
each (palettes in tools/schemes.json). Mapping (same as hardchats):
--bg is the scheme background, --text its foreground, --green/--amber/
--pink/--cyan/--red are ansi 2/3/5/6/1, --line is ansi 8 (bright
black), --muted is the foreground dimmed toward the background (never
under 3.5:1), --pane/--pane2 step 7%/13% toward the foreground.
--on-green/--on-cyan/--on-pink (text on the green/cyan/pink buttons)
are whichever of near-black / near-white contrasts more with that
button color, so they stay readable on light and dark grounds.

Player extras (not in hardchats): --row (track-row separators, 5%
toward fg), --line-strong (dashed/emphasis borders, 20% toward fg),
--dim (disabled/dim elements, 35% toward fg), --tint (hover/selected
tint — pane2 on terminal schemes), --tint2 (playing/active tint —
bg 12% toward green, so the playing row keeps its green glow on
every scheme). hub + playa + bbs are hand-set below.

The base :root (defaults: hub theme, see build.py) lives in the CSS
template; this file only holds the per-theme overrides. regenerate,
don't hand-edit.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

def hx(h): return tuple(int(h[i:i+2], 16) for i in (1, 3, 5))
def tohex(rgb): return "#%02x%02x%02x" % tuple(max(0, min(255, round(c))) for c in rgb)
def mix(a, b, t):  # a -> b by t
    ra, ga, ba, rb, gb, bb = *hx(a), *hx(b)
    return tohex((ra + (rb - ra) * t, ga + (gb - ga) * t, ba + (bb - ba) * t))
def lum(h):
    def f(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = hx(h)
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)

def on_color(button):
    # text on a button of this color: near-black or near-white, whichever contrasts more
    return "#04140a" if contrast("#04140a", button) >= contrast("#f8f8f2", button) else "#f8f8f2"

schemes = json.load(open(os.path.join(HERE, "schemes.json")))

def scheme_vars(s):
    bg, fg, ansi = s["bg"], s["fg"], s["ansi"]
    muted = None
    t = 0.30
    while t >= 0:
        cand = mix(fg, bg, t)
        if contrast(cand, bg) >= 3.5:
            muted = cand
            break
        t -= 0.05
    if muted is None:
        muted = fg
    green, cyan, pink = ansi[2], ansi[6], ansi[5]
    return {
        "--bg": bg,
        "--pane": mix(bg, fg, 0.07),
        "--pane2": mix(bg, fg, 0.13),
        "--row": mix(bg, fg, 0.05),
        "--line": ansi[8],
        "--line-strong": mix(bg, fg, 0.20),
        "--dim": mix(bg, fg, 0.35),
        "--text": fg,
        "--muted": muted,
        "--green": green,
        "--amber": ansi[3],
        "--pink": pink,
        "--cyan": cyan,
        "--red": ansi[1],
        "--tint": "var(--pane2)",
        "--tint2": mix(bg, green, 0.12),
        "--on-green": on_color(green),
        "--on-cyan": on_color(cyan),
        "--on-pink": on_color(pink),
    }

# hand-designed themes (not terminal schemes). playa is the player's
# current look, kept exactly as an option the way hardchats kept
# phosphor; hub is the site's visual language and the default. derived
# values (row/line-strong/dim/tint2) use the same mixes as the terminal
# schemes, from each theme's own bg/fg/green — except where noted.
def hand_vars(bg, fg, green, line, text, muted, amber, pink, cyan, red,
              tint, tint2, on_green, on_cyan, on_pink, pane, pane2):
    return {"--bg": bg, "--pane": pane, "--pane2": pane2,
            "--row": mix(bg, fg, 0.05), "--line": line,
            "--line-strong": mix(bg, fg, 0.20), "--dim": mix(bg, fg, 0.35),
            "--text": text, "--muted": muted, "--green": green,
            "--amber": amber, "--pink": pink, "--cyan": cyan, "--red": red,
            "--tint": tint, "--tint2": tint2, "--on-green": on_green,
            "--on-cyan": on_cyan, "--on-pink": on_pink}

EXTRA = {
 "playa": {
   "comment": "la.playa's current look, kept exactly: true black, pale mint text, phosphor green + teal cyan + hot pink. the default before themes existed.",
   # playa keeps every current value verbatim, so the mixes are
   # overridden back to the exact current hexes below.
   "vars": {"--bg": "#050505", "--pane": "#0a0a0a", "--pane2": "#111111", "--row": "#111111", "--line": "#222222", "--line-strong": "#333333", "--dim": "#555555", "--text": "#d8ffe9", "--muted": "#9aa79f", "--green": "#00ff66", "--amber": "#ffb000", "--pink": "#ff00c8", "--cyan": "#00e5d0", "--red": "#ff5d8f", "--tint": "#131a13", "--tint2": "#0d2b18", "--on-green": "#050505", "--on-cyan": "#050505", "--on-pink": "#050505"},
 },
 "hub": {
   "comment": "the hub's own palette, read from projects-hub/assets/site.css: warm off-white ink, gold amber, hot magenta, teal cyan on true black. the global default.",
   "vars": hand_vars("#050505", "#eceade", "#00ff66", "#26261f", "#eceade", "#a3a294", "#e8a020", "#ff00c8", "#00e5d0", "#ff2a00", "#131a13", "#0d2b18", "#04140a", "#04140a", "#04140a", "#0b0b0a", "#0e0e0c"),
 },
 "bbs": {
   "comment": "old-school BBS: deep navy, ANSI brights (white/cyan/magenta/yellow), warm-white text. a palette interpretation, not a replica of any one board.",
   # line-strong is hand-set: the 20% mix comes out darker than --line
   # on navy, and a dashed/emphasis border must read stronger, not weaker.
   "vars": dict(hand_vars("#00002b", "#e8e8d0", "#00ff66", "#2a2a8a", "#e8e8d0", "#8a8ab8", "#ffd700", "#ff00ff", "#00ffff", "#ff5555", "#0a0a55", "#001f32", "#04140a", "#04140a", "#04140a", "#000040", "#0a0a55"), **{"--line-strong": "#3a3a9a"}),
 },
}

VAR_ORDER = ["--bg", "--pane", "--pane2", "--row", "--line", "--line-strong",
             "--dim", "--text", "--muted", "--green", "--amber", "--pink",
             "--cyan", "--red", "--tint", "--tint2", "--on-green",
             "--on-cyan", "--on-pink"]

lines = []
lines.append("/* la.playa themes — generated by tools/generate_themes.py")
lines.append("   terminal schemes: mbadolato/iTerm2-Color-Schemes, one .itermcolors file each")
lines.append("   (palettes in tools/schemes.json). mapping: --bg is the")
lines.append("   scheme background, --text its foreground, --green/--amber/--pink/--cyan/--red")
lines.append("   are ansi 2/3/5/6/1, --line is ansi 8 (bright black), --muted is the foreground")
lines.append("   dimmed toward the background (never under 3.5:1), --pane/--pane2 step 7%/13%")
lines.append("   toward the foreground. --row/--line-strong/--dim step 5%/20%/35% toward the")
lines.append("   foreground. --tint is the hover/selected tint (pane2 on terminal schemes),")
lines.append("   --tint2 the playing/active tint (bg 12% toward green). --on-green/--on-cyan/")
lines.append("   --on-pink (text on the green/cyan/pink buttons) are computed per scheme so")
lines.append("   they stay readable on light and dark grounds.")
lines.append("   playa + hub + bbs are hand-set (see comments). the base :root in style.css")
lines.append("   holds the hub defaults; the hub rule here restates them, so every theme")
lines.append("   is listed in one place. regenerate, don't hand-edit. */")
lines.append("")
for name, spec in EXTRA.items():
    lines.append(f"/* {name}: {spec['comment']} */")
    lines.append(f':root[data-theme="{name}"] {{')
    for k in VAR_ORDER:
        lines.append(f"  {k}: {spec['vars'][k]};")
    lines.append("}")
    lines.append("")
for slug in sorted(schemes):
    s = schemes[slug]
    v = scheme_vars(s)
    lines.append(f"/* terminal / {s['name']} (itermcolors: bg {s['bg']}, fg {s['fg']}) */")
    lines.append(f':root[data-theme="terminal"][data-scheme="{slug}"] {{')
    for k in VAR_ORDER:
        lines.append(f"  {k}: {v[k]};")
    lines.append("}")
    lines.append("")
    print(f"{slug:24s} text/bg {contrast(v['--text'], v['--bg']):5.2f}  muted/bg {contrast(v['--muted'], v['--bg']):5.2f}  on-green/green {contrast(v['--on-green'], v['--green']):5.2f}  on-cyan/cyan {contrast(v['--on-cyan'], v['--cyan']):5.2f}  on-pink/pink {contrast(v['--on-pink'], v['--pink']):5.2f}")

out = os.path.join(ROOT, "assets", "themes.css")
open(out, "w").write("\n".join(lines))
print("\nwrote %s: %d rules" % (out, sum(1 for l in lines if l.startswith(":root"))))
