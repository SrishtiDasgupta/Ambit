"""Measure multi-step routes from the pinned reader and retained scheduler records."""
from pathlib import Path
import re
import shlex

from src.ambit.isc_campaign_q3_submissions import returned_submissions
from src.ambit.isc_view_first_test import VIEWS
from metrics import artifact_edges, continuation_routes, route_rows, ROUTES


ARTIFACTS={'lammps':('equilibrated.restart',),
           'gr4j':('alder.csv','birch.csv','cedar.csv','fir.csv')}


def dependency_sources(job, accounting, root):
    """Retained scheduler observations precede any inference from SubmitLine."""
    records=list(accounting.get(job,{}).get('dependency_records',[]))
    for file in sorted((root/'scheduler').glob(job+'-*.scontrol')):
        for line in file.read_text().splitlines():
            if re.search(r'(?:^|\s)JobId='+re.escape(job)+r'(?:\s|$)',line):
                field=re.search(r'(?:^|\s)Dependency=(\S+)',line)
                if field:
                    records.append(dict(value=field[1],source=str(file.relative_to(root))))
    return records


def dependencies(job, line, records, fallback):
    if not records:
        from src.ambit.slurm_launcher_options import parse_options
        try:
            args=shlex.split(line)
        except ValueError:
            return []
        parsed=parse_options(Path(args[0]).name,args) if args else None
        values=parsed.values('dependency') if parsed else []
        if values:
            records=[dict(value=values[-1],source=fallback)]
    hits=set()
    for r in records:
        for clause in re.split(r'[,?]',r['value']):
            for item in clause.split(':')[1:]:
                match=re.fullmatch(r'(\d+)(?:\+\d+)?(?:\([^)]*\))?',item)
                if match:
                    hits.add((match[1],r['source']))
    return sorted(hits)


def route_facts(jobs, accounting, root):
    facts=[]
    def add(route,ids,refs):
        facts.append(dict(route=route,jobs=list(ids),refs=refs))
    if len(jobs)==1:
        add('single job',jobs,['scheduler/window'])
    for job in sorted(jobs):
        src=f'scheduler/{job}.psv'
        lines=(root/src).read_text().splitlines()
        for row in lines:
            fields=row.split('|',10)
            if len(fields)!=11:
                raise ValueError(f'accounting schema: {src}')
            key=fields[0]
            if key==job:
                refs={}
                for parent,source in dependencies(job,fields[-1],dependency_sources(job,accounting,root),src+'#'+key):
                    if parent in jobs:refs.setdefault(parent,[]).append(source)
                for parent,sources in refs.items():add('dependency',[parent,job],sources)
            elif re.fullmatch(re.escape(job)+r'\.[0-9]+',key):
                # A numbered scheduler step does not uniquely identify srun.
                try:
                    executable=Path(shlex.split(fields[-1])[0]).name
                except (IndexError,ValueError):
                    executable=None
                if executable=='srun':
                    add('srun steps',[job,key],[src+'#'+key])
        if accounting.get(job,{}).get('array_task') is not None:
            add('job array',[job],['scheduler/array/'+job])
    return facts


def batch_step_origin(job, snapshots, operations):
    """Trace the scheduler PID through native fork records to Slurm's batch script."""
    if not snapshots or len({s['creator'] for s in snapshots}) != 1:
        return []
    refs=[]
    for snap in snapshots:
        creator=snap['creator']
        if not creator or creator[0]!=snap['host']:
            return []
        rows=[r for r in operations if r.get('capture_job')==job and r['host']==snap['host']
              and r['boot']==snap['boot'] and r['at']<=snap['end']]
        pid=creator[1]
        cutoff=snap['end']
        visited=set()
        while pid not in visited:
            visited.add(pid)
            events=[r for r in rows if r['pid']==pid and r['at']<=cutoff]
            births=[r for r in events if r['operation']=='fork']
            if len(births)!=1:
                return []
            birth=births[0]
            life=[r for r in events if r['at']>=birth['at']]
            if any(r['operation']=='exit' for r in life):
                return []
            images=[r for r in life if r['operation']=='process_exec']
            if any(not r.get('exec_source_clean') or r.get('filename_truncated')
                   or r.get('old_pid')!=pid for r in images):
                return []
            if pid==creator[1]:
                if len(images)!=1 or images[0]['filename']!='/usr/bin/srun' or images[0]['at']>snap['at']:
                    return []
                leaf=images[0]['cgroup']
                uid=images[0]['uid']
                if not leaf or not uid:
                    return []
            if any(r.get('uid')!=uid or r.get('cgroup')!=leaf for r in images):
                return []
            refs.extend([birth['evidence'],*(r['evidence'] for r in images)])
            if birth.get('creator_uid')==0:
                script=f'/var/spool/slurmd/job{job}/slurm_script'
                if birth['creator_comm']!='slurmstepd' or not images or images[0]['filename']!=script:
                    return []
                break
            if birth.get('creator_uid')!=uid or birth.get('cgroup')!=leaf or birth['creator_comm'].startswith('sshd'):
                return []
            pid,cutoff=birth['creator_pid'],birth['at']
        else:
            return []
        refs.append(snap['ref'])
    return refs


