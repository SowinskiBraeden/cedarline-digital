"""Derive channel banks for the fibre bundles from the OSM water mask.

1. Downsample the mask to GRID px per render unit and compute each water pixel's distance
   to land (two-pass chamfer).
2. Find the centreline as a least-cost path through water, start to mouth, kept inside a
   corridor around rough seed points; cost favours mid-channel, so the path never hops
   across islands or land.
3. Smooth/resample the path, cast rays across the channel to the shore each side (clamping
   side openings like Indian Arm), and write (bank A, bank B) stations to banks.json.
Render units = svg minus (40, 60)."""
import heapq, json, math, sys
S = sys.argv[1]
E = json.load(open(S + '/edges.json'))
x0, y0, K, W, H = E['x0'], E['y0'], E['scale'], E['W'], E['H']
OX, OY = 40, 60
with open(S + '/mask.pgm', 'rb') as f:
    f.readline(); line = f.readline()
    while line.startswith(b'#'): line = f.readline()
    f.readline(); px = f.read()

def water_hi(x, y):                    # full-res test, render units
    i, j = int((x + OX - x0) * K), int((y + OY - y0) * K)
    if not (0 <= i < W and 0 <= j < H): return True
    return px[j * W + i] > 127

SEEDS = {
    "FRASER": [(1100,412),(1050,440),(1000,465),(950,485),(900,490),(850,490),(800,495),
               (775,520),(745,550),(700,560),(670,575),(635,603),(600,600),(570,575),
               (530,550),(480,535),(420,533),(360,540),(310,550),(275,535),(240,510),
               (200,495),(160,480),(130,465),(105,452),(92,440),(80,430),(66,422)],
    "INLET":  [(880,295),(850,280),(800,260),(750,258),(700,265),(650,268),(600,265),
               (550,260),(500,250),(450,250),(400,245),(350,230),(320,210),(290,195),
               (260,185),(230,175)],
}
GRID = 2.0          # search grid px per render unit
CORRIDOR = {"FRASER": 22.0, "INLET": 48.0}   # max distance (render units) from the seed line;
                                               # the harbour is wide, the North Arm is not
STEP, MAXW = 6.0, 45.0

def seg_dist(p, a, b):
    ax, ay = a; bx, by = b; dx, dy = bx-ax, by-ay
    t = max(0.0, min(1.0, ((p[0]-ax)*dx + (p[1]-ay)*dy) / (dx*dx + dy*dy or 1)))
    return math.hypot(p[0]-ax-t*dx, p[1]-ay-t*dy)

