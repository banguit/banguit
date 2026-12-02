#!/usr/bin/env python3
"""Builds the animated SVGs for the github.com/banguit profile README.

GitHub shows a README's SVGs as images, where web fonts and scripts don't load. So every
letter here is an outline drawn from JetBrains Mono or Inter (both SIL OFL 1.1), and the
motion is CSS and SMIL inside each file. The hero plays its story once: a terminal opens an
ssh session to the homelab rack and runs a few commands. Then quiet loops keep going (the
rack's fans and LEDs, and the two cats on top). People who turn on reduced motion see the
finished picture, still.

Needs: pip install fonttools uharfbuzz, and the fonts in FONT_DIR (GoLand bundles both).
Run:   python3 src/build.py   (writes assets/*.svg)
Add a project: append it to PROJECTS, run the build, then add its card to README.md.
"""

import math
import os
import random
import re
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONT_DIR = Path(os.environ.get("FONT_DIR", Path.home() / "Applications/GoLand.app/Contents/jbr/Contents/Home/lib/fonts"))

# Midnight ink with a violet-to-cyan aurora, and mint for things that are up.
INK = "#0A0B16"
PANEL = "#0C0E1C"
BAR = "#12152C"
TEXT = "#EDEFFA"
BODY = "#B3B8D6"
MUTED = "#8389AD"
DIM = "#4D5379"
FRAME = "#5A6090"
VIOLET = "#A78BFA"
LAVENDER = "#C4B5FD"
INDIGO = "#818CF8"
CYAN = "#67E8F9"
MINT = "#5EEAD4"
GREEN = "#4ADE80"

NOW = [
    "day job   → HBO Max media engine at Skydance",
    "homelab   → k3s cluster with GPU nodes serving local LLMs",
    "learning  → AI infrastructure, LLM inference, fine-tuning",
    "offline   → dirt bikes and camping with my kids",
]

STACK = [
    "JavaScript · TypeScript · Go · C# / .NET · Node.js · React",
    "Docker · Kubernetes · Linux · PostgreSQL · Redis · Kafka · QuestDB",
]

# rack.txt: what the homelab runs, by role, and the rack unit (from the top) that lights up for each row.
RACK = [
    ("k3s", "self-hosted services", 1),
    ("llm", "Ollama · vLLM", 0),
    ("data", "PostgreSQL · QuestDB · Redis · Kafka · MySQL", 1),
    ("observe", "Prometheus · Grafana · Loki · cAdvisor", 2),
    ("ops", "Docker · Portainer · Consul", 1),
]

PROJECTS = [
    {
        "slug": "trader-farm",
        "name": "Trader Farm",
        "site": "trader.farm",
        "logo": "traderfarm-logo.svg",
        "accent": "#49A660",
        "accent_bright": "#6CC685",
        "accent_warm": "#9E6E37",
        "tagline": ("A screener that ", "shows its work.", "#F0C98A"),
        "about": ["A real-time stock screener for active traders,", "with charts, a watchlist and chat beside it."],
        "tags": [["Go", "TypeScript", "Next.js", "Kubernetes"], ["QuestDB", "PostgreSQL", "Redis", "Kafka"]],
    },
]

# Shared by every file: entrances, and a still picture for reduced motion.
BASE_CSS = """
.rise{animation:rise .9s cubic-bezier(.2,.7,.2,1) backwards}
@keyframes rise{from{opacity:0;transform:translateY(16px)}}
.fade{animation:fade 1s ease backwards}
@keyframes fade{from{opacity:0}}
.k{animation:on .01s linear backwards}
@keyframes on{from{opacity:0}}
@keyframes hold{from{opacity:1}to{opacity:1}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}.motion{display:none}}
"""

# Status LEDs: lg blinks like disk activity, lc breathes.
LED_CSS = (
    ".lg{animation:lg 2s step-end infinite}"
    "@keyframes lg{0%{opacity:1}9%{opacity:.25}13%{opacity:1}41%{opacity:.3}44%{opacity:1}63%{opacity:.22}"
    "66%{opacity:1}88%{opacity:.35}91%{opacity:1}}"
    ".lc{animation:lc 3s ease-in-out infinite alternate}"
    "@keyframes lc{from{opacity:1}to{opacity:.35}}"
)


def ntos(v):
    s = f"{v:.1f}"
    if s.endswith(".0"):
        s = s[:-2]
    return "0" if s == "-0" else s


class Font:
    """One font file, shaped with HarfBuzz into outline paths."""

    def __init__(self, name, features=None):
        path = FONT_DIR / name
        self.tt = TTFont(path)
        self.upem = self.tt["head"].unitsPerEm
        self.cmap = self.tt.getBestCmap()
        self.glyphs = self.tt.getGlyphSet()
        self.hb = hb.Font(hb.Face(hb.Blob(path.read_bytes())))
        self.features = features or {"kern": True, "liga": True}

    def text(self, s, x, baseline, size, tracking=0.0):
        """Returns (path data, advance width) for `s` set at `size` px from (x, baseline)."""
        buf = hb.Buffer()
        buf.add_str(s)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, self.features)
        k = size / self.upem
        pen_x = x
        parts = []
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            pen = SVGPathPen(None, ntos=ntos)
            t = (k, 0, 0, -k, pen_x + pos.x_offset * k, baseline - pos.y_offset * k)
            self.hb.draw_glyph_with_pen(info.codepoint, TransformPen(pen, t))
            parts.append(pen.getCommands())
            pen_x += pos.x_advance * k + tracking * size
        return "".join(parts), pen_x - x - (tracking * size if s else 0)


class Grid:
    """Monospaced glyphs drawn once in <defs> and placed on a character grid with <use>."""

    def __init__(self, font, size, prefix):
        self.font = font
        self.k = size / font.upem
        self.cell = font.tt["hmtx"][font.cmap[ord("a")]][0] * self.k
        self.prefix = prefix
        self.ids = {}
        self.paths = []

    def ref(self, ch):
        if ch not in self.ids:
            pen = SVGPathPen(self.font.glyphs, ntos=ntos)
            k = self.k
            self.font.glyphs[self.font.cmap[ord(ch)]].draw(TransformPen(pen, (k, 0, 0, -k, 0, 0)))
            gid = f"{self.prefix}{len(self.ids)}"
            self.ids[ch] = gid
            self.paths.append(f'<path id="{gid}" d="{pen.getCommands()}"/>')
        return self.ids[ch]

    def use(self, ch, x, attrs=""):
        if ch == " ":
            return ""
        return f'<use href="#{self.ref(ch)}" x="{ntos(x)}"{attrs}/>'

    def defs(self):
        return "".join(self.paths)


