"""List readable SquashFS paths using the partition offset in the SIF descriptor."""
import gzip,json,os,pwd,re,socket,stat,subprocess
from pathlib import Path
host=socket.gethostname()
root=Path('/nfshome/ambit-inventory-after-checkout-95475e6f')
images=[]
with gzip.open(root/(host+'.inventory.gz'),'rt') as stream:
    for line in stream:
        p,_,mode,*_=json.loads(line)
        if p.endswith('.sif') and stat.S_ISREG(mode):
            images.append(p)
with (root/(host+'.images.json')).open('w') as stream:
    u=pwd.getpwnam('user_srishti')
    os.initgroups(u.pw_name,u.pw_gid)
    os.setgid(u.pw_gid)
    os.setuid(u.pw_uid)
    os.chdir('/tmp')
    result=[]
    for path in images:
        if not os.access(path,os.R_OK): continue
        listing=subprocess.check_output(['apptainer','sif','list',path],text=True)
        partitions=[line for line in listing.splitlines() if 'Squashfs' in line]
        if len(partitions)!=1:
            result.append(dict(image=path,error='Cannot identify unique SquashFS partition',descriptor=listing))
            continue
        offset=re.search(r'(\d+)\s*-\s*\d+',partitions[0])[1]
        listing=subprocess.check_output(['unsquashfs','-l','-o',offset,path],text=True)
        hits=[p for p in listing.splitlines() if re.search(r'/src/ambit/|/ambit/[^ ]*\.(?:py|pyc)$|/(?:controls\.pyz|reference\.json|scientific-fixture\.tar\.gz|lammps_task_oracle\.py)$',p)]
        result.append(dict(image=path,entries=len(listing.splitlines()),matches=hits))
    json.dump(result,stream)
    print(json.dumps([{**r,'matches':r.get('matches',[])[:2]} for r in result]))
