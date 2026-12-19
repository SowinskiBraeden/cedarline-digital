"""Project OSM water onto the road map's coordinates.

Outputs (in the scratchpad):
  mask_src.svg  - rivers filled white + coastline as barrier lines, on black; flood-fill the sea
                  from a Strait seed afterwards to get the full water mask.
  edges.json    - candidate shoreline polylines in svg units: coastline ways, plus every
                  river-polygon member way (filtered later against the mask, since river
                  polygons are split by artificial lines across the water).
"""
import json, math, sys
S = sys.argv[1]
P = json.load(open(S + '/proj.json'))
d = json.load(open(S + '/osm/water.json'))

def proj(n):
    lon, lat = n['lon'], n['lat']
    return (P['sx']*lon + P['tx'],
            P['sy']*-math.degrees(math.log(math.tan(math.pi/4 + math.radians(lat)/2))) + P['ty'])

# Mask canvas: inside the fetched bbox so the coastline (clipped at the bbox) can't leak.
lon0, lon1, lat0, lat1 = -123.44, -122.51, 49.01, 49.49
x0, y1 = proj({'lon': lon0, 'lat': lat0}); x1, y0 = proj({'lon': lon1, 'lat': lat1})
SCALE = 3  # px per svg unit
W, H = int((x1-x0)*SCALE), int((y1-y0)*SCALE)

coast, river_ways, rings = [], [], []
for e in d['elements']:
    t = e.get('tags', {})
    if e['type'] == 'way' and 'geometry' in e:
        pts = [proj(n) for n in e['geometry'] if n]
        if t.get('natural') == 'coastline':
            coast.append(pts)
        else:
            river_ways.append(pts)
            if len(pts) > 3 and pts[0] == pts[-1]: rings.append(pts)
    elif e['type'] == 'relation':
        members = [[proj(n) for n in m['geometry'] if n] for m in e.get('members', [])
                   if m.get('type') == 'way' and m.get('geometry')]
        river_ways += members
        # assemble member ways into closed rings by joining matching endpoints
        pool = [m for m in members if len(m) > 1]
        while pool:
            ring = pool.pop(0)
            changed = True
            while ring[0] != ring[-1] and changed:
                changed = False
                for i, m in enumerate(pool):
                    if m[0] == ring[-1]: ring = ring + m[1:]
                    elif m[-1] == ring[-1]: ring = ring + m[::-1][1:]
                    elif m[-1] == ring[0]: ring = m + ring[1:]
                    elif m[0] == ring[0]: ring = m[::-1] + ring[1:]
                    else: continue
                    pool.pop(i); changed = True; break
            if len(ring) > 3: rings.append(ring)

def tf(p): return f"{(p[0]-x0)*SCALE:.1f},{(p[1]-y0)*SCALE:.1f}"
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}"><rect width="100%" height="100%" fill="#000"/>']
out.append('<path fill="#fff" fill-rule="evenodd" stroke="#fff" stroke-width="1" d="' +
           " ".join("M" + " L".join(tf(p) for p in r) + "Z" for r in rings) + '"/>')
out.append('<path fill="none" stroke="#808080" stroke-width="2" d="' +
           " ".join("M" + " L".join(tf(p) for p in c) for c in coast) + '"/>')
out.append('</svg>')
open(S + '/mask_src.svg', 'w').write("\n".join(out))
json.dump({"x0": x0, "y0": y0, "scale": SCALE, "W": W, "H": H, "coast": coast, "river": river_ways},
          open(S + '/edges.json', 'w'))
print(f"mask {W}x{H}px covering svg x {x0:.0f}..{x1:.0f} y {y0:.0f}..{y1:.0f}; "
      f"{len(coast)} coastline ways, {len(rings)} river rings, {len(river_ways)} river ways")