class Fonts:
    def __init__(self):
        no_ligatures = {"kern": True, "liga": False, "calt": False}
        self.mono = Font("JetBrainsMono-Regular.ttf", no_ligatures)
        self.mono_bold = Font("JetBrainsMono-Bold.ttf", no_ligatures)
        self.mono_heavy = Font("JetBrainsMono-ExtraBold.ttf", no_ligatures)
        self.sans = Font("Inter-Regular.otf")
        self.sans_semi = Font("Inter-SemiBold.otf")
        self.sans_semi_italic = Font("Inter-SemiBoldItalic.otf")


def runs(font, items, x, baseline, size, tracking=0.0):
    """Sets (text, fill) runs one after another. Returns (svg, width)."""
    out = []
    pen = x
    for text, fill in items:
        d, w = font.text(text, pen, baseline, size, tracking)
        out.append(f'<path d="{d}" fill="{fill}"/>')
        pen += w
    return "".join(out), pen - x


def svg_doc(w, h, css, defs, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">'
        f"<style>{BASE_CSS}{css}</style><defs>{defs}</defs>{body}</svg>\n"
    )


def card_defs(w, h, r, border_stops):
    """Rounded clip, dot grid and gradient border shared by every card."""
    stops = "".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in border_stops)
    return (
        f'<clipPath id="card"><rect width="{w}" height="{h}" rx="{r}"/></clipPath>'
        '<pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">'
        '<circle cx="1.5" cy="1.5" r="1.1" fill="#FFFFFF" fill-opacity=".055"/></pattern>'
        f'<linearGradient id="border" x1="0" y1="0" x2="{w}" y2="{h}" gradientUnits="userSpaceOnUse">{stops}</linearGradient>'
    )


def card_border(w, h, r):
    return (
        f'<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="{r - .75}" '
        'stroke="url(#border)" stroke-width="1.5"/>'
    )


def glow(gid, cx, cy, rad, color, opacity):
    return (
        f'<radialGradient id="{gid}" cx="{ntos(cx)}" cy="{ntos(cy)}" r="{ntos(rad)}" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{color}" stop-opacity="{opacity}"/>'
        f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
    )


def led(x, y, color, cls, dur, delay):
    return (
        f'<g class="{cls}" style="animation-duration:{dur}s;animation-delay:{delay}s">'
        f'<circle cx="{x}" cy="{y}" r="6.5" fill="{color}" fill-opacity=".22"/>'
        f'<circle cx="{x}" cy="{y}" r="2.6" fill="{color}"/></g>'
    )


# ---------------------------------------------------------------- the homelab rack

COS30 = 0.8660254
EDGE = ' stroke="#C4B5FD" stroke-opacity=".2" stroke-linejoin="round"'
RACK_W, RACK_D, PLINTH, UNIT_H = 250, 160, 12, 70
RACK_TOP = PLINTH + 3 * UNIT_H
UNIT_COLORS = (LAVENDER, MINT, CYAN)


def pt(u, s, z):
    """A point of the rack's space (u along the front, s into the depth, z up), measured from its front-left foot."""
    return COS30 * (u + s), 0.5 * (u - s) - z


def face(points, fill, extra=EDGE):
    path = " L".join(f"{ntos(x)} {ntos(y)}" for x, y in points)
    return f'<path d="M{path}Z" fill="{fill}"{extra}/>'


def plane(c, d, origin):
    """A transform that maps a flat drawing onto one of the rack's planes."""
    x, y = origin
    return f"matrix({COS30:.4f} {c} {d} {ntos(x)} {ntos(y)})"


def front_plane(z):
    return plane(".5 0", "1", pt(0, 0, z))


def side_plane(z):
    return plane("-.5 0", "1", pt(RACK_W, 0, z))


TOP_PLANE = plane(f".5 {COS30:.4f}", "-.5", pt(0, 0, RACK_TOP))


def unit_front(i):
    """The front face of unit i, counted from the top."""
    z1 = RACK_TOP - i * UNIT_H
    return [pt(0, 0, z1), pt(RACK_W, 0, z1), pt(RACK_W, 0, z1 - UNIT_H), pt(0, 0, z1 - UNIT_H)]


def panel_frame(w, h):
    """Rack ears with their screws, at both ends of a unit's front panel."""
    screws = "".join(
        f'<circle cx="{x}" cy="{y}" r="2.2" fill="#05060E" stroke="{FRAME}" stroke-opacity=".6"/>'
        for x in (6, w - 6)
        for y in (14, h - 14)
    )
    return f'<rect width="12" height="{h}" fill="#0F1230"/><rect x="{w - 12}" width="12" height="{h}" fill="#0F1230"/>{screws}'


def unit_labels(f, label, sub, color):
    return (
        f'<path d="{f.mono_bold.text(label, 22, 25, 11, 0.14)[0]}" fill="{color}"/>'
        f'<path d="{f.mono.text(sub, 22, 40, 9.5)[0]}" fill="{MUTED}"/>'
    )


def fan(cx, cy, r, dur):
    blade = f"M3 -3C10 -10 {r - 3} -9 {r - 2} -1C{r - 8} 0 10 2 3 3Z"
    blades = "".join(f'<path d="{blade}" transform="rotate({k * 60})"/>' for k in range(6))
    return (
        f'<g transform="translate({cx} {cy})"><circle r="{r}" fill="#080A16" stroke="#2C3160" stroke-width="1.5"/>'
        f'<g class="spin" style="animation-duration:{dur}s" fill="{LAVENDER}" fill-opacity=".5">{blades}</g>'
        f'<circle r="5" fill="#252A52" stroke="{LAVENDER}" stroke-opacity=".5"/>'
        f'<circle r="{r - 3}" stroke="{FRAME}" stroke-opacity=".3"/></g>'
    )


def inference_panel(f, w, h, rng):
    bars = "".join(
        f'<rect class="eq" x="{ntos(22 + i * 7.4)}" y="46" width="4.4" height="15" rx="1" fill="url(#eq)" '
        f'style="transform-origin:{ntos(24.2 + i * 7.4)}px 61px;animation-duration:{rng.uniform(.45, 1.05):.2f}s;'
        f'animation-delay:{-rng.uniform(0, 1):.2f}s"/>'
        for i in range(10)
    )
    return (
        panel_frame(w, h) + unit_labels(f, "INFERENCE", "vLLM · Ollama", LAVENDER) + bars
        + fan(142, 35, 22, 0.8) + fan(190, 35, 22, 1.1)
        + led(229, 22, GREEN, "lg", 1.6, -.3) + led(229, 48, VIOLET, "lc", 2.6, -.8)
    )


