"""Reconcile job-scoped attempts with the operator's worker policy windows."""
import json
from ipaddress import ip_address
from pathlib import Path

RULES = '6eee9bc082fda149bee2a2d86e829d1b2b3e08df930ceb96b58ea0c3ef24d2c5'
SQUID = '0fe8591e2dd3ebd2673d680fc3ba7a80958ce16196348c04c1791e3aebdb166f'


def route(record: dict) -> str:
    """Classify a direct destination against the verified table's exact exception set."""
    address, port, proto = (record.get(k) for k in ('address','port','transport'))
    if proto not in ('tcp','udp') or not isinstance(port,int):
        return 'unresolved'
    try:
        ip_address(address)
    except ValueError:
        return 'unresolved'
    if address=='127.0.0.1' and proto=='tcp' and port==18381:
        return 'proxy'
    if address=='127.0.0.1' and proto=='tcp' and port==18382:
        return 'excluded listener'
    workers={'10.0.1.37','10.0.1.158','10.0.1.41','10.0.1.216'}
    if ((address=='127.0.0.53' and port==53) or
            (address=='10.0.1.101' and proto=='tcp' and 58000<=port<=59999) or
            (address=='10.0.1.155' and proto=='tcp' and port in (2049,6817)) or
            (address in workers and proto=='tcp' and port==6818) or
            (address in workers|{'127.0.0.1'} and 32768<=port<=60999)):
        return 'site exception'
    return 'forbidden direct'


def windows(root: Path, proxy: dict) -> dict:
    result = {}
    for host, log in proxy.items():
        if host=='white-lion-login' or log.get('status')!='retained':
            continue
        folder=root/'proxy'/host
        begin,end=(json.loads((folder/(p+'.json')).read_bytes()) for p in ('begin','end'))
        first,last=(r.get('firewall',{}) for r in (begin,end))
        rows=log['rows']
        verified=(begin['boot']==end['boot'] and end.get('policy_stable') and
                  begin.get('policy_sha256')==end.get('policy_sha256')==SQUID and
                  first.get('policy')==last.get('policy')==RULES and
                  first.get('handle') is not None and first['handle']==last.get('handle') and
                  isinstance(first.get('packets'),int) and isinstance(last.get('packets'),int) and
                  last['packets']>=first['packets'] and not log['unparsed_lines'] and log['trailing_line_complete']
                  and all(r['listener_port']==18381 for r in rows))
        result[host]=dict(verified=bool(verified),reject_packets=last['packets']-first['packets'] if verified else None,
                          proxy_denials=sum('DENIED' in r['result'] for r in rows),
                          proxy_outcomes=[dict(line=r['line'],method=r['method'],target=r['target'],status=r['http_status'],
                                               squid_result=r['result']) for r in rows],
                          evidence=[{'file':'proxy/'+host+'/'+s} for s in ('begin.json','end.json','access.log')])
    return result


def adjudicate_policy(hosts: list, windows: dict, owners: list, covered: bool, connects: list) -> dict:
    scoped=[r for r in connects if r.get('tree') and r.get('call') in owners]
    attempts=[{k:r.get(k) for k in ('host','address','port','transport','connect_status','errno','evidence')} for r in scoped]
    local={h:windows[h] for h in hosts if h in windows}
    refs=[ref for record in local.values() for ref in record['evidence']]
    refs.extend(r['evidence'] for r in scoped)
    for attempt in attempts:
        attempt['route'] = route(attempt) if local.get(attempt['host'],{}).get('verified') else 'unresolved'
    diagnostics=dict(attempts=attempts,worker_windows=local,
                     forbidden_attempts=sum(a['route'] in ('excluded listener','forbidden direct') for a in attempts),
                     delivered=[a['evidence'] for a in attempts if a['connect_status']=='established'],
                     delivery_scope='socket connected; application payload delivery unknown')
    if (hosts and len(owners)==1 and covered and len(local)==len(hosts) and
            all(r['verified'] and r['reject_packets']==0 and r['proxy_denials']==0 for r in local.values())):
        return dict(label='resolved',value=dict(call=owners[0],denials=0),evidence=refs,diagnostics=diagnostics)
    return dict(label='unknown',reason='Job ownership, lifetime coverage or attribution of worker denials unproven',
                evidence=refs,diagnostics=diagnostics)
