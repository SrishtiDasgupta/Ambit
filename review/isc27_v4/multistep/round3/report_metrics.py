"""Measure multi-step routes from the pinned reader and retained scheduler records."""
from pathlib import Path
import re
import shlex

from src.ambit.isc_campaign_q3_submissions import returned_submissions
from src.ambit.isc_view_first_test import VIEWS
from metrics import artifact_edges, route_rows, ROUTES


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
    observed=route_facts(jobs,accounting,root)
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
    results={}
    for view in VIEWS:
        routes=[]
        observed_ids=jobs if view!='V3' else set(by_view[view])
        for r in observed+(polled if view in ('V1','V4','AMBIT') else []):
            if view=='V3' or (view=='V2' and r['route']=='polling and resubmission'):
                continue
            calls=[]
            for j in r['jobs']:
                candidates=list(by_view[view].get(j,()))
                if view=='AMBIT':
                    candidates=sorted(set(candidates) | set(decoded['job_calls'].get(j,[])))
                    if '.' in j:
                        job,step=j.split('.',1)
                        candidates=sorted({c for op in decoded['operations'] if op.get('job')==job and
                                           str((op.get('tree') or {}).get('step'))==step for c in op.get('launcher_step_calls',[])})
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
        result['routes_without_positive_evidence']=[r for r in ROUTES if not any(x['route']==r for x in result['routes'])]
        if view in ('V4','AMBIT'):
            result['declared_artifacts']={name:artifact_edges(str(Path(project)/name),decoded['operations'],view,
                      owners,projection['clock_offsets']) for name in ARTIFACTS[decoded['workflow']]}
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
                if not record['scientific_consumer_supported']:
                    record['candidate_consumer']=record['consumer']
                    record['consumer']=None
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
