#!/bin/sh
# what should a DNS site do when it's unhealthy?
#   off: pull its route (what happened in 2021)
#   on:  keep the route but with a longer AS_PATH, so it's a last resort
# usage: ./safeguard.sh on|off
set -eu
case "${1:-}" in
  on) action="touch" ;;
  off) action="rm -f" ;;
  *) echo "Usage: $0 on|off" >&2; exit 1 ;;
esac
for site in dns1 dns2; do
  docker exec "clab-facebook-$site" $action /tmp/safeguard-on
done
echo "Safeguard is $1."
