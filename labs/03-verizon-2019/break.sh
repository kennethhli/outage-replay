#!/bin/sh
# DQE's optimizer starts making up routes, and they leak out through Allegheny
set -eu
docker exec clab-verizon-dqe python3 /lab/optimizer.py on
