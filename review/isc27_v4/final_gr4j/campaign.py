"""One ordered campaign. Sleep on a filesystem event for qualification; join each slot process."""
from contextlib import closing
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import traceback
from prepare_dispatch import HERE, ROOT, WORK, D, DEP, RELEASE, read,save,sha
from package import package
from prepare_dispatch import check_lifecycle


def await_qualification():
    directory=HERE/'qualification'
    result=directory/'verdict.json'
    fd=os.open(directory,os.O_RDONLY)
    try:
        with closing(select.kqueue()) as queue:
            queue.control([select.kevent(fd,filter=select.KQ_FILTER_VNODE,flags=select.KQ_EV_ADD|select.KQ_EV_CLEAR,
                                         fflags=select.KQ_NOTE_WRITE)],0)
            while not result.exists():
                if (directory/'stop.json').is_file():raise RuntimeError('Qualification stopped')
                queue.control(None,1)
    finally:
        os.close(fd)
    if read(result)['science']!='pass':raise ValueError('GR4J qualification failed')


def checked(*argv, cwd=ROOT, **kwargs):
    subprocess.run(argv,cwd=cwd,check=True,**kwargs)


def publish(message,*paths):
    relative=[str(p.relative_to(ROOT)) for p in paths]
    checked('git','add','-f','--',*relative)
    checked('git','commit','--only','-m',message,'--',*relative)
    checked('git','push','private','HEAD:isc27-v4-scenarios')


def authorize(row, prior, replacements):
    schedule=read(D.parent/'schedule.json')
    if prior and (HERE/'results'/prior/'deviation.json').exists():
        decision=read(HERE/'results'/prior/'deviation.json')
        record=HERE/'slots'/prior/'transition.json'
        save(record,dict(trial=prior,successor=row['slot'],capture_lifecycle_complete=False,
                         disposition='Population replacement; original retained',evidence=decision))
        checked(ROOT/'deploy/ansible/run_white_lion_ansible.sh',HERE/'transition.yml',
                '-e','prior='+prior,'-e','transition='+str(record),env=dict(os.environ,AMBIT_ANSIBLE_LIMIT='white-lion-login'))
        schedule.setdefault('reviewed_incomplete',{})[row['slot']]=sha(record)
    elif prior:
        packet=read(HERE/'results'/prior/'packet.json')
        assert packet['controller_rc']==0 and not packet['stop_events']
        schedule['prior_closed'][prior]={k:packet[k] for k in ('workflow','cohort')}
    if row['slot'] not in schedule['slots']:
        original=schedule['slots'][row['replaces']]
        schedule['slots'][row['slot']]=dict(original,slot=row['slot'],index=row['index'],previous=prior)
        schedule['order'].append(row['slot'])
    save(D.parent/'schedule.json',schedule)
    pins=read(D/'policy/dispatch-pins.json')
    if replacements:
        appendix=dict(original_schedule_sha256=sha(HERE/'schedule.json'),slots=replacements)
        pins['appendix']=json.dumps(appendix,sort_keys=True)
        import hashlib
        pins['appendix_sha256']=hashlib.sha256(pins['appendix'].encode()).hexdigest()
    pins['authorized_index']=row['index']
    save(D/'policy/dispatch-pins.json',pins)
    save(D/'dispatch-pins.json',pins)
    release=read(WORK/RELEASE)
    hold=read(D/'campaign-hold.json')
    hold['authorized_slots']=[row['slot']]
    save(D/'campaign-hold.json',hold)
    for path in (D.parent/'schedule.json',D/'policy/dispatch-pins.json',D/'dispatch-pins.json',D/'campaign-hold.json'):
        release['dispatch_files'][str(path.relative_to(WORK))]=sha(path)
    save(WORK/RELEASE,release)
    checked(sys.executable,D/'gates.py',D.parent/'schedule.json',row['slot'])


