"""Offline human-readable views of the matched RQ1 evidence."""
from __future__ import annotations

from collections import Counter
from html import escape

from .study_rq1 import DESCRIPTIONS, ITERATIONS, METRICS, PAIRS, RECEIVES, RULES, SOCKETS

TITLES = {"noaa": "NOAA observations", "heat": "PETSc heat", "trajectory": "LAMMPS trajectory", "ensemble": "GR4J ensemble"}
NAMES = {SOCKETS: "Worker proxy connections", RECEIVES: "Worker positive receive events",
         "worker_acquisitions": "Worker dated acquisitions", "login_dns_queries": "Login DNS queries",
         "logical_copy_bytes": "Login copy bytes", "copied_bytes": "Login copy bytes", "jobs": "Accepted jobs",
         ITERATIONS: "Solver iterations", "seed_opens": "Solver seed opens", "forcing_opens": "Worker forcing-file opens",
         "trajectory_opens": "Successful trajectory opens", "trajectory_attempts": "Attempted trajectory opens"}
STYLE = """
*{box-sizing:border-box}body{font:16px/1.48 system-ui,sans-serif;color:#142a36;margin:0 auto;padding:24px;
max-width:1120px;background:#fff}h1,h2,h3{font-family:Georgia,serif;line-height:1.2}
h1{font-size:2.1rem}h2{border-top:2px solid #244659;padding-top:20px;margin-top:36px}
a{color:#174c74}p{max-width:85ch}nav a{margin-right:1em}table{border-collapse:collapse;font-variant-numeric:tabular-nums;
margin:.4em 0 1.1em;width:100%}td,th{padding:.32em .55em;text-align:left;border-bottom:1px solid #d5dfe2}
thead th{background:#edf3f4}summary{cursor:pointer;padding:.4em 0;font-weight:650}summary:focus,a:focus{outline:2px solid #23578d}
.slim td,.slim th{font-size:.87rem}.grid td{text-align:center}.grid td a{display:block;color:inherit}
.up{background:#f8e5ce}.down{background:#dcebf6}.zero{background:#f2f4f4}.miss{background:repeating-linear-gradient(135deg,#fff,#fff 5px,#e6e9eb 5px,#e6e9eb 6px)}
article{border-top:1px solid #b5c7ce;padding:4px 0}.scroll{overflow-x:auto}.panel{padding:0 10px 12px}
small{color:#3f535e}code{overflow-wrap:anywhere}caption{text-align:left;font-weight:bold}
"""
def _fmt(number):
    return "?" if number is None else format(number, ",d")


def _signed(number):
    return "?" if number is None else format(number, "+,d") if number else "0"


def _amount(metric, side):
    total = metric["totals"][side]
    return _fmt(total) if total is not None else "≥ " + _fmt(metric["witnessed"][side])


def _table(headers, rows, css="", caption=""):
    title = "<caption>" + escape(caption) + "</caption>" if caption else ""
    return (f'<div class="scroll"><table class="{css}">' + title + '<thead><tr>' +
            "".join("<th>" + h + "</th>" for h in headers) + "</tr></thead><tbody>" +
            "".join("<tr>" + "".join("<td>" + str(v) + "</td>" for v in row) + "</tr>" for row in rows) +
            "</tbody></table></div>")


def _identity(coords):
    parts = []
    for obj in coords["objects"]:
        parts.append(escape(", ".join(obj["paths"])) + " (inode " + escape(str(obj["inode"])) +
                     ", mount " + escape(str(obj["mount"])) + ", " + escape(str(obj["host"])) +
                     (", incomplete identity" if not obj["identity_complete"] else "") + ")")
    for row in coords["dated_proxy"]:
        for v in row["endpoints"]:
            parts.append(escape(f"{v['address']}:{v['port']}, socket {v['socket_cookie']}, netns {v['network_namespace_inode']}"))
    ranks = ["/".join(map(str, rank)) for rank in coords["job_step_ranks"]]
    if ranks:
        parts.append("Job/step/rank " + escape(", ".join(ranks)))
    return "<br>".join(parts) or "No linked coordinate in this scope"


