"""Cross-check the exported tables against published files without running a reader."""
import csv
import gzip
import hashlib
import json
import unittest
from collections import Counter, defaultdict

import analyze as a


def records(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def output(name):
    return records(a.OUT / (name+".csv"))


class PublishedFacts(unittest.TestCase):
    def test_hashes_and_population(self):
        manifest=output("inputs")
        for r in manifest:
            self.assertEqual(hashlib.sha256((a.BASE/r["file"]).read_bytes()).hexdigest(),r["sha256"])
        used={r["file"].split("/")[-1]:r["sha256"] for r in manifest if "/cache/" in r["file"]}
        expected={r["output"]:r["sha256"] for r in json.loads((a.REPLAY/"ledger.json").read_bytes())
                  if r["population"] in ("GR4J","LAMMPS")}
        self.assertEqual(used,expected)
        self.assertEqual(len(expected),20)

    def test_every_natural_native_outcome(self):
        counts=Counter()
        for r in records(a.REPLAY/"analysis/replay-outcomes.csv"):
            counts[r["population"],r["question"],r["view"],r["outcome"]]+=int(r["units"])
        for r in output("coverage"):
            if r["population"]=="suite":continue
            for field,outcome in [("correct","correct"),("wrong","wrong"),("no_answer","unknown"),
                                  ("resolved_unadjudicated","resolved"),("not_applicable","not_applicable")]:
                self.assertEqual(int(r[field]),counts[r["population"],r["question"],r["view"],outcome])

    def test_all_coverage_rollups(self):
        counts=defaultdict(Counter)
        for r in output("coverage"):
            n=int(r["applicable"])
            self.assertEqual(n,sum(int(r[k]) for k in ("answered","no_answer","resolved_unadjudicated")))
            self.assertEqual(int(r["answered"]),int(r["correct"])+int(r["wrong"]))
            counts[r["population"],r["view"]].update({k:int(r[k]) for k in
                ("applicable","answered","correct","wrong","resolved_unadjudicated","no_answer","not_applicable")})
        for r in output("coverage_summary"):
            for k,n in counts[r["population"],r["view"]].items():self.assertEqual(int(r[k]),n)
            for k in ("answered","correct"):
                if int(r["applicable"]):self.assertAlmostEqual(float(r[k+"_over_applicable"]),int(r[k])/int(r["applicable"]))
        suite=Counter((q,v,x) for q,v,x in a.suite_rows())
        for r in output("coverage"):
            if r["population"]=="suite":
                for field,label in [("correct","correct"),("wrong","wrong"),("no_answer","unknown"),("not_applicable","not_applicable")]:
                    self.assertEqual(int(r[field]),suite[r["question"],r["view"],label])

    def test_operations_trees_failures_and_summary(self):
        tree=Counter()
        pkinds=Counter()
        errs=Counter()
        for r in output("operation_kinds"):
            n=int(r["records"])
            tree[r["slot"],r["call"]]+=n
            pkinds[r["slot"],r["operation"]]+=n
            if r["outcome"].startswith("errno="):errs[r["slot"],r["call"],r["operation"],r["outcome"]]+=n
        self.assertEqual(errs,Counter({(r["slot"],r["call"],r["operation"],r["outcome"]):int(r["records"]) for r in output("failed_ops")}))
        trial=Counter()
        for r in output("trees"):
            if r["operations"]=="unknown":continue
            n=tree[r["slot"],r["call"]]
            self.assertEqual(int(r["operations"]),n)
            trial[r["slot"]]+=n
        for r in output("operation_attribution"):
            if r["attributed"]!="unknown":self.assertEqual(int(r["attributed"]),trial[r["slot"]])
        for r in output("mechanisms_final"):
            if r["edge_kind"]=="fork" and r["count"]!="unknown":
                self.assertEqual(int(r["count"]),sum(n for (s,k),n in pkinds.items() if k=="fork"))
        for r in output("trees_summary"):
            candidates=[int(t[r["metric"]]) for t in output("trees") if
                        (t["population"],t["view"])==(r["population"],r["view"]) and t[r["metric"]]!="unknown"]
            self.assertEqual(sum(candidates),int(r["total_call_memberships"]))

    def test_scheduling_and_no_cross_host_subtraction(self):
        for r in output("reach"):
            self.assertEqual(r["slurm_relative_to_return"],"unknown")
            self.assertEqual(r["return_to_last_exit_s"],"unknown")
            times=json.loads(r["slurm_start_end_by_id"])
            self.assertEqual(set(times),set(json.loads(r["jobs"])+json.loads(r["launched_steps"])))
            if r["duration_lower_bound_s"]:self.assertGreaterEqual(float(r["duration_lower_bound_s"]),0)
        for r in output("reach_summary"):
            self.assertEqual(int(r["selected_calls"]),sum(x["population"]==r["population"] for x in output("reach")))
        for r in output("reach_fractions"):
            self.assertEqual(r["fraction_after_return"],"unknown")
            if r["known_post_return_login_exec_records"]!="unknown":
                self.assertAlmostEqual(float(r["post_return_fraction_lower_bound"]),int(r["known_post_return_login_exec_records"])/int(r["attributed_records"]))

    def test_inventory_and_edges(self):
        for r in output("inventory"):
            if r["found_jobs"]!="unknown":self.assertLessEqual(int(r["found_jobs"]),int(r["accounting_jobs"]))
            if r["numbered_steps_with_call"]!="unknown":self.assertLessEqual(int(r["numbered_steps_with_call"]),int(r["accounting_numbered_steps"]))
        for r in output("dependencies"):
            self.assertNotEqual(r["writer_call"],r["reader_call"])
            self.assertTrue(r["evidence"])
        unique=Counter()
        for f in (a.OUT/"cache").glob("*.gz"):
            pop="GR4J" if "gr4j" in f.name else "LAMMPS"
            with gzip.open(f) as stream: d=json.load(stream)
            owner_ids={r["job_key"]["job_id"] for r in d["job_graph"]["owners"]}
            for b in d["bindings"]:
                if b["status"]=="unique":unique[pop,b.get("edge","E1")]+=1
            withheld=sum(r["status"]=="unresolved" and r["job"] not in owner_ids for r in d["bindings"])
            unique[pop,"withheld"]+=withheld
        for r in output("mechanisms_final"):
            if r["edge_kind"] in ("E1","allocation","step"):
                self.assertEqual(unique[r["population"],r["edge_kind"]],int(r["count"]))
        for pop in ("GR4J","LAMMPS"):
            self.assertEqual(unique[pop,"withheld"],sum(int(r["decisions"]) for r in output("withheld") if r["population"]==pop))

    def test_published_differences(self):
        original=records(a.REPLAY/"analysis/verdict-differences.csv")
        self.assertEqual(output("published_differences"),[r for r in original if r["population"] in ("LAMMPS","GR4J")])

    def test_independent_inputs_inventory_failures(self):
        manifest={r["file"]:r["sha256"] for r in output("inputs")}
        natural=records(a.REPLAY/"analysis/prevalence.csv")
        published={r["slot"]:r for r in natural}
        for r in output("inventory"):
            self.assertEqual(r["accounting_jobs"],published[r["slot"]]["jobs"])
            self.assertEqual(r["accounting_steps"],published[r["slot"]]["steps"])
        failure=Counter()
        for f in (a.OUT/"cache").glob("*.gz"):
            with gzip.open(f) as stream: d=json.load(stream)
            counts=Counter()
            for r in d["questions"]["rows"]:
                if r['view'] in ('AMBIT','V4') and r['question']=='Q7' and r['unit'][1]=='observed failures' and isinstance(r['value'],list):
                    counts[r['view']]+=sum(isinstance(e,dict) for e in r['value'])
            for v,n in counts.items(): failure[f.name.split('.')[0],v]=n
        exported=Counter()
        for r in output("job_failure_descriptions"): exported[r["slot"],r["view"]]+=int(r["descriptions"])
        self.assertEqual(+exported,+failure)
        unbound=Counter()
        for r in output("unresolved_operations"):unbound[r["slot"]]+=int(r["records"])
        for r in output("operation_attribution"):
            if r["attributed"]=="unknown":continue
            self.assertEqual(unbound[r["slot"]],int(r["ambiguous"])+int(r["unresolved"]))
            prov=a.LAM/r["slot"]/"result-provenance.json"
            expected=json.loads(prov.read_bytes())["outputs"]["operations.jsonl.gz"]
            self.assertEqual(manifest[str((prov.parent/"operations.jsonl.gz").relative_to(a.BASE))],expected)
