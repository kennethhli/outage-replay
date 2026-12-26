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

Then, from this folder, start the live map and open http://localhost:8080:

```sh
./map.py
```

The buttons on the page break and repair the lab. To do it all from the
terminal instead, leave `./watch.py` running and use a second one for the rest:

```sh
./break.sh          # shut down the backbone
./repair.sh         # bring it back
./safeguard.sh on   # unhealthy DNS sites stay reachable as a last resort
./safeguard.sh off  # unhealthy DNS sites withdraw their route, like 2021
```

## The live map

`map.py` reads the routers about once a second and only needs Python. The paths
on the map come from following each router's real routing table, one hop at a
time, starting from the users. If a router has no way forward, the map marks
where the traffic gets dropped.

It shows the way there, not the way back. Whether things actually work comes
from real DNS lookups and page loads, the same ones `watch.py` does.

It only listens on this computer, and the buttons can only run the scripts in
this folder.

## The pre-check

`break.sh` runs with no checks, like 2021. `change.py` looks at a change first:

```sh
./change.py changes/whole-backbone.txt  # blocked, every DNS site would lose the data center
./change.py changes/one-site.txt        # warning, needs --accept-risk to go ahead
./change.py changes/one-link.txt        # allowed, there is another path
```

Add `--check` to look without changing anything, and use `./repair.sh` to undo.
It asks the routers which ports are already down, so a change that is normally
fine still gets blocked if it would cut the last path.

The one-site change needs `--accept-risk` because it leaves no backup. If the
other site fails too, everything is down.

It only follows the cables. It does not check OSPF, BGP, or link capacity, and
it only covers links inside the company.

## The bug I found while testing

Cutting off one site was supposed to be harmless, but only 7 of 20 users could
still load the website. edge1 had lost the data center but kept announcing
10.50.0.0/16, so the ISP kept sending it users and it dropped their traffic.
`watch.py` said everything was fine because it only tested from one user.

Two things fixed it:

- The edges now also announce the website's own route, 10.50.80.0/24, but only
  while OSPF has it. When edge1 loses it, the ISP sends everyone to edge2.
- `watch.py` now loads the page as 20 different users.

With one site cut off it is now 20 of 20, after a couple of seconds of failures
while the routers catch up.

## What is different from the real outage

- One data center and two DNS sites, instead of a global network.
- Meta has not published its health check rules or the exact command. The ones
  here are made up, with short timers so the outage takes seconds.
- Meta's audit tool should have blocked the command but had a bug. Meta has not
  said how it worked, so `change.py` is my own version of the idea.
- There is no remote access failure, traffic surge, or power problem.
