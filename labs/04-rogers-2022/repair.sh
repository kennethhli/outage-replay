#!/bin/sh
# puts the filter back directly, which the real engineers couldn't do
# ./engineer.py does it the hard way, through the network
set -eu
docker exec clab-rogers-dist1 vtysh -c "configure terminal" -c "route-map TO-CORE permit 10" \
  -c "match ip address prefix-list CORE-ROUTES" >/dev/null
echo "The filter is back."
