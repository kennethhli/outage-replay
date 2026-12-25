# Facebook, October 2021

A maintenance command disconnected Facebook's backbone. Its DNS sites could no
longer reach the data centers, so they withdrew their own BGP routes. The DNS
servers were still running, but nobody could reach them.

Sources: [Meta](https://engineering.fb.com/2021/10/05/networking-traffic/outage-details/),
[Cloudflare](https://blog.cloudflare.com/october-2021-facebook-outage/)

```text
user -- isp --+-- edge1 -- bb1 --+
              |     |       |    |
              |    dns1     |   dc1 -- web
              |             |    |
              +-- edge2 -- bb2 --+
                    |
                   dns2
```

- `isp` is AS 65010, the company is AS 65020, and its DNS sites are AS 65053.
- Both DNS sites announce the same address, 10.50.53.53 (anycast).
- The edges always announce 10.50.0.0/16, which covers DNS and the website.
- The backbone (`edge`, `bb`, `dc1`) runs OSPF.

## Run it

Start the lab from the top folder of the project:

```sh
./clab.sh deploy -t labs/02-facebook-2021/topology.clab.yml
```

Then, from this folder, leave `./watch.py` running in one terminal and use a
second one for the rest:

```sh
./break.sh          # shut down the backbone
./repair.sh         # bring it back
./safeguard.sh on   # unhealthy DNS sites stay reachable as a last resort
./safeguard.sh off  # unhealthy DNS sites withdraw their route, like 2021
```

## What is different from the real outage

- One data center and two DNS sites, instead of a global network.
- Meta has not published its health check rules or the exact command. The ones
  here are made up, with short timers so the outage takes seconds.
- Meta's audit tool should have blocked the command but had a bug. This lab has
  no audit tool yet.
- There is no remote access failure, traffic surge, or power problem.
