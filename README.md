# Outage Replay

Rebuilding famous internet outages on my laptop to see what would have stopped them.

Each lab recreates an outage with real routing protocols running in containers:
break the network the same way, add a safeguard, break it again, and compare.

- [Facebook 2021](labs/02-facebook-2021): one bad command took down the backbone,
  and DNS went with it
- [Verizon and Cloudflare 2019](labs/03-verizon-2019): a small network's bad
  routes pulled in traffic meant for some of the biggest sites

## Roadmap

- [x] Get two routers talking BGP and look at the packets
- [x] Build a small Facebook-style network: a backbone, two DNS sites, an outside ISP
- [x] Break it on purpose, then try a fix and compare
- [x] Add a live map so you can watch it fail
- [x] Give an AI the logs and see if it can work out what happened
- [x] Verizon/Cloudflare 2019, and test which fixes would have stopped it
- [ ] Rogers 2022

## Tools

Containerlab, FRRouting, BIND, Python, Ansible, Prometheus, and Grafana.

This is a tiny version of a huge network, so it won't match the real outages
exactly. Differences are noted with each scenario.
