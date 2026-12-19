#!/bin/bash
# Rebuild the hero map's coastline layer and the fibre routes from OpenStreetMap.
#
#   tools/osm-water/build.sh WORKDIR [--no-fetch]
#
# Steps (WORKDIR holds the downloads and intermediates; nothing large lands in the repo):
#   1. fetch.sh   - Overpass: motorway/trunk roads + coastline/river water around Vancouver
#   2. fit.py     - recover the lon/lat -> SVG transform of assets/vancouver-roads.svg by
#                   fitting the OSM motorways onto its heaviest road layer (ICP)
#   3. water.py   - project the water; rasterise rivers + coastline barriers (mask_src.svg)
#   4. ImageMagick - flood-fill the sea from a Strait seed -> binary water mask (mask.pgm)
#   5. coast.py   - river-bank linework the road map lacks (sea coastline is already drawn
#                   there; stretches the map already traces are skipped to avoid doubled
#                   lines) -> written into assets/vancouver-roads.svg, replacing any previous
#   6. ImageMagick - morphological close to drop thin false-land lines where the coastline
#                   crosses river mouths
#   7. banks.py   - least-cost water centreline + bank rays -> tools/fiber-banks.json
#   8. gen-fiber.py - assets/fiber.svg
# Needs python3 and ImageMagick 7 (magick). Map data (c) OpenStreetMap contributors, ODbL.
set -euo pipefail
W=${1:?usage: build.sh WORKDIR [--no-fetch]}
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd)
mkdir -p "$W"

[[ "${2:-}" == "--no-fetch" ]] || bash "$HERE/fetch.sh" "$W"
python3 -I "$HERE/fit.py" "$ROOT/assets/vancouver-roads.svg" "$W/osm/roads.json" > "$W/proj.json"
python3 -I "$HERE/water.py" "$W"
magick -density 96 "$W/mask_src.svg" -colorspace Gray "$W/mask_src.png"
# seed pixel is open water in the Strait of Georgia (svg ~60,700) for the bbox in water.py
magick "$W/mask_src.png" -colorspace sRGB -type TrueColor -fill '#3050ff' -fuzz 0 \
    -draw "color 954,2925 floodfill" -channel B -separate +channel -threshold 75% -depth 8 "$W/mask.pgm"
python3 -I "$HERE/coast.py" "$W" "$ROOT/assets/vancouver-roads.svg"
python3 -I - "$W/coast_path.txt" "$ROOT/assets/vancouver-roads.svg" <<'EOF'
import re, sys
d = open(sys.argv[1]).read(); f = sys.argv[2]; s = open(f).read()
s = re.sub(r'<!-- Coastline and river shores.*?</svg>', '</svg>', s, flags=re.S)   # drop old layer
layer = ('<!-- Coastline and river shores (c) OpenStreetMap contributors, ODbL -->'
         f'<path stroke-width="0.9" d="{d}"/>')
i = s.rstrip().rfind('</svg>'); open(f, 'w').write(s[:i] + layer + s[i:])
EOF
magick "$W/mask.pgm" -morphology Close Disk:2 -threshold 50% -depth 8 "$W/mask_closed.pgm"
mv "$W/mask.pgm" "$W/mask_open.pgm"; cp "$W/mask_closed.pgm" "$W/mask.pgm"
python3 -I "$HERE/banks.py" "$W"
cp "$W/banks.json" "$ROOT/tools/fiber-banks.json"
python3 -I "$ROOT/tools/gen-fiber.py" "$ROOT/assets/fiber.svg"
echo "done: assets/vancouver-roads.svg coastline, tools/fiber-banks.json, assets/fiber.svg"
