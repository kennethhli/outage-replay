#!/bin/sh
# brings the backbone back up
set -eu
for router in bb1 bb2; do
  docker exec "clab-facebook-$router" vtysh -c "configure terminal" \
    -c "interface eth1" -c "no shutdown" \
    -c "interface eth2" -c "no shutdown" \
    -c "interface eth3" -c "no shutdown" >/dev/null
done
echo "The backbone is back up."