def k3s_panel(f, w, h, rng):
    pods = "".join(
        f'<circle class="pod" cx="{22 + i * 8}" cy="55" r="2.3" fill="{MINT}" style="animation-delay:{i * .16:.2f}s"/>'
        for i in range(9)
    )
    bays = []
    for j in range(6):
        x = 96 + j * 21
        bays.append(
            f'<rect x="{x}" y="12" width="18" height="46" rx="2" fill="#0A0C1B" stroke="#2C3160"/>'
            f'<path d="M{x + 4} 20H{x + 14}M{x + 4} 25H{x + 14}" stroke="{FRAME}" stroke-opacity=".7"/>'
            f'<rect class="lg" x="{x + 5}" y="49" width="8" height="3" rx="1" fill="{GREEN}" '
            f'style="animation-duration:{rng.uniform(.9, 2.2):.2f}s;animation-delay:{-rng.uniform(0, 2):.2f}s"/>'
        )
    return (
        panel_frame(w, h) + unit_labels(f, "K3S", "self-hosted", MINT) + pods + "".join(bays)
        + led(229, 22, GREEN, "lg", 2.3, -1.1) + led(229, 48, CYAN, "lc", 3.1, -.4)
    )


SCREEN = (108, 10, 114, 50)


def monitoring_panel(f, w, h, rng):
    sx, sy, sw, sh = SCREEN
    n = 14
    vals = [sy + sh * (.55 + .2 * math.sin(k / n * 4 * math.pi) + rng.uniform(-.12, .12)) for k in range(n)]
    pts = [(sx + sw * k / n, vals[k % n]) for k in range(2 * n + 1)]
    line = "M" + " L".join(f"{ntos(x)} {ntos(y)}" for x, y in pts)
    area = line + f" L{ntos(pts[-1][0])} {sy + sh} L{sx} {sy + sh}Z"
    status, _ = f.mono.text("all fine", sx + 7, sy + 11, 7.5)
    return (
        panel_frame(w, h) + unit_labels(f, "MONITORING", "Grafana · Loki", CYAN)
        + f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="4" fill="#060812" stroke="{CYAN}" stroke-opacity=".3"/>'
        + f'<g clip-path="url(#screen)"><g class="scroll"><path d="{area}" fill="url(#scr)"/>'
        f'<path d="{line}" stroke="{CYAN}" stroke-width="1.4" stroke-linejoin="round"/></g></g>'
        + f'<path d="{status}" fill="{MINT}" fill-opacity=".85"/>'
        + f'<circle class="lg" cx="{sx + sw - 8}" cy="{sy + 8}" r="2" fill="{MINT}" style="animation-duration:1.4s"/>'
        + led(229, 22, GREEN, "lg", 1.9, -.6) + led(229, 48, MINT, "lc", 2.8, -1.3)
    )


def side_vents(d):
    lines = "".join(f"M24 {v}H{d - 24}" for v in (20, 29, 38, 47))
    return f'<path d="{lines}" stroke="#05060E" stroke-opacity=".75" stroke-width="2.4" stroke-linecap="round"/>'


def orange_cat():
    """A ginger tabby asleep in a loaf, facing left. Origin: under the middle of the cat."""
    stripe = ' stroke="#C2410C" stroke-opacity=".55" stroke-linecap="round"'
    return (
        '<g class="breathe">'
        '<path d="M-34 0C-36 -20 -20 -31 0 -31C22 -31 36 -21 36 0Z" fill="url(#ginger)"/>'
        f'<path d="M-3 -30.5q4 6 .5 12M7 -30q4 6 .5 12M17 -27q3.5 5 .5 10M26 -21q3 4 .5 8" stroke-width="2.4"{stripe}/>'
        '<circle cx="-25" cy="-21" r="14" fill="url(#ginger)"/>'
        '<path d="M-37 -27L-35.5 -41L-27 -32.5ZM-23 -34.5L-15.5 -43L-14 -29.5Z" fill="url(#ginger)"/>'
        '<path d="M-35.2 -30.5L-34.6 -37L-30.6 -33ZM-20.5 -34.2L-17 -38.6L-16.6 -32.2Z" fill="#FED7AA" fill-opacity=".85"/>'
        f'<path d="M-29 -33.5l.8 3.5M-25 -34.8v3.6M-21 -33.5l-.8 3.5" stroke-width="1.6"{stripe}/>'
        '<path d="M-32 -19.5q2.6 2.4 5.2 0M-23.2 -19.5q2.6 2.4 5.2 0" stroke="#7C2D12" stroke-width="1.5" stroke-linecap="round"/>'
        '<circle cx="-25" cy="-15" r="1.3" fill="#FB7185"/>'
        "</g>"
        '<g class="tail"><path d="M31 -5C46 -3 45 11 24 10C8 9.5 -6 8 -18 5.5" stroke="url(#ginger-tail)" stroke-width="8" '
        'stroke-linecap="round"/></g>'
    )


