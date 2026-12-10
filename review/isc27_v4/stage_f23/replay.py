"""Re-evaluate the retained admission population using the F2.2 and F2.3 code."""
from collections import Counter
import json
import importlib.util
from pathlib import Path
import sys
import types
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
F22 = ROOT.parent / "stage_f22"
previous_runtime = F22 / "release_bundle/runtime.pyz"
new_runtime = ROOT / "release_bundle/runtime.pyz"
sys.path[:0] = [str(new_runtime), str(F22)]

# Import the unchanged prior population and all of its evidence checks. The old
# driver only puts F2.2 on sys.path, so select F2.3 before importing its reader.
from src.ambit import isc_e1_native, isc_transitive_scope
spec = importlib.util.spec_from_file_location("f22_replay_driver", F22 / "replay.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)


def main():
    before = types.ModuleType("src.ambit._f22_reference")
    before.__package__ = "src.ambit"
    with ZipFile(previous_runtime) as f22, ZipFile(new_runtime) as f23:
        assert set(f22.namelist()) == set(f23.namelist())
        assert f22.read(prior.MEMBER) == f23.read(prior.MEMBER)
        assert f22.read("src/ambit/isc_transitive_scope.py") == f23.read("src/ambit/isc_transitive_scope.py")
        exec(compile(f22.read(prior.MEMBER), prior.MEMBER, "exec"), before.__dict__)
    assert str(new_runtime) in isc_e1_native.__file__
    assert str(new_runtime) in isc_transitive_scope.__file__
    prior.binding_for = isc_e1_native.binding_for
    prior.bindings = isc_e1_native.bindings
    prior.decide = isc_transitive_scope.decide
    rows = [*prior.scenarios(before), *prior.storms(before), *prior.e1(before), *prior.e2b(before),
            *prior.e3_canary(before), *prior.legacy_canaries(), *prior.e4_counterexample(before)]
    matrix = Counter((row["family"], row["status"], row.get("equal")) for row in rows)
    print(json.dumps(dict(rows=rows, totals=[dict(family=family, status=status, equal=equal, rows=count)
          for (family,status,equal),count in sorted(matrix.items(), key=lambda row: str(row[0]))]),
          sort_keys=True, indent=2))
    if any(row.get("equal") is False for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
