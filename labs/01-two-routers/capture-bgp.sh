#!/bin/sh
# Restarts the BGP session and records it on r1's link to r2.
# Usage: ./labs/01-two-routers/capture-bgp.sh [lab-name]
set -eu
cd "$(dirname "$0")"

router="clab-${1:-two-routers}-r1"
file="bgp-session.pcap"
seconds=20

echo "Recording for $seconds seconds..."
docker exec -i "$router" python3 - eth1 "$seconds" < ../../tools/capture.py > "$file" &
recorder=$!
sleep 2

echo "Restarting the BGP session"
docker exec "$router" vtysh -c 'clear bgp 10.0.12.2'

wait "$recorder"
echo "Saved $PWD/$file"
