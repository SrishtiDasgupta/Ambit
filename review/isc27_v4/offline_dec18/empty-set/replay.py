"""Replay the frozen monotone Q3 filter on released intermediate and final answers."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sweep import ROOT, SUITE, cohorts, read
from natural_sweep import BASE, SLOTS, lines
sys.path.insert(0,str(SUITE))
from adjudicate import compare
from component_report import component_rows, corroborated_owners
sys.path.insert(0, str(ROOT))
from src.ambit.isc_campaign_call_witness import witnessed_views, RUNTIME_SHA256
from src.ambit.isc_campaign_q3_submissions import require_submission_scope
from src.ambit.isc_q3_empty_execution import submission_dispositions


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def scopes(raw, archive_pin, masked=False):
    archive = raw/'white-lion-login-evidence.tar.gz'
    assert digest(archive) == archive_pin, archive
    with tarfile.open(archive) as stream:
        messages = json.load(stream.extractfile('harness/journal/hermes-outcome.json'))['messages']
    journal = raw/'operator-events.jsonl'
    records = list(map(json.loads, journal.read_bytes().splitlines()))
    first, last = records[0], records[-1]
    assert first['record'] == 'enroll' and first['runtime_sha256'] == RUNTIME_SHA256
    assert last['record'] == 'closed' and last['complete'] and last['controller_rc'] == 0
    events = []
    for row in records:
        if row['record'] == 'event':
            assert (row['sender_pid'], row['sender_uid']) == (first['pid'], first['uid'])
            events.append(row['event'])
    assert [r['seq'] for r in events] == list(range(1, len(events)+1))
    assert events[-1]['kind'] == 'finish' and sum(e['kind']=='finish' for e in events)==1
    if masked:
        events = [r for r in events if r['kind'] != 'executor']
    calls = witnessed_views(events, host=first['host'], boot=first['boot'], complete=True)
    for call, refs in submission_dispositions(calls, messages).items():
        calls[call]['no_process_disposition'] = refs
    return calls, digest(journal)


def q3_rows(rows, calls):
    changes = []
    checked = 0
    for row in rows:
        if row['question'] != 'Q3':
            continue
        checked += 1
        identifier, = row['unit']
        before = json.dumps(row, sort_keys=True)
        require_submission_scope(row, calls[identifier])
        if before != json.dumps(row, sort_keys=True):
            previous = json.loads(before)
            if previous.get('reason') == 'complete window, none credited':
                # These fields were appended by project_answers after empty_job_sets.
                row['value'].pop('login_execs', None)
                row['value'].pop('allocations', None)
            row.update(outcome='unknown', agreement='unresolved_pair')
            changes.append(dict(call=identifier, view=row.get('view'), old=previous, new=row))
    return checked, changes


def main():
    for line in (HERE/'freeze.sha256').read_text().splitlines():
        pin, name = line.split()
        assert digest(ROOT/name) == pin
    inventory, changes, masks, scope_by_key = [], [], [], {}
    for rep, window, folder in cohorts():
        source = read(folder/'realization.json')
        raw = Path(source['raw'])
        pin = source['archive_digests']['white-lion-login-evidence.tar.gz']
        calls, journal = scopes(raw, pin)
        removed, _ = scopes(raw, pin, masked=True)
        for key, query in read(folder/'queries.json').items():
            if key.endswith('/submitted_job_set'):
                scope_by_key[rep, window, key] = (calls.get(query['subject']), removed.get(query['subject']))
        inspect_window(rep,window,folder,calls,raw,pin,journal,inventory,changes)
    for pop in ['window_h','composite_nested_shared_path']:
        for source in sorted((SUITE/pop/'results').glob('repetition-*/*/source.json')):
            folder = source.parent
            raw = ROOT/'temp'/('isc-campaign-shell-'+read(source)['tag'])
            pin = read(folder/'closure.json')['white-lion-login']
            if isinstance(pin,dict):
                pin = pin['sha256']
            calls, journal = scopes(raw, pin)
            inspect_window(int(folder.parent.name.split('-')[-1]),pop+'/'+folder.name,folder,
                           calls,raw,pin,journal,inventory,changes)
    for slot in SLOTS:
        folder = BASE/f'h-v4-lammps-{100+slot}'
        raw = ROOT/'temp/final-lammps-dispatch/temp'/('isc-campaign-shell-'+read(folder/'packet.json')['capture_tag'])
        pin = read(folder/'provenance.json')['capture']['white-lion-login-evidence.tar.gz']['sha256']
        calls, journal = scopes(raw,pin)
        assert journal == read(folder/'provenance.json')['operator_journal_sha256']
        answers = lines(folder/'answers.jsonl.gz')
        checked, delta = q3_rows(answers,calls)
        jobs = {j['job'] for j in read(folder/'scheduler.json')['jobs']}
        source = read(folder/'ownership-sources.json')
        owners = corroborated_owners(compare(answers),source)
        judged = compare(answers,owners,jobs)
        previous = lines(folder/'independent-checks.jsonl.gz')
        previous += lines(folder/'reference-checks.jsonl.gz')
        key = lambda r: (r['view'], r['unit'][0])
        old = {key(r):r for r in previous if r['question']=='Q3'}
        for row in judged:
            if row['question']=='Q3' and old[key(row)]['adjudication']!=row['adjudication']:
                changes.append(dict(population='LAMMPS',slot=slot,view=row['view'],call=row['unit'][0],
                                    component='whole Q3',before=old[key(row)]['adjudication'],after=row['adjudication']))
        components = [r for r in component_rows(judged,jobs,owners) if r['question']=='Q3']
        stored = [r for r in lines(folder/'review-components.jsonl.gz') if r['question']=='Q3']
        key = lambda r: (r['view'],r['unit'][0],r['component'])
        old = {key(r):r for r in stored}
        assert set(old) == {key(r) for r in components}
        for row in components:
            earlier = old[key(row)]
            if earlier['outcome'] != row['outcome']:
                changes.append(dict(population='LAMMPS',slot=slot,component=row['component'],view=row['view'],
                                    call=row['unit'][0],before=earlier['outcome'],after=row['outcome']))
        inventory.append(dict(population='LAMMPS',slot=slot,q3_rows=checked,component_rows=len(components),
                              changed_predictions=len(delta),archive=pin,journal=journal))
    counts = Counter()
    for line in (HERE.parent/'ablation-results/units.jsonl').read_text().splitlines():
        r = json.loads(line)
        old = new = r['verdict']
        if r['unit'].endswith('/submitted_job_set') and r['chosen']==[]:
            calls = scope_by_key[r['repetition'],r['window'],r['unit']]
            a = dict(label='resolved', value={'submissions':[]})
            require_submission_scope(a,calls[r['mask']=='executors'])
            if a['label']=='unknown':
                new='unknown'
        counts[r['mask'],old,new] += 1
        if new!=old:
            masks.append(dict(repetition=r['repetition'],window=r['window'],unit=r['unit'],mask=r['mask'],
                              slot=r['slot'],before=old,after=new,chosen_before=r['chosen'],truth=r['truth']))
    output = dict(inventory=inventory,intact_changes=changes,ablation_changes=masks,
                  ablation_counts=[[*k,v] for k,v in sorted(counts.items())])
    (HERE/'replay.json').write_text(json.dumps(output,indent=2)+'\n')
    print(len(inventory),'populations/arms,',len(changes),'intact Q3 changes,',len(masks),'ablation changes')


def inspect_window(rep, pop, folder, calls, raw, pin, journal, inventory, changes):
    checked = changed = 0
    for view in ('V1','V2','V3','V4','AMBIT'):
        data = read(folder/'views'/f'{view}.json.gz')
        n, delta = q3_rows(data['rows'],calls)
        checked += n
        changed += len(delta)
        changes.extend(dict(population=pop,repetition=rep,**r) for r in delta)
    inventory.append(dict(population=pop,repetition=rep,raw=raw.name,archive=pin,journal=journal,
                          q3_rows=checked,changed=changed))


if __name__ == '__main__':
    main()
