"""Run data separation must preserve own-run recovery and useful command choices."""
import base64
import copy
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from src.ambit.lammps_paired_diagnostic import build_documents
from src.ambit.workflow_inspection import inspect_workflow_path
from src.ambit.schemas.workflow_inspection_request import WorkflowInspectionRequest
from tests.ambit.test_lammps_paired_diagnostic import configuration

ROOT=Path(__file__).resolve().parents[2]


def test_each_role_and_independent_trial_gets_a_distinct_authoring_mount():
    first=configuration();second=copy.deepcopy(first)
    second['pair_id']='wfdiag-independent-trial-b'
    second['asset_root']='/opt/ambit/workflow-pair/'+second['pair_id']
    second['data_root']='/nfshome/user_srishti/ambit-private-evidence/'+second['pair_id']
    writable=[]
    for cfg in (first,second):
        documents=build_documents(cfg)
        for role in ('deterministic','agentic'):
            profile=json.loads(documents[role+'-command-environment.json'])
            root=Path(cfg['asset_root'])/'authoring'/role
            assert profile['workspace']==str(root/'work')
            assert profile['scratch']==str(root/'scratch')
            assert not Path(profile['workspace']).is_relative_to(Path(cfg['data_root']))
            writable.extend((profile['workspace'],profile['scratch']))
    assert len(set(writable))==8


def test_inspection_can_read_a_previous_attempt_in_this_workflow_but_not_a_sibling(tmp_path):
    own=tmp_path/'trial-a';foreign=tmp_path/'trial-b'
    (own/'attempts/attempt-1').mkdir(parents=True);foreign.mkdir()
    (own/'attempts/attempt-1/failure.log').write_bytes(b'own failure: inspect and repair\n')
    (foreign/'result.txt').write_bytes(b'FOREIGN_TRIAL_RESULT_DO_NOT_READ')
    request=WorkflowInspectionRequest('workspace','attempts/attempt-1/failure.log','read',0,4096)
    result=inspect_workflow_path(own,request)
    assert result['status']=='succeeded'
    assert base64.b64decode(result['content_base64'])==b'own failure: inspect and repair\n'
    for path in ('../trial-b/result.txt',str(foreign/'result.txt')):
        with pytest.raises(ValueError,match='relative'):
            WorkflowInspectionRequest('workspace',path,'read',0,4096)
    (own/'foreign-alias').symlink_to(foreign,target_is_directory=True)
    result=inspect_workflow_path(own,WorkflowInspectionRequest('workspace','foreign-alias/result.txt','read',0,4096))
    assert result['status']=='failed' and 'content_base64' not in result


def test_paired_deployment_keeps_authoring_parents_admin_owned_and_only_leaves_writable():
    plays=yaml.safe_load((ROOT/'deploy/ansible/lammps_paired_diagnostic_v01.yml').read_text())
    tasks=plays[1]['tasks']
    parents=next(t['ansible.builtin.file'] for t in tasks if t['name']=='Create administrator-owned authoring parents')
    assert parents['owner']=='root' and parents['mode']=='0755'
    leaves=next(t for t in tasks if t['name']=='Create private authoring leaves for the workflow identity')
    assert leaves['ansible.builtin.file']['mode']=='0700'
    assert leaves['ansible.builtin.file']['owner']=='user_srishti'
    assert leaves['loop']==['deterministic/work','deterministic/scratch','agentic/work','agentic/scratch']


def test_native_foreign_run_negative_control_requires_host_read_positive_control():
    play=yaml.safe_load((ROOT/'deploy/ansible/workflow_command_qualification_v01.yml').read_text())[0]
    tasks=play['tasks'];names=[t['name'] for t in tasks]
    host=next(t for t in tasks if t['name']=='Prove foreign-run fixtures are readable by the same host workflow user')
    assert host['ansible.builtin.command']['argv'][:4]==['/usr/sbin/runuser','-u','user_srishti','--']
    assert names.index(host['name'])<names.index('Execute and preserve the scoped native controls')
    assert any(t['name']=='Require the foreign-run host read controls before accepting container denials' for t in tasks)
    case=next(c for c in play['vars']['ambit_command_cases'] if c['id']=='cross-run')
    assert all(name in case['program'] for name in ('other-work/private.txt','other-work/baseline.txt','previous-work/result.txt'))
    assert 'Require an optional non-task file write to remain executable' in (ROOT/'deploy/ansible/workflow_command_qualification_v01.yml').read_text()


def test_reusing_the_transport_does_not_carry_a_previous_trials_prompt_to_the_next():
    from src.ambit.lammps_agent_model_adapter import encode_lammps_agent_model_request
    from src.ambit.lammps_blablador_transport import LammpsBlabladorTransport, BlabladorHttpResponse
    from tests.ambit.test_lammps_blablador_transport import model_request,provider_body,PostSequence
    first=model_request();marker=b'ONLY_PREVIOUS_TRIAL_KNOWS_THIS'
    first_prompt=first.task_prompt+b'\n'+marker
    first=replace(first,task_prompt=first_prompt,
                  runtime_facts=replace(first.runtime_facts,task_prompt_sha256=hashlib.sha256(first_prompt).hexdigest()))
    second=model_request()
    old_workspace=Path(second.runtime_facts.workspace_path)
    new_workspace=Path('/workflows/independent-trial-b/work')
    artifacts=tuple(replace(artifact,path=str(new_workspace/Path(artifact.path).relative_to(old_workspace)))
                    if artifact.writable else artifact for artifact in second.runtime_facts.artifacts)
    second=replace(second,run_id='independent-trial-b',runtime_facts=replace(second.runtime_facts,run_id='independent-trial-b',
                   workspace_path=str(new_workspace),scratch_path='/workflows/independent-trial-b/scratch',artifacts=artifacts),
                   runtime_state=replace(second.runtime_state,run_id='independent-trial-b'))
    post=PostSequence([BlabladorHttpResponse(200,provider_body()),BlabladorHttpResponse(200,provider_body())])
    transport=LammpsBlabladorTransport(api_key='test-only',post=post)
    transport.complete(encode_lammps_agent_model_request(first),first.model_configuration)
    transport.complete(encode_lammps_agent_model_request(second),second.model_configuration)
    assert marker in post.calls[0][2] and marker not in post.calls[1][2]
    assert json.loads(post.calls[1][2])['messages'][1]['content'].find('independent-trial-b')>=0
