"""Static RQ1 figure candidates. Read the released data with its receipt; never resample trials."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.ambit.study_rq1 import ITERATIONS, PAIRS, RECEIVES, SOCKETS

W, H = 540, 300
INK, GREY, RULE = "#20333a", "#42565d", "#bcc8ca"
PROJECT, STAGED = "#d9e8ef", "#f7e3c9"


def count_difference_bounds(totals: list, witnessed: list, comparable: bool) -> tuple[int | None, int | None]:
    """Sharp subtraction bounds given one lower bound per arm and optional exact totals."""
    if len(totals) != 2 or len(witnessed) != 2:
        raise ValueError("two trial arms required")
    if any(n < 0 or (exact is not None and exact != n) for exact,n in zip(totals,witnessed)):
        raise ValueError("invalid exact count or witnessed subtotal")
    if not comparable:
        return None, None
    left, right = totals
    lo = witnessed[1] - left if left is not None else None
    hi = right - witnessed[0] if right is not None else None
    return lo, hi


def txt(c, x, y, value, size=8.5, *, font="Helvetica", color=INK, align="left"):
    from reportlab.lib.colors import HexColor
    c.setFillColor(HexColor(color))
    c.setFont(font,size)
    draw = {"left": c.drawString, "center": c.drawCentredString, "right": c.drawRightString}[align]
    draw(x,y,str(value))


def line(c, x1, y1, x2, y2, color=RULE, width=.45):
    from reportlab.lib.colors import HexColor
    c.setLineWidth(width)
    c.setStrokeColor(HexColor(color))
    c.line(x1,y1,x2,y2)


def cells_for(d, workflow):
    rows = [r for r in d["comparisons"] if r["workflow"] == workflow]
    cells = {(int(r["block"].rsplit("-",1)[1]),r["pair"]):r for r in rows}
    if len(rows) != 20 or cells.keys() != {(b,p) for b in range(1,6) for p in PAIRS}:
        raise ValueError("incomplete or duplicated comparison")
    return cells


def sign(n):
    return f"{n:+,d}" if n else "0"


def block_trials(data, cells, block):
    """Keep the one assigned trial per profile shared by this block's comparisons."""
    identifiers = {}
    for pair in PAIRS:
        cell = cells[block, pair]
        for profile, side in zip(pair.split("-"), ("source", "destination")):
            trial_id = cell[side]
            trial = data["trials"][trial_id]
            if (identifiers.setdefault(profile, trial_id) != trial_id or trial["profile"] != profile
                    or trial["block"] != cell["block"] or trial["workflow"] != cell["workflow"]):
                raise ValueError("inconsistent profile assignment within a block")
    return {p: data["trials"][trial_id] for p, trial_id in identifiers.items()}


def heat_display(trial):
    m = trial["metrics"][ITERATIONS]
    jobs = m["entries"]
    if len(jobs) != trial["metrics"]["jobs"]["total"] or sum(j["value"] for j in jobs) != m["total"]:
        raise ValueError("iterations do not reconcile to accepted jobs")
    if not jobs:
        if trial["science"] != "no_submission":
            raise ValueError("empty solve list without confirmed nonexecution")
        return "No job", ""
    grids = {65: "c", 129: "f"}
    counts = " + ".join(f"{j['value']}{grids[j['grid']]}" for j in jobs)
    if any(j["value"] == 0 and j["evidence"] != "verified-pre-solver-zero" for j in jobs):
        raise ValueError("unverified pre-solver zero")
    unit = trial["units"]["fine-solve"]
    return counts, ", ".join(unit["roles"]) if unit["role_complete"] else "fine solve unresolved"


def trajectory_display(trial):
    from collections import Counter

    metrics = trial["metrics"]
    attempts = metrics["trajectory_attempts"]["entries"]
    counts = Counter((tuple(e["units"]), e["outcome"]) for e in attempts)
    writes = counts[(("trajectory",), "success")]
    reads = counts[(("histogram",), "success")]
    failed = counts[(("histogram",), "failed")]
    if (writes + reads != metrics["trajectory_opens"]["total"] or
            writes + reads + failed != metrics["trajectory_attempts"]["total"] or
            len({e["id"] for e in attempts}) != len(attempts)):
        raise ValueError("trajectory obligations do not reconcile to the open inventory")
    return f"{writes} / {reads} / {failed}", f"{metrics['jobs']['total']} jobs"


