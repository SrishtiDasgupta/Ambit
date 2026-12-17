"""Generate the A-only playbook from the frozen suite operator, verifying its source."""
import hashlib
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]

def build(tag):
    suite=REPO/'review/isc27_v4/delegation_suite/final'
    pin=json.loads((suite/'worker-lifetime.json').read_bytes())['operator_sha256']
    original=(REPO/'src/ambit/isc_campaign_shell_site.py').read_bytes()
    if hashlib.sha256(original).hexdigest()!=pin:
        raise ValueError("suite worker operator differs")
    text=original.decode()
    needle='    profile = installed["capture_profile"]'
    if text.count(needle)!=1:
        raise ValueError("unknown release builder")
    text=text.replace(needle,needle+'''
    if host == "white-lion-node1":
        os.sched_setaffinity(0, {7})
        profile = dict(profile, recording_policy=dict(profile["recording_policy"], cpu_affinity=[7]))''')
    directory=REPO/'temp'/('isc-campaign-shell-'+tag)
    op=directory/'specialized-operator.py'
    op.write_text(text)
    play=(REPO/'deploy/ansible/isc_campaign_shell_control.yml').read_text()
    needle="| from_json) if use_nfs_handles"
    if play.count(needle)!=1: raise ValueError("unknown candidate construction")
    play=play.replace('src: src/ambit/isc_campaign_shell_site.py', 'src: '+str(op.relative_to(REPO)))
    play=play.replace(needle,"| from_json) | combine({'operator_sha256':'"+hashlib.sha256(op.read_bytes()).hexdigest()+"'}) if use_nfs_handles")
    target=REPO/'deploy/ansible'/('rq4-specialization-'+tag+'.yml')
    target.write_text(play)
    return target
if __name__=='__main__':print(build(sys.argv[1]))
