#!/bin/sh
# the bad maintenance command, takes down the whole backbone at once
set -eu
for router in bb1 bb2; do
  docker exec "clab-facebook-$router" vtysh -c "configure terminal" \
    -c "interface eth1" -c "shutdown" \
    -c "interface eth2" -c "shutdown" \
    -c "interface eth3" -c "shutdown" >/dev/null
done
echo "The backbone is down."
