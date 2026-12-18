"""Extract mapped timing separately from pre-techmap multiplier widths."""
from collections import Counter
import json
import numpy as np

from run import ROOT, SCHEDULE, tool, execute
from systems import system_name, build_dir
from summarize import LABEL, rates, report, table

IDS = dict(LABEL, conv3x3_wino12="W12",conv3x3_wino6="W6",
           conv3x3_wino4="W4",wino_tile="Tile")


def widths(core):
    folder = build_dir(core)
    prefix = (folder/"synth.ys").read_text().split("tee -o")[0]
    script = folder/"widths.ys"
    script.write_text(prefix+"check -assert\nselect -assert-none t:$dlatch\n"+
                      f"write_json build/{core}/pre.json\n")
    execute([tool("yosys"),"-Q","-s",script],log=folder/"widths.log")
    cells = json.loads((folder/"pre.json").read_text())["modules"][core]["cells"]
    operands = Counter()
    for cell in cells.values():
        if cell["type"]=="$mul":
            p = cell["parameters"]
            a,b = [int(p[k+"_WIDTH"],2) for k in "AB"]
            operands[f"{a}x{b}"] += 1
    return sum(operands.values()), " ".join(f"{n}*{w}" for w,n in operands.items())


def publish(data,out):
    (out/"reports").mkdir(exist_ok=True)
    info, mul = {}, {}
    for name,timing in data["timing"].items():
        info[name],count = report(name,timing,out)
        if name in IDS:
            mul[name] = widths(name)
            if mul[name][0] != count:
                raise ValueError((name,mul[name],count))
    table(out,"timing.csv",list(info.values()))
    results = {}
    for group,file in [("ideal","core.csv"),("streams","systems.csv")]:
        rows = []
        for r in data[group]:
            if r["case"]!="random":
                continue
            c = r["core"]
            mode = r.get("memory","ideal")
            bits = r.get("bits_per_cycle","")
            name = c if not bits else system_name(c,int(mode[1]))
            t = info[name]
            path = build_dir(name)/str(bits)/"random"
            accepted = np.loadtxt(path/"accept.txt",dtype=int)
            lanes = SCHEDULE[c][0]
            if len(accepted)*lanes!=900:
                raise ValueError(name)
            intervals = Counter(np.diff(accepted))
            hist = " ".join(f"{k}:{v}" for k,v in sorted(intervals.items()))
            speed = rates(r,t)
            fixed = speed["target_mpx_s"]
            row = dict(id=IDS[c],mode=mode,bits=bits,lanes=lanes,transactions=len(accepted),
                       first_cycle=r.get("first_output",r.get("latency")),
                       latency=r.get("latency",r.get("first_output",0)-r.get("first_window",0)),
                       ii_hist=hist,frame_cycles=r["frame_cycles"],reads=r.get("reads",""),
                       read_cycles=r.get("read_cycles",""),starved=r.get("starved",""),
                       idle=r.get("idle",""),blocked=r["blocked"],multipliers=mul[c][0],
                       operands=mul[c][1],outputs_checked=r["outputs"],**t,**speed,
                       target_mpx_s_mm2=round(45e9/r["frame_cycles"]/t["area_um2"],3) if fixed else "",
                       timing="PASS" if fixed else "FAIL")
            results[IDS[c],mode,bits] = row
            rows.append(row)
        table(out,file,rows)
    comparisons = []
    for (label,mode,bits),r in results.items():
        for new,ref in [("W12","U2"),("W6","W12"),("W6","P9"),("W4","P9")]:
            if label!=new:
                continue
            b = results[ref,mode,bits]
            if new=="W12" and any(r[k]!=b[k] for k in ("reads","frame_cycles","ii_hist")):
                raise ValueError((mode,bits))
            ratio = b["frame_cycles"]/r["frame_cycles"]
            comparisons.append(dict(new=new,ref=ref,mode=mode,bits=bits,
                saving_pct=round(100*(1-r["area_um2"]/b["area_um2"]),4),
                speedup50=round(ratio,6) if r["target_mpx_s"] and b["target_mpx_s"] else "",
                speedup_est=round(ratio*r["estimated_fmax_mhz"]/b["estimated_fmax_mhz"],6)
                if r["estimated_mpx_s"] and b["estimated_mpx_s"] else ""))
    table(out,"comparisons.csv",comparisons)
    plot(results,out)


def plot(data,out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,ax = plt.subplots(figsize=(8,5),layout="constrained")
    for label in IDS.values():
        r = data[label,"ideal",""]
        x,y = r["area_um2"]/1000,r["estimated_mpx_s"]
        if y!="":
            ax.scatter(x,y,s=60)
            ax.annotate(label+("*" if r["timing"]!="PASS" else ""),(x,y),
                        xytext=(6,3),textcoords="offset points")
    ax.margins(.12)
    ax.set(xlabel="Core area (1000 µm²)",ylabel="Estimated Moutputs/s",
           title="Ideal input • 900 outputs per frame • SKY130 HD TT")
    ax.grid(alpha=.2)
    fig.savefig(out/"area_rate.png",dpi=180)
    plt.close(fig)
    fig,ax = plt.subplots(figsize=(8,5),layout="constrained")
    for i,label in enumerate(["P9","U2","W12","W6","W4"]):
        values = [data[label,"M1",b]["target_mpx_s"] for b in (8,24,72)]
        ax.bar(np.arange(3)+(i-2)*.16,[v or np.nan for v in values],.15,
               label=label+("*" if "" in values else ""))
    ax.set_xticks(range(3),["8","24","72"])
    ax.set(xlabel="Input bits/cycle",ylabel="Moutputs/s",title="M1 • Full frames at 50 MHz")
    ax.legend(ncol=5)
    fig.savefig(out/"bandwidth.png",dpi=180)
    plt.close(fig)