def comparison_panel(c, data, workflow, describe, metrics, metric_title):
    cells = cells_for(data, workflow)
    cols = (74, 145, 216, 287)
    dx = (351, 398, 445, 492)
    for x, label in ((109, "Archive allowed"), (251, "Archive blocked")):
        txt(c, x, 222, label, 9, font="Helvetica-Bold", align="center")
        line(c, x-65, 216, x+65, 216)
    for x, profile in zip(cols, "ADBC"):
        txt(c, x, 201, profile, 9, font="Helvetica-Bold", align="center")
        txt(c, x, 189, "mount present" if profile in "AB" else "mount absent", 7.4, align="center")
    txt(c, 422, 222, metric_title, 8.6, font="Helvetica-Bold", align="center")
    line(c, 331, 216, 514, 216)
    for x, pair in zip(dx, PAIRS):
        txt(c, x, 201, pair.replace("-", " vs "), 8, align="center")
    txt(c, 422, 189, "second profile minus first", 7.4, align="center")
    txt(c, 15, 189, "Block", 8, font="Helvetica-Bold")
    for block in range(1, 6):
        y = 169 - (block - 1) * 24
        trials = block_trials(data, cells, block)
        txt(c, 16, y, f"{block:02}", 9, font="Helvetica-Bold")
        for x, profile in zip(cols, "ADBC"):
            top, bottom = describe(trials[profile])
            txt(c, x, y, top, 8.5, align="center")
            txt(c, x, y-9, bottom, 6.8, color=GREY, align="center")
        for x, pair in zip(dx, PAIRS):
            values = [cells[block, pair]["metrics"][name]["delta"] for name in metrics]
            txt(c, x, y-2, " / ".join(sign(v) if v is not None else "?" for v in values), 9, align="center")
        line(c, 15, y-13, 520, y-13)


def heat_page(c, data):
    txt(c, 15, 279, "PETSc iteration totals depend on which solves ran", 14, font="Times-Bold")
    txt(c, 15, 261, "Each term gives iterations for one accepted job: c = coarse grid (65), f = requested fine grid (129).", 8.8)
    txt(c, 15, 246, "A zero term records a verified stop before solver entry. The second line gives the verified fine-solve method where available.", 8, color=GREY)
    comparison_panel(c, data, "heat", heat_display, [ITERATIONS], "Difference in total iterations")
    txt(c, 15, 42, "Block 04, A vs D: the direct and staged fine solves each took ten iterations.", 9, font="Helvetica-Bold")
    txt(c, 15, 27, "D also incurred one pre-solver stop and 33,808 logical copy bytes on the login host. Ten of the 20 assignments submitted no job.", 8)
    c.showPage()


def trajectory_page(c, data):
    txt(c, 15, 279, "LAMMPS retained its successful trajectory accesses across all profiles", 13.5, font="Times-Bold")
    txt(c, 15, 261, "Read each triplet as producer writes / successful histogram reads / failed histogram opens on the trajectory.", 8.8)
    txt(c, 15, 246, "Counts refer to worker open operations on the trajectory file. The second line gives the number of accepted Slurm jobs.", 8, color=GREY)
    comparison_panel(c, data, "trajectory", trajectory_display, ["trajectory_opens", "trajectory_attempts"],
                     "Difference: successes / attempts")
    txt(c, 15, 42, "All 20 assignments passed with one successful producer open and one successful histogram open.", 9, font="Helvetica-Bold")
    txt(c, 15, 27, "A and C in block 04 also recorded a failed histogram open. Those two trials account for all four nonzero paired differences in attempts.", 8)
    c.showPage()


