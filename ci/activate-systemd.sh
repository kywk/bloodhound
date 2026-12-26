#!/bin/sh
# Install outside the checkout on the deployment host. Grant restart for this unit only.
set -eu
test -x "$1/bloodhound"
: "${BH_PROBE_CONFIG:?path to a protected curl header config}"
test -f "$BH_PROBE_CONFIG" && test -r "$BH_PROBE_CONFIG" || exit 1
systemctl restart bloodhound.service
for attempt in 1 2 3 4 5; do
    if code=$(curl -q --config "$BH_PROBE_CONFIG" --noproxy '*' --silent --max-time 15 \
        --output /dev/null --write-out '%{http_code}' \
        http://127.0.0.1:8765/api/catalog) && [ "$code" = 200 ]; then
        exit 0
    fi
    sleep 1
done
echo "Bloodhound catalog is not ready" >&2
exit 1
