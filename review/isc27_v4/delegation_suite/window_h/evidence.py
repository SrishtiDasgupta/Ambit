"""Join sealed native handles to the original open ordinal; do not read actor truth."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile
from build import REPO
sys.path.insert(0,str(REPO))
from src.ambit.nfs_open_identity import DOMAIN,SIDECAR,handle_index
from src.ambit.study_history_noaa import file_records

def handles(raw):
    result={}
    for archive in raw.glob('white-lion-node*-evidence.tar.gz'):
        host=archive.name.split('-evidence')[0]
        with tarfile.open(archive) as stream:
            for name in stream.getnames():
                part=re.fullmatch(r'job-(\d+)/replay/SHA256SUMS',name)
                if not part:continue
                prefix=name.removesuffix('SHA256SUMS')
                sums={p:h for h,p in (line.split('  ',1) for line in stream.extractfile(name).read().decode().splitlines())}
                files={}
                for p in (DOMAIN,SIDECAR,'capture-binding.json','capture-profile.json','filesystem/filesystem.raw'):
                    files[p]=stream.extractfile(prefix+p).read()
                    if hashlib.sha256(files[p]).hexdigest()!=sums[p]:raise ValueError('archive member digest mismatch')
                for i,(ident,seq) in handle_index(files,host,file_records(files)).items():
                    result[host,part[1],i]=(ident,f'{archive.name}#{prefix}{SIDECAR}:{seq}')
    return result
