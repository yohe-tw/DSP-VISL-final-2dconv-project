"""Build a fresh study. Run from the project root, with one writer per build tree."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from ablation import study
from run import ROOT, LIB, SCHEDULE, BASE_CORES, tool, simulate, sample_cases
from systems import build_dir
from model.winograd import vectors, test
from model.grayscale import save_result, FILTERS
from model.golden import golden
from gate_check import gate_check

NEW = ("conv3x3_wino12", "conv3x3_wino6", "conv3x3_wino4", "wino_tile")
OUT = ROOT/"results/winograd"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifest(args):
    tools = {}
    for name, flag in [("iverilog","-V"),("vvp","-V"),("yosys","-V"),("sta","-version")]:
        if args.sim_only and name in ("yosys","sta"):
            continue
        path = Path(tool(name))
        msg = subprocess.run([path,flag],text=True,stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT,check=True).stdout
        # Keep compiler versions but omit the build machine's compiler path.
        version = msg.splitlines()[0]
        if name == "yosys" and ", Clang " in version:
            version = version.split(", Clang ")[0] + ")"
        tools[name] = dict(sha256=digest(path), version=version)
        binary = path.parent.parent/"libexec"/name
        if binary.is_file():
            tools[f"libexec/{binary.name}"] = digest(binary)
        if name == "yosys":
            for file in [path.with_name("yosys-abc"),
                         path.parent.parent/"libexec/yosys-abc"]:
                if file.is_file():
                    tools["bin/yosys-abc" if file.parent == path.parent else "libexec/yosys-abc"] = digest(file)
    files = [LIB,Path("config/timing.sdc"),Path("requirements.txt")]
    for folder in ("model","scripts","rtl","tb","examples"):
        files.extend(f for f in Path(folder).rglob("*") if f.is_file() and "__pycache__" not in f.parts)
    return dict(commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
                args=vars(args),schedule=SCHEDULE,tools=tools,python=sys.version,numpy=np.__version__,
                hashes={f.as_posix():digest(f) for f in sorted(files)},seed=42136,
                logs="build/<top>/{synth.log,area.rpt,timing.rpt,mapped.v}, build/<top>/[bits/]<case>/sim.log")


def extra(core, dest):
    cases = dict(vectors(32))
    cases["restart"] = sample_cases()["random"]
    folder = build_dir(core)
    rows = simulate(core,folder,cases,False)
    for name,(x,k) in cases.items():
        if not name.startswith("camera_"):
            continue
        preset = name[7:]
        photo = dict(preset=preset if preset in FILTERS else "custom",
                     operation="convolution" if preset=="flip" else "cross-correlation")
        actual = np.loadtxt(folder/name/"actual.csv",delimiter=",",dtype=np.int32)
        ref = golden(x,k)
        np.testing.assert_array_equal(actual,ref)
        for sub,y in [("direct",ref),("rtl",actual)]:
            target = folder/name/sub
            target.mkdir(exist_ok=True)
            save_result(target,x,k,y,**photo)
        def png(sub):
            return (folder/name/sub/"output.png").read_bytes()
        if png("direct") != png("rtl"):
            raise RuntimeError((core,name))
        if name=="camera_edge":
            (dest/f"{core}.png").write_bytes(png("rtl"))
            if core==NEW[0]:
                (dest/"direct.png").write_bytes(png("direct"))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs",type=int,default=4,choices=range(1,9))
    parser.add_argument("--sim-only",action="store_true")
    args = parser.parse_args()
    out = build_dir("wino_sim") if args.sim_only else OUT
    out.mkdir(exist_ok=True,parents=True)
    OUT.mkdir(exist_ok=True,parents=True)
    before = manifest(args)
    test(out)
    data = study(args.jobs,args.sim_only,BASE_CORES+NEW,out.name)
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = [row for group in pool.map(lambda core: extra(core,out),NEW) for row in group]
    import csv
    checks = data["ideal"]+data["streams"]+rows
    with (out/"correctness.csv").open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=sorted(set().union(*checks))+
                                ["mismatch","max_abs_error","status"],lineterminator="\n")
        writer.writeheader()
        for row in checks:
            writer.writerow(dict(row,mismatch=0,max_abs_error=0,status="PASS"))
    print("Verified frames",len(checks),flush=True)
    if not args.sim_only:
        gate_check(args.jobs,BASE_CORES+NEW[:3],"random",out)
        from winograd_report import publish
        publish(data,out)
    if before != manifest(args):
        raise RuntimeError("Inputs changed during study")
    (out/"manifest.json").write_text(json.dumps(before,indent=2)+"\n")


if __name__=="__main__":
    main()
