#!/bin/sh
set -eu
exec python3 -B "$(dirname "$0")/service_index.py" spring "$@"
