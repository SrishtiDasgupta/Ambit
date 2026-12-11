"""Look inside readable distributions for AMBIT, including renamed Python zipapps."""
import gzip
import json
import os
from pathlib import Path
import pwd
import socket
import stat
import tarfile
import zipfile

root=Path('/nfshome/ambit-inventory-after-checkout-95475e6f')
host=socket.gethostname()
def private(name):
    parts=Path(name).parts
    return ('ambit' in parts and name.endswith(('.py','.pyc','.c','.h'))) or (
        Path(name).name in {'controls.pyz','scientific-fixture.tar.gz','lammps_task_oracle.py',
                             'check_noaa.py','check_gr4j.py','reference.json'})

def run():
    with gzip.open(root/(host+'.inventory.gz'),'rt') as stream, (root/(host+'.packages.json')).open('w') as out:
        user=pwd.getpwnam('user_srishti')
        os.initgroups(user.pw_name,user.pw_gid)
        os.setgid(user.pw_gid)
        os.setuid(user.pw_uid)
        matches=[]
        errors=[]
        checked=0
        for line in stream:
            path,_,mode,*_=json.loads(line)
            if not stat.S_ISREG(mode) or not os.access(path,os.R_OK):
                continue
            iszip=path.lower().endswith(('.zip','.pyz','.whl','.egg'))
            istar=path.lower().endswith(('.tar.gz','.tgz','.tar'))
            if not (iszip or istar):
                continue
            try:
                if iszip:
                    if not zipfile.is_zipfile(path): continue
                    with zipfile.ZipFile(path) as archive:
                        found=next((x for x in archive.namelist() if private(x)),None)
                else:
                    with tarfile.open(path,'r|*') as archive:
                        found=next((x.name for x in archive if x.isfile() and private(x.name)),None)
                checked+=1
                if found: matches.append([path,found])
            except (FileNotFoundError, PermissionError,NotADirectoryError):
                continue
            except (OSError,ValueError,EOFError,tarfile.TarError,zipfile.BadZipFile) as exc:
                errors.append([path,str(exc)])
        json.dump(dict(matches=matches,checked=checked,errors=errors),out)
run()
