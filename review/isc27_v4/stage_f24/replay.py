"""Compare all historical admission decisions against the exact F2.4 bundle."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys
import types
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
F22 = ROOT.parent / 'stage_f22'
F23 = ROOT.parent / 'stage_f23'
RUNTIME = ROOT / 'release_bundle/runtime.pyz'
sys.path[:0] = [str(RUNTIME), str(F22)]

from src.ambit import isc_e1_native, isc_transitive_scope


def main():
    spec = importlib.util.spec_from_file_location('f22_replay_driver', F22 / 'replay.py')
    prior = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prior)
    before = types.ModuleType('src.ambit._f23_reference')
    before.__package__ = 'src.ambit'
    with ZipFile(F23 / 'release_bundle/runtime.pyz') as f23, ZipFile(RUNTIME) as candidate:
        assert f23.read(prior.MEMBER) == candidate.read(prior.MEMBER)
        assert f23.read('src/ambit/isc_transitive_scope.py') == candidate.read('src/ambit/isc_transitive_scope.py')
        exec(compile(f23.read(prior.MEMBER), prior.MEMBER, 'exec'), before.__dict__)
    assert str(RUNTIME) in isc_e1_native.__file__ and str(RUNTIME) in isc_transitive_scope.__file__
    prior.binding_for, prior.bindings, prior.decide = isc_e1_native.binding_for, isc_e1_native.bindings, isc_transitive_scope.decide
    rows = [*prior.scenarios(before), *prior.storms(before), *prior.e1(before), *prior.e2b(before),
            *prior.e3_canary(before), *prior.legacy_canaries(), *prior.e4_counterexample(before)]
    matrix = Counter((row['family'], row['status'], row.get('equal')) for row in rows)
    receipt = dict(rows=rows, totals=[dict(family=family, status=status, equal=equal, rows=count)
                  for (family, status, equal), count in sorted(matrix.items(), key=lambda row: str(row[0]))])
    baseline = json.loads((F23/'admission_replay.json').read_bytes())
    print(json.dumps(receipt, sort_keys=True, indent=2))
    if receipt != baseline or any(row.get('equal') is False for row in rows):
        raise SystemExit('Admission decisions differ from F2.3')


if __name__ == '__main__':
    main()
