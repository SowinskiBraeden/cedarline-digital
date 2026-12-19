#!/bin/bash
# Fetch OSM roads (for projection fitting) and water/coastline for Metro Vancouver, with backoff.
D=${1:?usage: fetch.sh WORKDIR}/osm; mkdir -p "$D"
BB='49.0,-123.45,49.5,-122.5'
EPS=(https://overpass-api.de/api/interpreter https://overpass.private.coffee/api/interpreter https://maps.mail.ru/osm/tools/overpass/api/interpreter)

fetch() { # name query
  local name=$1 q=$2 wait=15
  for attempt in 1 2 3 4 5 6; do
    for ep in "${EPS[@]}"; do
      curl -sS -A "map-tool/1.0" --max-time 240 "$ep" --data-urlencode "data=$q" -o "$D/$name.tmp" 2>/dev/null
      if head -c 20 "$D/$name.tmp" | grep -q '^{'; then
        mv "$D/$name.tmp" "$D/$name.json"; echo "$name: ok via $ep ($(wc -c <"$D/$name.json") bytes)"; return 0
      fi
      echo "$name: attempt $attempt failed at $ep"
    done
    sleep $wait; wait=$((wait*2))
  done
  echo "$name: gave up"; return 1
}

fetch roads "[out:json][timeout:180];way[\"highway\"~\"^(motorway|trunk)\$\"]($BB);out geom;"
fetch water "[out:json][timeout:180];(way[\"natural\"=\"coastline\"]($BB);nwr[\"natural\"=\"water\"][\"water\"~\"^(river|bay|lagoon|harbour)\$\"]($BB);nwr[\"waterway\"=\"riverbank\"]($BB););out geom($BB);"
