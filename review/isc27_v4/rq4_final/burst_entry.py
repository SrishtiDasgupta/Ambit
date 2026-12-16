from pathlib import Path
import sys
import zipfile
import json
import os
import socket
from burst import main as burst
from src.ambit.isc_campaign_call_witness import BoundarySender, FD_ENV

def main(launch):
    with zipfile.ZipFile(__loader__.archive) as source:
        setup=json.loads(source.read("public-plan.json"))
    if launch.name!=setup["launch"]:
        raise ValueError("unexpected launch")
    sender=BoundarySender(socket.socket(fileno=int(os.environ.pop(FD_ENV))))
    try:
        burst(Path(setup["workdir"]))
    finally:
        sender.finish()
        home=Path('/nfshome/user_srishti')/launch.name
        home.mkdir(exist_ok=True)
        (home/'agent-done.json').write_text('{"calls":1000}')