def black_cat(wake):
    """A black cat sitting up, facing left, with a violet rim against the dark. Its eyes open at `wake` seconds."""
    shapes = (
        '<path d="M-17 0C-21 -16 -18 -34 -6 -40C6 -44 17 -32 17 -16C17 -8 15 -3 13 0Z"/>'
        '<circle cx="-6" cy="-50" r="13"/>'
        '<path d="M-17 -55L-16 -69L-8 -60ZM-2 -61L4 -70L6 -55Z"/>'
    )
    tail = "M12 -4C28 -3 31 -18 25 -29C22 -35 24 -41 29 -43"
    return (
        f'<g class="swish"><path d="{tail}" stroke="#8B7FD0" stroke-opacity=".8" stroke-width="8" stroke-linecap="round"/>'
        f'<path d="{tail}" stroke="#16131F" stroke-width="5.4" stroke-linecap="round"/></g>'
        f'<g fill="#8B7FD0" fill-opacity=".8" stroke="#8B7FD0" stroke-opacity=".8" stroke-width="2.6" stroke-linejoin="round">{shapes}</g>'
        f'<g fill="url(#black-fur)">{shapes}</g>'
        '<path d="M-15 -55.5L-14.4 -64.5L-10 -59.5ZM-.6 -60.5L3 -66.5L4.2 -57Z" fill="#3B2F4F"/>'
        '<path d="M-13 -45l-8 -1.6M-13 -43.4l-8 .6M1 -45l8 -1.6M1 -43.4l8 .6" stroke="#8B7FD0" stroke-opacity=".55" '
        'stroke-width=".8" stroke-linecap="round"/>'
        f'<path class="lids" style="animation-duration:{wake:.2f}s" d="M-13.2 -50.5q2.6 2 5.2 0M-4 -50.5q2.6 2 5.2 0" '
        'stroke="#6E6390" stroke-width="1.4" stroke-linecap="round"/>'
        f'<g class="eyes" style="animation-delay:{wake:.2f}s"><g class="blink" style="animation-delay:{wake + 1.6:.2f}s">'
        '<ellipse cx="-10.6" cy="-51" rx="2.5" ry="3.1" fill="#E3F56B"/><ellipse cx="-1.4" cy="-51" rx="2.5" ry="3.1" fill="#E3F56B"/>'
        '<ellipse cx="-11" cy="-51" rx=".75" ry="2.4" fill="#1A1A0A"/><ellipse cx="-1.8" cy="-51" rx=".75" ry="2.4" fill="#1A1A0A"/>'
        "</g></g>"
        '<path d="M-7.4 -46.2h2.8l-1.4 1.5Z" fill="#4A3B5E"/>'
    )


