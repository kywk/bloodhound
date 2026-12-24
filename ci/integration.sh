#!/bin/sh
# The runner provisions two empty, migrated databases and destroys them after the job.
set -eu
umask 077
cd "$(dirname "$0")/.."
: "${RAGGLE_CHECKOUT:?missing Raggle checkout}"
: "${BH_INDEX_TEST_DSN:?provide a dedicated empty index test database}"
: "${BH_GRAPH_TEST_DSN:?provide a separate empty graph test database}"
test "$BH_INDEX_TEST_DSN" != "$BH_GRAPH_TEST_DSN"
index_connection=$BH_INDEX_TEST_DSN
graph_connection=$BH_GRAPH_TEST_DSN
unset BH_INDEX_TEST_DSN BH_GRAPH_TEST_DSN RAGGLE_DSN DOGSTACK_DSN BH_PREVIEW_DSN BH_CD_DSN
mkdir -p .local/tmp .local/cache
export TMPDIR="$PWD/.local/tmp" GOCACHE="$PWD/.local/cache" PYTHONDONTWRITEBYTECODE=1
go build -o .local/test-server .
BH_TEST_ADMIN_DSN="$index_connection" python3 -B tests/ci_postgres.py -v
BH_TEST_ADMIN_DSN="$graph_connection" BH_TEST_SERVER="$PWD/.local/test-server" \
  python3 -B adapters/postgres_smoke.py -v
