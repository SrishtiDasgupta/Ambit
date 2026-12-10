"""Read-only Nova layout queries for the local E2 controller; publish only selected fields."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HOSTS = ['white-lion-login'] + [f'white-lion-node{n}' for n in range(1,6)]
E3_HOSTS = ['white-lion-login'] + [f'white-lion-node{n}' for n in range(1, 10)]


def read_layout(specs: dict, executable: str) -> dict:
    begin=time.time_ns()
    result={}
    for h in specs:
        server_id=specs[h]['staged']['platform']['server_id']
        value=json.loads(subprocess.check_output([executable,'server','show',server_id,'-f','json','-c','id',
                                                '-c','name','-c','flavor','-c','hostId'],timeout=45))
        if (value['name']!=h or value['id']!=server_id or not re.fullmatch('[a-f0-9]{56}',value['hostId']) or
                value['flavor']['vcpus']!=specs[h]['staged']['platform']['vcpus']):
            raise ValueError(f'Nova response differs from the guest identity for {h}')
        result[h]=value
    return dict(begin_realtime_ns=begin,end_realtime_ns=time.time_ns(),hosts=result)


def watch(root: Path, executable: str) -> None:
    hosts = E3_HOSTS if root.name == 'isc-e3' else HOSTS[:5] if root.name == 'isc-f23-noaa' else HOSTS
    specs={h:json.loads((root/'host-spec'/(h+'.json')).read_bytes()) for h in hosts}
    requests=root/'layout-requests'
    requests.mkdir(exist_ok=True)
    end=time.monotonic()+(30 if root.name in {"isc-e2b", "isc-e3"} else 18)*3600
    while time.monotonic()<end:
        if (requests/'stop').exists():
            return
        for request in sorted(requests.glob('*.request')):
            if not re.fullmatch(r'(probe-[0-9]+|(?:arm|pilot)-[a-z0-9-]+-(before|after))',request.stem):
                continue
            receipt=request.with_suffix('.json')
            if receipt.exists():
                continue
            value=read_layout(specs,executable)
            tmp=receipt.with_suffix('.tmp')
            tmp.write_text(json.dumps(value,sort_keys=True)+'\n')
            tmp.replace(receipt)
        time.sleep(2)


if __name__=='__main__':
    watch(Path(sys.argv[1]),sys.argv[2])
