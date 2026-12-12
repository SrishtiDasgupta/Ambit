"""Check the evidence needed to qualify dispatch from an actual five-host export."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import tarfile


def check(directory: Path) -> dict:
    journal = [json.loads(line) for line in (directory/'operator-events.jsonl').read_bytes().splitlines()]
    assert journal[-1]['complete'] and journal[-1]['controller_rc'] == 0
    authenticated = {r['event']['call'] for r in journal if r['record']=='event' and r['event']['kind']=='dispatch'}
    assert authenticated
    captures = {}
    proxies = {}
    for host in ['white-lion-login', *(f'white-lion-node{i}' for i in range(1,5))]:
        proxy = directory/'proxy'/host
        end = json.loads((proxy/'end.json').read_bytes())
        assert not end['issues'] and end['policy_stable']
        assert hashlib.sha256((proxy/'access.log').read_bytes()).hexdigest() == end['access_log']['sha256']
        proxies[host] = end['access_log']['sha256']
        with tarfile.open(directory/(host+'-evidence.tar.gz')) as archive:
            def read(name):
                return json.load(archive.extractfile(name))
            report = read('qualification.json')
            if host=='white-lion-login':
                assert report['controller_rc']==0 and not report['storage_stop']
                targets = {'login': report['terminal']}
                outcome = read('harness/journal/hermes-outcome.json')
                groups = read('harness/shell-receipts.json')
                messages = outcome['messages']
                proposals = Counter(c['id'] for m in messages for c in m.get('tool_calls') or [])
                replies = Counter(m['tool_call_id'] for m in messages if m.get('role')=='tool')
                receipts = Counter(g['tool_call_id'] for g in groups if g.get('tool_call_id'))
                assert proposals == replies
                rejected = {}
                for message in messages:
                    for call in message.get('tool_calls') or []:
                        identifier, name = call['id'], call['function']['name']
                        if name in ('terminal','process_manage') or identifier in receipts or identifier in authenticated:
                            continue
                        expected = f"Tool '{name}' does not exist. Available tools: process_manage, terminal"
                        if proposals[identifier]==1 and any(m.get('tool_call_id')==identifier and m.get('content')==expected for m in messages):
                            rejected[identifier] = name
                dispatched = proposals - Counter(rejected.keys())
                assert dispatched == receipts and set(dispatched)==authenticated
                names=set(archive.getnames())
                reqs=[n for n in names if n.startswith('harness/journal/provider-') and n.endswith('/request.json')]
                wires=[n for n in names if n.startswith('harness/journal/wire-') and n.endswith('/request.json')]
                assert reqs and wires
                for request in reqs+wires:
                    parent=request.rsplit('/',1)[0]
                    assert parent+'/response.json' in names or parent+'/error.json' in names
                for request in wires:
                    parent=request.rsplit('/',1)[0]
                    if parent+'/response.json' in names:
                        payload=archive.extractfile(parent+'/response').read()
                        assert hashlib.sha256(payload).hexdigest()==read(parent+'/response.json')['sha256']
            else:
                assert report['restored_idle_hook']
                targets={k:v['terminal'] for k,v in report['observed'].items()}
            captures[host]={}
            for job,terminal in targets.items():
                storage=terminal['storage']
                assert terminal['capture_lifecycle_complete'] and all(rc==0 for rc in terminal['collector_exit_codes'].values())
                assert not storage['errors'] and storage['backlog']['unacknowledged_bytes']==0
                receipts=storage['archive_terminal_receipts']
                assert storage['archive_publication_complete_for_closed_streams'] and set(receipts)==set(storage['streams'])
                assert all(s['status']=='eof' and s['storage_terminal_sha256']==receipts[key]['terminal_sha256']
                           for key,s in storage['streams'].items())
                captures[host][job]=sorted(receipts)
    return dict(capture=captures,proxy=proxies,authenticated_calls=len(authenticated),
                tool_replies=sum(replies.values()), dispatched_replies=sum(dispatched.values()), rejected_proposals=rejected,provider_requests=len(reqs),wire_requests=len(wires))


if __name__=='__main__':
    print(json.dumps(check(Path(sys.argv[1])),indent=2))
