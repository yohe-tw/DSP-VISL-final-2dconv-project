"""Exercise each linked standard-cell netlist using an independent RTL scoreboard."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv

from run import ROOT, LIB, BASE_CORES, SCHEDULE, check_frame, execute, sample_cases, tool, write_case
from systems import build_dir, system_name


def verify(pair):
    core, mode, case = pair
    lanes = SCHEDULE[core][0]
    name = system_name(core, mode)
    folder = build_dir(name) / "gates"
    image, kernel = sample_cases()[case]
    expected = write_case(folder, image, kernel)
    exe = folder / "gate.vvp"
    execute([tool("iverilog"), "-g2012", "-s", "tb_system", f"-DGATE_TOP={name}",
             f"-Ptb_system.MODE={mode}", f"-Ptb_system.LANES={lanes}", "-o", exe,
             "build/ablation/cells.v", f"build/{name}/mapped.v", "tb/tb_system.sv"],
            log=folder / "compile.log")
    output = execute([tool("vvp"), exe, "+bits=24", *(["+gaps"] if case == "gaps" else [])], cwd=folder, log=folder / "sim.log")
    actual, counts = check_frame(folder, expected, output)
    rtl_log = (folder.parent / f"24/{case}/sim.log").read_text()
    if next(s for s in output.splitlines() if s.startswith("PASS ")) not in rtl_log:
        raise RuntimeError(f"Gate cycle counts differ from RTL for {name}")
    print(f"PASS {name}: gate-level data and cycle counts match")
    return dict(system=name, case=case, bits_per_cycle=24, outputs=actual.size, **counts)


def gate_check(jobs, cores=BASE_CORES, case="gaps", dest=ROOT / "results/ablation"):
    out = build_dir("ablation")
    execute([tool("yosys"), "-Q", "-p",
             "read_liberty -ignore_miss_func -ignore_miss_dir -ignore_miss_data_latch "
             f"{LIB.as_posix()}; write_verilog -noattr build/ablation/cells.v"],
            log=out / "models.log")
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(verify, [(c, m, case) for c in cores for m in range(3)]))
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "gate_checks.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=3, choices=range(1, 9))
    gate_check(parser.parse_args().jobs)
