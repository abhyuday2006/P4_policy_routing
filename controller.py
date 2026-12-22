import sys
import time
import statistics

sys.path.append("../../utils")
import p4runtime_lib.bmv2
import p4runtime_lib.helper
from p4runtime_lib.switch import ShutdownAllSwitchConnections
from p4.v1 import p4runtime_pb2

NETWORK = {2: "B", 3: "C"}          # s1's output port -> which network


def number(raw):
    return int.from_bytes(raw, "big")


def show(p4info, s1):
    """Ask s1 which rows are in its policy table right now."""
    table_id = p4info.get_tables_id("MyIngress.policy")
    count = 0
    for response in s1.ReadTableEntries(table_id):
        for entity in response.entities:
            row = entity.table_entry
            match = {}
            for m in row.match:
                name = p4info.get_match_field_name("MyIngress.policy", m.field_id)
                match[name] = number(m.ternary.value)
            params = {}
            for p in row.action.action.params:
                name = p4info.get_action_param_name("MyIngress.ipv4_forward", p.param_id)
                params[name] = number(p.value)
            print("TCP port", match["hdr.tcp.dstPort"],
                  "-> network", NETWORK[params["port"]],
                  "(priority", str(row.priority) + ")")
            count += 1
    if count == 0:
        print("policy table is empty")

PORTS = {"B": ("08:00:00:00:02:00", 2),   # network: (next MAC, s1 port)
         "C": ("08:00:00:00:03:00", 3)}


def web_row(p4info, network):
    """The web policy row, pointing at the chosen network."""
    mac, port = PORTS[network]
    return p4info.buildTableEntry(
        table_name="MyIngress.policy",
        match_fields={"standard_metadata.ingress_port": [1, 511],
                      "hdr.ipv4.dstAddr": ["10.0.4.4", "255.255.255.255"],
                      "hdr.tcp.dstPort": [80, 65535]},
        action_name="MyIngress.ipv4_forward",
        action_params={"dstAddr": mac, "port": port},
        priority=10)


def set_web(p4info, s1, network,quiet=False):
    """Change the existing web row in one step (MODIFY)."""
    request = p4runtime_pb2.WriteRequest()
    request.device_id = s1.device_id
    request.election_id.low = 1
    update = request.updates.add()
    update.type = p4runtime_pb2.Update.MODIFY
    update.entity.table_entry.CopyFrom(web_row(p4info, network))
    s1.client_stub.Write(request)
    if not quiet:
    	print("web traffic now goes via", network)

def bench(p4info, s1, runs=50):
    """Flip the web rule B <-> C many times and time each change."""
    times = []
    for i in range(runs + 1):
        network = "C" if i % 2 == 0 else "B"
        start = time.perf_counter()
        set_web(p4info, s1, network, quiet=True)
        times.append((time.perf_counter() - start) * 1000)
    times = times[1:]                      # drop the first, warm-up run
    set_web(p4info, s1, "B", quiet=True)   # leave web on B, as before

    with open("results.csv", "w") as f:
        f.write("run,ms\n")
        for i, ms in enumerate(times, 1):
            f.write("%d,%.3f\n" % (i, ms))

    p95 = statistics.quantiles(times, n=20)[18]
    print("runs:   ", len(times))
    print("median: %.2f ms" % statistics.median(times))
    print("p95:    %.2f ms" % p95)
    print("max:    %.2f ms" % max(times))
    print("saved results.csv")

p4info = p4runtime_lib.helper.P4InfoHelper("build/sdx.p4.p4info.txtpb")
s1 = p4runtime_lib.bmv2.Bmv2SwitchConnection(
    name="s1", address="127.0.0.1:50051", device_id=0)
s1.MasterArbitrationUpdate()        # "I'm the controller in charge"

if len(sys.argv) == 3 and sys.argv[1] == "web":
    set_web(p4info, s1, sys.argv[2].upper())

if len(sys.argv) == 2 and sys.argv[1] == "bench":
    bench(p4info, s1)

show(p4info, s1)
ShutdownAllSwitchConnections()