def homelab(f, connect, flashes):
    """The three-unit rack from rack.txt with two cats on top, drawn from its front-left foot at (0, 0).

    Each face is drawn flat and mapped onto the box with a matrix, so panels, labels and fans sit in
    the isometric planes. A unit lights up for each (time, unit) in `flashes`, and the black cat wakes
    when the ssh session connects. Returns (defs, css, body, port), where port is the point on the
    rack's front that the session plugs into.
    """
    rng = random.Random(11)
    w, d, uh, zt = RACK_W, RACK_D, UNIT_H, RACK_TOP

    grid = []
    for s in range(-240, 401, 40):
        (x1, y1), (x2, y2) = pt(-280, s, 0), pt(520, s, 0)
        grid.append(f"M{ntos(x1)} {ntos(y1)}L{ntos(x2)} {ntos(y2)}")
    for u in range(-280, 521, 40):
        (x1, y1), (x2, y2) = pt(u, -240, 0), pt(u, 400, 0)
        grid.append(f"M{ntos(x1)} {ntos(y1)}L{ntos(x2)} {ntos(y2)}")
    fx, fy = pt(w / 2, d / 2, 0)
    floor = (
        f'<path d="{"".join(grid)}" stroke="{VIOLET}" stroke-opacity=".16" mask="url(#floor-mask)"/>'
        + face([pt(-16, -16, 0), pt(w + 16, -16, 0), pt(w + 16, d + 16, 0), pt(-16, d + 16, 0)], "#03040A", ' fill-opacity=".6"')
    )

    base = face([pt(w, 0, PLINTH), pt(w, d, PLINTH), pt(w, d, 0), pt(w, 0, 0)], "#080A18") + face(
        [pt(0, 0, PLINTH), pt(w, 0, PLINTH), pt(w, 0, 0), pt(0, 0, 0)], "#0B0D20"
    )
    units = []
    for i, panel in enumerate((inference_panel, k3s_panel, monitoring_panel)):
        z1 = zt - i * uh
        z0 = z1 - uh
        body = (
            face([pt(w, 0, z1), pt(w, d, z1), pt(w, d, z0), pt(w, 0, z0)], "#0D1026")
            + f'<g transform="{side_plane(z1)}">{side_vents(d)}</g>'
            + face(unit_front(i), "#161A37")
            + f'<g transform="{front_plane(z1)}">{panel(f, w, uh, rng)}</g>'
        )
        if i == 0:
            (hx1, hy1), (hx2, hy2) = pt(0, 0, zt), pt(w, 0, zt)
            vents = "".join(f"M40 {s}H210" for s in (118, 126, 134, 142))
            body += (
                face([pt(0, 0, zt), pt(w, 0, zt), pt(w, d, zt), pt(0, d, zt)], "#1F2550")
                + f'<g transform="{TOP_PLANE}"><path d="{vents}" stroke="#05060E" stroke-opacity=".55" stroke-width="2.4" '
                'stroke-linecap="round"/></g>'
                + f'<path d="M{ntos(hx1)} {ntos(hy1)}L{ntos(hx2)} {ntos(hy2)}" stroke="{LAVENDER}" stroke-opacity=".55"/>'
            )
        units.append(f'<g class="drop" style="animation-delay:{.3 + (2 - i) * .16:.2f}s">{body}</g>')
    stack = f'<g class="drop" style="animation-delay:.15s">{base}</g>' + "".join(reversed(units))
    lights = "".join(
        face(unit_front(unit), UNIT_COLORS[unit], f' class="flash" style="animation-delay:{t:.2f}s"') for t, unit in flashes
    )

    # Warm air off the GPUs: small motes rising from the top.
    heat, heat_css = [], []
    for k in range(12):
        x, y = pt(rng.uniform(20, 230), rng.uniform(20, 150), zt)
        dx, dy = rng.uniform(-10, 10), rng.uniform(40, 85)
        heat_css.append(
            f"@keyframes h{k}{{0%{{opacity:0;transform:translate(0,0)}}20%{{opacity:.9}}"
            f"100%{{opacity:0;transform:translate({dx:.1f}px,{-dy:.1f}px)}}}}"
        )
        heat.append(
            f'<rect class="motion" x="{ntos(x - 1.4)}" y="{ntos(y - 1.4)}" width="2.8" height="2.8" rx=".7" '
            f'fill="{rng.choice([MINT, CYAN, LAVENDER])}" '
            f'style="animation:h{k} {rng.uniform(2.2, 3.8):.2f}s ease-out {-rng.uniform(0, 3.8):.2f}s infinite"/>'
        )

    ox, oy = pt(78, 52, zt)
    bx, by = pt(206, 122, zt)
    cats = (
        f'<g class="fade" style="animation-delay:1.05s"><g transform="{TOP_PLANE}">'
        '<ellipse cx="78" cy="52" rx="52" ry="33" fill="#05060E" fill-opacity=".45"/>'
        '<ellipse cx="206" cy="122" rx="30" ry="22" fill="#05060E" fill-opacity=".45"/></g></g>'
        f'<g transform="translate({ntos(ox)} {ntos(oy)}) scale(1.4)"><g class="cat">{orange_cat()}</g></g>'
        f'<g transform="translate({ntos(bx)} {ntos(by)}) scale(1.3)"><g class="cat" style="animation-delay:1.2s">'
        f"{black_cat(connect + .15)}</g></g>"
    )
    zs = []
    for k, (ch, size) in enumerate((("z", 11), ("z", 13), ("Z", 15))):
        d_z, _ = f.mono_bold.text(ch, ox - 24, oy - 74, size)
        zs.append(f'<g class="zzz" style="animation-delay:{1.7 + k * 1.05:.2f}s"><path d="{d_z}" fill="{LAVENDER}"/></g>')

    sx, sy, sw, sh = SCREEN
    big = 'x="-700" y="-800" width="2000" height="1600"'
    defs = (
        glow("lab-glow", fx, fy - 140, 330, "#22D3EE", .14)
        + glow("gpu-glow", *pt(w / 2, d / 2, zt), 220, "#8B5CF6", .22)
        + f'<radialGradient id="floor-fade" cx="{ntos(fx)}" cy="{ntos(fy)}" r="430" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        f'<mask id="floor-mask" maskUnits="userSpaceOnUse" {big}><rect {big} fill="url(#floor-fade)"/></mask>'
        '<linearGradient id="eq" x1="0" y1="46" x2="0" y2="61" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{CYAN}"/><stop offset="1" stop-color="{MINT}"/></linearGradient>'
        f'<linearGradient id="scr" x1="0" y1="{sy}" x2="0" y2="{sy + sh}" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{CYAN}" stop-opacity=".35"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/>'
        "</linearGradient>"
        f'<clipPath id="screen"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="4"/></clipPath>'
        '<linearGradient id="ginger" x1="0" y1="-44" x2="0" y2="0" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#FDBA74"/><stop offset="1" stop-color="#F97316"/></linearGradient>'
        '<linearGradient id="ginger-tail" x1="-18" y1="0" x2="46" y2="0" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#EA580C"/><stop offset="1" stop-color="#FB923C"/></linearGradient>'
        '<linearGradient id="black-fur" x1="0" y1="-70" x2="0" y2="0" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#2A2440"/><stop offset="1" stop-color="#110F19"/></linearGradient>'
    )
    css = (
        ".drop{animation:drop .8s cubic-bezier(.2,.8,.2,1) backwards}"
        "@keyframes drop{from{opacity:0;transform:translateY(-28px)}}"
        ".spin{transform-origin:0 0;animation:spin 1s linear infinite}"
        "@keyframes spin{to{transform:rotate(360deg)}}"
        ".eq{animation:eq .8s ease-in-out infinite}"
        "@keyframes eq{0%,100%{transform:scaleY(.3)}50%{transform:scaleY(1)}}"
        ".pod{animation:pod 2.2s ease-in-out infinite}"
        "@keyframes pod{0%,100%{opacity:.25}20%{opacity:1}45%{opacity:.25}}"
        ".scroll{animation:scroll 6s linear infinite}"
        f"@keyframes scroll{{to{{transform:translateX(-{sw}px)}}}}"
        ".flash{opacity:0;animation:flash .9s ease-out backwards}"
        "@keyframes flash{0%{opacity:0}12%{opacity:.3}100%{opacity:0}}"
        ".cat{transform-origin:0 0;animation:catin .7s cubic-bezier(.2,.9,.3,1.3) 1.05s backwards}"
        "@keyframes catin{from{opacity:0;transform:translateY(-16px) scale(.9)}}"
        ".breathe{transform-origin:0 0;animation:breathe 3.2s ease-in-out infinite}"
        "@keyframes breathe{50%{transform:scale(1.02,1.055)}}"
        ".tail{transform-origin:31px -5px;animation:tail 5s ease-in-out infinite}"
        "@keyframes tail{0%,72%,100%{transform:rotate(0deg)}80%{transform:rotate(-7deg)}88%{transform:rotate(3deg)}}"
        ".swish{transform-origin:12px -4px;animation:swish 3.6s ease-in-out infinite}"
        "@keyframes swish{0%,100%{transform:rotate(0deg)}50%{transform:rotate(10deg)}}"
        ".lids{opacity:0;animation:hold 1s step-end}"
        ".eyes{transform-origin:-6px -51px;animation:open .35s ease-out backwards}"
        "@keyframes open{from{transform:scaleY(.08)}}"
        ".blink{transform-origin:-6px -51px;animation:blink 4.6s ease-in-out infinite}"
        "@keyframes blink{0%,91%,100%{transform:scaleY(1)}94%{transform:scaleY(.1)}}"
        ".zzz{opacity:0;animation:zzz 3.15s ease-out infinite}"
        "@keyframes zzz{0%{opacity:0;transform:translate(0,0)}20%{opacity:.9}100%{opacity:0;transform:translate(16px,-34px)}}"
        + LED_CSS
        + "".join(heat_css)
    )
    body = (
        f'<rect {big} fill="url(#lab-glow)"/>{floor}'
        f'<rect {big} fill="url(#gpu-glow)"/>{stack}{lights}'
        f'<g class="fade" style="animation-delay:1s">{"".join(heat)}</g>{cats}{"".join(zs)}'
    )
    return defs, css, body, pt(6, 0, zt - uh - uh / 2)


# ---------------------------------------------------------------- the terminal

LOCAL_PROMPT = [("~", VIOLET, True), (" % ", MINT, True)]
REMOTE_PROMPT = [("dima@homelab", MINT, True), (":", DIM, False), ("~", VIOLET, True), ("$ ", DIM, False)]


def dots(line, fill):
    out = []
    for i, part in enumerate(line.split(" · ")):
        if i:
            out.append((" · ", DIM, False))
        out.append((part, fill, False))
    return out


