"""Empty job-set controls; never turn a missing call boundary into a negative."""
from copy import deepcopy

import pytest

from src.ambit.isc_campaign_q3_submissions import empty_job_sets, incomplete_submissions

CALLS = {'chatcmpl-tool-a47ca74213fbd546': (47,48),
         'chatcmpl-tool-b3f234115d99779b': (130,131),
         'chatcmpl-tool-87360261edfdf95e': (132,134)}
HOST = 'white-lion-login'
WINDOW = dict(host=HOST, boot='b', start=1, end=50, evidence=[{'file':'process/events.jsonl'}])


def call(start=10,end=20,seq=(1,2)):
    return dict(host=HOST,boot='b',dispatch_ns=start,returned_ns=end,
                boundary_sequences=seq,executor_windows=[],no_process_disposition=[{"file":"journal/hermes-outcome.json"}],transcript={'file':'operator/events.jsonl'})


def unit(c):
    return dict(question='Q3',unit=[c],eligible=True,views={})


def op(c, at):
    return dict(host=HOST,boot='b',job=None,operation='exec',at=at,uid=39200065,
                filename='/usr/bin/sbatch',sid=5,executor_calls=[c],evidence={'ordinal':3})


@pytest.mark.parametrize('identifier,seq',CALLS.items())
def test_no_jobs_for_closed_slot_one_calls(identifier,seq):
    u=unit(identifier)
    empty_job_sets([u], {identifier:call(seq=seq)}, [], [WINDOW], [])
    assert u['views']['AMBIT']['value']['submissions']==[]
    assert u['views']['AMBIT']['evidence'][0]['return_seq']==seq[1]
    assert set(u['views'])=={'AMBIT','V3','V4'}


def test_ambiguous_submission():
    u=unit('c')
    incomplete_submissions([u],[{'job':'1','evidence':[{'file':'scheduler'}]}],
                           {'1':[({'host':HOST,'uid':39200065,'alloc_sid':5},{})]}, {}, [op('c',30)])
    empty_job_sets([u], {'c':call()}, [op('c',30)], [WINDOW], [])
    assert u['views']['AMBIT']['value']['possible_jobs']==['1']
    assert u['views']['AMBIT']['label']=='unknown'


@pytest.mark.parametrize('receipt,coverage,failures',[
    (call(end=None),[WINDOW],[]),(call(),[],[]),(call(),[dict(WINDOW,end=19)],[]),
    (call(),[WINDOW],['incomplete host']),(call(),[dict(WINDOW,boot='other')],[])])
def test_unproven_window(receipt,coverage,failures):
    u=unit('c')
    empty_job_sets([u],{'c':receipt},[],coverage,failures)
    assert not u['views']


def test_poll_does_not_inherit_later_submission():
    owner,poll=unit('owner'),unit('poll')
    owner['views']['AMBIT']=dict(label='resolved',value={'submissions':[{'job':'12'}]})
    before=deepcopy(owner)
    empty_job_sets([owner,poll],{'owner':call(2,5),'poll':call()},[op('owner',30)], [WINDOW], [])
    assert owner['views']['AMBIT']==before['views']['AMBIT']
    assert poll['views']['AMBIT']['value']['submissions']==[]


def test_unowned_fork_in_baseline_window_requires_view_specific_evidence():
    u=unit('c')
    receipt=dict(call(),harness_empty_executors={'file':'shell-receipts.json','group':1})
    empty_job_sets([u],{'c':receipt},[dict(op('earlier',12),operation='fork')],[WINDOW],[])
    assert set(u['views'])=={'AMBIT','V4'}
    assert receipt['harness_empty_executors'] in u['views']['V4']['evidence']
    assert receipt['harness_empty_executors'] not in u['views']['AMBIT']['evidence']


def test_pending_srun_after_authenticated_executors_removed():
    receipt = call()
    del receipt['no_process_disposition']  # dispatch and return survive the executor intervention
    receipt.update(tool='terminal', end_status='ok', sessions=['pending-srun'])
    u = unit('launch')
    u['views']['V4'] = dict(label='resolved', value={'submissions': [], 'login_execs': ['srun']},
                            evidence=[{'file': 'login-process'}])
    empty_job_sets([u], {'launch': receipt}, [], [WINDOW], [])
    for answer in u['views'].values():
        assert answer['label'] == 'unknown'
        assert (answer.get('value') or {}).get('submissions') is None
    assert u['views']['V4']['value']['login_execs'] == ['srun']
