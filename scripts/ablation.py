"""Run the entire Conv2D study. Each job writes to a distinct build directory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import sys

from run import ROOT, BASE_CORES, evaluate, sample_cases, simulate
from systems import build_dir, front_name, link_system, map_front, simulate_system, system_name


def study(jobs, sim_only, cores=BASE_CORES, output="ablation"):
    cases = sample_cases()
    fronts = [(mode, lanes) for mode in range(3) for lanes in (1, 2)]
    systems = [(c, mode) for c in cores if c != "wino_tile" for mode in range(3)]
    results = {"ideal": [], "streams": [], "timing": {}}
    out = build_dir(output)
    with ThreadPoolExecutor(jobs) as pool:
        core_sim = [pool.submit(simulate, c, build_dir(c), cases, False) for c in cores]
        for future in core_sim:
            results["ideal"].extend(future.result())
        # Schedule the two slowest ABC jobs first. Each composed system waits
        # for both of its own mapped inputs before linking.
        blocks = {}
        if not sim_only:
            for c in reversed(cores):
                blocks[c] = pool.submit(evaluate, c, build_dir(c))
            for mode, lanes in fronts:
                blocks[front_name(mode, lanes)] = pool.submit(map_front, mode, lanes)
        sim_jobs = [pool.submit(simulate_system, c, m, cases) for c, m in systems]
        for future in sim_jobs:
            results["streams"].extend(future.result())
        for name, future in blocks.items():
            results["timing"][name] = future.result()
        if not sim_only:
            linked = {system_name(c, m): pool.submit(link_system, c, m) for c, m in systems}
            for name, future in linked.items():
                results["timing"][name] = future.result()

    dest = out / ("simulation.json" if sim_only else "measurements.json")
    dest.write_text(json.dumps(results, indent=2), encoding="utf-8")
    total = len(results["ideal"]) + len(results["streams"])
    print(f"PASS {total} frames, {total*900} checked outputs. Measurements: {dest}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=3, choices=range(1, 9))
    parser.add_argument("--sim-only", action="store_true", help="Skip synthesis, STA and charts")
    args = parser.parse_args()
    results = study(args.jobs, args.sim_only)
    if not args.sim_only:
        from gate_check import gate_check
        from summarize import publish
        gate_check(args.jobs)
        publish(results, ROOT / "results/ablation")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
