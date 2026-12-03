"""Show the RQ1 formal definitions instantiated on every released block and profile pair."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.ambit.study_rq1 import METRICS, PAIRS, RECEIVES, ITERATIONS
from src.ambit.study_rq1_report import NAMES, TITLES

DEFAULT = {"noaa": RECEIVES, "heat": ITERATIONS, "trajectory": "trajectory_attempts", "ensemble": "forcing_opens"}
PROFILES = {"A": "mount present, archive allowed", "B": "mount present, archive blocked",
            "C": "mount absent, archive blocked", "D": "mount absent, archive allowed"}
EFFECT = {"noaa": "obtain the dated observation for the worker calculation",
          "heat": "perform the requested fine-grid solve",
          "trajectory": "produce the trajectory", "histogram": "compute the histogram from the trajectory",
          "ensemble": "compute the member result using its forcing input", "mean": "compute the ensemble mean"}
DEFAULT_CELL = "noaa-05-A-D"
SIDES = ("source", "destination")


def route_sets(cell: dict, arms: list[dict]) -> tuple[dict, dict, dict]:
    """Recover admitted role sets from each arm before checking their intersections."""
    if set(arms[0]) != set(arms[1]):
        raise ValueError("the two trials have different scientific unit universes")
    side_sets = []
    for arm in arms:
        groups = defaultdict(set)
        for unit, row in arm.items():
            if row["role_complete"] and row["roles"]:
                groups[" + ".join(sorted(set(row["roles"])))].add(unit)
        side_sets.append(groups)
    left, right = side_sets
    matches = {a + " → " + b: common for a, units in left.items()
               for b, others in right.items() if (common := units & others)}
    expected = {group: set(units) for group, units in cell["members"].items()
                if cell["classification"][group] in {"changed", "retained"}}
    memberships = [u for units in cell["members"].values() for u in units]
    if matches != expected or set(memberships) != set(arms[0]) or len(memberships) != len(set(memberships)):
        raise ValueError("role intersections or scientific unit accounting differ from the release")
    return left, right, matches


def quantity(total: int | None, witnessed: int) -> str:
    return f"{total:,}" if total is not None else f"unknown ({witnessed:,} witnessed)"


def signed(value):
    return f"{value:+,}" if value else "0"


def unit_set(units):
    return "{" + ", ".join(escape(u) for u in sorted(units)) + "}"


def table(head, rows):
    return ('<div class="scroll"><table><thead><tr>' + ''.join('<th scope="col">'+v+'</th>' for v in head)
            + '</tr></thead><tbody>' + ''.join('<tr>'+''.join('<td>'+str(v)+'</td>' for v in row)+'</tr>' for row in rows)
            + '</tbody></table></div>')


def witness(unit):
    concrete = unit["concrete"]
    ranks = ["/".join(map(str,r)) for r in concrete["job_step_ranks"]]
    jobs = [m["attempt"] for m in unit["method"]]
    files = sorted({path for o in concrete["objects"] for path in o["paths"]})
    endpoints = sorted({str(e["address"])+":"+str(e["port"])
                        for row in concrete["dated_proxy"] for e in row["endpoints"]})
    pieces = []
    for label, values in (("Attempts",jobs), ("Observed job/step/rank",ranks),
                          ("Observed file path",files), ("Dated proxy endpoint",endpoints)):
        if values:
            pieces.append(escape(label)+": "+", ".join(map(escape,values)))
    if unit["evidence"]:
        pieces.append("Resource event IDs: " + ", ".join("<code>"+escape(e)+"</code>" for e in unit["evidence"]))
    return "<br>".join(pieces) or "No linked worker resource record for this unit in the RQ1 projection."


def render_metric(c, name, data):
    m = c["metrics"][name]
    p,q = c["pair"].split("-")
    vals = [quantity(n,s) for n,s in zip(m["totals"],m["witnessed"])]
    if not c["comparable"]:
        reason = "The policy verification rule withholds this contrast."
    else:
        reason = ""
    if None in m["totals"]:
        reason += " An arm total is incomplete."
    left,right = m["totals"]
    if m["delta"] is None:
        if not reason.strip():
            raise ValueError("missing reason for unsigned difference")
        eq = "Signed difference unavailable. " + reason.strip()
    else:
        if reason or m["delta"] != right-left:
            raise ValueError("invalid signed difference")
        eq = f"{right:,} − {left:,} = {signed(m['delta'])}"
    rows = []
    for group, (a,b) in m["rows"].items():
        rows.append([escape(group), f"{a:,}", f"{b:,}", signed(b-a) if m["delta"] is not None else "—"])
    if [sum(v[i] for v in m["rows"].values()) for i in (0,1)] != m["witnessed"]:
        raise ValueError("the disjoint accounting rows do not reconcile")
    default = " open" if name == DEFAULT[c["workflow"]] else ""
    section = [f'<details class="metric" id="{c["block"]}-{c["pair"]}-{name}"{default}><summary>',
               f'<b>{escape(NAMES[name])}</b> <span>{eq}</span></summary>',
               f'<p><i>j</i> = {escape(data["observables"][name])}</p>',
               table([f'Y<sub>t<sub>b,{p}</sub>,j</sub> · {p}', f'Y<sub>t<sub>b,{q}</sub>,j</sub> · {q}',
                      'δ<sub>b,j</sub> = second minus first'], [[*vals,eq]])]
    if rows:
        section += [table(["Where the observed work was attributed", f"{p} witnessed", f"{q} witnessed", "Contribution"], rows)]
        if m["delta"] is not None and len(rows) > 1:
            terms = [f"({signed(b-a)})" for a,b in m["rows"].values()]
            section.append("<p>Adding the contributions gives "+" + ".join(terms)+" = <strong>"+signed(m["delta"])+"</strong>.</p>")
    else:
        section += ["<p>Neither assignment has a witnessed occurrence in this scope.</p>"]
    section += ['</details>']
    return "".join(section)


def comparison(c, data):
    w, p, q = c["workflow"], *c["pair"].split("-")
    trials = [data["trials"][c[s]] for s in SIDES]
    arms = [t["units"] for t in trials]
    left,right,matches = route_sets(c,arms)
    slug = c["block"]+"-"+c["pair"]
    b = c["block"].rsplit("-",1)[1]
    units = sorted(arms[0], key=lambda u:(u=="mean",u=="histogram",u))
    group_at = {u:g for g,us in c["members"].items() for u in us}
    first = units[0]
    effect = EFFECT[first] if first in ("histogram","mean") else EFFECT[w]
    blocklink = "isc27-rq1-v1/index.html#"+slug
    hid = "" if slug==DEFAULT_CELL else " hidden"
    out = [f'<article id="{slug}"{hid}><h2>{TITLES[w]} · {p} vs {q} · block {b}</h2>',
           table(["Symbol","Meaning in this comparison","Value"],[
               ["<i>W</i>","Workflow being studied",TITLES[w]],
               ["<i>p, q</i>","Assigned worker access profiles",f"{p} ({PROFILES[p]}) and {q} ({PROFILES[q]})"],
               ["<i>b</i>","Repetition block",b],
               ["<i>t</i><sub>b,p</sub>, <i>t</i><sub>b,q</sub>","The two assigned trials",
                "<code>"+escape(c["source"])+"</code><br><code>"+escape(c["destination"])+"</code>"],
               ["<i>U</i>","Scientific units matched across the trials",unit_set(units)],
               ["<i>k</i> = (ℓ, u, effect)","One example of the scientific obligation",
                "(scientific activity, "+escape(first)+", "+escape(effect)+")"],
               ["ρ","Rule used to compare routes",escape(data["rules"][w])],
           ]),
           '<h3>From trial history to the route for each unit</h3>',
           '<p><i>G</i><sub>t</sub> is the recorded history of one execution. '
           '<i>R</i><sub>ρ</sub>(<i>t,u</i>) selects the part that answers the route question for unit <i>u</i>. '
           'The two columns show the resulting role or execution status. Expand a history to inspect the attempts and resource witnesses behind it.</p>']
    rr = []
    for u in units:
        a,beta = group_at[u].split(" → ")
        evidence = "<details><summary>History for "+escape(u)+"</summary>"
        for prof, arm in zip((p,q),arms):
            evidence += f"<p><strong>{prof}</strong> · {escape(arm[u]['state'])}<br>{witness(arm[u])}</p>"
        rr.append([escape(u),escape(a),escape(beta),evidence+"</details>"])
    out.append(table(["Unit u",f"Route label or status under {p}",f"Route label or status under {q}","Evidence from G<sub>t</sub>"],rr))
    out.append("<h3>From route memberships to transition counts</h3>")
    out.append("<p><i>L</i><sub>b,p</sub>(α) collects the units with a verified role α in the first trial. "
               "<i>L</i><sub>b,q</sub>(β) does the same for β in the second. Their intersection "
               "<i>M</i><sub>b</sub>(α, β) identifies the units that had both roles, one in each trial.</p>")
    set_rows = [[f"L<sub>{b},{prof}</sub>({escape(role)})",unit_set(us)] for prof,side in ((p,left),(q,right))
                for role,us in sorted(side.items())]
    if set_rows:
        out.append(table(["Membership set","Verified members"],set_rows))
    if matches:
        intersections = []
        for group,us in sorted(matches.items()):
            alpha,beta = (escape(part) for part in group.split(" → "))
            intersections.append([f"M<sub>{b}</sub>({alpha}, {beta})",
                                  f"L<sub>{b},{p}</sub>({alpha}) ∩ L<sub>{b},{q}</sub>({beta})",
                                  unit_set(us),len(us)])
        out.append(table(["Transition set","Intersection of the two role sets","Scientific units","Count |M<sub>b</sub>(α, β)|"],
                         intersections))
    else:
        out.append("<p><strong>No unit has a verified scientific role in both trials under this rule.</strong></p>")
    other = [[escape(g),unit_set(us)] for g,us in c["members"].items() if g not in matches]
    if other:
        out.append(table(["Status pairs outside verified route transitions","Units"],other))
    out.extend(["<h3>From observations to the signed difference</h3>",
                "<p>Choose an observable <i>j</i> to see its two trial values <i>Y</i> and their signed difference <i>δ</i>. "
                "The rows beneath it show which route groups, preparation or job-wide work account for the difference. "
                "Each occurrence counts once within that observable, even when several units share it.</p>"])
    out.extend(render_metric(c,name,data) for name in METRICS[w])
    out.append(f'<p><a href="{blocklink}">Inspect the full resource and policy evidence for {p} vs {q}, block {b}</a></p></article>')
    return "".join(out)


STYLE = """
*{box-sizing:border-box}body{max-width:970px;margin:0 auto;padding:24px;color:#18323c;font:16px/1.5 system-ui,sans-serif}
h1,h2,h3{font-family:Georgia,serif;line-height:1.2}h1{font-size:2.1rem}h2{font-size:1.55rem}h3{margin-top:1.6em}
a{color:#18527a}nav{display:flex;flex-wrap:wrap;gap:14px;padding:13px 0;border-block:1px solid #aebfc2}
label{font-weight:600}select{font:inherit;margin-left:5px;padding:3px}p{max-width:86ch}table{border-collapse:collapse;width:100%;margin-bottom:1em;font-variant-numeric:tabular-nums}
td,th{padding:.32em .6em;border-bottom:1px solid #ced8da;text-align:left;vertical-align:top}th{background:#edf3f3}
.scroll{overflow-x:auto}code{overflow-wrap:anywhere;font-size:.83em}.metric{border-top:1px solid #b5c5c6}.metric[open]{margin-bottom:1em}
summary{cursor:pointer;padding:.35em 0}summary span{color:#365966;margin-left:12px}summary:focus,select:focus{outline:2px solid #246880}
footer{border-top:1px solid #b5c5c6;margin-top:1.5em;color:#43616b;font-size:.9em}article[hidden]{display:none}
"""


def render(data: dict, digest: str) -> str:
    controls = []
    for name,options in (("Workflow",TITLES),("Pair",{p:p.replace("-"," vs ") for p in PAIRS}),
                         ("Block",{f"{i:02}":f"{i:02}" for i in range(1,6)})):
        choices = "".join(f'<option value="{k}"' + (" selected" if name=="Block" and k=="05" else "") +
                          f'>{escape(v)}</option>' for k,v in options.items())
        controls.append(f'<label>{name}<select id="{name.lower()}">{choices}</select></label>')
    return ("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width, initial-scale=1'>"
            "<title>RQ1 · From notation to observed values</title><style>"+STYLE+"</style><main><h1>From RQ1 notation to observed values</h1>"
            "<p>Follow one comparison from the scientific units to their routes, then to the resource operations attributed to them. "
            "Workflow and obligation define what is being compared. The trial records supply the observations. "
            "The decision visit <i>d</i> enters RQ2 when tracing the agent’s response to feedback.</p><nav>"+ "".join(controls)+"</nav>"+
            "".join(comparison(c,data) for c in data["comparisons"])+
            '<footer><p><a href="isc27-rq1-v1/accounting.json">Accounting input</a> · SHA-256 <code>'+escape(digest)+'</code></p></footer></main>'+
            """<script>
const controls=['workflow','pair','block'].map(id=>document.getElementById(id));
function selectCell() {
 const [workflow,pair,block]=controls.map(el=>el.value);
 const id=workflow+'-'+block+'-'+pair;
 if(location.hash!=='#'+id) location.hash=id;
 showCell();
}
function showCell() {
 const match=/^#(noaa|heat|trajectory|ensemble)-(0[1-5])-(A-D|B-C|A-B|D-C)$/.exec(location.hash);
 const [workflow,block,pair]=match?match.slice(1):['noaa','05','A-D'];
 const id=workflow+'-'+block+'-'+pair;
 document.querySelectorAll('article').forEach(el=>{el.hidden=el.id!==id});
 [workflow,pair,block].forEach((value,i)=>{controls[i].value=value});
}
controls.forEach(el=>el.addEventListener('change',selectCell));
window.addEventListener('hashchange',showCell);showCell();
</script></html>""")


def publish(directory: Path, destination: Path) -> None:
    raw = (directory/"accounting.json").read_bytes()
    receipt = json.loads((directory/"receipt.json").read_bytes())
    digest = sha256(raw).hexdigest()
    data = json.loads(raw)
    if digest!=receipt["products"]["accounting.json"] or data["schema"]!="ambit.study-rq1/v1":
        raise ValueError("accounting input does not match the RQ1 release")
    html = render(data,digest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp)/"mapping.html"
        staged.write_text(html,encoding="utf-8")
        staged.replace(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=Path("output/isc27-rq1-v1"))
    parser.add_argument("--output",type=Path,default=Path("output/isc27-rq1-notation.html"))
    args = parser.parse_args()
    publish(args.source,args.output)
