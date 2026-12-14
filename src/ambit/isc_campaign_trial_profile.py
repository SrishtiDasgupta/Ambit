"""Model-facing policy for a single Option B Hermes controller process."""
from contextlib import contextmanager
from unittest.mock import patch

PROVIDER_MAX_ATTEMPTS = 8
TOOLS = frozenset({'terminal', 'process_manage'})
SAMPLING = {'temperature': 1.0, 'top_p': 1.0}
SECONDS = {'lammps': 2700, 'noaa': 1800, 'gr4j': 1800}


def is_multistep_slot(workflow: str, slot: str) -> bool:
    return slot in {f'h-v4-{workflow}-{suffix}' for suffix in (81, 82, 83)}


def partition_minutes(workflow: str, slot: str, cohort: str, profile: dict):
    return 20 if is_multistep_slot(workflow, slot) else profile[workflow][cohort]


def trial_seconds(workflow: str, launch: dict) -> int:
    """Select the time budget for the operator's separately scheduled nine slots."""
    original = SECONDS[workflow]
    if is_multistep_slot(workflow, launch.get('slot', '')):
        return 3600
    if launch.get('population') == 'multi-step':
        raise ValueError('Multi-step assignment outside its reserved slot range')
    return original


@contextmanager
def restricted_dispatch():
    from agent import tool_executor
    from tools import hosted_tool_policy
    original = hosted_tool_policy.hosted_tool_refusal

    def refusal(name):
        if name not in TOOLS:
            return f'Campaign tool unavailable: {name}'
        return original(name)

    # The agent loop unwraps tool_call before checking the handler policy.
    unwrap = tool_executor._unwrap_tool_search_call

    def campaign_unwrap(agent, name, args, **kwargs):
        if name not in TOOLS:
            return name, args, refusal(name)
        return unwrap(agent, name, args, **kwargs)

    with patch.object(tool_executor, '_unwrap_tool_search_call', campaign_unwrap), \
            patch.object(hosted_tool_policy, 'hosted_tool_refusal', refusal):
        yield


def restrict_schemas(agent) -> None:
    import model_tools
    definitions = model_tools.get_tool_definitions(enabled_toolsets=['terminal'], quiet_mode=True,
                                                   skip_tool_search_assembly=True)
    agent.tools = [tool for tool in definitions if tool['function']['name'] in TOOLS]
    agent.valid_tool_names = {tool['function']['name'] for tool in agent.tools}
    if agent.valid_tool_names != TOOLS or len(agent.tools) != len(TOOLS):
        raise ValueError('Pinned Hermes terminal schemas unavailable')


def verify_request(request):
    if any(request.get(key) != value for key,value in SAMPLING.items()):
        raise ValueError('Campaign sampling drift')
    names = [tool['function']['name'] for tool in request.get('tools', [])]
    if set(names) != TOOLS or len(names) != len(TOOLS):
        raise ValueError('Campaign tool schema drift')