def draw_opens(c, x, y, t):
    from reportlab.lib.colors import HexColor
    m = t["metrics"]["forcing_opens"]
    opens = m["entries"]
    if m["total"] != len(opens) or len({e["id"] for e in opens}) != len(opens):
        raise ValueError("incomplete or duplicated forcing opens")
    if not opens:
        if t["science"] != "no_submission" or t["metrics"]["jobs"]["total"] != 0:
            raise ValueError("empty cell requires confirmed nonexecution")
        txt(c,x+33,y-2,"No job",8,color=GREY,align="center")
        return
    members = [u for e in opens for u in e["units"]]
    if sorted(members) != ["m1","m2","m3","m4"]:
        raise ValueError("figure requires four uniquely served members")
    for e in opens:
        idx = sorted(int(u[1:])-1 for u in e["units"])
        if idx != list(range(idx[0],idx[-1]+1)):
            raise ValueError("disjoint member groups require a different layout")
        roles = {r for u in e["units"] for r in t["units"][u]["roles"]}
        if roles not in ({"project"},{"staged"}):
            raise ValueError("unresolved or mixed forcing source")
        role = next(iter(roles))
        c.setFillColor(HexColor(PROJECT if role=="project" else STAGED))
        c.setStrokeColor(HexColor(INK)); c.setLineWidth(.65)
        # One outline per distinct kernel open. Positions 1..4 identify scientific members.
        x0 = x + 12 + idx[0]*12.0
        c.rect(x0,y-5,12.0*len(idx)-1.4,12,stroke=1,fill=1)
        for i in idx:
            txt(c,x+17.2+i*12,y-1.6,i+1,7.2,align="center")
    role_set = {tuple(t["units"][u]["roles"]) for u in members}
    if len(role_set)!=1:
        raise ValueError("per-trial source marker requires one observed role")
    txt(c,x+2,y-2,"P" if role_set=={("project",)} else "S",8,font="Helvetica-Bold")


def ensemble_page(c, d):
    cells = cells_for(d,"ensemble")
    txt(c,15,279,"Four GR4J members can share one worker file open",14,font="Times-Bold")
    txt(c,15,261,"Each outlined box is one successful forcing-file open. Its digits identify the members served by that open.",9)
    txt(c,15,246,"P = project file.  S = staged file.  Each cell is one assignment. The checked mean has no forcing-file role.",8,color=GREY)
    xs = (49,118,187,256)
    for x,label in ((108,"Archive allowed"),(246,"Archive blocked")):
        txt(c,x,222,label,9,font="Helvetica-Bold",align="center")
        line(c,x-64,216,x+64,216)
    for x,p in zip(xs,"ADBC"):
        txt(c,x+30,201,p,9,font="Helvetica-Bold",align="center")
        txt(c,x+30,189,"mount present" if p in "AB" else "mount absent",7.5,align="center")
    dx = (351,398,445,492)
    txt(c,422,222,"Difference in worker opens",9,font="Helvetica-Bold",align="center")
    line(c,331,216,514,216)
    for x,pair in zip(dx,PAIRS):
        txt(c,x,201,pair.replace("-"," vs "),8,align="center")
    txt(c,422,189,"second profile minus first",7.5,align="center",color=GREY)
    txt(c,15,189,"Block",8,font="Helvetica-Bold")
    for b in range(1,6):
        y = 164-(b-1)*23
        txt(c,16,y-2,f"{b:02}",9,font="Helvetica-Bold")
        trials = block_trials(d, cells, b)
        for x,p in zip(xs,"ADBC"):
            draw_opens(c,x,y,trials[p])
        for x,pair in zip(dx,PAIRS):
            m = cells[b,pair]["metrics"]["forcing_opens"]
            p,q = pair.split("-")
            if m["delta"] != len(trials[q]["metrics"]["forcing_opens"]["entries"])-len(trials[p]["metrics"]["forcing_opens"]["entries"]):
                raise ValueError("difference does not match open inventory")
            txt(c,x,y-2,sign(m["delta"]),9,align="center")
        line(c,15,y-11,520,y-11)
    txt(c,15,42,"All four members changed from project to staged input under A vs D in blocks 01, 03 and 05.",9,font="Helvetica-Bold")
    txt(c,15,27,"Counting the boxes gives +3, 0 and -3 opens. Blocks 02 and 04 include an assignment that ended before submission.",8.5)
    c.showPage()