def main():
    await_qualification()
    helper='src/ambit/isc_campaign_trial_lifecycle.py'
    check_lifecycle(WORK/helper, read(WORK/RELEASE)['dispatch_files'][helper], read(D/'capture.json'),
                    [read(WORK/'review/isc27_v4/reconciliation/capture-overlay.json'),
                     read(WORK/'review/isc27_v4/delegation_suite/final/worker-lifetime.json')])
    stamp=(HERE/'qualification/stamp').read_text().strip()
    lock=HERE.parent/'final_lammps/exclusivity'
    if not (HERE/'resume.json').exists():
        publish('Qualify GR4J on the concurrent-capture release',HERE/'qualification',
            lock/'ledgers'/('suite-'+stamp+'-g'))
    prior=None
    assignments=read(HERE/'schedule.json')['slots']
    replacements=[]
    if (HERE/'resume.json').is_file():
        resume=read(HERE/'resume.json')
        assert resume['schedule_sha256']==sha(HERE/'schedule.json')
        prior=resume['closed_slot']
        assert prior==assignments[0]['slot']
        replacement=read(HERE/'results'/prior/'deviation.json')['replacement']
        assert replacement['replaces']==prior and replacement['population']==assignments[0]['population']
        replacements.append(replacement)
        assignments=assignments[1:]+replacements.copy()
        for completed in resume.get('completed', []):
            if assignments[0]['slot'] != completed['slot']:
                raise ValueError('Resume would skip a scheduled slot')
            if 'deviation_sha256' in completed:
                path=HERE/'results'/completed['slot']/'deviation.json'
                if sha(path)!=completed['deviation_sha256']:
                    raise ValueError('Prior deviation differs from the reviewed record')
                extra=read(path)['replacement']
                if extra['replaces']!=completed['slot'] or extra['population']!=assignments[0]['population']:
                    raise ValueError('Replacement differs from the original slot')
                replacements.append(extra)
                assignments.append(extra)
                prior=assignments.pop(0)['slot']
                continue
            path=HERE/'results'/completed['slot']/'packet.json'
            if sha(path)!=completed['packet_sha256'] or read(path)['stop_events'] or read(path)['controller_rc']!=0:
                raise ValueError('Prior closure packet differs from the reviewed completion')
            prior=assignments.pop(0)['slot']
        if assignments[0]['slot'] != resume['next_slot']:
            raise ValueError('Resume slot does not match the saved schedule')
    for row in assignments:
        slot=row['slot']
        label=slot
        logs=HERE/'slots'/slot
        retry=read(HERE/'resume.json').get('prelaunch_retry',{}) if (HERE/'resume.json').is_file() else {}
        if retry.get('slot')==slot:
            previous=lock/'ledgers'/slot
            if (not (previous/'released').is_file() or (previous/'accounting.psv').read_text().strip()
                    or (logs/'dispatch.log').exists() or sha(logs/'rotation.log')!=retry['rotation_sha256']
                    or ('storage_sha256' in retry and sha(logs/'storage.log')!=retry['storage_sha256'])):
                raise ValueError('Previous attempt is not the verified pre-dispatch cleanup stop')
            failed=retry.get('failed_pre_agent')
            if failed:
                prior_ledger=lock/'ledgers'/failed['label']
                report=HERE/'slots'/slot/'failed-before-agent.json'
                if (not (prior_ledger/'released').is_file() or (prior_ledger/'accounting.psv').read_bytes().strip()
                        or sha(report)!=failed['report_sha256'] or read(report)['agent_started'] is not False):
                    raise ValueError('Pre-agent failure lacks a verified empty-account recovery')
            label=retry['label']
            logs=logs/label
        logs.mkdir(exist_ok=False,parents=True)
        authorize(row,prior,replacements)
        try:
            with (logs/'lock.log').open('x') as out:
                checked('bash',lock/'locked.sh',label,'bash',HERE/'slot.sh',slot,str(logs),stdout=out,stderr=subprocess.STDOUT)
        except subprocess.CalledProcessError:
            # Only actual measured trials can be replaced. A preflight, report or
            # transport failure by itself cannot change the measured population.
            ledger=lock/'ledgers'/label
            if not (ledger/'released').exists() or (ledger/'end-queue.txt').read_text().strip():raise
            result=D.parent/'results'/slot
            packet=result/'packet.json'
            reason=None
            if packet.is_file() and any(x.startswith('setup deviation:') for x in read(packet)['stop_events']):
                reason='setup deviation'
            sources=[p.parent for p in (WORK/'temp').glob('isc-campaign-shell-*/public-slot')
                     if p.read_text().strip()==slot]
            if len(sources)!=1:raise
            hostfile=sources[0]/'white-lion-login-qualification.json'
            if hostfile.is_file() and read(hostfile).get('terminal',{}).get('capture_lifecycle_complete') is False:
                reason='capture closure failed'
            for file in sources[0].glob('white-lion-node*-qualification.json'):
                if any(obs.get('terminal',{}).get('capture_lifecycle_complete') is False for obs in read(file)['observed'].values()):
                    reason='capture closure failed'
            if reason is None:raise
            folder=HERE/'results'/slot
            folder.mkdir(parents=True,exist_ok=True)
            for name in ('science.json','packet.json','window.json','closure.json'):
                if (result/name).is_file():shutil.copyfile(result/name,folder/name)
            extra=dict(row,index=assignments[-1]['index']+1,slot=f"h-v4-gr4j-{101+assignments[-1]['index']}",
                       replaces=row.get('replaces',slot))
            assignments.append(extra); replacements.append(extra)
            save(folder/'deviation.json',dict(reason=reason,slot=slot,replacement=extra,
                 archives={p.name:sha(p) for p in sources[0].glob('*-evidence.tar.gz')}))
        else:
            package(slot, WORK/'temp'/(slot+'.closure.b64'))
        publish('Publish final GR4J '+slot,HERE/'slots'/slot,HERE/'results'/slot,lock/'ledgers'/label)
        prior=slot
    checked(sys.executable,HERE/'final_replay.py')


if __name__=='__main__':
    try:main()
    except Exception:
        (HERE/'campaign-stop.txt').write_text(traceback.format_exc())
        raise
