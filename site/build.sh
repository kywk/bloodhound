#!/bin/sh
# Assemble the static GitHub Pages output directory from site/, web/, and fixtures/go-demo/.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-"$ROOT/.local/pages-dist"}

rm -rf "$OUT"
mkdir -p "$OUT/brand" "$OUT/demo/fixtures"
cp -R "$ROOT/site/locales" "$OUT/locales"
cp "$ROOT/web/dogstack-i18n.js" "$OUT/dogstack-i18n.js"
cp "$ROOT/site/brand/login-art.webp" "$OUT/brand/login-art.webp"

cp "$ROOT/site/index.html" "$OUT/index.html"
cp "$ROOT/site/site.css" "$OUT/site.css"
cp "$ROOT/site/frame.css" "$OUT/frame.css"
cp "$ROOT/site/site.js" "$OUT/site.js"
cp "$ROOT/site/preview.js" "$OUT/demo/preview.js"

for asset in mark.svg favicon.svg; do
  cp "$ROOT/web/brand/$asset" "$OUT/brand/$asset"
done

# Stage synthetic-data Live Demo from web/ + fixtures/go-demo/ without modifying web/ source.
cp -R "$ROOT/web/"* "$OUT/demo/"
cp "$ROOT/fixtures/go-demo/catalog.json" "$OUT/demo/fixtures/catalog.json"
cp "$ROOT/fixtures/go-demo/internals.json" "$OUT/demo/fixtures/internals.json"
cp "$ROOT/site/demo-api.js" "$OUT/demo/demo-api.js"

node -e '
const fs = require("fs");
const path = require("path");
const demoDir = process.argv[1];

const { createHash } = require("node:crypto");
const siteDir = path.dirname(demoDir);
const homepage = path.join(siteDir, "index.html");
const html = fs.readFileSync(homepage, "utf8").replace(
  /((?:href|src)=")((?:\.\/)?[\w./-]+\.(?:css|js))"/g,
  (_, prefix, asset) => {
    const content = fs.readFileSync(path.join(siteDir, asset));
    const version = createHash("sha256").update(content).digest("hex");
    return prefix + asset + "?v=" + version + "\"";
  }
);
fs.writeFileSync(homepage, html);

function rewriteHtml(file, entryScript) {
  let html = fs.readFileSync(file, "utf8");
  html = html
    .replaceAll("href=\"/", "href=\"./")
    .replaceAll("src=\"/", "src=\"./")
    .replace(
      `<script src="./${entryScript}" type="module"></script>`,
      `<script src="./demo-api.js"></script>\n  <script src="./${entryScript}" type="module"></script>\n  <script src="./preview.js" type="module"></script>`
    );
  fs.writeFileSync(file, html);
}

rewriteHtml(path.join(demoDir, "index.html"), "app.js");
rewriteHtml(path.join(demoDir, "explore.html"), "explore.js");

for (const name of fs.readdirSync(demoDir)) {
  if (!name.endsWith(".js") || name === "demo-api.js") continue;
  const full = path.join(demoDir, name);
  let js = fs.readFileSync(full, "utf8");
  js = js
    .replaceAll("href=\"/", "href=\"./")
    .replaceAll("src=\"/", "src=\"./")
    .replaceAll("href=\"/explore.html\"", "href=\"./explore.html\"")
    .replaceAll("\x27/explore.html?\x27", "\x27./explore.html?\x27")
    .replaceAll("location.assign(\x27/?\x27", "location.assign(\x27./?\x27")
    .replaceAll("history.pushState(null, \x27\x27, \x27/?\x27", "history.pushState(null, \x27\x27, \x27./?\x27");
  if (name === "report.js") {
    // A tab-triggered analysis must leave focus and scroll with the homepage.
    js = js.replace("$(\x27report-title\x27).focus", "if (window.frameElement?.dataset.view) return;\n    $(\x27report-title\x27).focus");
  }
  if (name === "explore.js") {
    // Open a new case in the full demo instead of nesting it in the graph tab.
    js = js.replace("location.assign(", "openCase(")
      + "\nfunction openCase(url) { (window.frameElement?.dataset.view ? window.parent : window).location.assign(new URL(url, location.href)); }";
  }
  fs.writeFileSync(full, js);
}
' "$OUT/demo"

: > "$OUT/.nojekyll"

for js in "$OUT"/*.js; do
  node --input-type=module --check < "$js"
done

for js in "$OUT/demo"/*.js; do
  if [ "$(basename "$js")" = "demo-api.js" ]; then
    node --check "$js"
  else
    node --input-type=module --check < "$js"
  fi
done

echo "Built GitHub Pages site at $OUT"