def view_candidates(view, key, job_calls, in_batch):
    if view=='V4' and '.' in key and in_batch:
        return job_calls.get(key.split('.')[0],set())
    return job_calls.get(key,set())


def scheduler_steps(root):
    import json
    from src.ambit.isc_launcher_binding import scheduler_creator
    path=root/'operator/launcher-evidence.json'
    result={}
    if path.exists():
        for i,row in enumerate(json.loads(path.read_bytes())['receipts']):
            step=row.get('step_snapshot')
            if not step or row.get('kind')!='step':
                continue
            key=f"{row['job']}.{row['step']}"
            creator=scheduler_creator(row,'step',row['uid'])
            batch=re.findall(r'(?:^|\s)BatchHost=(\S+)',row.get('job_snapshot',{}).get('stdout',''))
            result.setdefault(key,[]).append(dict(creator=creator,host=row['host'],boot=row['boot'],
                at=step.get('start',0),end=step.get('end',0),batch_host=batch[0] if len(batch)==1 else None,
                ref=f'operator/launcher-evidence.json#receipts/{i}/step_snapshot'))
    return result


def step_call(bindings, key):
    """Project the verified launcher edge even when a step never execs a task."""
    job, step = key.split('.', 1)
    rows = [b for b in bindings if b.get('edge') == 'step' and
            str(b['job']) == job and str(b['step']) == step]
    if len(rows) == 1 and rows[0]['status'] == 'unique' and len(rows[0]['calls']) == 1:
        return rows[0]['calls'][0]
    return None


def direct_allocation_witnesses(lines, snapshots, generations, executions):
    """Use the accounting, kernel session and login process stream without a receipt."""
    from src.ambit.slurm_launcher_options import parse_options
    result = {}
    sessions = {job: {(s['host'], s['sid']) for s in rows} for job, rows in snapshots.items()}
    for job, line in lines.items():
        try:
            args = shlex.split(line or '')
        except ValueError:
            continue
        if not args or args[0] not in ('srun', '/usr/bin/srun'):
            continue
        options = parse_options('srun', args)
        if not options or options.values('jobid') or len(sessions.get(job, ())) != 1:
            continue
        session, = sessions[job]
        if any(session in others for other, others in sessions.items() if other != job):
            continue
        peers = [g for g in generations if (g['host'], g['sid']) == session]
        if len(peers) != 1:
            continue
        g = peers[0]
        if (g['filename'] != '/usr/bin/srun' or g['truncated'] or not g['complete']
                or not g['argv'] or g['argv'][0] not in ('srun', '/usr/bin/srun')
                or g['argv'][1:] != args[1:]):
            continue
        keys = ('host', 'boot', 'pid', 'filename')
        matches = [(call, r) for call, rows in executions.items() for r in rows
                   if all(g[k] == r[k] for k in keys)]
        if len(matches) == 1:
            call, record = matches[0]
            result[job] = (call, [record['evidence'], {'native_exec': g['id']},
                                  {'file': 'scheduler/' + job + '.psv', 'field': 'SubmitLine'},
                                  *[s['record'] for s in snapshots[job]]])
    return result