def _proxy_profiles(data):
    rows = []
    for profile in "ABCD":
        sockets = [e for t in data["trials"].values() if t["workflow"] == "noaa" and t["profile"] == profile
                   for e in t["metrics"][SOCKETS]["entries"]]
        counts = Counter((e["proxy_port"], tuple(e["transfer_peer_ports"]), bool(e["units"])) for e in sockets)
        for (requested, observed, dated), count in sorted(counts.items()):
            rows.append([profile, requested, ", ".join(map(str, observed)), count, count if dated else 0])
    return (_table(["Profile", "Connect port", "Peer port at transfer", "Connections carrying data",
                    "Linked to a dated acquisition"], rows, caption="The same requested worker proxy leads to different listeners") +
            "<p>Each row counts distinct connections across the five unique assignments under that profile. "
            "The named proxy is local to the worker. The transfer peer is the local listener after redirection. "
            "A positive receive can include a service response even when no dated acquisition was verified.</p>")


def _worked(data, w):
    block, measures = {"noaa": (5, [SOCKETS, RECEIVES]), "heat": (4, ["seed_opens", ITERATIONS, "jobs"]),
                       "trajectory": (4, ["trajectory_opens", "trajectory_attempts", "jobs"]),
                       "ensemble": (3, ["forcing_opens", "jobs"])}[w]
    c = next(c for c in data["comparisons"] if c["block"] == f"{w}-{block:02d}" and c["pair"] == "A-D")
    rows = []
    for name in measures:
        for group, (left, right) in c["metrics"][name]["rows"].items():
            rows.append([NAMES[name], escape(group), _fmt(left), _fmt(right), _signed(right-left)])
    return _table(["Observable", "Matched unit or scope", "A", "D", "Difference"], rows, "slim",
                  f"Worked comparison · A → D, block {block:02d}")


def _details(data, c):
    tid = c["block"] + "-" + c["pair"]
    a, b = [data["trials"][c[s]] for s in ("source", "destination")]
    p, q = c["pair"].split("-")
    parts = [f'<article id="{tid}"><details><summary>{c["block"]} · {p} → {q}</summary><div class="panel">']
    parts.append(_table(["Arm", "Assignment", "Science", "Accepted jobs", "Changed rule", "Whole profile"], [
        [p_, escape(c[s].split("/")[0]), escape(t["science"]), _fmt(t["metrics"]["jobs"]["total"]),
         escape(c["rule_verification"][s]), escape(c["profile_status"][i])]
        for i, (s, p_, t) in enumerate(zip(("source", "destination"), (p, q), (a, b)))], "slim"))
    if not c["comparable"]:
        parts.append("<p>The released policy comparison is unsigned. Both arm observations remain visible.</p>")
    parts.append(_table(["Route under "+p+" → route under "+q, "Scientific units", "Count", "Interpretation"],
                        [[escape(g), ", ".join(map(escape, units)), len(units), escape(c["classification"][g])]
                         for g, units in sorted(c["members"].items())], caption="Route-transition sets"))
    parts.append(_table(["Observable", p, q, "Signed difference"],
                        [[NAMES[n], _amount(m, 0), _amount(m, 1), _signed(m["delta"])] for n,m in c["metrics"].items()],
                        caption="Access and work in native units"))
    for name, m in c["metrics"].items():
        rows = [[escape(k), _fmt(v[0]), _fmt(v[1]), _signed(v[1]-v[0]) if m["delta"] is not None else "—"]
                for k, v in m["rows"].items()]
        if rows:
            parts.append("<details><summary>" + NAMES[name] + " by route and scope</summary>" +
                         _table(["Evidence links", p+" witnessed", q+" witnessed", "Contribution"], rows, "slim") +
                         "</details>")
    coords = [[escape(u), _identity(arm_a["concrete"]), _identity(b["units"][u]["concrete"])]
              for u, arm_a in sorted(a["units"].items())]
    parts.append("<details><summary>File, rank and immediate proxy witnesses by unit</summary>" +
                 _table(["Unit", p, q], coords, "slim") + "</details>")
    if c["workflow"] == "noaa":
        dns = [[p_, e["units"][0], escape(e["lookup"]), e["query_type"], escape(e["resolver"]),
                escape(e["archive_peer"]["peer"])] for p_, t in ((p,a),(q,b))
               for e in t["metrics"]["login_dns_queries"]["entries"]]
        if dns:
            parts.append("<details><summary>DNS records during login preparation</summary>" +
                         _table(["Arm", "Date", "Name", "Type (1=A, 28=AAAA)", "Resolver", "Connected archive peer"],
                                dns, "slim") + "</details>")
    parts.append("</div></details></article>")
    return "".join(parts)


