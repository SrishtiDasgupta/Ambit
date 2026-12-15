"""Verify the bounded engineering census from Git; no cluster access required."""
from pathlib import Path
import hashlib
import json
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

def git_source(revision, name):
    return subprocess.check_output(['git', 'show', revision + ':' + name], cwd=REPO).decode()

def main():
    census = json.loads((HERE / 'source-size.json').read_bytes())
    revision = census['source_revision']
    generator = {'__name__': 'verification_only'}
    exec(compile(git_source(revision, 'review/isc27_v4/nfs_fh/prototype/generate.py'),
                 'pinned_nfs_generator', 'exec'), generator)
    def source(name):
        data = git_source(revision, name)
        if name.endswith('/filesystem_open_v01.bpf.c'):
            data = generator['bpf'](data)
        elif name.endswith('/filesystem_collector_v01.c'):
            data = generator['collector'](data)
        return data
    for name, metadata in census['files'].items():
        data = source(name)
        assert len(data.splitlines()) == metadata['lines'], name
        assert hashlib.sha256(data.encode()).hexdigest() == metadata['sha256'], name
    for name, lines in census['selected_native_closure_lines'].items():
        assert len(source(name).splitlines()) == lines, name
    groups = {g: sum(r['lines'] for r in census['files'].values() if r['group'] == g)
              for g in census['groups']}
    assert groups == census['groups']
    evidence = [
        'review/isc27_v4/reconciliation/capture-overlay.json',
        'review/isc27_v4/reconciliation/reader-package.json',
        'review/isc27_v4/final_lammps/dispatch-release.json',
        'review/isc27_v4/final_lammps/report-freeze.json',
        'review/isc27_v4/final_lammps/reader-revision-2/overlay.json',
        'review/isc27_v4/final_lammps/reader-revision-3/extension.json',
        'review/isc27_v4/final_lammps/reader-revision-4/pins.json',
    ]
    receipt = dict(source_revision=revision, verified_primary_files=len(census['files']),
                   verified_native_source_files=len(census['selected_native_closure_lines']),
                   scope='Source census and retained local pins only; no binary equivalence or cluster requalification claim',
                   evidence={n: hashlib.sha256((REPO/n).read_bytes()).hexdigest() for n in evidence},
                   files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                          [HERE/'engineering_summary.md', HERE/'source-size.json', HERE/'verify.py']})
    (HERE/'verification.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({k: receipt[k] for k in ['source_revision','verified_primary_files','verified_native_source_files']}))

if __name__ == '__main__':
    main()
