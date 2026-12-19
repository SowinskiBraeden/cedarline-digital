"""Generate assets/fiber.svg: fibre bundles running down the Fraser North Arm and Burrard
Inlet, held between the real shorelines, then spraying west into the Strait.

Usage: python3 tools/gen-fiber.py assets/fiber.svg

Coordinates are "render" units: the road map's viewBox (40 60 1100 842) shifted so its
top-left is 0,0. fiber-banks.json holds, per channel, (bank A, bank B) stations from
upstream to the mouth, derived from OpenStreetMap water (see tools/osm-water/). A strand
keeps a fixed fraction across the channel the whole way down."""
import json, math, os, random, sys
random.seed(11)
OX, OY = 40, 60
VB = (-560, -60, 1700, 1020)          # fiber.svg canvas in svg units; reaches past the map's west edge

BANKS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fiber-banks.json')))
FRASER, INLET = BANKS['FRASER'], BANKS['INLET']

def smooth(chan, passes):
    """Average bank stations with their neighbours (ends fixed); evens out pier-edge noise."""
    for _ in range(passes):
        chan = [chan[0]] + [[[(chan[i-1][b][k]+2*chan[i][b][k]+chan[i+1][b][k])/4 for k in (0, 1)] for b in (0, 1)]
                            for i in range(1, len(chan)-1)] + [chan[-1]]
    return chan

INLET = smooth(INLET, 2)

def P(x, y): return f"{x+OX:.1f} {y+OY:.1f}"

def dp(pts, tol):
    """Douglas-Peucker: drop points that don't change the line by more than tol."""
    if len(pts) < 3: return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]
    L = math.hypot(bx-ax, by-ay) or 1e-9
    best, bi = -1, 0
    for i in range(1, len(pts)-1):
        d = abs((bx-ax)*(ay-pts[i][1]) - (ax-pts[i][0])*(by-ay)) / L
        if d > best: best, bi = d, i
    if best <= tol: return [pts[0], pts[-1]]
    return dp(pts[:bi+1], tol)[:-1] + dp(pts[bi:], tol)

def poly(pts):
    s = "M" + P(*pts[0]) + "".join("L" + P(*p) for p in pts[1:])
    (ax, ay), (bx, by) = pts[-2], pts[-1]
    return s, pts[-1], (bx-ax, by-ay)

def cat(pts):
    s = "M" + P(*pts[0])
    for i in range(len(pts)-1):
        p0 = pts[max(i-1, 0)]; p1 = pts[i]; p2 = pts[i+1]; p3 = pts[min(i+2, len(pts)-1)]
        c1 = (p1[0]+(p2[0]-p0[0])/6, p1[1]+(p2[1]-p0[1])/6)
        c2 = (p2[0]-(p3[0]-p1[0])/6, p2[1]-(p3[1]-p1[1])/6)
        s += "C" + P(*c1) + " " + P(*c2) + " " + P(*p2)
    return s, pts[-1], (pts[-1][0]-c2[0], pts[-1][1]-c2[1])

def bundle(chan, n, cloud, exit_bias=(0, 0), spread=(0.15, 0.85)):
    """cloud = (cx, cy, sx, sy): where this bundle's tips gather, left of the hero text."""
    cx, cy, sx, sy = cloud
    out = []
    for _ in range(n):
        f = random.uniform(*spread)                  # share of the channel to fill, off the shore itself
        pts = []
        for (ax, ay), (bx, by) in chan:
            g = f + random.uniform(-.01, .01)
            pts.append((ax+(bx-ax)*g, ay+(by-ay)*g))
        pts = pts[random.randint(0, 3):]             # ragged upstream end
        pts = dp(pts, 0.45)
        s, S, t = poly(pts); tl = math.hypot(*t)
        # exit direction: the channel's heading, nudged (e.g. westward, clear of Point Grey)
        t = (t[0]/tl + exit_bias[0], t[1]/tl + exit_bias[1]); tl = math.hypot(*t); t = (t[0]/tl, t[1]/tl)
        r = random.random()
        k = random.uniform(0.2, 0.6) if r < 0.12 else random.uniform(1.1, 1.35) if r < 0.18 else 1
        # keep the bank order: strands from the upper bank land on the upper side of the cloud
        ex = cx + random.gauss(0, sx); ey = cy + (f - .5) * sy * 2.2 + random.gauss(0, sy * .45)
        ex = S[0] + (ex - S[0]) * k; ey = S[1] + (ey - S[1]) * k
        lim = VB[0] - OX + 25                        # stay on canvas without piling up at the edge
        if ex < lim: ex = lim + random.uniform(0, 110)
        D = math.hypot(ex-S[0], ey-S[1])
        C1 = (S[0]+t[0]*D*.38, S[1]+t[1]*D*.38)       # leave the mouth along the channel...
        C2 = (ex+D*.32, ey+random.uniform(-8, 8))     # ...and arrive heading west
        s += "C" + P(*C1) + " " + P(*C2) + " " + P(ex, ey)
        out.append((s, (ex+OX, ey+OY)))
    return out

