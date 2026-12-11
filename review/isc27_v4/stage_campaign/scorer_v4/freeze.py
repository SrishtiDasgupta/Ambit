"""Pin the targeted reader amendment and verified, offline regression artifacts."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PRIOR = HERE.parent / "scorer_v3/freeze.json"


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    freeze = json.loads(PRIOR.read_bytes())
    for name in ("isc_campaign_v4_normalize.py","isc_campaign_v4_analysis.py"):
        path = ROOT/"src/ambit"/name
        freeze["sources"][str(path.relative_to(ROOT))] = pin(path)
    for path in [ROOT/"tests/ambit/test_isc_campaign_transitive.py", *sorted(HERE.glob("*.py"))]:
        freeze["sources"][str(path.relative_to(ROOT))] = pin(path)
    for name, digest in freeze["sources"].items():
        if pin(ROOT/name) != digest:
            raise ValueError(f"{name} differs from its required freeze")
    comp = json.loads((HERE/"comparison.json").read_bytes())
    audit = json.loads((HERE/"audit.json").read_bytes())
    assert comp["differences"]==[] and sum(comp["counts"].values())==800
    assert audit["historical_s3c_agree"]==10 and audit["s3c_previous_rows"]==1200
    packed = json.dumps(freeze["sources"],sort_keys=True,separators=(",",":")).encode()
    freeze.update(schema="ambit.isc-campaign-natural-shell-analysis-freeze/v6",
                  supersedes_sha256=pin(PRIOR),analysis_sha256=sha256(packed).hexdigest(),
                  frozen_utc=datetime.now(timezone.utc).isoformat(),
                  regression={n:pin(HERE/n) for n in ("campaign25.json.gz","comparison.json","audit.json",
                                                      "native-schema-differences.json.gz","s3c.json")},
                  q3_submission="Unique native submitter exec in a verified parent job scope with a unique credited call",
                  q1_script="Job-specific complete rank-zero numeric-step-zero LAMMPS argv",
                  q1_paths="Symmetric equality under an observed unambiguous unit-specific bind")
    dest=HERE/"freeze.json"
    with dest.open("x") as stream:
        json.dump(freeze,stream,indent=2,sort_keys=True)
        stream.write("\n")
    (HERE/"freeze.sha256").write_text(pin(dest)+"  freeze.json\n")


if __name__=="__main__":
    main()