def centreline(seeds, CORRIDOR):
    xs = [p[0] for p in seeds]; ys = [p[1] for p in seeds]
    bx0, by0 = min(xs) - CORRIDOR - 2, min(ys) - CORRIDOR - 2
    gw = int((max(xs) - bx0 + CORRIDOR + 2) * GRID); gh = int((max(ys) - by0 + CORRIDOR + 2) * GRID)
    def to_r(i, j): return (bx0 + (i + .5) / GRID, by0 + (j + .5) / GRID)
    # passable = water and inside the corridor around the seed polyline
    ok = bytearray(gw * gh)
    for j in range(gh):
        for i in range(gw):
            x, y = to_r(i, j)
            if water_hi(x, y) and min(seg_dist((x, y), a, b) for a, b in zip(seeds, seeds[1:])) <= CORRIDOR:
                ok[j*gw + i] = 1
    # chamfer distance to the nearest non-passable pixel
    INF = 1e9; dist = [0.0 if not ok[k] else INF for k in range(gw*gh)]
    for j in range(gh):
        for i in range(gw):
            k = j*gw + i
            if dist[k]:
                if i: dist[k] = min(dist[k], dist[k-1] + 1)
                if j: dist[k] = min(dist[k], dist[k-gw] + 1)
                if i and j: dist[k] = min(dist[k], dist[k-gw-1] + 1.414)
                if j and i < gw-1: dist[k] = min(dist[k], dist[k-gw+1] + 1.414)
    for j in range(gh-1, -1, -1):
        for i in range(gw-1, -1, -1):
            k = j*gw + i
            if dist[k]:
                if i < gw-1: dist[k] = min(dist[k], dist[k+1] + 1)
                if j < gh-1: dist[k] = min(dist[k], dist[k+gw] + 1)
                if i < gw-1 and j < gh-1: dist[k] = min(dist[k], dist[k+gw+1] + 1.414)
                if j < gh-1 and i: dist[k] = min(dist[k], dist[k+gw-1] + 1.414)
    def nearest_ok(p):
        ci, cj = int((p[0]-bx0)*GRID), int((p[1]-by0)*GRID); best = None
        for r in range(0, 40):
            for j in range(cj-r, cj+r+1):
                for i in range(ci-r, ci+r+1):
                    if 0 <= i < gw and 0 <= j < gh and ok[j*gw+i]:
                        d = dist[j*gw+i]
                        if best is None or d > best[0]: best = (d, j*gw+i)
            if best: return best[1]
        raise SystemExit(f"no water near seed {p}")
    src, dst = nearest_ok(seeds[0]), nearest_ok(seeds[-1])
    # least-cost path; stepping cost grows sharply near the shore
    cost = {src: 0.0}; prev = {}; pq = [(0.0, src)]
    nb = [(-1,0,1),(1,0,1),(0,-1,1),(0,1,1),(-1,-1,1.414),(1,-1,1.414),(-1,1,1.414),(1,1,1.414)]
    while pq:
        c, k = heapq.heappop(pq)
        if k == dst: break
        if c > cost.get(k, INF): continue
        i, j = k % gw, k // gw
        for di, dj, w in nb:
            ni, nj = i+di, j+dj
            if 0 <= ni < gw and 0 <= nj < gh:
                nk = nj*gw + ni
                if ok[nk]:
                    nc = c + w * (1 + 30.0 / (dist[nk] ** 2))
                    if nc < cost.get(nk, INF): cost[nk] = nc; prev[nk] = k; heapq.heappush(pq, (nc, nk))
    path = [dst]
    while path[-1] != src: path.append(prev[path[-1]])
    # label land components; small ones not touching the grid edge are islets -> water
    filled = bytearray(ok); seen = bytearray(gw * gh); limit = ISLET_AREA * GRID * GRID
    for k0 in range(gw * gh):
        if ok[k0] or seen[k0]: continue
        comp = [k0]; seen[k0] = 1; edge = False; qi = 0
        while qi < len(comp):
            k = comp[qi]; qi += 1; i, j = k % gw, k // gw
            if i in (0, gw-1) or j in (0, gh-1): edge = True
            for di, dj in ((1,0),(-1,0),(0,1),(0,-1)):
                ni, nj = i+di, j+dj
                if 0 <= ni < gw and 0 <= nj < gh:
                    nk = nj*gw + ni
                    if not ok[nk] and not seen[nk]: seen[nk] = 1; comp.append(nk)
        if not edge and len(comp) < limit:
            for k in comp: filled[k] = 1
    def water(x, y):
        i, j = int((x-bx0)*GRID), int((y-by0)*GRID)
        return 0 <= i < gw and 0 <= j < gh and filled[j*gw + i] == 1
    return [to_r(k % gw, k // gw) for k in reversed(path)], water

def resample(pts, step):
    out = [pts[0]]; carry = 0.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        L = math.hypot(bx-ax, by-ay)
        if L == 0: continue
        d = step - carry
        while d <= L:
            out.append((ax+(bx-ax)*d/L, ay+(by-ay)*d/L)); d += step
        carry = L - (d - step)
    out.append(pts[-1]); return out

def smooth(pts, n):
    for _ in range(n):
        pts = [pts[0]] + [tuple((pts[i-1][k]+2*pts[i][k]+pts[i+1][k])/4 for k in (0, 1))
                          for i in range(1, len(pts)-1)] + [pts[-1]]
    return pts

ISLET_AREA = 30.0   # enclosed land blobs smaller than this (render units^2) count as channel

def march(water, x, y, nx, ny):
    t = 0.0
    while t < MAXW and water(x+nx*t, y+ny*t): t += 0.2
    return t

def stations(path, water):
    centre = resample(smooth(resample(path, 1.0), 6), STEP)
    raw = []
    for i, (x, y) in enumerate(centre):
        a = centre[max(i-1, 0)]; b = centre[min(i+1, len(centre)-1)]
        tx, ty = b[0]-a[0], b[1]-a[1]; L = math.hypot(tx, ty); nx, ny = -ty/L, tx/L
        raw.append((x, y, nx, ny, march(water, x, y, nx, ny), march(water, x, y, -nx, -ny)))
    def med(vals): v = sorted(vals); return v[len(v)//2]
    L = [w[4] for w in raw]; R = [w[5] for w in raw]
    # 1) clamp side openings (Indian Arm etc.) against a wide local median
    L = [min(L[i], 1.5*med(L[max(0, i-16):i+17]) + 1) for i in range(len(L))]
    R = [min(R[i], 1.5*med(R[max(0, i-16):i+17]) + 1) for i in range(len(R))]
    # 2) median filter knocks out one-off pinches/spikes, 3) light moving average
    L = [med(L[max(0, i-3):i+4]) for i in range(len(L))]; R = [med(R[max(0, i-3):i+4]) for i in range(len(R))]
    for _ in range(2):
        L = [L[0]] + [(L[i-1]+2*L[i]+L[i+1])/4 for i in range(1, len(L)-1)] + [L[-1]]
        R = [R[0]] + [(R[i-1]+2*R[i]+R[i+1])/4 for i in range(1, len(R)-1)] + [R[-1]]
    return [((x+nx*l, y+ny*l), (x-nx*r, y-ny*r)) for (x, y, nx, ny, _, _), l, r in zip(raw, L, R)]

out = {}
for name, seeds in SEEDS.items():
    path, water = centreline(seeds, CORRIDOR[name])
    st = stations(path, water)
    if st[-1][0][1] > st[-1][1][1]: st = [(b, a) for a, b in st]   # bank A ends up on top at the mouth
    out[name] = [[[round(a[0], 1), round(a[1], 1)], [round(b[0], 1), round(b[1], 1)]] for a, b in st]
    widths = [math.hypot(a[0]-b[0], a[1]-b[1]) for a, b in st]
    print(f"{name}: path {len(path)} px, {len(st)} stations, width {min(widths):.1f}..{max(widths):.1f}", file=sys.stderr)
json.dump(out, open(S + '/banks.json', 'w'))
