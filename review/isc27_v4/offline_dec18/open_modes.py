"""Recover open modes omitted from the published compact operations table."""
from collections import defaultdict
import hashlib
from pathlib import Path
import tarfile
from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01 as WIDTH,decode_filesystem_open_record
from src.ambit.isc_campaign_file_lineage import open_access
from natural_sweep import raw_folder

def restore_modes(folder,ops):
    groups=defaultdict(lambda:defaultdict(list))
    for op in ops:
        ref=op['evidence']
        groups[Path(ref['file']).name][ref['member']].append(op)
    for name,members in groups.items():
        with tarfile.open(raw_folder(folder)/name,'r|gz') as archive:
            for entry in archive:
                if entry.name not in members:continue
                rows=members.pop(entry.name)
                data=archive.extractfile(entry).read()
                assert {r['evidence']['source_sha256'] for r in rows}=={hashlib.sha256(data).hexdigest()}
                for r in rows:
                    index=r['evidence']['ordinal']-1
                    assert index>=0
                    record=decode_filesystem_open_record(data[index*WIDTH:(index+1)*WIDTH])
                    rd,wr,*_=open_access(record.flags)
                    assert r['read']==rd and r['at']==record.entry_boot_ns
                    r['write']=wr
            assert not members
    return ops
