"""Export attributed occurrences or analyze a detached, checksum-bound bundle."""
from __future__ import annotations

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import tempfile


def encode(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)+'\n').encode()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked(value: dict, schema: str) -> dict:
    if value.get('schema') != schema:
        raise ValueError(f"expected {schema}, received {value.get('schema')}")
    return value


@contextmanager
def publication(destination: Path) -> Iterator[Path]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    temporary = Path(tempfile.mkdtemp(prefix='.' + destination.name + '-', dir=destination.parent))
    try:
        yield temporary
        if destination.exists():
            raise FileExistsError(destination)
        temporary.rename(destination)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def ref(source: str, pointer: str = '', member: str | None = None, embedded: str | None = None) -> dict:
    result = dict(source=source, pointer=pointer)
    if member:
        result['member'] = member
    if embedded is not None:
        result['embedded_pointer'] = embedded
    return result


class Inputs:
    def __init__(self, root: Path, pins: dict) -> None:
        self.root = root.resolve()
        self.pins = pins
        self.used = {}
        self.formats = {}

    def bytes(self, name: str) -> bytes:
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root) or Path(name).is_absolute():
            raise ValueError(f'invalid selection path {name}')
        data = path.read_bytes()
        if digest(data) != self.pins[name]:
            raise ValueError(f'evidence hash mismatch for {name}')
        self.used[name] = self.pins[name]
        return data

    def json(self, name: str) -> dict:
        value=json.loads(self.bytes(name))
        self.formats[name]=value.get('schema') or value.get('kind') or 'unversioned pinned JSON'
        return value


class Table:
    def __init__(self) -> None:
        self.trials = {}
        self.rows = {}

    def trial(self, assignment: dict, evidence: list[dict]) -> str:
        key = assignment['id']
        if key in self.trials or assignment['profile'] not in 'ABCD' or len(assignment['profile']) != 1:
            raise ValueError(f'invalid or repeated assignment {key}')
        self.trials[key] = dict(assignment, sources=evidence, coverage={})
        return key

    def record(self, trial: str, identity: list, sources: list[dict], *, stage: str, actor: str, operation: str,
               outcome: str, **fields) -> str:
        identifier = digest(encode([trial, identity]))
        row = dict(id=identifier, trial=trial, identity=identity, stage=stage, actor=actor, operation=operation,
                   outcome=outcome, item=None, context=None, value=1, unit='occurrence', call=None,
                   component=None, job=None, step=None, rank=None, process=None, target=None, order=None,
                   parents=[])
        row.update(fields)
        if not sources or trial not in self.trials or not identity:
            raise ValueError('an occurrence requires a trial, evidence and identity')
        if row['unit']=='occurrence' and (type(row['value']) is not int or row['value']!=1):
            raise ValueError('occurrence rows have unit weight')
        if not isinstance(row['value'], (int,float)) or row['value']<0:
            raise ValueError('invalid nonnegative weight')
        if identifier in self.rows:
            old = self.rows[identifier]
            if row != {k:v for k,v in old.items() if k!='sources'}:
                raise ValueError(f'contradictory occurrence {identity}')
            sources = sources + old['sources']
        self.rows[identifier] = dict(row, sources=[json.loads(s) for s in sorted({encode(s) for s in sources})])
        return identifier

    def cover(self, trial: str, name: str, expected: list, covered: list, sources: list[dict], reason: str | None = None) -> None:
        expected, covered = sorted(set(expected)), sorted(set(covered))
        if not set(covered) <= set(expected):
            raise ValueError('covered scope outside expected population')
        missing = sorted(set(expected)-set(covered))
        self.trials[trial]['coverage'][name] = dict(expected=expected, covered=covered, unavailable=missing,
                full=not missing and not reason, reason=reason or ('expected units lack complete evidence' if missing else None), sources=sources)


def portable(table: Table, inputs: Inputs, group: dict) -> None:
    name = group['source']
    data = checked(inputs.json(name), 'ambit.portable-observations/v1')
    if group['assignments'] != [t['id'] for t in data['trials']]:
        raise ValueError('assignment list disagrees with evidence')
    for index, trial in enumerate(data['trials']):
        prefix = f'/trials/{index}'
        key = table.trial({k:v for k,v in trial.items() if k not in ('events','coverage')}, [ref(name,prefix)])
        for n, row in enumerate(trial['events']):
            table.record(key, sources=[ref(name,f'{prefix}/events/{n}')], **row)
        for measure, coverage in trial['coverage'].items():
            table.cover(key, measure, sources=[ref(name,f'{prefix}/coverage/{measure}')], **coverage)


def worker_policy_fields(checks: list[bool | None], *, metadata_only: bool = False) -> dict:
    if not checks:
        return dict(policy_status="no_workers", policy_valid=None)
    if False in checks:
        return dict(policy_status="failed_verification", policy_valid=False)
    if metadata_only:
        return dict(policy_status="site_attachment_required", policy_valid=False)
    if None in checks:
        return dict(policy_status="unresolved", policy_valid=False)
    return dict(policy_status="verified", policy_valid=True)