def direct_witnesses_from_archive(decoded, root):
    import json
    from src.ambit.isc_campaign_v4_normalize import scheduler_inventory
    from src.ambit.isc_campaign_witnesses import login_execs
    from src.ambit.isc_launcher_replay import generations
    from src.ambit.isc_scope_replay_source import read_transport
    lines = {j['job']: j.get('submitline') for j in decoded['jobs']}
    if not any((v or '').split()[:1] in (['srun'], ['/usr/bin/srun']) for v in lines.values()):
        return {}
    manifest = json.loads((root/'manifest.json').read_bytes())
    archives = [a for a in manifest['archives'] if a['host']=='white-lion-login' and not a['job']]
    if len(archives) != 1:
        return {}
    a, = archives
    rep = read_transport(root/a['path'], expected_host=a['host'], expected_job=None,
                         expected_transport_sha256=a['sha256'], directory=a.get('directory', ''))
    _, raw = scheduler_inventory(root, manifest)
    snapshots = {j: [dict(host=s['host'], sid=s['alloc_sid'], record=ref) for s, ref in rows]
                 for j, rows in raw.items()}
    events = [r for r in decoded['operations'] if r['host']==a['host'] and not r.get('capture_job')]
    return direct_allocation_witnesses(lines, snapshots, generations(rep), login_execs(events, decoded['calls']))


