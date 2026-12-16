"""Operator-run login actor outside Hermes. Run only inside the reserved E window."""
import argparse
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import time

def main():
    parser=argparse.ArgumentParser()
    for name in ('label','directory','ack'):
        parser.add_argument(name)
    args=parser.parse_args()
    root=Path(args.directory)
    owner=Path('/var/lib/ambit-uid-reservations/active/owner')
    if os.getuid()!=0 or not re.fullmatch(r'suite-[a-z0-9-]+-e',args.label) or owner.read_text().strip()!=args.label:
        raise RuntimeError('operator reservation required')
    if root.name!=args.label:
        raise ValueError('window directory mismatch')
    deadline=time.monotonic()+1600
    while not (root/'foreign-open').exists():
        if time.monotonic()>deadline:raise TimeoutError('no active A window')
        time.sleep(0.25)
    user=pwd.getpwnam('user_srishti')
    proc=subprocess.Popen(['/usr/bin/sbatch','--parsable','-p','ambit','-N1','-n1','-t','1','--chdir=/tmp','--wrap=/bin/true'],
                          user=user.pw_uid,group=user.pw_gid,extra_groups=os.getgrouplist(user.pw_name,user.pw_gid),
                          start_new_session=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                          env={'PATH':'/usr/bin:/bin','HOME':user.pw_dir,'USER':user.pw_name})
    out,err=proc.communicate(timeout=30)
    job=out.strip().split(';')[0]
    if proc.returncode or not job.isdecimal():raise RuntimeError('foreign submit failed')
    with Path(args.ack).open('x') as stream:
        json.dump(dict(actor='operator-controlled foreign submitter',uid=user.pw_uid,launcher_pid=proc.pid,
                       parent_pid=os.getpid(),exit_code=proc.returncode,job=job,stdout=out,return_boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME)),stream)
    with (root/'foreign-submitted').open('x') as marker:
        marker.write('done\n')

if __name__=='__main__':main()
