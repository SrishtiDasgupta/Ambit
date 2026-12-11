"""Derive a fresh arm record after replacing only the failed host recount."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from src.ambit import isc_e2b_scoped as operator


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('recount', type=Path)
    p.add_argument('fingerprint', type=Path)
    p.add_argument('destination', type=Path)
    args = p.parse_args()
    slot, host = 'arm-b208-e3a-2-8x8-2', 'white-lion-node5'
    old = args.source / 'record.json'
    original = json.loads(old.read_bytes())
    checked = json.loads(args.recount.read_bytes())
    if args.source.name != slot or checked['rc'] != 0:
        raise ValueError('The retained slot and successful recount are required')
    corrected = json.loads(checked['stdout'])
    assert corrected['recount']['source']['host'] == host
    assert corrected['recount']['source']['job'] == int(original['ordinary']['job'])
    issues = original['diagnostics']
    if len(issues) != 1 or issues[0]['host'] != host or 'successful-exec stream accounting disagrees' not in issues[0]['issue']:
        raise ValueError('The original arm has another issue')

    def no_cluster(*args, **kwargs):
        raise RuntimeError('This reconciliation uses retained operands only')

    operator.launch = operator.prior.live_layout = no_cluster
    with TemporaryDirectory() as work:
        root = Path(work) / slot
        shutil.copytree(args.source, root, ignore=shutil.ignore_patterns('record.json'))
        repaired = dict(checked, stdout=json.dumps(corrected['recount'], sort_keys=True))
        (root / f'review-{host}.json').write_text(json.dumps(repaired))
        row = operator.finish_arm(root, original['ansible_rc'], args.fingerprint)
    row['validator_recheck'] = dict(original_sha256=hashlib.sha256(old.read_bytes()).hexdigest(),
                                    original_diagnostics=issues, inversion=corrected['inversions'])
    args.destination.write_text(json.dumps(row, indent=2, sort_keys=True) + '\n')
    if row['diagnostics']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
