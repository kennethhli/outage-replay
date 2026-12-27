# Verizon and Cloudflare, June 2019

DQE, a small internet provider, used a "BGP optimizer" that cuts other people's
address blocks into smaller ones to steer its own traffic. Those made up routes
leaked to its customer Allegheny, which passed them on to Verizon. Verizon
accepted them and told everyone else.

Routers always pick the smallest matching block, so traffic for Cloudflare and
many others went through two small networks that couldn't handle it. It lasted
about two hours, and Cloudflare lost about 15% of its traffic at the worst point.

Sources: Cloudflare's [first post](https://blog.cloudflare.com/how-verizon-and-a-bgp-optimizer-knocked-large-parts-of-the-internet-offline-today/)
and [deep dive](https://blog.cloudflare.com/the-deep-dive-into-how-verizon-and-a-bgp-optimizer-knocked-large-parts-of-the-internet-offline-monday/)

```text
                   att -- att-user
                  /   \
cloudflare -- level3 -- verizon -- vz-user
                  \       |
                  dqe -- allegheny
```

The AS numbers are the real ones, so the leaked path looks the same as it did in
2019: `701 396531 33154 3356 13335`. The addresses are private, and the lab isn't
connected to the internet.

## Run it

Start the lab from the top folder of the project:

```sh
./clab.sh deploy --reconfigure -t labs/03-verizon-2019/topology.clab.yml
```

Then, from this folder, leave `./watch.py` running and use a second terminal:

```sh
./break.sh       # start the leak
./fix.py         # list the fixes
./fix.py rpki    # turn one on, this works during the leak too
./fix.py off
./repair.sh      # stop the leak
```

## Which fixes would have stopped it

`./compare.py` replays the leak once per fix, with 60 page loads from each network:

| Fix | Verizon users | AT&T users | Stopped it? |
|---|---|---|---|
| Nothing, like 2019 | 12 of 60 | 60 of 60 | no |
| Limit how many routes Allegheny can send | 60 of 60 | 60 of 60 | yes, but it closes the session |
| Only accept addresses Allegheny owns | 60 of 60 | 60 of 60 | yes |
| Refuse customer routes that go through another big network | 60 of 60 | 60 of 60 | yes |
| RPKI, with Cloudflare's real /20 limit | 60 of 60 | 60 of 60 | yes |
| RPKI, if Cloudflare had allowed down to a /24 | 11 of 60 | 60 of 60 | **no** |
| DQE marks the routes as not for sharing | 60 of 60 | 60 of 60 | yes |

The failing rows change a little between runs, since it's random which packets
get dropped.

**RPKI alone wasn't enough.** RPKI checks who owns an address block. The
optimizer kept Cloudflare at the end of the path, so the owner looked right. It
only gets caught because Cloudflare also said "nothing smaller than a /20" and
the leaked blocks were /21s. Without that limit, Verizon's router marks the leak
as valid.

**The route limit is a blunt tool.** It drops the whole session, so Allegheny
loses its direct link to Verizon. It stayed reachable here only because it has a
second way in through DQE.

**AT&T was fine the whole time,** because it was already dropping RPKI invalid
routes in 2019. It's set up that way here too.

## How it works

- `dqe/optimizer.py` reads DQE's routes, cuts each /20 in half and announces the
  halves.
- `rpki.py` is a small RPKI server I wrote. It speaks the real protocol
  (RFC 8210) to the routers, but it has a fixed list instead of checking
  signatures.
- `crowd.py` is everyone else's traffic, about 5 Mbit/s. Allegheny's link fits
  1 Mbit/s, so most of it gets dropped, along with the page loads.

`python3 test_lab.py` runs the tests that don't need the lab.

## What is different from the real outage

- Only Cloudflare's routes leak here, 10 blocks cut into 20. The real one hit
  over 2,000 networks.
- The posts don't say exactly how Allegheny was set up. I gave it no filters at
  all, which is enough to cause this.
- Verizon prefers routes from customers here, which is normal for big networks,
  but I don't know its real settings. The leak doesn't need it, since smaller
  blocks win anyway.
- The link speeds are made up. What's real is that the link was too small.
- AT&T is the only other big network here, and it was protected. Plenty of others
  weren't.
