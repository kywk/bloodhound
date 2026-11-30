#!/bin/sh
set -eu

fixture_dir=$(CDPATH= cd "$(dirname "$0")" && pwd)
fixture_build_dir=$(mktemp -d "${TMPDIR:-/tmp}/bloodhound-bh01.XXXXXXXX")
trap 'rm -rf -- "$fixture_build_dir"' 0

javac --release 17 -Xlint:all -Werror -d "$fixture_build_dir" \
    "$fixture_dir"/src/example/bloodhound/bh01/*.java "$fixture_dir"/replay/Replay.java
java -cp "$fixture_build_dir" example.bloodhound.bh01.Replay "$@"
