#!/bin/sh
# Run in an isolated checkout provisioned with Go, Python, Node, JDK and Ruby.
set -eu
umask 077
cd "$(dirname "$0")/.."
mkdir -p .local/tmp .local/cache
export TMPDIR="$PWD/.local/tmp" GOCACHE="$PWD/.local/cache" PYTHONDONTWRITEBYTECODE=1
go mod verify
unformatted=$(gofmt -l main.go internal)
if [ -n "$unformatted" ]; then
    printf 'Run gofmt on:\n%s\n' "$unformatted" >&2
    exit 1
fi
go vet ./...
go test -race -count=1 ./...
for file in web/*.js; do
    node --input-type=module --check < "$file"
done
node tests/i18n.mjs
node tests/graph_model.mjs
node tests/report_result.mjs
node tests/report_text.mjs
sh fixtures/bh-01/verify.sh
python3 -B -m unittest discover -s adapters -p 'test_*.py' -v
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
python3 -B ci/check_docs.py
