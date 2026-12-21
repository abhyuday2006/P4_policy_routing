import json

# switch: [(destination IP, next stop's MAC, output port), ...]
ROWS = {
    "s1": [("10.0.1.1", "08:00:00:00:01:11", 1),   # to h1
           ("10.0.4.4", "08:00:00:00:03:00", 3)],  # to h4, via C
    "s2": [("10.0.1.1", "08:00:00:00:01:00", 1),
           ("10.0.4.4", "08:00:00:00:04:00", 2)],
    "s3": [("10.0.1.1", "08:00:00:00:01:00", 1),
           ("10.0.4.4", "08:00:00:00:04:00", 2)],  # your answer: port 2
    "s4": [("10.0.1.1", "08:00:00:00:03:00", 3),   # reply, via C
           ("10.0.4.4", "08:00:00:00:04:44", 1)],  # to h4
}
# switch: [(priority, in port, destination IP, TCP port, next MAC, output port), ...]
# used for exceptions going to the same destination, differentiated service 
POLICY = {
    "s1": [(10, 1, "10.0.4.4", 80, "08:00:00:00:02:00", 2)],  # web via B
}

for switch, rows in ROWS.items():
    entries = [{"table": "MyIngress.ipv4_lpm", "default_action": True,
                "action_name": "MyIngress.drop", "action_params": {}}]
    for ip, mac, port in rows:
        entries.append({"table": "MyIngress.ipv4_lpm",
                        "match": {"hdr.ipv4.dstAddr": [ip, 32]},
                        "action_name": "MyIngress.ipv4_forward",
                        "action_params": {"dstAddr": mac, "port": port}})
    for prio, in_port, ip, tcp_port, mac, port in POLICY.get(switch, []):
        entries.append({"table": "MyIngress.policy",
                        "priority": prio,
                        "match": {"standard_metadata.ingress_port": [in_port, 511],
                                  "hdr.ipv4.dstAddr": [ip, "255.255.255.255"],
                                  "hdr.tcp.dstPort": [tcp_port, 65535]},
                        "action_name": "MyIngress.ipv4_forward",
                        "action_params": {"dstAddr": mac, "port": port}})
 
    config = {"target": "bmv2",
              "p4info": "build/sdx.p4.p4info.txtpb",
              "bmv2_json": "build/sdx.json",
              "table_entries": entries}
    with open(switch + "-runtime.json", "w") as f:
        json.dump(config, f, indent=2)
print("wrote rows for", ", ".join(ROWS))