def session():
    """The terminal session, line by line: prompts with their commands, then what each prints."""
    lines = []

    def prompt(where, cmd):
        lines.append({"prompt": where, "cmd": cmd})

    def out(items, unit=None):
        lines.append({"runs": items, "unit": unit})

    prompt("local", "ssh dima@homelab")
    out([("Welcome to homelab. Everything is fine.", MUTED, False)])
    prompt("remote", "whoami")
    out([("Dmytro (Dima) Antonenko", TEXT, True), (" · ", DIM, False), ("20 years building software at scale", BODY, False)])
    prompt("remote", "cat now.txt")
    for text in NOW:
        out([(text[:10], CYAN, False), (text[10], VIOLET, False), (text[11:], TEXT, False)])
    prompt("remote", "cat rack.txt")
    for role, what, unit in RACK:
        out([(f"{role:<10}", CYAN, False), ("→", VIOLET, False), (" ", TEXT, False)] + dots(what, TEXT), unit)
    prompt("remote", "cat stack.txt")
    for text in STACK:
        out(dots(text, TEXT))
    prompt("remote", "")
    return lines


def console(f, tx, ty):
    """A terminal window at (tx, ty) that opens an ssh session to the homelab and runs a few commands.

    Returns the window's markup and the story's events: when the session connects, when each command
    travels to the rack, and when the rack's units light up.
    """
    size, lh, bar, pad = 16, 22.5, 36, 22
    reg, bold = Grid(f.mono, size, "r"), Grid(f.mono_bold, size, "b")
    cw = reg.cell
    lines = session()
    prompts = {"local": LOCAL_PROMPT, "remote": REMOTE_PROMPT}

    def width(line):
        if "prompt" in line:
            return sum(len(t) for t, _, _ in prompts[line["prompt"]]) + len(line["cmd"])
        return sum(len(t) for t, _, _ in line["runs"])

    w = int(pad * 2 + max(width(ln) for ln in lines) * cw)
    h = int(bar + 28 + (len(lines) - 1) * lh + 20)
    x0 = tx + pad
    rng = random.Random(5)

    def base(i):
        return ty + bar + 28 + i * lh

    # The story's clock: type a command, send it to the rack, print what comes back.
    t = 1.3
    steps, packets, flashes = [], [], []
    connect = None
    for i, line in enumerate(lines):
        line["t"] = t
        if "prompt" in line:
            plen = sum(len(s) for s, _, _ in prompts[line["prompt"]])
            line["plen"] = plen
            steps.append((t, plen, i))
            if not line["cmd"]:
                continue
            t += 0.5
            line["typed"] = []
            for j in range(len(line["cmd"])):
                line["typed"].append(t)
                steps.append((t, plen + j + 1, i))
                t += rng.uniform(0.045, 0.1)
            t += 0.3
            travel = 0.6 if line["prompt"] == "local" else 0.32
            packets.append((t, travel))
            t += travel
            if line["prompt"] == "local":
                connect = t
                flashes.append((t, 1))
                t += 0.3
            else:
                flashes.append((t, 1))
        else:
            if line["unit"] is not None:
                flashes.append((t, line["unit"]))
                t += 0.16
            else:
                t += 0.07
            if i + 1 < len(lines) and "prompt" in lines[i + 1]:
                t += 0.4
    end = lines[-1]["t"]

    rows = []
    for i, line in enumerate(lines):
        cells = []
        col = 0
        items = prompts[line["prompt"]] if "prompt" in line else line["runs"]
        for text, fill, is_bold in items:
            g = bold if is_bold else reg
            cells.append(f'<g fill="{fill}">' + "".join(g.use(ch, x0 + (col + j) * cw) for j, ch in enumerate(text)) + "</g>")
            col += len(text)
        if "prompt" in line and line["cmd"]:
            typed = "".join(
                reg.use(ch, x0 + (col + j) * cw, f' class="k" style="animation-delay:{line["typed"][j]:.2f}s"')
                for j, ch in enumerate(line["cmd"])
            )
            cells.append(f'<g fill="{TEXT}">{typed}</g>')
        rows.append(f'<g class="k" style="animation-delay:{line["t"]:.2f}s" transform="translate(0 {ntos(base(i))})">{"".join(cells)}</g>')

    # One cursor: it follows the typing, then waits at the last prompt, blinking.
    last = len(lines) - 1
    final_col = lines[-1]["plen"]
    span = end + 0.01
    frames = "".join(
        f"{tm / span * 100:.3f}%{{transform:translate({(c - final_col) * cw:.1f}px,{(row - last) * lh:.1f}px)}}"
        for tm, c, row in steps
    )
    cursor = (
        f'<rect class="cur" x="{ntos(x0 + final_col * cw)}" y="{ntos(base(last) - size * .82)}" '
        f'width="{ntos(cw)}" height="{ntos(size * 1.08)}" rx="1.5" fill="{LAVENDER}" fill-opacity=".85"/>'
    )

    local_title, lw = f.mono.text("zsh", 0, 0, 13)
    remote_title, rw = f.mono.text("dima@homelab: ~", 0, 0, 13)
    title_y = ty + bar / 2 + 4.5
    titles = (
        f'<path class="t-local" style="animation-duration:{connect:.2f}s" transform="translate({ntos(tx + (w - lw) / 2)} {ntos(title_y)})" '
        f'd="{local_title}" fill="{MUTED}"/>'
        f'<g class="k" style="animation-delay:{connect:.2f}s"><path transform="translate({ntos(tx + (w - rw) / 2)} {ntos(title_y)})" '
        f'd="{remote_title}" fill="{MUTED}"/></g>'
    )
    lights = "".join(
        f'<circle cx="{tx + 22 + i * 19}" cy="{ty + bar / 2}" r="5.5" fill="{c}" fill-opacity=".9"/>'
        for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840"))
    )
    defs = (
        '<filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="18"/></filter>'
        f'<clipPath id="window"><rect x="{tx}" y="{ty}" width="{w}" height="{h}" rx="14"/></clipPath>'
        f'<linearGradient id="window-edge" x1="{tx}" y1="{ty}" x2="{tx + w}" y2="{ty + h}" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{VIOLET}" stop-opacity=".55"/><stop offset=".6" stop-color="{INDIGO}" stop-opacity=".2"/>'
        f'<stop offset="1" stop-color="{CYAN}" stop-opacity=".45"/></linearGradient>'
        + reg.defs()
        + bold.defs()
    )
    css = (
        f".cur{{animation:on .01s linear {steps[0][0]:.2f}s backwards,curmove {span:.2f}s step-end forwards,"
        f"blinkcur 1.1s step-end {span:.2f}s infinite}}"
        f"@keyframes curmove{{{frames}}}"
        "@keyframes blinkcur{50%{opacity:0}}"
        ".t-local{opacity:0;animation:hold 1s step-end}"
    )
    body = (
        f'<g class="rise" style="animation-delay:.35s">'
        f'<rect x="{tx}" y="{ty + 22}" width="{w}" height="{h}" rx="14" fill="#000" fill-opacity=".55" filter="url(#soft)"/>'
        f'<g clip-path="url(#window)"><rect x="{tx}" y="{ty}" width="{w}" height="{h}" fill="{PANEL}" fill-opacity=".94"/>'
        f'<rect x="{tx}" y="{ty}" width="{w}" height="{bar}" fill="{BAR}"/>'
        f'<rect x="{tx}" y="{ty + bar}" width="{w}" height="1" fill="#FFFFFF" fill-opacity=".06"/>'
        f"{lights}{titles}</g>"
        f'<rect x="{tx + .75}" y="{ty + .75}" width="{w - 1.5}" height="{h - 1.5}" rx="13.25" stroke="url(#window-edge)" stroke-width="1.5"/>'
        f'{"".join(rows)}{cursor}</g>'
    )
    return {
        "defs": defs, "css": css, "body": body, "w": w, "h": h,
        "connect": connect, "packets": packets, "flashes": flashes, "ssh_y": base(0) - size * .3,
    }


