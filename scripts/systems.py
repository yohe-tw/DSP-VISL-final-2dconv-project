"""Simulate and time the same RTL interconnect for each core and input stream."""
from run import ROOT, SCHEDULE, core_sources, execute, tool, evaluate, check_frame, write_case
from model.grayscale import save_result

BANDWIDTHS = (8, 24, 72)


def front_name(mode, lanes):
    return f"feed_m{mode}x{lanes}"


def system_name(core, mode):
    return f"sys_{core.removeprefix('conv3x3_')}_m{mode}"


def build_dir(top):
    folder = ROOT / "build" / top
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def map_front(mode, lanes):
    name = front_name(mode, lanes)
    params = (f"chparam -set MODE {mode} -set LANES {lanes} conv_front\n"
              f"rename conv_front {name}")
    return evaluate(name, build_dir(name), ["rtl/memory/conv_front.v"], params)


def link_system(core, mode):
    lanes = SCHEDULE[core][0]
    front = front_name(mode, lanes)
    name = system_name(core, mode)
    sources = [f"build/{top}/mapped.v" for top in (front, core)]
    params = (f"read_verilog -DCORE={core} -DMAPPED_FRONT={front} rtl/conv_system.v\n"
              f"chparam -set MODE {mode} -set LANES {lanes} conv_system\n"
              f"rename conv_system {name}")
    return evaluate(name, build_dir(name), sources, params, compose=True)


def simulate_system(core, mode, cases, bandwidths=BANDWIDTHS, wave=False, photo=None):
    lanes, latency, ii = SCHEDULE[core]
    folder = build_dir(system_name(core, mode))
    exe = folder / "sim.vvp"
    execute([tool("iverilog"), "-g2012", "-Wall", "-s", "tb_system",
             f"-DCORE={core}", f"-Ptb_system.MODE={mode}", f"-Ptb_system.LANES={lanes}",
             "-o", exe, *core_sources(core), "rtl/memory/conv_front.v",
             "rtl/conv_system.v", "tb/tb_system.sv"], log=folder / "compile.log")
    vvp = tool("vvp")
    rows = []
    for bits in bandwidths:
        for name, (image, kernel) in cases.items():
            case = folder / str(bits) / name
            expected = write_case(case, image, kernel)
            args = [vvp, exe, f"+bits={bits}"]
            if wave:
                args.append("+wave")
            if name == "gaps":
                args.append("+gaps")
            output = execute(args, cwd=case, log=case / "sim.log")
            actual, counts = check_frame(case, expected, output)
            if photo:
                save_result(case, image, kernel, actual, **photo)
            if core == "conv3x3_wino4":
                accepts = list(map(int, (case / "accept.txt").read_text().split()))
                if (len(accepts) != 450 or counts["first_output"] != accepts[15]+4
                        or counts["frame_cycles"] != accepts[-1]+4+15):
                    raise RuntimeError(f"{case}: invalid tile schedule")
            elif counts["first_output"] - counts["first_window"] != latency:
                raise RuntimeError(f"{case}: unexpected core latency")
            # For a work-conserving source, only missing windows can add to the
            # gap-free processing time. This also checks the timing counter origin.
            ideal_cycles = (actual.size // lanes - 1) * ii + latency
            if ii and counts["frame_cycles"] != ideal_cycles + counts["starved"]:
                raise RuntimeError(f"{case}: unexplained cycles")
            rows.append(dict(core=core, memory=f"M{mode}", bits_per_cycle=bits, case=name,
                             outputs=actual.size, **counts,
                             outputs_per_cycle=round(actual.size / counts["frame_cycles"], 6)))
    print(f"{core} M{mode} verified {len(rows)} frames", flush=True)
    return rows