DEFAULT_SPEC = Path(__file__).resolve().parents[2] / 'docs/ambit/attributed_measurements_v1.json'


def export(selection: Path, root: Path, output: Path, evidence: str = 'full', spec_path: Path = DEFAULT_SPEC) -> None:
    from .attributed_analysis import measure
    from .attributed_heat import heat
    from .attributed_noaa import campaign_slot, noaa
    raw = selection.read_bytes()
    plan = checked(json.loads(raw),'ambit.operation-selection/v1')
    inputs = Inputs(root,plan['sources'])
    reader_pins=plan.get('reader_sha256',{})
    for name,pin in reader_pins.items():
        if Path(name).name!=name or digest(Path(__file__).with_name(name).read_bytes())!=pin:
            raise ValueError(f'pinned reader changed: {name}')
    table = Table()
    for group in plan['groups']:
        adapter = group['adapter']
        if adapter == 'portable/v1' and evidence=='full':
            portable(table, inputs, group)
        elif adapter in ('heat-fixed/v1','heat-campaign/v1'):
            heat(table, inputs, group, evidence)
        elif adapter == 'seeded-heat/v1' and evidence == 'full':
            from .attributed_seeded_heat import seeded_heat
            seeded_heat(table, inputs, group)
        elif adapter == 'seeded-heat-agent/v1' and evidence == 'full':
            from .attributed_seeded_heat import live_heat
            live_heat(table, inputs, group)
        elif adapter == 'noaa-hermes/v1' and evidence=='full':
            noaa(table, inputs, group)
        elif adapter == 'noaa-campaign-slot/v1' and evidence=='full':
            campaign_slot(table, inputs, group)
        else:
            raise ValueError(f'unsupported adapter or evidence mask: {adapter}, {evidence}')
    for campaign in {g['campaign'] for g in plan['groups'] if g.get('campaign')}:
        population=inputs.json(campaign)['assignments']
        groups=[g for g in plan['groups'] if g.get('campaign')==campaign]
        first=groups[0]
        selected=[(t['id'].split('/')[0],t['profile']) for t in table.trials.values()
                  if t['campaign']==first.get('campaign_id',campaign)
                  and ('block' not in first or t['block']==first['block'])]
        if sorted(selected)!=sorted((a['run_id'],a['profile']) for a in population):
            raise ValueError('export selection omits or duplicates a frozen campaign assignment')
    spec_bytes=spec_path.read_bytes()
    specs=checked(json.loads(spec_bytes),'ambit.operation-measurements/v1')['measures']
    by_trial={}
    for row in table.rows.values():
        by_trial.setdefault(row['trial'],[]).append(row)
    for key,trial in table.trials.items():
        for name,coverage in trial['coverage'].items():
            if name in specs:
                result=measure(by_trial.get(key,[]),trial,specs[name])
                coverage.update(subtotal=result['subtotal'],unit=result['unit'],total=result['total'])
    if evidence=='full' and inputs.used!=inputs.pins:
        raise ValueError(f'unused selected sources: {set(inputs.pins)-set(inputs.used)}')
    with publication(output) as tmp:
        rows = b''.join(encode(table.rows[k]) for k in sorted(table.rows))
        manifest=dict(schema='ambit.attributed-operations/v1', exporter='ambit.operation-export/v1',
                      selection_sha256=digest(raw), evidence=evidence, sources=inputs.used,
                      source_formats={n:inputs.formats.get(n,'tar/gzip') for n in inputs.used},
                      measurement_schema='ambit.operation-measurements/v1', measurement_sha256=digest(spec_bytes),
                      reader_sha256=reader_pins, implementation_sha256={name:digest(Path(__file__).with_name(name).read_bytes())
                          for name in ('attributed_operations.py','attributed_analysis.py','attributed_heat.py',
                                       'attributed_noaa.py','attributed_journal.py')},
                      trials=table.trials, operations_sha256=digest(rows), rows=len(table.rows),
                      adapters=sorted({g['adapter'] for g in plan['groups']}))
        (tmp/'operations.jsonl').write_bytes(rows)
        blob=encode(manifest)
        (tmp/'manifest.json').write_bytes(blob)
        (tmp/'manifest.sha256').write_text(digest(blob)+'\n')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    ex=commands.add_parser('export')
    ex.add_argument('--selection',required=True,type=Path)
    ex.add_argument('--root',required=True,type=Path)
    ex.add_argument('--spec',type=Path,default=DEFAULT_SPEC)
    ex.add_argument('--evidence',choices=['full','ordinary'],default='full')
    an=commands.add_parser('analyze')
    an.add_argument('--bundle',required=True,type=Path)
    an.add_argument('--spec',required=True,type=Path)
    for cmd in (ex,an):
        cmd.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if args.command=='export':
        export(args.selection,args.root,args.output,args.evidence,args.spec)
    else:
        from .attributed_analysis import analyze
        analyze(args.bundle,args.spec,args.output)


if __name__=='__main__':
    main()