# ---------------------------------------------------------------- hero


def hero(f):
    con = console(f, 60, 300)
    W, H, R = 1280, 300 + con["h"] + 41, 26
    L = 72
    name1, _ = f.mono_heavy.text("Dmytro", L - 4, 118, 72, -0.03)
    name2, n2w = f.mono_heavy.text("Antonenko", L - 4, 190, 72, -0.03)
    sep = (" · ", VIOLET)
    line1, _ = runs(f.sans, [("Full-Stack Engineering", BODY), sep, ("AI Infrastructure Enthusiast", BODY)], L, 238, 19)
    line2, _ = runs(f.sans, [("Distributed Systems", BODY), sep, ("Performance", BODY)], L, 266, 19)
    caret_x = L - 4 + n2w + 12

    lab_defs, lab_css, lab, port = homelab(f, con["connect"], con["flashes"])
    scale, lx, ly = 1.12, 828, 560
    ex, ey = lx + scale * port[0], ly + scale * port[1]
    sx, sy = 60 + con["w"], con["ssh_y"]
    link = f"M{ntos(sx)} {ntos(sy)}C{ntos(sx + 60)} {ntos(sy)} {ntos(ex - 70)} {ntos(ey)} {ntos(ex)} {ntos(ey)}"
    packets = "".join(
        f'<circle class="motion" r="4" fill="{MINT}" opacity="0">'
        f'<set attributeName="opacity" to="1" begin="{t0:.2f}s"/>'
        f'<animateMotion path="{link}" begin="{t0:.2f}s" dur="{dur:.2f}s" fill="freeze" calcMode="spline" keyTimes="0;1" '
        'keySplines=".4 0 .2 1"/>'
        f'<set attributeName="opacity" to="0" begin="{t0 + dur:.2f}s"/></circle>'
        for t0, dur in con["packets"]
    )
    start = con["packets"][0][0]
    connection = (
        f'<path class="link" style="animation-delay:{start:.2f}s,0s" d="{link}" stroke="{MINT}" '
        'stroke-opacity=".55" stroke-width="1.6" stroke-dasharray="2 7" stroke-linecap="round"/>'
        f'<circle class="k" style="animation-delay:{start:.2f}s" cx="{ntos(sx)}" cy="{ntos(sy)}" r="3" fill="{MINT}"/>'
        f'<circle class="k" style="animation-delay:{con["connect"]:.2f}s" cx="{ntos(ex)}" cy="{ntos(ey)}" r="3" fill="{MINT}"/>'
        f"{packets}"
    )

    defs = (
        card_defs(W, H, R, [(0, VIOLET, .55), (.5, CYAN, .22), (1, MINT, .4)])
        + glow("aurora-violet", 250, 30, 620, "#8B5CF6", .30)
        + glow("aurora-cyan", 620, H + 40, 560, "#22D3EE", .14)
        + '<radialGradient id="grid-fade" cx="380" cy="300" r="760" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        f'<mask id="grid-mask"><rect width="{W}" height="{H}" fill="url(#grid-fade)"/></mask>'
        '<linearGradient id="name" x1="66" y1="0" x2="480" y2="0" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{LAVENDER}"/><stop offset=".5" stop-color="{VIOLET}"/>'
        f'<stop offset="1" stop-color="{CYAN}"/></linearGradient>'
        + lab_defs
        + con["defs"]
    )
    css = (
        ".drift1{animation:drift1 14s ease-in-out infinite alternate}"
        "@keyframes drift1{to{transform:translate(70px,26px)}}"
        ".drift2{animation:drift2 17s ease-in-out infinite alternate}"
        "@keyframes drift2{to{transform:translate(-60px,-30px)}}"
        ".caret{animation:blinkcur 1.1s step-end 1.2s infinite}"
        ".link{animation:fade .5s ease-out backwards,dash 1.2s linear infinite}"
        "@keyframes dash{to{stroke-dashoffset:-18}}"
        ".d2{animation-delay:.12s}.d3{animation-delay:.22s}.d4{animation-delay:.32s}.d5{animation-delay:.4s}"
        + lab_css
        + con["css"]
    )
    body = (
        '<g clip-path="url(#card)">'
        f'<rect width="{W}" height="{H}" fill="{INK}"/>'
        f'<rect width="{W}" height="{H}" fill="url(#dots)" mask="url(#grid-mask)"/>'
        f'<rect class="drift1" x="-200" y="-200" width="{W + 400}" height="{H + 400}" fill="url(#aurora-violet)"/>'
        f'<rect class="drift2" x="-200" y="-200" width="{W + 400}" height="{H + 400}" fill="url(#aurora-cyan)"/>'
        f'<g transform="translate({lx} {ly}) scale({scale})">{lab}</g>'
        f"{connection}{con['body']}"
        f'<path class="rise d2" d="{name1}" fill="{TEXT}"/>'
        f'<g class="rise d3"><path d="{name2}" fill="url(#name)"/>'
        f'<rect class="caret" x="{ntos(caret_x)}" y="137" width="20" height="59" rx="2" fill="{CYAN}" fill-opacity=".9"/></g>'
        f'<g class="rise d4">{line1}</g><g class="rise d5">{line2}</g>'
        "</g>"
        + card_border(W, H, R)
    )
    return svg_doc(W, H, css, defs, body)


# ---------------------------------------------------------------- project cards


