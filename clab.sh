#!/bin/sh
# Runs Containerlab inside Docker, so nothing extra is installed on macOS.
# Example: ./clab.sh deploy -t labs/01-two-routers/topology.clab.yml
set -eu
cd "$(dirname "$0")"

tty=""
if [ -t 0 ] && [ -t 1 ]; then tty="-it"; fi

# Containerlab needs privileged access to Docker's Linux VM to wire up links.
exec docker run --rm $tty --privileged --network host --pid host \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v /var/run/netns:/var/run/netns \
  -v /var/lib/docker/containers:/var/lib/docker/containers \
  -v "$PWD:$PWD" -w "$PWD" \
  --entrypoint containerlab \
  ghcr.io/srl-labs/clab:0.83.0 "$@"