def render(data: dict) -> str:
    out = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
           '<title>RQ1 · Resource use across worker profiles</title><style>', STYLE, '</style><main>',
           '<h1>What changed when worker access narrowed?</h1>',
           '<p>Each column compares two assignments of the same workflow in the same block. Read a column down to see which scientific units changed route and where more or less work occurred. Read a row across to see whether that result recurred.</p>',
           '<p>Five blocks per workflow, four assigned profiles and 80 distinct trials. Each trial appears in two contrasts. The four contrasts in one block reuse assignments. Within a trial, the same operation can serve several scientific units.</p>',
           '<nav>' + "".join(f'<a href="#{w}">{t}</a>' for w,t in TITLES.items()) + '<a href="#definitions">Observables</a></nav>',
           '<p><b>A → D and B → C</b> remove the worker project mount. <b>A → B and D → C</b> remove worker archive access. Login permissions stay fixed. A signed value gives the second assignment minus the first. Orange means an increase, blue a decrease, grey an exact zero. A hatched cell (?) has an incomplete total or insufficient policy evidence. Select a value to inspect the two assignments.</p>']
    for w, title in TITLES.items():
        out.extend([f'<section id="{w}"><h2>{title}</h2><p>{RULES[w]}</p>'])
        out.append(_worked(data, w))
        if w == "noaa":
            out.append(_proxy_profiles(data))
        for pair in PAIRS:
            cells = sorted((c for c in data["comparisons"] if c["workflow"]==w and c["pair"]==pair), key=lambda c:c["block"])
            out.append('<div class="scroll"><table class="grid slim"><caption>' + pair.replace("-", " → ") +
                       '</caption><thead><tr><th>Per assigned pair</th>' +
                       "".join(f'<th>Block {i:02}</th>' for i in range(1,6)) + '</tr></thead><tbody>')
            for kind in ("changed", "retained", "failed, unexecuted or unresolved", "inapplicable"):
                if kind=="inapplicable" and w!="ensemble":
                    continue
                out.append('<tr><th>Units · '+kind+'</th>')
                for c in cells:
                    n = sum(len(v) for k,v in c["members"].items() if c["classification"][k]==kind)
                    out.append(f'<td><a href="#{c["block"]}-{pair}">{n}</a></td>')
                out.append('</tr>')
            for name in METRICS[w]:
                out.append('<tr><th>'+NAMES[name]+'</th>')
                for c in cells:
                    n=c["metrics"][name]["delta"]
                    css = "miss" if n is None else "up" if n>0 else "down" if n<0 else "zero"
                    out.append(f'<td class="{css}"><a href="#{c["block"]}-{pair}">{_signed(n)}</a></td>')
                out.append('</tr>')
            out.append('</tbody></table></div>')
        out.append('<h3>Assignments and underlying evidence</h3>')
        out.extend(_details(data, c) for c in data["comparisons"] if c["workflow"]==w)
        out.append('</section>')
    out.append('<h2 id="definitions">Observables and evidence</h2>')
    out.append(_table(["Observable", "What was counted"], [[NAMES[n], escape(d)] for n,d in DESCRIPTIONS.items()]))
    out.append('<p>Route comparisons use the verified scientific role. The detailed view preserves operating-system identities in their node, process and job context. Equal role labels can mask different concrete targets. Preparation by date establishes work on that date and leaves subsequent scientific use to worker-side evidence. An absent worker can establish zero worker operations. Effective enforcement was never exercised in that arm.</p>')
    out.append('<p>Every amount beside ≥ is a witnessed subtotal. The detailed accounting adds to the witnessed total on each side. Its contribution column is shown only when the pair has an exact signed total. An operation shared across transitions occupies one row. Missing resource observations limit only the claims that depend on them.</p>')
    out.append('<p><a href="accounting.json">Machine-readable data, source digests and evidence identities</a> · <a href="receipt.json">Reproduction receipt</a></p></main>')
    out.append("""<script>function follow(){const el=document.getElementById(location.hash.slice(1));if(el && el.tagName==='ARTICLE'){el.querySelector('details').open=true;el.scrollIntoView()}}window.addEventListener('hashchange',follow);document.addEventListener('click',e=>{const a=e.target.closest('a');if(a && a.hash && a.hash===location.hash) follow()});follow()</script></html>""")
    return "".join(out)
