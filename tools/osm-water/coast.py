"""Build the thin coastline path for the road map from OSM edges + the water mask.
Usage: coast.py WORKDIR [ROADS_SVG]  -> writes coast_path.txt (one SVG path 'd', svg units).
With ROADS_SVG, shoreline that the existing map already draws (some coastline and coastal
roads are in it) is skipped, so the new layer only fills gaps instead of doubling lines."""
import json, math, re, sys
S = sys.argv[1]
ROADS = sys.argv[2] if len(sys.argv) > 2 else None
NEAR = 12.0         # svg units: shoreline this close to an existing line counts as already drawn
DUP_SHARE = 0.35    # drop a whole shoreline stretch if more than this share of it is already drawn
E = json.load(open(S + '/edges.json'))
x0, y0, K, W, H = E['x0'], E['y0'], E['scale'], E['W'], E['H']

with open(S + '/mask.pgm', 'rb') as f:
    assert f.readline().strip() == b'P5'
    line = f.readline()
    while line.startswith(b'#'): line = f.readline()
    w, h = map(int, line.split()); f.readline()
    px = f.read()
assert (w, h) == (W, H)

def water(x, y):
    i, j = int((x - x0) * K), int((y - y0) * K)
    if not (0 <= i < W and 0 <= j < H): return None
    return px[j * W + i] > 127

VB = (40 - 15, 60 - 15, 1140 + 15, 902 + 15)       # road map viewBox plus a margin
def inside(p): return VB[0] <= p[0] <= VB[2] and VB[1] <= p[1] <= VB[3]

def real_shore(a, b):
    """Land on one side, open water (wider than a creek) on the other."""
    mx, my = (a[0]+b[0])/2, (a[1]+b[1])/2
    dx, dy = b[0]-a[0], b[1]-a[1]; L = math.hypot(dx, dy)
    if L == 0: return False
    nx, ny = -dy/L, dx/L
    for side in (1, -1):
        near = water(mx + side*nx*1.0, my + side*ny*1.0)
        deep = water(mx + side*nx*3.0, my + side*ny*3.0)
        other = water(mx - side*nx*1.0, my - side*ny*1.0)
        if near and deep and other is False: return True
    return False

def dp(pts, tol):
    if len(pts) < 3: return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]
    L = math.hypot(bx-ax, by-ay) or 1e-9
    best, bi = -1, 0
    for i in range(1, len(pts)-1):
        d = abs((bx-ax)*(ay-pts[i][1]) - (ax-pts[i][0])*(by-ay)) / L
        if d > best: best, bi = d, i
    if best <= tol: return [pts[0], pts[-1]]
    return dp(pts[:bi+1], tol)[:-1] + dp(pts[bi:], tol)

# spatial hash of the existing map's line segments (ignoring any earlier coastline layer)
existing = {}
CELL = 12.0
if ROADS:
    src = re.split(r'<!-- Coastline and river shores', open(ROADS).read())[0]
    for d in re.findall(r'<path[^>]* d="([^"]+)"', src):
        cur = None
        for c, x, y in re.findall(r'([ML])\s*(-?[\d.]+)[ ,](-?[\d.]+)', d):
            p = (float(x), float(y))
            if c == 'L' and cur:
                for i in range(int(min(cur[0], p[0])//CELL), int(max(cur[0], p[0])//CELL)+1):
                    for j in range(int(min(cur[1], p[1])//CELL), int(max(cur[1], p[1])//CELL)+1):
                        existing.setdefault((i, j), []).append((cur, p))
            cur = p

def near_existing(q):
    ci, cj = int(q[0]//CELL), int(q[1]//CELL)
    for i in (ci-1, ci, ci+1):
        for j in (cj-1, cj, cj+1):
            for (ax, ay), (bx, by) in existing.get((i, j), ()):
                dx, dy = bx-ax, by-ay
                t = max(0.0, min(1.0, ((q[0]-ax)*dx + (q[1]-ay)*dy) / (dx*dx + dy*dy or 1)))
                if math.hypot(q[0]-ax-t*dx, q[1]-ay-t*dy) <= NEAR: return True
    return False

def duplicate(a, b):
    return bool(existing) and all(near_existing(q) for q in (a, ((a[0]+b[0])/2, (a[1]+b[1])/2), b))

runs = []
# The road map already draws the sea coastline (and offsets from it read as doubled lines),
# so only river banks are added. Coastline ways still shape the water mask upstream.
ncoast = 0
for wi, way in enumerate(E['river']):
    is_coast = False                  # river polygons are split by lines across the water
    cur = []
    for a, b in zip(way, way[1:]):
        if (inside(a) or inside(b)) and (is_coast or real_shore(a, b)):
            if not cur: cur = [a]
            cur.append(b)
        elif cur:
            runs.append(cur); cur = []
    if cur: runs.append(cur)

paths, kept = [], 0
for r in runs:
    seglen = [math.hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(r, r[1:])]
    length = sum(seglen)
    if length < 8: continue
    # decide per stretch, not per segment, so kept shoreline stays continuous (no dashes)
    dup = sum(L for L, (a, b) in zip(seglen, zip(r, r[1:])) if duplicate(a, b))
    if dup > DUP_SHARE * length: continue
    r = dp(r, 0.35); kept += len(r)
    paths.append("M" + "L".join(f"{x:.1f} {y:.1f}".replace(".0 ", " ").replace(".0L", "L") for x, y in r))
d = "".join(paths)
open(S + '/coast_path.txt', 'w').write(d)
print(f"{len(paths)} shoreline runs, {kept} points, {len(d)} bytes")
