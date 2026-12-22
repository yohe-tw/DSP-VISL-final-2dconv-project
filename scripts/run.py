"""Run from any directory. Keep generated files under build/<core>/."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from model.golden import read_csv, sample_cases, write_case
from model.grayscale import FILTERS, load_pixels, save_result
from scripts.fanout import buffer_netlist

BASE = "conv3x3_parallel"
DUAL = "conv3x3_unfold2"
# (external output lanes, input-to-output latency, minimum initiation interval)
SCHEDULE = {
    "conv3x3_fold1": (1, 9, 9), "conv3x3_fold3": (1, 3, 3), BASE: (1, 1, 1),
    "conv3x3_pipe2": (1, 2, 1), "conv3x3_pipe4": (1, 4, 1), DUAL: (2, 1, 1),
}
BASE_CORES = tuple(SCHEDULE)
SCHEDULE.update(wino_tile=(4, 4, 4), conv3x3_wino4=(2, 0, 0), conv3x3_wino12=(2, 1, 1), conv3x3_wino6=(2, 2, 2))
LIB = Path("config/sky130/sky130_fd_sc_hd__tt_025C_1v80.lib")
LIB_SHA256 = "92eb4e93a3d4c2563018ac81cdec2f02fdeaced9b39337ed5c141fa63e0ad8f8"


def tool(name):
    local = ROOT / "config/tools.local.json"
    overrides = json.loads(local.read_text(encoding="utf-8-sig")) if local.exists() else {}
    exe = shutil.which(overrides.get(name, name))
    if not exe:
        raise RuntimeError(f"Cannot find {name}. See README.md or config/tools.local.json.")
    return exe


def execute(args, cwd=ROOT, log=None, env=None):
    process = subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace")
    output = process.stdout
    if log:
        log.write_text(output, encoding="utf-8")
    if process.returncode or re.search(r"^(?:ERROR|Error):", output, re.M):
        raise RuntimeError(f"{Path(args[0]).name} failed. Log: {log}\n{output[-2400:]}")
    return output


def core_sources(core):
    sources = [f"rtl/core/{core}.v"]
    if core in ("conv3x3_fold1", "conv3x3_fold3"):
        sources.append("rtl/common/conv_folded.v")
    elif core in ("conv3x3_pipe2", "conv3x3_pipe4"):
        sources.append("rtl/common/conv_pipelined.v")
    elif core == "conv3x3_wino4":
        sources.append("rtl/core/wino_tile.v")
    elif core == DUAL:
        sources.append(f"rtl/core/{BASE}.v")
    elif core in ("conv3x3_wino12", "conv3x3_wino6"):
        sources.append("rtl/common/wino_pair.v")
    return sources


def simulate(core, folder, cases, wave, photo=None):
    exe = folder / "sim.vvp"
    lanes, latency, ii = SCHEDULE.get(core, (1, 0, 0))
    output = execute([tool("iverilog"), "-g2012", "-Wall", "-s", "tb_conv3x3",
                      f"-DCORE={core}", f"-Ptb_conv3x3.LANES={lanes}",
                      f"-Ptb_conv3x3.TILE={int(core == 'wino_tile')}", "-o", exe, *core_sources(core), "tb/tb_conv3x3.sv"],
                     log=folder / "compile.log")
    if output.strip():
        print(output)
    vvp = tool("vvp")
    rows = []
    for name, (image, kernel) in cases.items():
        case = folder / name
        expected = write_case(case, image, kernel)
        args = [vvp, exe, f"+latency={latency}", f"+ii={ii}"]
        if name == "restart":
            args.append("+restart")
        if name == "gaps":
            args.append("+gaps")
        if wave:
            args.append("+wave")
        output = execute(args, cwd=case, log=case / "sim.log")
        actual, counts = check_frame(case, expected, output)
        details = " ".join(f"{k}={v}" for k, v in counts.items())
        print(f"{core} {name:10} PASS 900/900 {details}")
        if photo:
            save_result(case, image, kernel, actual, **photo)
        rows.append(dict(core=core, case=name, outputs=actual.size, **counts,
                         outputs_per_cycle=round(actual.size / counts["frame_cycles"], 6)))
    return rows


def check_frame(case, expected, output):
    match = re.search(r"^PASS 900/900 .*$", output, re.M)
    if not match:
        raise RuntimeError(f"Missing PASS in {case / 'sim.log'}")
    actual = np.array([int(s, 16) for s in (case / "actual.hex").read_text().split()],
                      dtype=np.uint32).view(np.int32).reshape(30, 30)
    np.testing.assert_array_equal(actual, expected)
    np.savetxt(case / "actual.csv", actual, fmt="%d", delimiter=",")
    return actual, {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", match.group())}


def report_value(pattern, text):
    match = re.search(pattern, text, re.M)
    if not match:
        raise RuntimeError(f"Report missing field matching {pattern}")
    return float(match.group(1))


def evaluate(core, folder, sources=None, parameters="", *, compose=False):
    lib_hash = hashlib.sha256((ROOT / LIB).read_bytes()).hexdigest()
    if lib_hash != LIB_SHA256:
        raise RuntimeError(f"Wrong Liberty content: SHA256 {lib_hash}")
    flow = "compose.ys.in" if compose else "synth.ys.in"
    template = (ROOT / "scripts" / flow).read_text(encoding="utf-8")
    script = template.replace("@CORE@", core).replace("@LIB@", LIB.as_posix())
    script = script.replace("@SOURCES@", " ".join(sources or core_sources(core)))
    script = script.replace("@PARAMETERS@", parameters)
    yosys = tool("yosys")
    # Avoid an extra Windows shell invocation for the optional SCL cache.
    # Older releases read Liberty directly and have no libcache command.
    if "libcache -scl" in execute([yosys, "-Q", "-p", "help libcache"]):
        script = "libcache -scl -disable\n" + script
    (folder / "synth.ys").write_text(script, encoding="utf-8")
    print(f"{core}: mapping to SKY130 HD TT ...", flush=True)
    synth = execute([yosys, "-Q", "-s", f"build/{core}/synth.ys"],
                    log=folder / "synth.log")
    if re.search(r"^Warning:", synth, re.M):
        print("Yosys reported warnings. See", folder / "synth.log")
    return analyze(core, folder)


def run_sta(core, folder):
    sta = execute([tool("sta"), "-no_init", "-exit", "scripts/timing.tcl"],
                  env=dict(os.environ, CONV_CORE=core, CONV_LIB=LIB.as_posix()),
                  log=folder / "timing.rpt")
    if "Warning:" in sta:
        raise RuntimeError(f"Review OpenSTA warnings in {folder / 'timing.rpt'}")
    return sta


def analyze(core, folder):
    sta = run_sta(core, folder)
    inserted = 0
    if "VIOLATED" in sta.split("=== Electrical violations ===")[-1]:
        # ABC cannot see the true fanout behind a single combinational output.
        # Inspect the entire mapped block, then recheck area and timing.
        path = f"build/{core}"
        (folder / "before_buffers.rpt").write_text(sta, encoding="utf-8")
        execute([tool("yosys"), "-Q", "-p",
                 f"read_liberty -lib -ignore_miss_func {LIB.as_posix()}; "
                 f"read_verilog {path}/mapped.v; hierarchy -check -top {core}; "
                 f"write_json {path}/cells.json"])
        inserted = buffer_netlist(folder / "cells.json", core, 8)
        execute([tool("yosys"), "-Q", "-p",
                 f"read_json {path}/cells.json; hierarchy -check -top {core}; "
                 f"check -assert; select -assert-none t:$*; "
                 f"tee -o {path}/area.rpt stat -liberty {LIB.as_posix()}; "
                 f"write_verilog -noattr -noexpr {path}/mapped.v"],
                log=folder / "buffers.log")
        sta = run_sta(core, folder)
    violations = sta.split("=== Electrical violations ===")[-1].count("VIOLATED")
    area = report_value(r"Chip area for (?:top )?module .*?:\s*([\d.]+)",
                        (folder / "area.rpt").read_text())
    period = report_value(r"^set period_ns\s+([\d.]+)", (ROOT / "config/timing.sdc").read_text())
    setup = report_value(r"worst slack max\s+([-.\d]+)", sta)
    hold = report_value(r"worst slack min\s+([-.\d]+)", sta)
    fmax = round(1000 / (period - setup), 3)
    print(f"{core}: area {area} um^2, setup {setup} ns, hold {hold} ns, "
          f"estimated Fmax {fmax} MHz, buffers {inserted}, electrical violations {violations}")
    return dict(liberty=LIB.name, area_um2=area, period_ns=period, setup_slack_ns=setup,
                hold_slack_ns=hold, estimated_fmax_mhz=fmax, buffers_added=inserted,
                electrical_violations=violations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=["sim", "all"], default="sim")
    parser.add_argument("--core", default=BASE, help="RTL module and filename stem in rtl/core")
    parser.add_argument("--memory", choices=("M0", "M1", "M2"), help="Attach a streaming frontend")
    parser.add_argument("--bits", type=int, choices=(8, 24, 72), help="Input bits/cycle (default 24)")
    parser.add_argument("--case", choices=sample_cases().keys())
    parser.add_argument("--wave", action="store_true")
    parser.add_argument("--image", type=Path, help="32x32 grayscale image or signed INT8 CSV")
    kernel_args = parser.add_mutually_exclusive_group()
    kernel_args.add_argument("--kernel", type=Path, help="3x3 signed decimal CSV")
    kernel_args.add_argument("--filter", choices=FILTERS, help="Image preset (default: edge)")
    parser.add_argument("--convolution", action="store_true",
                        help="Rotate the kernel 180 degrees before sending it to the core")
    parser.add_argument("--output", type=Path, help="Also save the image result at this .png path")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z_]\w*", args.core, re.ASCII) or not (
            ROOT / "rtl/core" / f"{args.core}.v").is_file():
        parser.error("Expected an existing module in rtl/core/<core>.v")
    photo = None
    if args.image:
        if args.case:
            parser.error("Choose --image or --case")
        preset = "custom" if args.kernel else (args.filter or "edge")
        if args.image.suffix.lower() == ".csv":
            if not args.kernel or args.output:
                parser.error("Signed CSV input requires --kernel and produces CSV output only")
            image = read_csv(args.image, (32, 32))
            name = "custom"
        else:
            if args.output and (args.output.suffix.lower() != ".png" or
                                args.output.resolve() == args.image.resolve()):
                parser.error("--output must be a PNG path different from --image")
            image = load_pixels(args.image)
            name = f"photo_{preset}"
            photo = dict(preset=preset, output=args.output,
                         operation="convolution" if args.convolution else "cross-correlation")
        kernel = (read_csv(args.kernel, (3, 3)) if args.kernel
                  else np.array(FILTERS[preset], dtype=np.int8))
        if args.convolution:
            kernel = kernel[::-1, ::-1]
        cases = {name: (image, kernel)}
    else:
        if args.kernel or args.filter or args.output or args.convolution:
            parser.error("Supply --image to use kernel, filter, convolution or output options")
        cases = sample_cases()
        if args.case:
            cases = {args.case: cases[args.case]}
    if args.bits and not args.memory:
        parser.error("Use --bits with --memory")
    if args.memory:
        from systems import build_dir, link_system, map_front, simulate_system, system_name
        if args.core not in SCHEDULE or args.core == "wino_tile":
            parser.error("Streaming tests require a registered core schedule")
        mode, bits = int(args.memory[1:]), args.bits or 24
        rows = simulate_system(args.core, mode, cases, (bits,), args.wave, photo)
        folder = build_dir(system_name(args.core, mode)) / str(bits)
    else:
        folder = ROOT / "build" / args.core
        folder.mkdir(parents=True, exist_ok=True)
        rows = simulate(args.core, folder, cases, args.wave, photo)
    if args.action == "all":
        if args.memory:
            evaluate(args.core, build_dir(args.core))
            map_front(mode, SCHEDULE[args.core][0])
            metrics = link_system(args.core, mode)
        else:
            metrics = evaluate(args.core, folder)
        for row in rows:
            row.update(metrics)
    summary = folder / f"{args.action}_summary.csv"
    with summary.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("Results:", summary)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
