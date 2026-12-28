# Rogers, July 2022

Rogers was upgrading its network and deleted a filter on a distribution router.
That router normally sent about 10,000 routes into the core. Without the filter
it sent over 900,000, and the core routers crashed within minutes.

Internet, mobile and home phones all used the same core, so they all went down
for more than 12 million people, and many couldn't call 911. The engineers'
management network used that core too, so they were locked out. It took about 14
hours to find the cause.

Sources: the [review done for Canada's regulator](https://crtc.gc.ca/eng/publications/reports/xona2024.htm),
[Cloudflare](https://blog.cloudflare.com/cloudflares-view-of-the-rogers-communications-outage-in-canada),
[Internet Society](https://pulse.internetsociety.org/blog/rogers-outage-what-do-we-know-after-two-months)
and [Wikipedia](https://en.wikipedia.org/wiki/2022_Rogers_Communications_outage)

```text
             internet --- feed (200,000 routes)
            /        \
        dist1        dist2
          |  \      /  |
          |   \    /   |
          |    \  /    |
          |     \/     |
          |     /\     |
          |    /  \    |
        core1        core2
          |            |
          +-- access --+-- user
          +-- phone ---+
          +-- ops -----+   (the engineers)
```

- Rogers is AS 812, its real number. The addresses and routes are made up.
- `dist1` and `dist2` know all 200,000 routes and send about 2,000 to the core.
  That's close to the same 1 to 90 ratio as the real one.
- The core routers have 120 MB of memory. 2,000 routes fit easily, 200,000 don't.

## Run it

The lab needs about 1.5 GB of memory. Start it from the top folder of the project:

```sh
./clab.sh deploy --reconfigure -t labs/04-rogers-2022/topology.clab.yml
```

Give it 20 seconds. Then, from this folder, leave `./watch.py` running and use a
second terminal:

```sh
./break.sh           # delete the filter
./engineer.py        # try to repair it over SSH, like the engineers had to
./repair.sh          # put the filter back directly

./fix.py             # list the fixes
./fix.py management  # turn one on, do this before breaking it
./fix.py off
```

## Which fixes would have helped

`./compare.py` replays the outage once per fix, with an engineer trying to repair
it, and stops after a minute:

| Fix | Internet down | 911 down | Core crashes | |
|---|---|---|---|---|
| Nothing, like 2022 | 57s | 56s | 8 | still down after a minute |
| The core refuses more than 5,000 routes | 0s | 0s | 0 | never went down |
| Engineers get a separate network | 37s | 37s | 4 | engineer fixed it |
| The change undoes itself after 15 seconds | 21s | 20s | 2 | fixed itself |

The crashes are for both core routers together. The two fixes that shorten it
took between 20 and 40 seconds across my runs, depending on whether the core had
just started another reboot.

**Only the limit prevents it.** The core hangs up on `dist1` and keeps going with
`dist2`. The review said the core routers had no limit like this.

**The other two make it shorter.** With no fix, the core reboots, gets flooded
again and crashes every 15 seconds or so. The engineer gets in for a few seconds
each time and gets cut off before finishing.

## How it works

- `feed/feed.py` speaks just enough BGP to announce 200,000 made up routes.
- The memory limit and the crash are real. Linux runs out and kills the router's
  biggest program.
- Linux would keep forwarding packets after that, which a crashed router doesn't
  do. So `core/crash.py` takes the ports down for 8 seconds, like a reboot.
- `engineer.py` uses real SSH from the `ops` machine.

`python3 test_lab.py` runs the tests that don't need the lab.

## A mistake I almost missed

At first the engineer could sometimes repair it with no fix turned on, but only
the first time after starting the lab. The separate management network was
already on. Its config said `shutdown`, but Containerlab plugs the cables in
after the router reads its config, and that turned the ports back on. I only
noticed because I ran the same test several times.

## What is different from the real outage

- Everything is faster. The real reboots and repair took hours, not seconds.
- The engineer needs 20 seconds of steady connection to find the problem. I
  picked that number, so don't read much into the exact times.
- The accounts I found say the routes were too much for the core routers, but not
  exactly which part gave up. Running out of memory is my guess.
- Rogers sent its routes into the core its own way. I used BGP between the
  distribution and core routers.
- Rogers also promised to split mobile and home internet into separate cores. I
  didn't test that one.
