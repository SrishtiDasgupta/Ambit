from src.ambit.isc_campaign_policy_q6 import adjudicate_policy


def snapshot(packets=0, denies=0):
    return {'verified':True,'reject_packets':packets,'proxy_denials':denies,'evidence':[{'file':'window'}]}


def test_q6_zero_requires_all_hosts_coverage_and_owner():
    hosts=['w1','w2']
    evidence={h:snapshot() for h in hosts}
    assert adjudicate_policy(hosts,evidence,['A'],True,[])['value']['denials']==0
    assert adjudicate_policy(hosts,evidence,['A'],False,[])['label']=='unknown'
    assert adjudicate_policy(hosts,evidence,[],True,[])['label']=='unknown'
    assert adjudicate_policy(hosts,{'w1':snapshot()},['A'],True,[])['label']=='unknown'


def test_q6_packet_or_proxy_denial_cannot_identify_job_in_overlap():
    for evidence in (snapshot(4),snapshot(0,1)):
        assert adjudicate_policy(['w'],{'w':evidence},['A'],True,[])['label']=='unknown'


def test_forbidden_pending_attempt_does_not_count_as_delivery_or_confirmed_denial():
    r=dict(host='w', tree={'step':'0'}, call='A', address='192.0.2.1', port=443,
           transport='tcp',connect_status='pending',errno=115,evidence={'ordinal':2})
    answer=adjudicate_policy(['w'],{'w':snapshot(3)},['A'],True,[r])
    assert answer['label']=='unknown'
    assert answer['diagnostics']['forbidden_attempts']==1
    assert answer['diagnostics']['delivered']==[]