fraser = bundle(FRASER, 70, (-330, 395, 150, 95), exit_bias=(-1.2, 0.5))
inlet  = bundle(INLET,  120, (-310, 265, 150, 90), exit_bias=(-0.5, 0.6), spread=(0.08, 0.92))

css = """
.s{stroke:#7f97ff;stroke-width:.5;stroke-opacity:.075}
.p{stroke:#a9b8ff;stroke-opacity:.19;stroke-width:.8;stroke-dasharray:22 3000;stroke-dashoffset:22;animation:run ease-in infinite}
.t{opacity:.35}
.ta{animation:flare ease-out infinite}
@keyframes run{0%{stroke-dashoffset:22}55%,100%{stroke-dashoffset:-1000}}
@keyframes flare{0%,50%{opacity:.35}54%{opacity:.5}74%,100%{opacity:.35}}
@media (prefers-reduced-motion:reduce){.p{display:none}.ta{animation:none}}
"""

def fade_mask(mid, x_from, x_to):
    """Fade a bundle in along its upstream end (svg x from transparent to opaque)."""
    return (f'<linearGradient id="{mid}g" gradientUnits="userSpaceOnUse" x1="{x_from}" y1="0" x2="{x_to}" y2="0">'
            '<stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient>'
            f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="{VB[0]}" y="{VB[1]}" width="{VB[2]}" height="{VB[3]}">'
            f'<rect x="{VB[0]}" y="{VB[1]}" width="{VB[2]}" height="{VB[3]}" fill="url(#{mid}g)"/></mask>')

def layer(strands, n_anim, mask):
    g = [f'<g mask="url(#{mask})">', '<g class="s">'] + [f'<path d="{s}"/>' for s, _ in strands] + ['</g>']
    idx = set(random.sample(range(len(strands)), n_anim)); tips = []
    for i in sorted(idx):
        s, (ex, ey) = strands[i]
        dur = random.uniform(9.2, 14.8); dl = -random.uniform(0, dur)
        st = f'animation-duration:{dur:.2f}s;animation-delay:{dl:.2f}s'
        g.append(f'<path class="p" pathLength="1000" style="{st}" d="{s}"/>')
        tips.append((ex, ey, st))
    for i, (s, (ex, ey)) in enumerate(strands):
        if i not in idx:
            g.append(f'<circle class="t" cx="{ex:.1f}" cy="{ey:.1f}" r="{random.uniform(1.4, 2.3):.1f}" fill="url(#tip)"/>')
    for ex, ey, st in tips:
        g.append(f'<circle class="t ta" cx="{ex:.1f}" cy="{ey:.1f}" r="2.8" fill="url(#tip)" style="{st}"/>')
    return g + ['</g>']

vb = " ".join(map(str, VB))
o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" fill="none" stroke-linecap="round">',
     '<!-- Generated by tools/gen-fiber.py; routes follow OpenStreetMap shorelines (ODbL) -->',
     f'<style>{css.strip()}</style>',
     '<defs><radialGradient id="tip"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="#c9d4ff" stop-opacity=".8"/><stop offset="1" stop-color="#6f8cff" stop-opacity="0"/></radialGradient>',
     fade_mask('mf', 1140, 1050),               # Fraser enters from the map's east edge
     fade_mask('mi', 925, 845),                 # Burrard Inlet starts at Port Moody
     '</defs>']
o += layer(fraser, 14, "mf") + layer(inlet, 20, "mi")
o.append('</svg>')
open(sys.argv[1], 'w').write("\n".join(o) + "\n")

xs = [e[0] for _, e in fraser + inlet]; ys = [e[1] for _, e in fraser + inlet]
print(f"tips x {min(xs):.0f}..{max(xs):.0f}  y {min(ys):.0f}..{max(ys):.0f}  canvas x {VB[0]}..{VB[0]+VB[2]} y {VB[1]}..{VB[1]+VB[3]}", file=sys.stderr)
