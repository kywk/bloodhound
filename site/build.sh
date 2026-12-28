#!/bin/sh
# Assemble the static GitHub Pages output directory from site/ and web/brand/.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-"$ROOT/.local/pages-dist"}

rm -rf "$OUT"
mkdir -p "$OUT/brand"

cp "$ROOT/site/index.html" "$OUT/index.html"
cp "$ROOT/site/site.css" "$OUT/site.css"
cp "$ROOT/site/site.js" "$OUT/site.js"
cp "$ROOT/site/demo-data.js" "$OUT/demo-data.js"

for asset in mark.svg favicon.svg chevron.svg login-art.webp; do
  cp "$ROOT/web/brand/$asset" "$OUT/brand/$asset"
done

: > "$OUT/.nojekyll"

for js in "$OUT"/*.js; do
  node --input-type=module --check < "$js"
done

echo "Built GitHub Pages site at $OUT"
