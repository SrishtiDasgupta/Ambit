"""Install the prospective overlay in a dispatch checkout while keeping dispatch held."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
here=Path(__file__).resolve().parent
repo=here.parents[2]
def load(p):return json.loads(p.read_bytes())
def save(p,v):p.write_text(json.dumps(v,indent=2,sort_keys=True)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def prepare(work,mode):
    d=work/'review/isc27_v4/stage_campaign/final_freeze/deployment'
    paths=['deploy/ansible/isc_campaign_shell_control.yml','src/ambit/isc_campaign_shell_site.py','src/ambit/isc_scope_e1_live.py']
    paths.extend('review/isc27_v4/delegation_suite/'+name for name in ('pilot-export.py','pilot_report.py'))
    for name in ['capture-overlay.json','runtime.pyz']:
        paths.append(str((here/name).relative_to(repo)))
    for n in paths:
        dest=work/n
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.resolve()!=(repo/n).resolve():shutil.copyfile(repo/n,dest)
    # Preserve the workflow-specific checker while updating the reader's output receipt.
    driver=d/'reader.py'
    anchor="(root/'reader.json').write_text"
    source=(repo/driver.relative_to(work)).read_text()
    snippet=source[source.index("result['job_graph'] = decoded['job_graph']"):source.index(anchor)]
    installed=driver.read_text()
    if snippet not in installed:
        if installed.count(anchor)!=1:raise ValueError('Unrecognized trial reader output')
        driver.write_text(installed.replace(anchor,snippet+anchor))
    paths.append(str(driver.relative_to(work)))
    base=load(here.parent/'multistep/round3/site.json') if mode=='multistep' else load(work/'review/isc27_v4/stage_campaign/readiness_round1/site.json')
    # Both prospective modes use the current site's accepted module and Hermes-shell corrections.
    current_site=load(here.parent/'multistep/round3/site.json')
    for key in ('/opt/site/modules/lammps','/etc/profile.d/ambit-site-modules.sh'):
        base['common'][key]=current_site['common'][key]
    overlay=load(here/'capture-overlay.json')
    for item in overlay['nfs-open-handles-v1']['white-lion-login']['artifacts'].values():
        base['common'][item['path']]=item['sha256']
    site=work/'review/isc27_v4/stage_campaign/readiness_round1/site.json'
    save(site,base)
    save(here/(mode+'-site.json'),base)
    release=load(here/'reader-package.json')
    save(d/'reader-package.json',release)
    save(d/'campaign-hold.json',dict(paused=True,authorized_slots=[],reason='Reconciliation review; no workload dispatch authorized.'))
    paths.extend(str(p.relative_to(work)) for p in [site,d/'reader-package.json',d/'campaign-hold.json'])
    profile=dict(mode=mode,dispatch_files={p:sha(work/p) for p in paths},extension='nfs-open-handles-v1',
        mount='/nfshome',reader=release,coverage='all future campaign and multi-step slots, repeats and delegation-suite measurements',launch_authorized=False)
    export=here/('export-multistep.yml' if mode=='multistep' else 'export-natural.yml')
    profile['export_playbook']=str(export.relative_to(repo))
    profile['export_sha256']=sha(export)
    if mode=='multistep':
        parent=here.parent/'multistep/round3/release.json'
        lock=load(parent)
        lock['dispatch_files'].update(profile['dispatch_files'])
        lock.update(authorized_slots=[],reader=release,site_sha256=sha(site),predecessor_sha256=sha(parent))
        save(work/'review/isc27_v4/multistep/round1/release.json',lock)
    save(here/(mode+'-profile.json'),profile)
if __name__=='__main__':prepare(Path(sys.argv[1]).resolve(),sys.argv[2])