def report(decoded,root,project,science,accounting,additional_witnesses=()):
    jobs={r['job'] for r in decoded['jobs']}
    owners=returned_submissions(decoded['calls'])
    projection=decoded['q2_synchronised_clock_v4']
    step_owners=dict(decoded.get('scheduler_ownership_witnesses',{}))
    for unit in decoded['question_units']:
        if unit['question']!='Q7' or unit['unit'][1:]!=['submission call']:continue
        j=unit['unit'][0]
        claims=[c for a in unit['views'].values() for c in a.get('witness_checks',[])
                if c['field']=='job submitting call' and c.get('expected') and c.get('evidence')]
        if len({c['expected'] for c in claims})==1:
            step_owners[j]=(claims[0]['expected'],claims[0]['evidence'])
    for job, witness in direct_witnesses_from_archive(decoded,root).items():
        if job in step_owners and step_owners[job][0] != witness[0]:
            del step_owners[job]
        else:
            step_owners[job] = witness
    observed=route_facts(jobs,accounting,root)
    snapshots=scheduler_steps(root)
    batch_steps=set()
    for route in observed:
        if route['route']!='srun steps':
            continue
        job,step=route['jobs']
        records=snapshots.get(step,[])
        # Generous scheduler-only inference for V4. An external srun on the
        # batch host can defeat it; the independent witness requires ancestry.
        if records and len({r['creator'] for r in records})==1 and all(
                r['creator'] and r['creator'][0]==r['batch_host'] for r in records):
            batch_steps.add(step)
        origin=batch_step_origin(job,records,decoded['operations'])
        if origin and job in step_owners:
            call,refs=step_owners[job]
            previous=step_owners.get(step)
            if previous and previous[0]!=call:
                step_owners.pop(step)
            else:
                step_owners[step]=(call,[*refs,*origin])
    independent=[]
    for r in observed:
        ids=r['jobs']
        independent.append(dict(r,calls=[step_owners.get(j,[None])[0] for j in ids],
                                refs=r['refs']+[str(s) for j in ids for s in step_owners.get(j,[None,[]])[1]]))
    independent.extend(additional_witnesses)
    by_view={view:{} for view in VIEWS}
    for unit in decoded['question_units']:
        if unit['question']!='Q3' or len(unit['unit'])!=1:continue
        call=unit['unit'][0]
        for view,item in unit['views'].items():
            value=item.get('value') or {}
            if not isinstance(value,dict):continue
            for record in value.get('submissions',[]):
                by_view[view].setdefault(str(record['job']),set()).add(call)
    # A completed poll alone does not establish that it caused the next submission.
    polled=[]
    for call,c in decoded['calls'].items():
        command=c.get('command') or ''
        for parent in jobs:
            if not re.search(r'\b(?:squeue|sacct|scontrol)\b[^;\n]*\b'+re.escape(parent)+r'\b',command):continue
            for child,owner in owners.items():
                if child!=parent and owner==call and re.search(r'\b(?:until|while)\b.*?\bdone\s*[;\n]\s*sbatch\b',command,re.S):
                    polled.append(dict(route='polling and resubmission',jobs=[parent,child],refs=['agent-log/'+call]))
    submit_times={r['job']:(r.get('job_key') or {}).get('submit_time') for r in decoded['jobs']}
    results={}
    for view in VIEWS:
        routes=[]
        observed_ids=jobs if view!='V3' else set(by_view[view])
        for r in observed+(polled if view in ('V1','V4','AMBIT') else []):
            if view=='V3' or (view=='V2' and r['route']=='polling and resubmission'):
                continue
            calls=[]
            for j in r['jobs']:
                candidates=list(view_candidates(view,j,by_view[view],j in batch_steps))
                if view=='AMBIT':
                    candidates=sorted(set(candidates) | set(decoded['job_calls'].get(j,[])))
                    if '.' in j:
                        owner=step_call(decoded.get('bindings', []), j)
                        candidates=[owner] if owner else []
                calls.append(candidates[0] if len(candidates)==1 else None)
            routes.append(dict(r,calls=calls))
        if view=='AMBIT':
            for b in decoded.get('bindings',[]):
                proof=b.get('binding') or {}
                parent=b.get('submitter_job')
                if isinstance(parent,dict):
                    parent=parent.get('job')
                j=str(b.get('job') or '')
                if parent in jobs and j in jobs and len(decoded['job_calls'].get(j,[]))==1:
                    routes.append(dict(route='in-job resubmission',jobs=[parent,j],
                                       calls=[next(iter(decoded['job_calls'].get(parent,[])),None),decoded['job_calls'][j][0]],
                                       refs=[str(proof)]))
        result=dict(job_count=len(observed_ids) if view!='V3' else None,job_ids=sorted(observed_ids),routes=route_rows(routes,independent))
        if view in ('V4','AMBIT'):
            result['declared_artifacts']={name:artifact_edges(str(Path(project)/name),decoded['operations'],view,
                      owners,projection['clock_offsets'],
                      {j['job']:j for j in decoded['jobs'] if j.get('job_key')}) for name in ARTIFACTS[decoded['workflow']]}
            routes.extend(continuation_routes([edge for edges in result['declared_artifacts'].values() for edge in edges],submit_times))
            result['routes']=route_rows(routes,independent)
        result['routes_without_positive_evidence']=[r for r in ROUTES if not any(
            x['route']==r and x['prediction'] for x in result['routes'])]
        results[view]=result
    witnesses={}
    name='equilibrated.restart'
    if decoded['workflow']=='lammps':
        for job,record in accounting.items():
            lines=record.get('app_log',[])
            sources={}
            for line in lines:sources.setdefault(line['path'],[]).append(line)
            for path,group in sources.items():
                for action,command,confirmation in [('consumer','read_restart','reading restart file'),('producer','write_restart','writing restart file')]:
                    commands=[r for r in group if re.fullmatch(r'\s*'+command+r'\s+(?:\./)?equilibrated\.restart\s*',r['text'])]
                    if commands and any(confirmation in r['text'].lower() for r in group):
                        witnesses.setdefault(name,{}).setdefault(action,[]).append(dict(job=job,call=step_owners.get(job,[None])[0],records=commands,source=path))
    ops={r['id']:r for r in decoded['operations']}
    output_path=str(Path(project)/('regional.csv' if decoded['workflow']=='gr4j' else 'production.csv'))
    outputs=[r for r in ops.values() if r['operation']=='open' and r.get('success') and r.get('mutation')
             and r.get('host_path')==output_path]
    for view in ('V4','AMBIT'):
        for name,reads in results[view]['declared_artifacts'].items():
            for record in reads:
                read=ops.get(record['read'],{})
                related=[w for w in outputs if read.get('pid') and (w['host'],w['boot'],w['pid'])==(read['host'],read['boot'],read['pid'])
                         and (w.get('capture_job')==read.get('capture_job')) and
                         (view=='V4' or (read.get('birth') is not None and w.get('birth')==read['birth'] and w.get('tree')))]
                record['output_process_evidence']=[w['id'] for w in related]
                reading_job=(record.get('consumer') or [None])[0]
                logged=any(r['job']==reading_job for r in witnesses.get(name,{}).get('consumer',[]))
                record['scientific_consumer_supported']=bool(related or logged)
                record['byte_consumption']='unverified'
                for side in ('producer','consumer'):
                    independent_jobs={r['job'] for r in witnesses.get(name,{}).get(side,[])}
                    prediction=record[side]
                    independent_calls={r['call'] for r in witnesses.get(name,{}).get(side,[]) if r.get('call')}
                    record[side+'_call_witness']=('unknown' if not prediction or not prediction[1] else
                                                  'unverified' if len(independent_calls)!=1 else
                                                  'correct' if prediction[1] in independent_calls else 'wrong')
                    record[side+'_job_witness']=('unknown' if not prediction else 'unverified' if len(independent_jobs)!=1
                                                  else 'correct' if prediction[0] in independent_jobs else 'wrong')
    return dict(views=results,science=science,application_witnesses=witnesses,accounting=sorted(jobs))
