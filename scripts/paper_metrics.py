"""Literature evaluation metrics on top of the ablation snapshot.

Area, timing and cycle counts are read from results/ablation (the shared study).
This script adds the metrics used in published accelerator evaluations:
multiplier utilization and peak vs sustained GOPS (Sze et al. 2020), roofline
and arithmetic intensity (Williams et al. 2009, Zhang et al. FPGA'15), input
traffic against its lower bound and on-chip storage (Eyeriss JSSC'17,
Chen/Han/Wang 2020), gate-level power and energy (Horowitz ISSCC'14), power at
equal throughput and register overhead (Parhi, VLSI DSP Systems), AT and AT^2
(Thompson 1979), GOPS/mm^2, and an analytical image-width scaling model.

Power needs the mapped netlists in build/, produced by `python scripts/ablation.py`.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import re
import sys

import numpy as np

from run import BASE_CORES, LIB, ROOT, SCHEDULE, execute, tool, write_case, sample_cases
from systems import BANDWIDTHS, build_dir, system_name

SRC = ROOT / "results/ablation"
DEST = ROOT / "results/metrics"
LABEL = dict(zip(BASE_CORES, ("P1", "P3", "P9", "S2", "S4", "U2")))
CORE = {v: k for k, v in LABEL.items()}
PIXELS, OUTPUTS, MACS = 32*32, 900, 900*9
OPS_PER_MAC = 2          # Eyeriss / Sze convention: 1 MAC = 1 multiply + 1 add
CLK_NS = 20.0            # testbench and SDC clock, 50 MHz
ISO_MPX_S = 10.0         # common throughput target, reachable by every design
STA_POWER = """read_liberty {lib}
read_verilog {netlist}
link_design {top}
read_sdc config/timing.sdc
read_vcd -scope {scope} -begin_time {begin_ps} -end_time {end_ps} {vcd}
report_activity_annotation
report_power -digits 6
"""


def rows(name):
    with (SRC / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def table(name, data):
    with (DEST / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=data[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def seq_area(top):
    text = (SRC / "reports" / f"{top}.rpt").read_text(encoding="utf-8")
    return float(re.search(r"used for sequential elements: ([\d.]+)", text).group(1))


# ---------------------------------------------------------------- power
def gate_power(job):
    """Zero-delay gate-level simulation of the mapped netlist, then OpenSTA power."""
    kind, top, core, mode, bits, case = job
    lanes, latency, ii = SCHEDULE[core]
    folder = build_dir(top) / "power" / (f"{bits}_{case}" if bits else case)
    image, kernel = sample_cases()["random"] if case == "random" else photo_case()
    expected = write_case(folder, image, kernel)
    exe = folder / "gate.vvp"
    if kind == "core":
        tb, args = "tb_conv3x3", [f"-DCORE={core}", f"-Ptb_conv3x3.LANES={lanes}"]
        run = [f"+latency={latency}", f"+ii={ii}"]
    else:
        tb, args = "tb_system", [f"-DGATE_TOP={top}", f"-Ptb_system.MODE={mode}",
                                 f"-Ptb_system.LANES={lanes}"]
        run = [f"+bits={bits}"]
    tbfile = "tb/tb_conv3x3.sv" if kind == "core" else "tb/tb_system.sv"
    execute([tool("iverilog"), "-g2012", "-s", tb, *args, "-o", exe, "build/ablation/cells.v",
             f"build/{top}/mapped.v", tbfile], log=folder / "compile.log")
    out = execute([tool("vvp"), exe, *run, "+wave"], cwd=folder, log=folder / "sim.log")
    actual = np.array([int(s, 16) for s in (folder / "actual.hex").read_text().split()],
                      dtype=np.uint32).view(np.int32).reshape(30, 30)
    np.testing.assert_array_equal(actual, expected)
    cycles = int(re.search(r"frame_cycles=(\d+)", out).group(1))
    # Reset is released at the 40 ns falling edge. Cycle 0 is the next rising edge,
    # the last result is sampled at 50 + 20*frame_cycles ns.
    begin, end = 40.0, 50.0 + CLK_NS*cycles
    script = folder / "power.tcl"
    script.write_text(STA_POWER.format(lib=LIB.as_posix(), netlist=f"build/{top}/mapped.v",
                                       top=top, scope=f"{tb}/dut", begin_ps=int(begin*1000),
                                       end_ps=int(end*1000),  # VCD timescale is 1 ps
                                       vcd=(folder / "wave.vcd").as_posix()), encoding="utf-8")
    sta = execute([tool("sta"), "-no_init", "-exit", script], log=folder / "power.rpt")
    (folder / "wave.vcd").unlink()   # hundreds of MB each; the report keeps the result
    vcd = re.search(r"^vcd\s+(\d+)\s*$", sta, re.M)
    missing = re.search(r"^unannotated\s+(\d+)\s*$", sta, re.M)
    if not vcd or int(missing.group(1)):
        raise RuntimeError(f"Incomplete VCD annotation in {folder / 'power.rpt'}")
    power = {g.lower(): [float(v) for v in vals.split()] for g, vals in re.findall(
        r"^(Sequential|Combinational|Clock|Macro|Pad|Total)\s+((?:[-\d.e+]+\s+){3}[-\d.e+]+)", sta, re.M)}
    report = DEST / "reports" / f"power_{top}_{folder.name}.rpt"
    report.write_text("\n".join(l.rstrip() for l in sta.splitlines()[6:]) + "\n", encoding="utf-8")
    print(f"{top} {folder.name}: {power['total'][3]*1e3:.3f} mW", flush=True)
    return dict(top=top, case=case, bits=bits, cycles=cycles, window_ns=end-begin,
                annotated_pins=int(vcd.group(1)), **flatten(power))


def flatten(power):
    names = ("internal", "switching", "leakage", "total")
    return {f"{g}_{n}_w": v for g in ("sequential", "combinational", "total")
            for n, v in zip(names, power[g])}


def photo_case():
    from model.grayscale import FILTERS, load_pixels
    return load_pixels(ROOT / "examples/camera32.png"), np.array(FILTERS["edge"], dtype=np.int8)


def measure_power(jobs):
    (DEST / "reports").mkdir(parents=True, exist_ok=True)
    if not (ROOT / "build/ablation/cells.v").exists():
        raise RuntimeError("Run `python scripts/ablation.py` first to build netlists and cell models")
    work = [("core", c, c, None, 0, case) for c in BASE_CORES for case in ("random", "photo")]
    work += [("system", system_name(c, m), c, m, b, "random")
             for c in BASE_CORES for m in range(3) for b in BANDWIDTHS]
    with ThreadPoolExecutor(jobs) as pool:
        result = list(pool.map(gate_power, work))
    (build_dir("ablation") / "power.json").write_text(json.dumps(result, indent=2))
    return result


# ---------------------------------------------------------------- metrics
def power_terms(p, outputs_per_cycle, fmax):
    """Energy from the 50 MHz gate-level run, plus power at the common throughput."""
    total, leak = p["total_total_w"], p["total_leakage_w"]
    dyn_per_cycle = (total - leak) * CLK_NS * 1e-9            # J per clock
    energy = total * p["window_ns"] * 1e-9 / OUTPUTS            # J per output
    f_iso = ISO_MPX_S / outputs_per_cycle                       # MHz
    iso = dyn_per_cycle * f_iso * 1e6 + leak if f_iso <= fmax else None
    return dict(power_mw_50mhz=round(total*1e3, 4), leakage_uw=round(leak*1e6, 3),
                seq_power_pct=round(100*p["sequential_total_w"]/total, 2),
                pj_per_output=round(energy*1e12, 3), pj_per_mac=round(energy*1e12/9, 3),
                gops_per_w=round(OPS_PER_MAC*9/energy/1e9, 1),
                iso_mhz=round(f_iso, 3), iso_power_mw=round(iso*1e3, 4) if iso else "")


def at_terms(area, mpx_s):
    t_ns = 1e3 / mpx_s                                          # ns per output
    return dict(t_ns_per_output=round(t_ns, 4), at_um2_ns=round(area*t_ns, 1),
                at2_um2_ns2=round(area*t_ns**2, 1))


def core_metrics(power):
    out = []
    for r in rows("cores.csv"):
        core, top = CORE[r["id"]], r["top"]
        m, fmax, area = int(r["multipliers"]), float(r["estimated_fmax_mhz"]), float(r["area_um2"])
        rate, mpx = float(r["effective_px_cycle"]), float(r["estimated_mpx_s"])
        seq = seq_area(top)
        row = dict(id=r["id"], multipliers=m, area_um2=area, fmax_mhz=fmax,
                   peak_gops=round(OPS_PER_MAC*m*fmax/1e3, 4),
                   sustained_gops=round(OPS_PER_MAC*9*mpx/1e3, 4),
                   mult_utilization_pct=round(100*9*rate/m, 2),
                   gops_per_mm2=round(OPS_PER_MAC*9*mpx/1e3/(area*1e-6), 2),
                   dff=int(r["dff"]), seq_area_um2=seq, seq_area_pct=round(100*seq/area, 2),
                   latency_cycles=int(r["latency"]),
                   latency_ns_at_fmax=round(int(r["latency"])*1e3/fmax, 3),
                   **at_terms(area, mpx))
        for case in ("random", "photo"):
            p = next(x for x in power if x["top"] == core and x["case"] == case)
            terms = power_terms(p, rate, fmax)
            if case == "random":
                row.update(terms)
            else:
                row["photo_pj_per_output"] = terms["pj_per_output"]
        out.append(row)
    base = next(r for r in out if r["id"] == "P9")
    for r in out:
        for k in ("at_um2_ns", "at2_um2_ns2", "pj_per_output"):
            r[f"{k.split('_')[0]}_vs_p9"] = round(r[k]/base[k], 3)
    return out


def system_metrics(power, cores):
    core_dff = {r["id"]: r["dff"] for r in cores}
    core_area = {r["id"]: r["area_um2"] for r in cores}
    out = []
    for r in rows("systems.csv"):
        core, mode, bits = CORE[r["id"]], int(r["memory"][1:]), int(r["bits_per_cycle"])
        lanes, _, ii = SCHEDULE[core]
        m = 9*lanes // ii
        area, fmax = float(r["area_um2"]), float(r["estimated_fmax_mhz"])
        rate, reads = float(r["effective_px_cycle"]), int(r["reads"])
        intensity = MACS / reads                               # MAC per input byte
        # Roofline input ceiling. The nominal port gives bits/8 bytes per cycle, but a
        # feeder may accept fewer (M2 takes one pixel per cycle); read_cycles is the
        # measured back-to-back transfer count, so reads/read_cycles is the usable rate.
        port = min(bits/8, reads/int(r["read_cycles"]))
        nominal = min(m, bits/8*intensity)
        bound = min(m, port*intensity)
        limit = ("balanced" if abs(m - port*intensity) < 1e-6 else
                 "compute" if m < port*intensity else "input")
        front_dff = int(r["dff"]) - core_dff[r["id"]]
        seq = seq_area(r["top"])
        mpx = float(r["estimated_mpx_s"])
        p = next(x for x in power if x["top"] == r["top"] and x["bits"] == bits)
        out.append(dict(id=r["id"], memory=r["memory"], bits_per_cycle=bits, multipliers=m,
                        reads=reads, reads_vs_lower_bound=round(reads/PIXELS, 3),
                        mac_per_byte=round(intensity, 4),
                        usable_bytes_cycle=round(port, 4),
                        nominal_roofline_mac_cycle=round(nominal, 4),
                        roofline_mac_cycle=round(bound, 4),
                        measured_mac_cycle=round(9*rate, 4),
                        roofline_attained_pct=round(100*9*rate/bound, 2),
                        limited_by=limit,
                        mult_utilization_pct=round(100*9*rate/m, 2),
                        front_storage_bits=front_dff, front_um2=float(r["front_um2"]),
                        core_um2=core_area[r["id"]], area_um2=area,
                        front_area_pct=round(100*float(r["front_um2"])/area, 2),
                        seq_area_pct=round(100*seq/area, 2),
                        peak_gops=round(OPS_PER_MAC*m*fmax/1e3, 4),
                        sustained_gops=round(OPS_PER_MAC*9*mpx/1e3, 4),
                        gops_per_mm2=round(OPS_PER_MAC*9*mpx/1e3/(area*1e-6), 2),
                        **at_terms(area, mpx), **power_terms(p, rate, fmax)))
    return out


def scaling(systems):
    """Analytic reads and window storage for a W x W image and K x K kernel, single lane.
    At W=32, K=3 the reads must equal the measured counts."""
    def model(w, k, mode):
        o = w - k + 1
        reads = {0: o*o*k*k, 1: o*(k*k + (o-1)*k), 2: w*w}[mode]
        storage = {0: k*k, 1: k*k, 2: (k-1)*w + k}[mode]      # pixels kept on chip
        return reads, storage
    for s in systems:
        if s["id"] == "P9" and s["bits_per_cycle"] == 24:
            if model(32, 3, int(s["memory"][1:]))[0] != s["reads"]:
                raise RuntimeError("Scaling model disagrees with measured reads")
    out = []
    for k in (3, 5, 7):
        for w in (32, 64, 128, 256, 512, 1024):
            o = (w - k + 1)**2
            for mode in range(3):
                reads, storage = model(w, k, mode)
                out.append(dict(kernel=k, width=w, memory=f"M{mode}",
                                reads=reads, reads_per_output=round(reads/o, 4),
                                reads_vs_lower_bound=round(reads/(w*w), 4),
                                mac_per_byte=round(o*k*k/reads, 4),
                                storage_pixels=storage, storage_bits=8*storage))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--reuse-power", action="store_true",
                        help="Reuse build/ablation/power.json instead of re-simulating")
    args = parser.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    cache = build_dir("ablation") / "power.json"
    power = json.loads(cache.read_text()) if args.reuse_power else measure_power(args.jobs)
    cores = core_metrics(power)
    systems = system_metrics(power, cores)
    table("cores.csv", cores)
    table("systems.csv", systems)
    scale = scaling(systems)
    table("scaling.csv", scale)
    table("power.csv", power)
    from plot_metrics import plot
    plot(cores, systems, scale, DEST)
    print("Results:", DEST)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