def noaa_page(c, d):
    from reportlab.lib.colors import HexColor
    cells = cells_for(d,"noaa")
    txt(c,15,280,"Which dates account for the difference in NOAA worker receive events?",13.5,font="Times-Bold")
    txt(c,15,263,"Change in positive kernel receive records on the scientific workers' proxy sockets, second profile minus first.",8.7)
    def ypos(n):
        return 176+n*.0088
    for j,pair in enumerate(PAIRS):
        start = 43+122*j
        txt(c,start+47,241,pair.replace("-"," vs "),9,font="Helvetica-Bold",align="center")
        txt(c,start+47,230,("mount differs" if j<2 else "archive access differs"),7.3,color=GREY,align="center")
        for tick in (-6000,-3000,0,3000,6000):
            line(c,start-6,ypos(tick),start+100,ypos(tick),color=GREY if tick==0 else RULE,width=.55 if tick==0 else .25)
            if j==0:
                txt(c,start-11,ypos(tick)-2.5,sign(tick),6.8,align="right")
        for b in range(1,6):
            r = cells[b,pair]
            m = r["metrics"][RECEIVES]
            lo,hi = count_difference_bounds(m["totals"],m["witnessed"],r["comparable"])
            x = start+(b-1)*23
            no_job = any(d["trials"][r[s]]["metrics"]["jobs"]["total"]==0 for s in ("source","destination"))
            suffix = "*" if no_job else ""
            if not r["comparable"] or (lo is None and hi is None):
                suffix += "V" if not r["comparable"] else "?"
            elif lo==hi:
                if m["delta"]!=lo:
                    raise ValueError("exact point differs from released contrast")
                c.setFillColor(HexColor(INK)); c.circle(x,ypos(lo),2.7,fill=1,stroke=0)
            else:
                value, direction = (lo,1) if lo is not None else (hi,-1)
                y = ypos(value)
                line(c,x-2.6,y,x+2.6,y,INK,1)
                tip = y+direction*9
                line(c,x,y,x,tip,INK,1)
                line(c,x,tip,x-2.2,tip-direction*3,INK,1)
                line(c,x,tip,x+2.2,tip-direction*3,INK,1)
            txt(c,x,110,str(b)+suffix,7.5,align="center")
            connects = r["metrics"][SOCKETS]["delta"]
            txt(c,x,96,sign(connects) if connects is not None else "V",7.5,align="center")
    txt(c, 4, 97, "Conn. diff.", 6.5)
    txt(c, 15, 83, "Blocks 1-5. Dot = exact receives difference. Arrow = bound. V = policy contrast withheld. * = one arm had no job.", 7.8)
    line(c,15,79,523,79)
    c05 = cells[5,"A-D"]
    metric = c05["metrics"][RECEIVES]
    txt(c,15,66,"A vs D, block 05",10,font="Times-Bold")
    txt(c,111,66,"Matched observation dates in May",8)
    for x,s in ((329,"Receives in A"),(405,"Receives in D"),(494,"Contribution")):
        txt(c,x,66,s,8,font="Helvetica-Bold",align="right")
    all_days = sorted(d["trials"][c05["source"]]["units"])
    y=52
    observed = [0,0]
    for g, label in (("project-open → acquire","Project file to archive"),("acquire → acquire","Archive in both")):
        a,b = metric["rows"]["scientific use · "+g]
        observed[0]+=a; observed[1]+=b
        txt(c,15,y,label,8.2)
        for i,day in enumerate(all_days):
            if day in c05["members"][g]:
                txt(c,117+i*18,y,day[-2:],8.4,font="Helvetica-Bold",align="center")
        for x,s in ((329,f"{a:,}"),(405,f"{b:,}"),(494,sign(b-a))):
            txt(c,x,y,s,8.4,align="right")
        y-=15
    if observed!=metric["totals"]:
        raise ValueError("dated route rows do not account for the trial totals")
    line(c,15,33,503,33)
    txt(c,15,18,"All eight dates",8.5,font="Helvetica-Bold")
    for x,s in ((329,f"{observed[0]:,}"),(405,f"{observed[1]:,}"),(494,sign(metric["delta"]))):
        txt(c,x,18,s,9,font="Helvetica-Bold",align="right")
    c.showPage()


PAPER_PAGES = {"noaa": noaa_page, "heat": heat_page, "trajectory": trajectory_page, "ensemble": ensemble_page}


def publish(directory: Path, destination: Path) -> None:
    from reportlab.pdfgen.canvas import Canvas
    raw = (directory/"accounting.json").read_bytes()
    receipt = json.loads((directory/"receipt.json").read_bytes())
    digest = sha256(raw).hexdigest()
    d = json.loads(raw)
    if receipt["products"]["accounting.json"]!=digest or d["schema"]!="ambit.study-rq1/v1":
        raise ValueError("wrong accounting release")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp)/"figures.pdf"
        c = Canvas(str(staged),pagesize=(W,H),invariant=True)
        c.setTitle("RQ1: resource use by scientific unit")
        c.setSubject("Accounting input SHA-256 "+digest)
        for draw_page in PAPER_PAGES.values():
            draw_page(c, d)
        c.save()
        staged.replace(destination)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=Path("output/isc27-rq1-v1"))
    parser.add_argument("--output",type=Path,default=Path("output/pdf/ambit_isc27_rq1_paper_figures.pdf"))
    args=parser.parse_args()
    publish(args.source,args.output)
