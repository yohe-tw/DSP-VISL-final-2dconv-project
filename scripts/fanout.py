"""Insert non-inverting SKY130 buffers on overloaded, cell-driven data nets."""
from collections import defaultdict
import json

BUFFER = "sky130_fd_sc_hd__buf_4"


def buffer_netlist(path, top, limit):
    """Split sink lists in a flat Yosys JSON design. Leave primary inputs/clock alone."""
    design = json.loads(path.read_text(encoding="utf-8"))
    module = design["modules"][top]
    cells = module["cells"]
    drivers = set()
    sinks = defaultdict(list)
    for cell in cells.values():
        for port, bits in cell["connections"].items():
            for i, bit in enumerate(bits):
                if isinstance(bit, int):
                    if cell["port_directions"][port] == "output":
                        drivers.add(bit)
                    else:
                        sinks[bit].append((bits, i))

    last = max(drivers | sinks.keys())
    inserted = 0
    for net in sorted(drivers):
        loads = sinks[net]
        # Build the tree from leaves to root, one buffer per group of sinks.
        while len(loads) > limit:
            parents = []
            for i in range(0, len(loads), limit):
                last += 1
                inserted += 1
                for pins, index in loads[i:i+limit]:
                    pins[index] = last
                source = [net]
                cells[f"fanout_buf_{inserted}"] = {
                    "hide_name": 0, "type": BUFFER, "parameters": {}, "attributes": {},
                    "port_directions": {"A": "input", "X": "output"},
                    "connections": {"A": source, "X": [last]},
                }
                parents.append((source, 0))
            loads = parents
    path.write_text(json.dumps(design), encoding="utf-8")
    return inserted
