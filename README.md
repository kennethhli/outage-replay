# Outage Replay

Rebuilding famous internet outages on my laptop to see what would have stopped them.

Each lab is a small network of real routers running in containers. I break it the
same way the real one broke, add a fix, break it again and compare.

![The live map: one command takes Facebook off the internet, then the repair brings it back](docs/facebook-map.gif)

*Facebook 2021 on the live map, at 2x speed. The paths come from the routers' own
routing tables.*

## What I found

| Outage | What broke it | What would have stopped it | What wouldn't |
|---|---|---|---|
| [Facebook 2021](labs/02-facebook-2021) | One command shut down the backbone, so the DNS sites took themselves offline too | Checking the command first, which blocks it before it runs | Keeping DNS online. Lookups work, but the website is still down |
| [Verizon and Cloudflare 2019](labs/03-verizon-2019) | A small network's made up routes pulled in Cloudflare's traffic | A route limit, a filter, or RPKI with a size limit | RPKI without the size limit. The bad routes look valid |
| [Rogers 2022](labs/04-rogers-2022) | One deleted filter flooded the core routers until they crashed | A limit on how many routes the core accepts | A separate network for the engineers. It only makes the outage shorter |

Each lab's README has the numbers, how to run it, and what's different from the
real outage.

## Also in here

- **A pre-check** in the Facebook lab that works out what a change would cut off, and refuses to run
  it if that's too much.
- **An AI investigator**, also in the Facebook lab, that reads the router logs and says what broke. It runs
  locally and can't touch the network. On failures I kept out of the tuning, it
  scored 29 out of 36, and that lab's README covers what it got wrong.
- **A small RPKI server and a BGP route feed**, written from scratch in Python.
- **[A first lab](labs/01-two-routers)** with two routers talking BGP, and a packet
  capture of them doing it.

## Run it

You need [Docker](https://www.docker.com/) and Python 3.9 or newer. I've only run
it on a Mac. This starts the Facebook lab and its live map:

```sh
./clab.sh deploy --reconfigure -t labs/02-facebook-2021/topology.clab.yml
cd labs/02-facebook-2021
./map.py
```

Give it a few seconds, then open http://localhost:8080 and press "Run the 2021
command". To shut it down, press Ctrl+C and run this from the top folder:

```sh
./clab.sh destroy -t labs/02-facebook-2021/topology.clab.yml
```

## Built with

[Containerlab](https://containerlab.dev) and [FRRouting](https://frrouting.org) for
the routers (BGP and OSPF), BIND for DNS, Python for everything else, and
[Ollama](https://ollama.com) for the AI. The Python only uses the standard library,
so there's nothing to install for it.

These are tiny versions of huge networks, so they won't match the real outages
exactly.
