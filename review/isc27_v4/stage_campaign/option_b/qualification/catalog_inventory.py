"""Preserve the complete content-addressed catalog DAG without accessing payloads."""
import collections
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import urllib.request
import zlib

root=Path('/nfshome/ambit-account-postarchive-20261211/catalogs')
root.mkdir(mode=0o700,exist_ok=True)
os.umask(0o077)

def collect(repo):
    mount='/cvmfs/'+repo
    start=os.getxattr(mount,'user.root_hash').decode()
    revision=os.getxattr(mount,'user.revision').decode()
    base=os.getxattr(mount,'user.host').decode().rstrip('/')
    catalog=root/repo
    catalog.mkdir(exist_ok=True)
    def inspect(oid):
        assert len(oid)==40 and all(c in '0123456789abcdef' for c in oid)
        dest=catalog/(oid+'.C')
        if not dest.is_file():
            free=os.statvfs(root)
            if free.f_bavail*free.f_frsize<20*1024**3:
                raise RuntimeError('Shared reserve approached')
            url=base+'/data/'+oid[:2]+'/'+oid[2:]+'C'
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(url,timeout=30) as reply:
                        data=reply.read()
                    break
                except OSError:
                    if attempt==3: raise
                    time.sleep(2**attempt)
            if hashlib.sha1(data).hexdigest()!=oid: raise ValueError(url)
            with tempfile.NamedTemporaryFile(dir=catalog,delete=False) as tmp:
                tmp.write(data)
            Path(tmp.name).replace(dest)
        else:
            data=dest.read_bytes()
            if hashlib.sha1(data).hexdigest()!=oid: raise ValueError(oid)
        with tempfile.NamedTemporaryFile(dir=catalog) as tmp:
            tmp.write(zlib.decompress(data));tmp.flush()
            conn=sqlite3.connect('file:'+tmp.name+'?mode=ro&immutable=1',uri=True)
            try:
                children=conn.execute('select path,sha1 from nested_catalogs').fetchall()
                entries,=conn.execute('select count(*) from catalog').fetchone()
                hits=conn.execute("select name from catalog where name in ('lammps_task_oracle.py','isc_campaign_shell_agent.py','scientific-fixture.tar.gz','controls.pyz')").fetchall()
            finally:
                conn.close()
        return dict(catalog=oid,entries=entries,children=children,study_filenames=hits)
    todo=collections.deque([start]);seen={start}
    entries=0;hits=0;finished=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool, (catalog/'manifest.partial').open('w') as stream:
        futures=set()
        while todo or futures:
            while todo and len(futures)<6: futures.add(pool.submit(inspect,todo.popleft()))
            done,futures=concurrent.futures.wait(futures,return_when=concurrent.futures.FIRST_COMPLETED)
            for future in done:
                row=future.result()
                entries+=row['entries'];hits+=len(row['study_filenames']);finished+=1
                print(json.dumps(row,separators=(',',':')),file=stream,flush=True)
                for _,oid in row['children']:
                    if oid not in seen:
                        seen.add(oid);todo.append(oid)
    (catalog/'manifest.partial').replace(catalog/'manifest.jsonl')
    (catalog/'closure.json').write_text(json.dumps(dict(repo=repo,revision=revision,root_hash=start,
                      catalogs=finished,entries_including_mountpoints=entries,study_filename_hits=hits)))
for repo in ('cvmfs-config.cern.ch','software.eessi.io'):
    collect(repo)
