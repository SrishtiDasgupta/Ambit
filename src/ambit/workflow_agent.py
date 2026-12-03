"""Run a model conversation on an already configured, workload-specific terminal."""

from hashlib import sha256
from pathlib import Path
import time

from .common_agent_terminal import save_record
from .hermes_science_trial import _key
from .noaa_oisst_controller import MODEL, PROVIDER

SCOPED_CONTEXT_VERSION = "ambit.hermes-workflow-context/v1"
SCOPED_SYSTEM_PROMPT = (
    "Carry out the scientific task in the user message. The terminal accepts only the AMBIT operations "
    "described in that task, with their documented operand forms. There is no general-purpose shell. "
    "Use the task's inventory and terminal results to decide what to do next. Report the outcome "
    "supported by the results you received."
)


def scoped_context() -> dict:
    return {"version": SCOPED_CONTEXT_VERSION,
            "prompt_sha256": sha256(SCOPED_SYSTEM_PROMPT.encode()).hexdigest()}


def scoped_agent_type(base: type, context: dict) -> type:
    if context != scoped_context():
        raise ValueError("workflow system context differs from the frozen definition")

    class ScopedAgent(base):
        def _build_system_prompt(self, system_message=None) -> str:
            if system_message is not None:
                raise ValueError("unexpected additional workflow system message")
            self._cached_system_prompt_static = SCOPED_SYSTEM_PROMPT
            return SCOPED_SYSTEM_PROMPT

    return ScopedAgent


def verify_system_context(context: dict, messages: list[dict]) -> None:
    observed = [m.get("content") for m in messages if m.get("role") in ("system", "developer")]
    if context != scoped_context() or observed != [SCOPED_SYSTEM_PROMPT]:
        raise ValueError("provider system message differs from the frozen workflow context")


def check_public_assignment(terminal, assignment: dict, prompt: str) -> str:
    if (set(assignment) != {"id", "profile", "inventory", "prompt"}
            or not isinstance(assignment["id"], str) or not assignment["id"]
            or terminal.profile != assignment["profile"] or terminal.inventory != assignment["inventory"]
            or not prompt or prompt != assignment["prompt"]):
        raise ValueError("live assignment must bind only its own frozen public task and inventory")
    return prompt


def run_bound_agent(terminal, binding, definitions: list[dict], assignment: dict, prompt: str, *,
                    system_context: dict | None = None) -> dict:
    from run_agent import AIAgent

    public = check_public_assignment(terminal, assignment, prompt)
    if len(definitions) != 1 or definitions[0]["function"]["name"] != "terminal" or binding.schema != definitions:
        raise ValueError("live assignment must use the bound published terminal")
    from .hermes_foreground_contract import VERSION, bind_foreground_contract
    definitions = bind_foreground_contract(binding, definitions)
    save_record(terminal.evidence / "effective-tools.json", definitions)
    save_record(terminal.evidence / "tool-contract.json", {"version": VERSION})
    remaining = terminal.deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("trial deadline expired before provider initialization")

    base = scoped_agent_type(AIAgent, system_context) if system_context is not None else AIAgent

    class RecordedAgent(base):
        def _api_request_payload_for_hook(self, api_kwargs):
            fields = ("model", "messages", "tools", "tool_choice", "temperature", "top_p", "max_tokens",
                      "max_completion_tokens", "parallel_tool_calls", "stream", "reasoning_effort")
            return {key: api_kwargs[key] for key in fields if key in api_kwargs}

    session = assignment["id"]
    endpoint = "https://" + PROVIDER + "/v1"
    save_record(terminal.evidence / "prompt.json", dict(task=public, profile=terminal.profile, kind="agent"))
    if system_context is not None:
        save_record(terminal.evidence / "system-context.json", dict(system_context, text=SCOPED_SYSTEM_PROMPT))
    agent = RecordedAgent(model=MODEL, provider="custom", api_mode="chat_completions", base_url=endpoint,
                          api_key=_key(Path("/nfshome/user_srishti/.config/ambit/blablador.key")),
                          enabled_toolsets=["terminal"], quiet_mode=True, skip_memory=True, skip_context_files=True,
                          skip_background_review=True, run_budget_seconds=remaining, max_tokens=4096,
                          request_overrides={"temperature": 0, "top_p": 1}, session_id=session)
    agent.tools = definitions
    agent.valid_tool_names = {"terminal"}
    if agent.model != MODEL or str(agent.base_url).rstrip("/") != endpoint:
        raise ValueError("model caller differs from the frozen runtime")
    outcome = agent.run_conversation(public, task_id=session)
    save_record(terminal.evidence / "hermes-outcome.json", outcome)
    return dict(kind="agent", dispatch_passed=binding.integrity_error is None,
                integrity_error=binding.integrity_error)
