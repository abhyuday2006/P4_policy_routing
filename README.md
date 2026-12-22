# p4-policy-routing

Per-application routing in a P4 data plane, with a Python controller that changes the policy at runtime over P4Runtime.

Two hosts are joined by two possible paths. Web traffic (TCP port 80) from `h1` to `h4` takes path B; all other traffic takes path C. The controller can move web traffic between B and C while the network is running, with no restart or recompile.

I built this to learn P4, BMv2 and P4Runtime.

## Topology

```
                 h2
                 |
            +----s2----+          path B (web)
            |  (B)     |
h1 ---- s1 -+          +- s4 ---- h4 (web server)
        |   |  (C)     |
        |   +----s3----+          path C (everything else, and all replies)
        |        |
   policy here   h3
```

| Link | Ports |
|---|---|
| h1 – s1 | s1 port 1 |
| s1 – s2 (B) | s1 port 2 → s2 port 1 |
| s1 – s3 (C) | s1 port 3 → s3 port 1 |
| s2 – s4 | s2 port 2 → s4 port 2 |
| s3 – s4 | s3 port 2 → s4 port 3 |
| h4 – s4 | s4 port 1 |

Hosts: `h1` 10.0.1.1, `h2` 10.0.2.2, `h3` 10.0.3.3, `h4` 10.0.4.4. The topology is emulated with Mininet; each switch is a BMv2 `simple_switch_grpc` running `sdx.p4`.

## How it works

**Data plane (`sdx.p4`)**

1. **Parser:** Ethernet → IPv4 → TCP.
2. **`policy` table:** ternary match on ingress port, destination IP and TCP destination port, with priorities. Applied first, and only to TCP packets.
3. **`ipv4_lpm` table:** normal longest-prefix-match routing on destination IP. Applied only if the policy table had no match.
4. **`ipv4_forward` action:** sets the output port, rewrites source and destination MAC for the next hop, decrements TTL.
5. **Deparser:** emits Ethernet, IPv4 and TCP.

So a packet from `h1` to `h4:80` matches the policy row and goes out of s1 port 2 (B). A packet to `h4:8080` misses the policy table, falls through to `ipv4_lpm`, and goes out of port 3 (C). Replies from `h4` are routed by `ipv4_lpm` and return via C.

**Control plane**

- `make_rows.py` generates each switch's initial table entries (`s*-runtime.json`), which are loaded at startup.
- `controller.py` connects to s1 over P4Runtime (gRPC, port 50051) and can:
  - read and print the current policy table,
  - change the web rule between B and C with a single P4Runtime `MODIFY`, so there is no moment when the rule is missing,
  - benchmark how long a policy change takes.

## Running it

This folder is meant to sit inside the [p4lang/tutorials](https://github.com/p4lang/tutorials) repository at `exercises/<this-folder>`, because the Makefile uses `../../utils` from there. I used the prebuilt P4 tutorials VM (Ubuntu 24.04, aarch64, under UTM).

```bash
python3 make_rows.py     # write the initial table entries
make run                 # compile sdx.p4, start Mininet, load the entries
```

At the `mininet>` prompt, start two web servers on h4 (one line at a time):

```
h4 python3 -m http.server 80 > /dev/null 2>&1 &
h4 python3 -m http.server 8080 > /dev/null 2>&1 &
```

In a second terminal, watch path C for requests to port 80:

```bash
sudo tcpdump -ni s3-eth1 tcp dst port 80
```

In a third terminal, use the controller:

```bash
python3 controller.py            # show the policy table
python3 controller.py web c      # move web traffic to C
python3 controller.py web b      # move it back to B
python3 controller.py bench      # time 50 policy changes
python3 plot.py                  # graph the benchmark
```

Send a request from h1 after each change:

```
h1 curl -s -o /dev/null -w "%{http_code}\n" http://10.0.4.4:80/
```

With web on B, tcpdump on C stays quiet. After `web c`, the requests appear on C. Both cases return `200`.

## Result

![Policy update latency](policy_update_latency.png)

Time for the controller to change the web rule on the running switch, measured from sending the P4Runtime `MODIFY` to the switch acknowledging it, over 50 changes alternating B and C (first run discarded as warm-up):

- Median **0.31 ms**, range 0.26–0.45 ms (run shown above)

**Limits of this number**

- Controller and switch run on the same machine, so there is no network delay between them.
- BMv2 is a software switch in a VM on a laptop. This says nothing about hardware switches.
- The policy table holds one entry. Larger tables may behave differently.
- It measures when the switch accepts the change, not when packets start taking the new path.

## What is mine and what is not

- **From p4lang/tutorials:** the VM, the build and run scripts (`utils/`), the P4Runtime helper library, and the starting point for `sdx.p4` (the `basic` exercise, which I completed first).
- **Written for this project:** the topology, the TCP parsing, the `policy` table and its use before `ipv4_lpm`, the table entries, `controller.py`, the benchmark and the plot.
- I used an AI assistant to learn the concepts and to help write and debug the code. I have worked through and can explain each part.

## Possible next steps

- **Automatic failover:** watch the state of s1's port to B and `MODIFY` the web rule to C when it goes down, then measure the outage seen by a running flow.
- Measure the time until traffic actually moves, not just until the switch accepts the rule.
- More than one policy, and policies spanning several switches.
- Detect silent failures with probe packets instead of relying on port state
