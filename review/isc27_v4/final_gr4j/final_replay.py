import os
import sys
from prepare_dispatch import HERE, ROOT, READER, read,save
from campaign import checked,publish
sys.path.insert(0,str(HERE.parent/'offline_dec18'))
from sweep import cohorts,SUITE
from natural_sweep import SLOTS

def main():
    captures=[dict(slot=f'h-v4-lammps-{100+n}',population='LAMMPS') for n in SLOTS]
    captures.extend(dict(slot=p.parent.name,population='GR4J') for p in sorted((HERE/'results').glob('*/packet.json')))
    for rep,w,folder in cohorts():
        captures.append(dict(slot=os.path.basename(read(folder/'realization.json')['raw']),population='suite-'+w,rep=rep))
    for pop in ['window_h','composite_nested_shared_path']:
        for source in sorted((SUITE/pop/'results').glob('repetition-*/*/source.json')):
            captures.append(dict(slot='isc-campaign-shell-'+read(source)['tag'],population=pop,
                                 repetition=source.parent.parent.name,arm=source.parent.name))
    folder=HERE/'final-replay'
    folder.mkdir(exist_ok=True)
    pins={os.path.basename(name):pin for pin,name in (r.split() for r in (HERE.parent/'offline_dec18/empty-set/freeze.sha256').read_text().splitlines())}
    save(folder/'plan.json',dict(captures=captures,overlays=[['/var/lib/ambit-review-submitline-v1',
          read(SUITE/'final/submitline-pins.json')],[READER,pins]]))
    tag='evaluated-gr4j-lammps-suite-73d4baa7'
    checked('git','tag','-a',tag,'-m','Evaluated natural campaign and delegation suite; attribution reader 73d4baa7')
    checked('git','push','private','refs/tags/'+tag)
    checked(ROOT/'deploy/ansible/run_white_lion_ansible.sh',HERE/'final-replay.yml',
            env=dict(os.environ,AMBIT_ANSIBLE_LIMIT='white-lion-login'))
    assert len(read(folder/'ledger.json'))==len(captures)
    publish('Publish final sealed-archive replay provenance ledger',folder)

if __name__=='__main__':main()