def price_line(rng, n, x0, x1, y_mid, amp):
    """A quiet line, an alert, a measured rise and a pullback. Returns (points, alert index)."""
    alert = int(n * 0.62)
    ys, y = [], y_mid
    for i in range(n):
        if i < alert:
            y += rng.uniform(-1, 1) * amp * 0.14 + (y_mid - y) * 0.2
        elif i == alert:
            y -= amp * 0.35
        elif i < alert + 7:
            y += -amp * 0.17 + rng.uniform(-1, .8) * amp * .08
        elif i < alert + 11:
            y += amp * 0.08 + rng.uniform(-.6, .8) * amp * .06
        else:
            y += rng.uniform(-1, 1) * amp * .08
        ys.append(y)
    xs = [x0 + (x1 - x0) * i / (n - 1) for i in range(n)]
    return list(zip(xs, ys)), alert


def logo_markup(name):
    svg = (ROOT / "src" / name).read_text()
    return re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S).group(1)


def project_card(f, p):
    """A project's card. Its tags come as rows, one line of chips each, and the card grows to fit them."""
    W, R = 640, 22
    H = 340 + (len(p["tags"]) - 1) * 35
    rng = random.Random(p["slug"])
    pad = 32

    name, _ = f.sans_semi.text(p["name"], 104, 62, 28)
    site, _ = f.mono.text(p["site"], 104, 88, 14)
    lead, tail, tail_color = p["tagline"]
    tagline, lead_w = runs(f.sans_semi, [(lead, TEXT)], pad, 150, 24)
    tagline2, _ = runs(f.sans_semi_italic, [(tail, tail_color)], pad + lead_w, 150, 24)
    about = "".join(f'<path d="{f.sans.text(line, pad, 186 + i * 26, 17.5)[0]}" fill="{BODY}"/>' for i, line in enumerate(p["about"]))

    chips = []
    for r, row in enumerate(p["tags"]):
        x, y = pad, 290 + r * 35
        for tag in row:
            d, w = f.mono.text(tag, x + 11, y + 19, 12.5)
            chips.append(
                f'<g class="rise" style="animation-delay:{.5 + len(chips) * .06:.2f}s">'
                f'<rect x="{ntos(x)}" y="{y}" width="{ntos(w + 22)}" height="27" rx="13.5" fill="#FFFFFF" fill-opacity=".05" '
                f'stroke="#FFFFFF" stroke-opacity=".09"/><path d="{d}" fill="{BODY}"/></g>'
            )
            x += w + 22 + 8

    points, ai = price_line(rng, 46, 352, 606, 252, 46)
    line = "M" + " L".join(f"{ntos(px)} {ntos(py)}" for px, py in points)
    area = line + f" L{ntos(points[-1][0])} 284 L{ntos(points[0][0])} 284 Z"
    ax, ay = points[ai]

    defs = (
        card_defs(W, H, R, [(0, p["accent"], .5), (.5, VIOLET, .2), (1, p["accent_warm"], .45)])
        + glow("c-accent", W - 60, 10, 380, p["accent"], .26)
        + glow("c-warm", 40, H + 40, 330, p["accent_warm"], .16)
        + f'<linearGradient id="c-area" x1="0" y1="200" x2="0" y2="284" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{p["accent_bright"]}" stop-opacity=".3"/>'
        f'<stop offset="1" stop-color="{p["accent_bright"]}" stop-opacity="0"/></linearGradient>'
        '<linearGradient id="c-fade" x1="352" y1="0" x2="452" y2="0" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient>'
        f'<mask id="c-mask"><rect width="{W}" height="{H}" fill="url(#c-fade)"/></mask>'
    )
    css = (
        ".line{stroke-dasharray:1;animation:draw 2.2s cubic-bezier(.45,0,.2,1) .5s backwards}"
        "@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
        ".pop{transform-box:fill-box;transform-origin:center;animation:pop .5s cubic-bezier(.2,.8,.3,1.4) 2.2s backwards}"
        "@keyframes pop{from{opacity:0;transform:scale(.4)}}"
        ".pulse{transform-box:fill-box;transform-origin:center;opacity:0;animation:pulse 2.6s ease-out 2.6s infinite}"
        "@keyframes pulse{0%{opacity:.6;transform:scale(1)}100%{opacity:0;transform:scale(3.2)}}"
    )
    body = (
        '<g clip-path="url(#card)">'
        f'<rect width="{W}" height="{H}" fill="{PANEL}"/>'
        f'<rect width="{W}" height="{H}" fill="url(#dots)" opacity=".7"/>'
        f'<rect width="{W}" height="{H}" fill="url(#c-accent)"/>'
        f'<rect width="{W}" height="{H}" fill="url(#c-warm)"/>'
        '<g mask="url(#c-mask)">'
        f'<path class="fade" style="animation-delay:1.6s" d="{area}" fill="url(#c-area)"/>'
        f'<path class="line" pathLength="1" d="{line}" stroke="{p["accent_bright"]}" stroke-width="2.4" '
        'stroke-linejoin="round" stroke-linecap="round"/></g>'
        f'<g class="pop"><circle cx="{ntos(ax)}" cy="{ntos(ay)}" r="5.5" fill="{p["accent_bright"]}" stroke="{PANEL}" stroke-width="2.5"/></g>'
        f'<circle class="pulse motion" cx="{ntos(ax)}" cy="{ntos(ay)}" r="5.5" stroke="{p["accent_bright"]}" stroke-width="1.8"/>'
        f'<g class="rise"><g transform="translate({pad} 30) scale({58 / 1024:.6f})">{logo_markup(p["logo"])}</g>'
        f'<path d="{name}" fill="{TEXT}"/><path d="{site}" fill="{MUTED}"/></g>'
        f'<g class="rise" style="animation-delay:.25s">{tagline}{tagline2}</g>'
        f'<g class="rise" style="animation-delay:.35s">{about}</g>'
        f'{"".join(chips)}'
        "</g>"
        + card_border(W, H, R)
    )
    return svg_doc(W, H, css, defs, body)


def main():
    f = Fonts()
    ASSETS.mkdir(exist_ok=True)
    out = {"hero.svg": hero(f)}
    for p in PROJECTS:
        out[f"project-{p['slug']}.svg"] = project_card(f, p)
    for name, svg in out.items():
        (ASSETS / name).write_text(svg)
        print(f"assets/{name}: {len(svg) // 1024} KB")


if __name__ == "__main__":
    main()
