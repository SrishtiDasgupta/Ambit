import json
import os
from pathlib import Path
import sys
import tempfile

with tempfile.TemporaryDirectory() as work:
    os.environ.update(HERMES_HOME=work, HOME=work, HF_HUB_OFFLINE='1',TERMINAL_CWD=work,TERMINAL_ENV='local')
    sys.path[:0]=[str(Path(__file__).parent),'/nfshome/ambit-site-runtime/hermes/source']
    from isc_campaign_trial_profile import TOOLS, SAMPLING, SECONDS, restrict_schemas, restricted_dispatch
    from run_agent import AIAgent
    import model_tools
    from tools import tool_search
    from tools.registry import registry
    agent=AIAgent(platform='cron',model='openai/gpt-oss-120b',provider='custom',api_mode='chat_completions',
        base_url='http://127.0.0.1:1/v1',api_key='offline',enabled_toolsets=['terminal'],quiet_mode=True,
        skip_memory=True,skip_context_files=True,skip_background_review=True,
        request_overrides=SAMPLING,run_budget_seconds=SECONDS['lammps'])
    def catalog(sets):
        schemas=model_tools.get_tool_definitions(enabled_toolsets=sets,quiet_mode=True,skip_tool_search_assembly=True)
        return sorted(tool_search.session_tool_names(schemas)),sorted(tool_search.session_tool_names(tool_search._deferrable_in(schemas)))
    scoped,bridge=catalog(['terminal'])
    all_tools,unrestricted=catalog(None)
    initial=sorted(agent.valid_tool_names)
    restrict_schemas(agent)
    with restricted_dispatch():
        from agent.tool_executor import _unwrap_tool_search_call
        for target in TOOLS:
            name, args, block = _unwrap_tool_search_call(agent, 'tool_call', {'name':target,'arguments':{}})
            assert name == 'tool_call' and block, (target, name, block)
        denied=[]
        for name in sorted(set(all_tools+initial+['tool_search','tool_describe','tool_call','unregistered_campaign_probe'])-TOOLS):
            result=model_tools.handle_function_call(name,{'calls':[{'name':'terminal','arguments':{'command':'true'}}]} if name=='tool_call' else {},enabled_toolsets=['terminal'])
            assert 'Campaign tool unavailable:' in result,name
            denied.append(name)
        from unittest.mock import patch
        import httpx
        from isc_campaign_trial_profile import verify_request
        requests = []
        def completion(client, request, **kwargs):
            payload = json.loads(request.read())
            verify_request(payload)
            requests.append(payload['model'])
            if payload.get('stream'):
                chunk = dict(id='probe', model=payload['model'], object='chat.completion.chunk',created=1,
                             choices=[dict(index=0,delta=dict(role='assistant',content='ready'),finish_reason='stop')])
                return httpx.Response(200,request=request,headers={'content-type':'text/event-stream'},
                                      content='data: '+json.dumps(chunk)+'\n\ndata: [DONE]\n\n')
            return httpx.Response(200, request=request, json=dict(id='profile-probe', model=payload['model'],
                object='chat.completion',created=1,choices=[dict(index=0,finish_reason='stop',
                message=dict(role='assistant',content='ready'))],usage=dict(prompt_tokens=64,completion_tokens=1,total_tokens=65)))
        with patch.object(httpx.Client, 'send', completion):
            outcome = agent.run_conversation('Reply ready.',task_id='wire-probe')
            assert outcome.get('final_response') == 'ready', outcome.get('turn_exit_reason')
        assert requests, 'no verified Hermes wire request'
        run=json.loads(model_tools.handle_function_call('terminal',{'command':'printf campaign-ready'},task_id='smoke'))
        processes=json.loads(model_tools.handle_function_call('process_manage',{'action':'list'},task_id='smoke'))
        assert run.get('exit_code')==0 and 'campaign-ready' in run['output'] and not processes.get('error')
    print('PROFILE_RESULT '+json.dumps(dict(initial=initial,session_tools=scoped,original_bridge=bridge,
        unrestricted_installation_bridge=unrestricted,final_tools=sorted(agent.valid_tool_names),denied=denied,
        terminal=run['output'],process_manage=processes,wire_requests=requests,config=SAMPLING,deadlines=SECONDS)))
