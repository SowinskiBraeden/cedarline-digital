"""Recover the lon/lat -> SVG transform used by assets/vancouver-roads.svg by fitting OSM
motorway/trunk geometry onto the map's heaviest road layer (ICP, axis-aligned scale+offset
in Web Mercator). Usage: fit.py roads.svg roads.json -> prints JSON params."""
import json, math, re, sys

svg = open(sys.argv[1]).read()
osm = json.load(open(sys.argv[2]))

def svg_paths(svg):
    out = {}
    for w, d in re.findall(r'<path stroke-width="([\d.]+)" d="([^"]+)"', svg):
        cmds = re.findall(r'([MLml])\s*(-?[\d.]+)[ ,](-?[\d.]+)', d)
        lines, cur = [], None
        for c, x, y in cmds:
            p = (float(x), float(y))
            if c in 'Mm': cur = [p]; lines.append(cur)
            else: cur.append(p)
        out[w] = lines
    return out

def densify(lines, step=2.0):
    pts = []
    for ln in lines:
        for (x1, y1), (x2, y2) in zip(ln, ln[1:]):
            n = max(1, int(math.hypot(x2-x1, y2-y1) / step))
            pts += [(x1+(x2-x1)*i/n, y1+(y2-y1)*i/n) for i in range(n)]
    return pts

def merc(lon, lat):
    return lon, -math.degrees(math.log(math.tan(math.pi/4 + math.radians(lat)/2)))

paths = svg_paths(svg)
heavy = max(paths, key=float)
target = densify(paths[heavy])
src = [merc(n['lon'], n['lat']) for e in osm['elements'] if 'geometry' in e for n in e['geometry']]

# spatial hash for nearest-neighbour on the target
CELL = 8.0
grid = {}
for p in target:
    grid.setdefault((int(p[0]//CELL), int(p[1]//CELL)), []).append(p)
def nearest(q, rmax):
    cx, cy = int(q[0]//CELL), int(q[1]//CELL); r = int(rmax//CELL)+1
    best, bd = None, rmax*rmax
    for i in range(cx-r, cx+r+1):
        for j in range(cy-r, cy+r+1):
            for p in grid.get((i, j), ()):
                d = (p[0]-q[0])**2 + (p[1]-q[1])**2
                if d < bd: bd, best = d, p
    return best, bd

def bbox(ps):
    xs = [p[0] for p in ps]; ys = [p[1] for p in ps]
    return min(xs), min(ys), max(xs), max(ys)

# initial guess: match bounding boxes of the parts that overlap the viewBox region
tb = bbox(target); sb = bbox(src)
sx = (tb[2]-tb[0])/(sb[2]-sb[0]); sy = sx
tx = tb[0]-sx*sb[0]; ty = (tb[1]+tb[3])/2 - sy*(sb[1]+sb[3])/2

def fit_axis(pairs):
    n = len(pairs); mx = sum(a for a, _ in pairs)/n; my = sum(b for _, b in pairs)/n
    var = sum((a-mx)**2 for a, _ in pairs); cov = sum((a-mx)*(b-my) for a, b in pairs)
    s = cov/var; return s, my - s*mx

src_s = src[::2]
for it, rmax in enumerate([120]*6 + [60]*6 + [30]*6 + [12]*8 + [6]*6):
    px, py, dist = [], [], []
    for X, Y in src_s:
        q = (sx*X+tx, sy*Y+ty)
        p, d = nearest(q, rmax)
        if p: px.append((X, p[0])); py.append((Y, p[1])); dist.append(d)
    if len(px) < 50: continue
    sx, tx = fit_axis(px); sy, ty = fit_axis(py)
    # keep aspect locked to Mercator once close (a real map won't stretch one axis)
    s = (sx + sy)/2
    if rmax <= 30:
        tx = sum(b - s*a for a, b in px)/len(px); ty = sum(b - s*a for a, b in py)/len(py); sx = sy = s
def stats(sx, sy, tx, ty):
    ds = []
    for X, Y in src[::3]:
        p, d = nearest((sx*X+tx, sy*Y+ty), 25)
        if p: ds.append(math.sqrt(d))
    ds.sort(); return {"n": len(ds), "median": round(ds[len(ds)//2], 2), "p80": round(ds[int(len(ds)*.8)], 2)}

print("locked aspect", stats(sx, sy, tx, ty), file=sys.stderr)
# final refinement with each axis free, in case the source wasn't plain Mercator
for r in [8, 8, 5, 5, 4, 4, 3, 3]:
    px, py = [], []
    for X, Y in src[::2]:
        p, d = nearest((sx*X+tx, sy*Y+ty), r)
        if p: px.append((X, p[0])); py.append((Y, p[1]))
    sx, tx = fit_axis(px); sy, ty = fit_axis(py)
print("free aspect  ", stats(sx, sy, tx, ty), file=sys.stderr)
print(json.dumps({"sx": sx, "sy": sy, "tx": tx, "ty": ty}))
