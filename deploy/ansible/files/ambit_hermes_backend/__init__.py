"""Hermes v0.23.3 terminal environment and provider evidence hooks."""
from agent.terminal_env_provider import TerminalEnvironmentProvider
from src.ambit import hermes_trial_binding as trial
from src.ambit.common_agent_terminal import save_record


class AmbitProvider(TerminalEnvironmentProvider):
    name = "ambit-trial"
    display_name = "AMBIT trial"
    is_remote = True
    is_container = True
    default_cwd = "/work"
    description = "Foreground login and ranked workflow operations in one AMBIT trial"

    def is_available(self) -> bool:
        return trial.active is not None

    def create_environment(self, *, cwd: str, timeout: int, task_id: str = "default", **kwargs: object):
        if trial.active is None or cwd != "/work":
            raise ValueError("no trial bound at /work")
        return trial.active


def register(ctx):
    ctx.register_terminal_environment_provider(AmbitProvider())

    def before(api_request_id, request, **kwargs):
        route = {k: kwargs.get(k) for k in ("base_url", "provider", "api_mode", "session_id", "turn_id")}
        trial.active.before_request(api_request_id, request, route=route)

    def after(api_request_id, response, **kwargs):
        trial.active.after_response(api_request_id, response)

    def guard(tool_name, args, task_id=None, **kwargs):
        if trial.active is None:
            return {"action": "block", "message": "no bound trial"}
        rejection = trial.active.guard(tool_name, args)
        if rejection:
            return rejection
        from tools import terminal_tool
        try:
            plan = terminal_tool._plan_execution(args["command"], task_id=task_id, timeout=args.get("timeout"),
                                                background=False, _host_local=False)
            if (plan.env_type != "ambit-trial" or plan.cwd != "/work" or plan.promoted_from_foreground_timeout
                    or getattr(plan, "auto_background_command", None) is not None
                    or terminal_tool._acquire_env(plan, task_id) is not trial.active):
                raise ValueError("resolved terminal backend differs from the assigned foreground trial")
        except Exception as exc:
            return {"action": "block", "message": "trial backend unavailable: " + str(exc)}
        return None

    def error(api_request_id, status_code=None, retry_count=None, error=None, **kwargs):
        # Index by event, since the provider may report several retry events.
        import uuid
        save_record(trial.active.terminal.evidence / ("provider-error-" + uuid.uuid4().hex + ".json"),
                    dict(api_request_id=api_request_id, status_code=status_code, retry_count=retry_count, error=error))

    def returned(tool_name, args, result, **kwargs):
        trial.active.returned(tool_name, args, result)

    ctx.register_hook("pre_api_request", before)
    ctx.register_hook("post_api_request", after)
    ctx.register_hook("pre_tool_call", guard)
    ctx.register_hook("post_tool_call", returned)
    ctx.register_hook("api_request_error", error)
