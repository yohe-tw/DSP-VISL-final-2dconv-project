"""Export a reviewable snapshot after full simulation, synthesis and STA."""
import csv
import json
import re

from run import ROOT, SCHEDULE, BASE_CORES
from systems import BANDWIDTHS, front_name, system_name

LABEL = dict(zip(BASE_CORES, ("P1", "P3", "P9", "S2", "S4", "U2")))


def table(dest, name, rows):
    with (dest / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def report(top, metrics, dest):
    directory = ROOT / "build" / top
    area = (directory / "area.rpt").read_text(encoding="utf-8")
    timing = (directory / "timing.rpt").read_text(encoding="utf-8")
    starts = re.findall(r"^Startpoint: (\S+)", timing, re.M)
    ends = re.findall(r"^Endpoint: (\S+)", timing, re.M)
    cells = re.findall(r"^\s*(\d+)\s+\S+\s+sky130_fd_sc_hd__(\w+)\s*$", area, re.M)
    if len(starts) < 2 or len(ends) < 2 or not cells:
        raise RuntimeError(f"Missing STA or SKY130 cell data for {top}")
    count = sum(int(n) for n, _ in cells)
    if count != int(re.search(r"^\s*(\d+)\s+\S+\s+cells\s*$", area, re.M).group(1)):
        raise RuntimeError(f"Incomplete cell accounting for {top}")
    ff = sum(int(n) for n, kind in cells if re.match(r"e?df", kind))
    rtl = ""
    if top in SCHEDULE or top.startswith("feed_"):
        rtl = (directory / "rtl.rpt").read_text(encoding="utf-8")
    muls = sum(int(n) for n in re.findall(r"^\s*(\d+)\s+\$mul_\d+\s*$", rtl, re.M))
    raw = rtl + "\n" + area + "\n" + timing
    (dest / "reports" / f"{top}.rpt").write_text(
        "\n".join(line.rstrip() for line in raw.splitlines()) + "\n", encoding="utf-8")
    return dict(top=top, cells=count, dff=ff, **metrics,
                setup_from=starts[0], setup_to=ends[0], hold_from=starts[1], hold_to=ends[1]), muls


def rates(counts, info):
    rate = counts["outputs"] / counts["frame_cycles"]
    freq = 1000 / info["period_ns"]
    peak = rate * info["estimated_fmax_mhz"]
    at_target = info["setup_slack_ns"] >= 0 and info["hold_slack_ns"] >= 0
    clean = info["electrical_violations"] == 0 and info["hold_slack_ns"] >= 0
    return dict(effective_px_cycle=round(rate, 6),
                target_mpx_s=round(rate*freq, 4) if clean and at_target else "",
                estimated_mpx_s=round(peak, 4) if clean else "",
                estimated_mpx_s_mm2=round(peak*1e6/info["area_um2"], 2) if clean else "")


def publish(results, dest):
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "reports").mkdir(exist_ok=True)
    info, multipliers = {}, {}
    for top, metrics in results["timing"].items():
        info[top], multipliers[top] = report(top, metrics, dest)
    table(dest, "timing.csv", list(info.values()))
    table(dest, "core_checks.csv", results["ideal"])
    table(dest, "system_checks.csv", results["streams"])

    cores, systems = [], []
    for row in results["ideal"]:
        if row["case"] != "random":
            continue
        core = row["core"]
        lanes, latency, ii = SCHEDULE[core]
        if row["frame_cycles"] != (900 // lanes - 1)*ii + latency:
            raise RuntimeError(f"Unexpected frame duration for {core}")
        observed_ii = (row["output_span"] - 1) / (900 // lanes - 1)
        if observed_ii != ii or multipliers[core] != 9*lanes // ii:
            raise RuntimeError(f"Schedule or physical parallelism mismatch for {core}")
        cores.append(dict(id=LABEL[core], lanes=lanes, multipliers=multipliers[core],
                          latency=row["latency"], ii=ii, frame_cycles=row["frame_cycles"],
                          compute_px_cycle=round(lanes / ii, 6),
                          **rates(row, info[core]), **info[core]))
    for row in results["streams"]:
        if row["case"] != "random":
            continue
        core, m = row["core"], int(row["memory"][1:])
        lanes, _, ii = SCHEDULE[core]
        top = system_name(core, m)
        front = front_name(m, lanes)
        # Fully back-to-back reads, counting actual transfer granularity and row boundaries.
        mem_rate = row["outputs"] / row["read_cycles"]
        rate = row["outputs"] / row["frame_cycles"]
        if rate > min(mem_rate, lanes / ii) + 1e-9:
            raise RuntimeError(f"Rate above theoretical limit for {top}")
        buf = sum(info[t]["buffers_added"] for t in (front, core, top))
        systems.append(dict(id=LABEL[core], memory=row["memory"], bits_per_cycle=row["bits_per_cycle"],
                            frame_cycles=row["frame_cycles"], reads=row["reads"],
                            bits_per_output=row["reads"]*8/900, read_cycles=row["read_cycles"],
                            first_window=row["first_window"], first_output=row["first_output"],
                            starved=row["starved"], blocked=row["blocked"],
                            compute_px_cycle=round(lanes / ii, 6), memory_px_cycle=round(mem_rate,6),
                            **rates(row, info[top]), utilization_pct=round(100 * rate * ii/lanes, 2),
                            input_bits_s_at_fmax=round(row["bits_per_cycle"]*info[top]["estimated_fmax_mhz"]*1e6),
                            front_um2=info[front]["area_um2"], total_added_buffers=buf, **info[top]))
    if len(cores) != len(BASE_CORES) or len(systems) != len(cores)*len(BANDWIDTHS)*3:
        raise RuntimeError("Incomplete sweep")
    table(dest, "cores.csv", cores)
    table(dest, "systems.csv", systems)
    from plot_results import plot
    plot(cores, systems, dest)
    print("Results:", dest)


if __name__ == "__main__":
    publish(json.loads((ROOT/"build/ablation/measurements.json").read_text()),
            ROOT/"results/ablation")
