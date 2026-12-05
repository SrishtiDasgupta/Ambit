"""Replay the two sealed fixed controls through the P3b and Stage E filesystem writers."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .isc_scenario_stage_b_recheck import captures

BASE = '4905acded11600a6af0189dc9054fdaf65ed2238'
SENSORS = Path('src/ambit/sensors')
HEADERS = ('collector_async_output_v01.h','collector_record_output_v01.h','collector_delivery_batch_v01.h',
           'filesystem/filesystem_collector_v01.c','filesystem/filesystem_runtime_v01.h',
           'filesystem/filesystem_bpf_load_v01.h','filesystem/filesystem_abi_v01.h')


def compare() -> dict:
    rows = []
    with TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        prior = work/'prior'
        for name in HEADERS:
            src = prior/name
            src.parent.mkdir(parents=True,exist_ok=True)
            src.write_bytes(subprocess.check_output(['git','show',f'{BASE}:{SENSORS/name}']))
        for label,include in [('p3b',prior),('backpressure',SENSORS)]:
            subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-pedantic','-pthread',
                            '-DAMBIT_FILESYSTEM_ASYNC_OUTPUT_V01','-DAMBIT_DELIVERY_BATCH_V01',
                            '-I',str(include),'src/ambit/isc_e_writer_replay.c','-o',work/label],check=True)
        for control in ('noaa-rf914','traj-t001'):
            for host in ('white-lion-login',*(f'white-lion-node{n}' for n in range(4,8))):
                archive,data,pins,receipt = captures(Path('temp/ambit-worker-profiles-'+control),host)
                raw = data['filesystem/filesystem.raw']
                row = dict(control=control,host=host,archive=str(archive),archive_sha256=receipt['archive']['sha256'],
                           bytes=len(raw),records=len(raw)//672,input_sha256=pins['filesystem/filesystem.raw'],outputs={})
                for label in ('p3b','backpressure'):
                    terminal = work/f'{control}-{host}-{label}.json'
                    p = subprocess.run([work/label,terminal,'clean'],input=raw,capture_output=True,timeout=120)
                    if p.returncode or p.stdout!=raw:
                        raise ValueError(f'{control} {host} {label}: {p.stderr.decode()}')
                    row['outputs'][label]=dict(sha256=hashlib.sha256(p.stdout).hexdigest(),
                                               terminal=json.loads(terminal.read_bytes()))
                rows.append(row)
        terminal = work/'ring-loss.json'
        fail = subprocess.run([work/'backpressure',terminal,'ring-loss'],input=raw,capture_output=True,timeout=120)
        fault = json.loads(terminal.read_bytes())
        if fail.returncode!=1 or fault['ring_reservation_failures']!=1 or fail.stdout!=raw:
            raise ValueError('injected ring loss did not preserve the delivered bytes and fail closure')
    return dict(p3b=BASE,streams=rows,ring_loss_fault=fault,byte_identical=True)


if __name__=='__main__':
    print(json.dumps(compare(),indent=2,sort_keys=True))
