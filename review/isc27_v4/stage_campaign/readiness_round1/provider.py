"""Exercise the campaign request/wire reconciliation on one live completion."""
import json
from pathlib import Path
import sys
import httpx
from src.ambit.isc_campaign_shell_agent import SessionLog
from src.ambit.isc_campaign_v4_launcher import provider_wire
from src.ambit.noaa_oisst_controller import MODEL, PROVIDER

journal=Path(sys.argv[1])
journal.mkdir(mode=0o700)
session=SessionLog(journal)
request=dict(model=MODEL,messages=[dict(role='user',content='Reply with the single word ready.')],max_tokens=64)
session.before('readiness',request)
with provider_wire(journal,on_request=session.record_wire), httpx.Client(timeout=90) as client:
    response=client.post('https://'+PROVIDER+'/v1/chat/completions',json=request,
                         headers={'Authorization':'Bearer '+Path(sys.argv[2]).read_text().strip()})
session.close_attempts()
attempt,=journal.glob('provider-*')
wire,=journal.glob('wire-*')
receipt=json.loads((attempt/'response.json').read_bytes())
assert receipt['source']==wire.name+'/response.json'
print(json.dumps(dict(model=MODEL,status=response.status_code,attempt=attempt.name,wire=wire.name,
                      terminal=json.loads((wire/'response.json').read_bytes()),requests=1,reconciled=1)))
response.raise_for_status()
