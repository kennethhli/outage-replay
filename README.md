# Outage Replay

Rebuilding famous internet outages on my laptop to see what would have stopped them.

In 2021, Facebook disappeared from the internet for hours. This project recreates
that outage with real routing protocols running in containers: break the network
the same way, add a safeguard, break it again, and compare.

## Roadmap

- [x] Get two routers talking BGP and look at the packets
- [x] Build a small Facebook-style network: a backbone, two DNS sites, an outside ISP
- [x] Break it on purpose, then try a fix and compare
- [x] Add a live map so you can watch it fail
- [x] Give an AI the logs and see if it can work out what happened
- [ ] Verizon/Cloudflare 2019 and Rogers 2022

## Tools

Containerlab, FRRouting, BIND, Python, Ansible, Prometheus, and Grafana.

This is a tiny version of a huge network, so it won't match the real outages
exactly. Differences are noted with each scenario.
