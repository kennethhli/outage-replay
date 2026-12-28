#!/bin/sh
# deletes the filter on dist1, so all 200,000 routes go to the core routers
set -eu
dist1="docker exec clab-rogers-dist1"
if $dist1 test -f /tmp/auto-undo; then
  # ./fix.py undo is on, start the timer before touching anything
  docker exec -d clab-rogers-dist1 sh -c 'sleep 15; vtysh -c "configure terminal" \
    -c "route-map TO-CORE permit 10" -c "match ip address prefix-list CORE-ROUTES"'
fi
$dist1 vtysh -c "configure terminal" -c "route-map TO-CORE permit 10" \
  -c "no match ip address prefix-list CORE-ROUTES" >/dev/null
echo "The filter is gone."
