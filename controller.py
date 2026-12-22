import sys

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


def set_web(p4info, s1, network):
    """Change the existing web row in one step (MODIFY)."""
    request = p4runtime_pb2.WriteRequest()
    request.device_id = s1.device_id
    request.election_id.low = 1
    update = request.updates.add()
    update.type = p4runtime_pb2.Update.MODIFY
    update.entity.table_entry.CopyFrom(web_row(p4info, network))
    s1.client_stub.Write(request)
    print("web traffic now goes via", network)


p4info = p4runtime_lib.helper.P4InfoHelper("build/sdx.p4.p4info.txtpb")
s1 = p4runtime_lib.bmv2.Bmv2SwitchConnection(
    name="s1", address="127.0.0.1:50051", device_id=0)
s1.MasterArbitrationUpdate()        # "I'm the controller in charge"

if len(sys.argv) == 3 and sys.argv[1] == "web":
    set_web(p4info, s1, sys.argv[2].upper())

show(p4info, s1)
ShutdownAllSwitchConnections()
