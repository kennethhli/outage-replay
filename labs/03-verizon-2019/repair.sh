#!/bin/sh
# DQE stops sending the made up routes, which is how it ended in 2019
set -eu
docker exec clab-verizon-dqe python3 /lab/optimizer.py off
