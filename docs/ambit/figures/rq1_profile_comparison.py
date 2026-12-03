"""Render four aligned RQ1 comparison sheets from the released accounting product.

Run from the repository root with Python and ReportLab:
    python -m docs.ambit.figures.rq1_profile_comparison
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from src.ambit.study_rq1 import ITERATIONS, METRICS, PAIRS, RECEIVES, SOCKETS
from src.ambit.study_rq1_report import NAMES, TITLES

PAGE = (1060, 670)
LEFT, GRID, STEP, GAP = 30, 180, 39.9, 14
INK, MUTED, LINE = "#102f3b", "#435964", "#b8c5c6"
CHANGE, UP, DOWN, NEUTRAL = "#c2e2e4", "#f7e2c7", "#dce9f5", "#f0f3f2"
ROLES = {"project-open": "P", "project": "P", "staged-open": "S", "staged": "S",
         "acquire": "A", "direct": "D", "cold": "C", "read": "R", "write": "W",
         "failed": "F", "unexecuted": "U", "unresolved": "?", "inapplicable": "-"}
LEGEND = {
    "noaa": "P  project file     S  staged file     A  verified worker acquisition",
    "heat": "D  direct seed     S  staged seed     C  cold solve",
    "trajectory": "W  producer write     R  histogram read",
    "ensemble": "P  project forcing file     S  staged forcing file     -  forcing-source role inapplicable to the mean",
}
SCOPE = {
    "noaa": "Scientific unit: one observation date. Compare the source that supplied each date to its worker.",
    "heat": "Scientific unit: the requested 129-grid solve. The iteration row includes all accepted solves, including work on another grid.",
    "trajectory": "Scientific units: the trajectory and its histogram. Compare the worker's file operation for each obligation.",
    "ensemble": "Scientific units: four GR4J members and their mean. Compare the forcing-file source for each member.",
}
EXAMPLES = {
    "noaa": (5, RECEIVES, "Worker receives by dated source",
             "Six dates switched to worker acquisition. Two dates retained it."),
    "heat": (4, "seed_opens", "Resource use with a direct seed and a staged seed",
             "Both fine solves opened a seed and reached the same iteration count. The staged trial also copied the seed on the login host and used a second job."),
    "trajectory": (4, "trajectory_attempts", "Trajectory open attempts by obligation and outcome",
                   "Both successful operations recurred. The failed histogram open accounts for the difference in attempts."),
    "ensemble": (3, "forcing_opens", "Resource use after all four members changed forcing source",
                 "Worker open counts and login copy bytes were equal across these trials, although their forcing-file sources and job counts differed."),
}
ROW_LABELS = {SOCKETS: "Worker proxy connections", RECEIVES: "Worker positive receives",
              "trajectory_attempts": "All trajectory open attempts", "logical_copy_bytes": "Login logical copy bytes",
              "copied_bytes": "Login logical copy bytes"}
GROUP_LABELS = {("noaa", "scientific use · acquire → acquire"): "Worker acquisition in both profiles",
                ("noaa", "scientific use · project-open → acquire"): "Project file to worker acquisition",
                ("heat", "scientific use · direct → staged"): "Direct seed to staged seed",
                ("trajectory", "scientific use · read → read"): "Histogram read succeeded",
                ("trajectory", "scientific use · write → write"): "Trajectory write succeeded",
                ("trajectory", "failed attempt in recorded job · read → read"): "Histogram read failed in an attempted job",
                ("ensemble", "scientific use · project → staged"): "Project forcing file to staged forcing file"}


def text(c, x, y, value, size=10, *, font="Helvetica", color=INK, align="left"):
    c.setFont(font, size)
    c.setFillColor(HexColor(color))
    if align == "center":
        c.drawCentredString(x, y, value)
    elif align == "right":
        c.drawRightString(x, y, value)
    else:
        c.drawString(x, y, value)


def rule(c, x, end, y):
    c.setStrokeColor(HexColor(LINE))
    c.setLineWidth(0.55)
    c.line(x, y, end, y)


def signed(value):
    return "0" if value == 0 else f"{value:+,d}"


def tile(c, x, y, value, fill, *, size=8.5):
    if fill:
        c.setFillColor(HexColor(fill))
        c.rect(x+0.6, y-4, STEP-1.2, 15, fill=1, stroke=0)
    text(c, x+STEP/2, y, value, size, align="center")


def column(i):
    return GRID + i * STEP + (i // 5) * GAP


def route_keys(cells):
    by_cell = []
    for cell in cells:
        units = {}
        for group, members in cell["members"].items():
            first, second = group.split(" → ")
            for unit in members:
                if unit in units:
                    raise ValueError(f"duplicate scientific unit {unit}")
                units[unit] = (f"{ROLES[first]} / {ROLES[second]}", cell["classification"][group])
        by_cell.append(units)
    if any(v.keys() != by_cell[0].keys() for v in by_cell):
        raise ValueError("the assigned unit universe changed")
    return by_cell


def delta_cell(cell, metric):
    policy_missing = not cell["comparable"]
    coverage_missing = None in metric["totals"]
    if policy_missing or coverage_missing:
        if metric["delta"] is not None:
            raise ValueError("an unsupported difference is signed")
        return ("V+E" if policy_missing and coverage_missing else "V" if policy_missing else "E"), None
    left, right = metric["totals"]
    value = metric["delta"]
    if right-left != value:
        raise ValueError("paired difference differs from arm totals")
    return signed(value), UP if value > 0 else DOWN if value < 0 else NEUTRAL


def worked_panel(c, w, cells, y):
    block, name, title, caption = EXAMPLES[w]
    cell = next(cell for cell in cells if cell["pair"] == "A-D" and cell["block"] == f"{w}-{block:02}")
    m = cell["metrics"][name]
    rule(c, LEFT, 1028, y+10)
    text(c, LEFT, y-9, f"A vs D, block {block:02d}   |   {title}", 14, font="Times-Bold")
    text(c, LEFT, y-26, caption, 10)
    xvals = (430, 510, 610)
    for x, hdr in zip(xvals, ("A", "D", "Difference")):
        text(c, x, y-49, hdr, 10, font="Helvetica-Bold", align="right")
    if w in ("heat", "ensemble"):
        rows = [(ROW_LABELS.get(n, NAMES[n]), *cell["metrics"][n]["totals"]) for n in METRICS[w]]
    else:
        rows = [(GROUP_LABELS[w,group], *amounts) for group, amounts in m["rows"].items()]
    for label, left, right in rows:
        y -= 16
        text(c, LEFT, y-49, label, 10)
        for x, val in zip(xvals, (f"{left:,}",f"{right:,}",signed(right-left))):
            text(c, x, y-49, val, 10, align="right")
    if w in ("heat", "ensemble"):
        return
    rule(c, LEFT, 620, y-54)
    text(c, LEFT, y-68, "Total", 10, font="Helvetica-Bold")
    for x, val in zip(xvals, (f"{m['totals'][0]:,}", f"{m['totals'][1]:,}", signed(m["delta"]))):
        text(c, x, y-68, val, 10, font="Helvetica-Bold", align="right")


def page(c, data, w, pageno):
    indexed = {(r["pair"],r["block"]):r for r in data["comparisons"] if r["workflow"]==w}
    cells = [indexed[pair,f"{w}-{b:02}"] for pair in PAIRS for b in range(1,6)]
    if len(indexed) != 20:
        raise ValueError("expected four one-rule pairs and five blocks")
    key = route_keys(cells)
    text(c, LEFT, 637, TITLES[w], 24, font="Times-Bold")
    text(c, 1028, 641, f"RQ1    /    {pageno} of 4", 10, align="right")
    text(c, LEFT, 613, SCOPE[w], 11)
    text(c, LEFT, 595, "Each column compares two separate assignments in the same block. Read down the column to connect a route to the change in resource use.", 10, color=MUTED)
    for j, subtitle in enumerate(("Archive allowed", "Archive blocked", "Mount present", "Mount absent")):
        start = column(j*5)
        center = start + STEP*2.5
        text(c, center, 559, PAIRS[j].replace("-", " vs "), 13, font="Helvetica-Bold", align="center")
        text(c, center, 544, subtitle+" in both", 9.5, align="center")
        for b in range(5):
            text(c, start+STEP*(b+0.5), 522, f"{b+1:02d}", 9, align="center")
    for j, title in enumerate(("Project mount differs", "Worker archive access differs")):
        start, end = column(10*j), column(10*j+9)+STEP
        text(c,(start+end)/2,579,title,11,font="Helvetica-Bold",align="center")
        rule(c,start,end,573)
    text(c, LEFT, 522, "Block", 10, font="Helvetica-Bold")
    rule(c, LEFT, 1028, 516)
    text(c, LEFT, 498, "Scientific route for each unit", 13, font="Times-Bold")
    text(c, GRID+36, 499, LEGEND[w] + "     |     F  failed     U  unexecuted     ?  unresolved", 9.5, color=MUTED)
    y = 477
    for u in sorted(key[0], key=lambda u:(u=="mean",u=="histogram",u)):
        label = ("May "+u[-2:]+", 2023") if w=="noaa" else {"fine-solve":"Fine solve", "mean":"Checked mean"}.get(u,u.capitalize())
        text(c, LEFT, y, label, 10)
        for i,k in enumerate(key):
            pair, kind = k[u]
            tile(c,column(i),y,pair,CHANGE if kind=="changed" else NEUTRAL if kind=="retained" else None)
        y -= 16
    text(c, LEFT, y-2, "Scientific verdict", 10)
    for i,cell in enumerate(cells):
        verdict = {"pass":"P","fail":"F","unknown":"?", "no_submission":"N"}
        value = " / ".join(verdict[data["trials"][cell[s]]["science"]] for s in ("source","destination"))
        tile(c,column(i),y-2,value,None)
    y -= 30
    text(c, LEFT, y, "Difference in resource use", 13, font="Times-Bold")
    text(c, GRID+36, y+1, "Second profile minus first. Blue = decrease, orange = increase, grey = exact zero. E = incomplete amount, V = policy verification incomplete.", 9.5, color=MUTED)
    for name in METRICS[w]:
        y -= 16
        text(c,LEFT,y,ROW_LABELS.get(name,NAMES[name]),10)
        for i,cell in enumerate(cells):
            val,fill = delta_cell(cell,cell["metrics"][name])
            tile(c,column(i),y,val,fill,size=7.1 if len(val)>7 else 8.5)
    worked_panel(c,w,cells,y-34)
    rule(c,LEFT,1028,38)
    text(c,LEFT,23,"Route cells show first / second profile. Teal marks a verified change. Verdicts use P = pass, F = fail, N = no submission and ? = unknown. Login permissions remain fixed.",9,color=MUTED)
    c.showPage()


def draw(source: Path, output: Path) -> None:
    raw = (source/"accounting.json").read_bytes()
    receipt = json.loads((source/"receipt.json").read_bytes())
    if receipt["products"]["accounting.json"] != sha256(raw).hexdigest():
        raise ValueError("accounting input does not match its release receipt")
    data = json.loads(raw)
    if data["schema"] != "ambit.study-rq1/v1" or len(data["trials"]) != 80 or len(data["comparisons"]) != 80:
        raise ValueError("unexpected RQ1 edition or assignment matrix")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "comparison.pdf"
        c = Canvas(str(staged),pagesize=PAGE,invariant=1)
        c.setTitle("RQ1 | Scientific routes and resource use across worker profiles")
        c.setSubject("Accounting input SHA-256 " + sha256(raw).hexdigest())
        for i,w in enumerate(METRICS,1):
            page(c,data,w,i)
        c.save()
        staged.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("output/isc27-rq1-v1"))
    parser.add_argument("--output", type=Path, default=Path("output/pdf/ambit_isc27_rq1_profile_comparisons.pdf"))
    args = parser.parse_args()
    draw(args.source,args.output)
