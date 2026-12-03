"""The AMBIT foreground subset of the pinned Hermes terminal."""

VERSION = "ambit.hermes-foreground-terminal/v1"


def argument_error(args: dict) -> str | None:
    if not isinstance(args.get("command"), str):
        return "command must be a string"
    if any(args.get(key) for key in ("background", "pty", "notify", "heartbeat", "persist_on_release")):
        return "this terminal supports foreground calls only"
    if set(args) - {"command", "timeout", "workdir"}:
        return "unknown terminal argument"
    if "workdir" in args and args["workdir"] != "/work":
        return "workdir must be omitted or /work"
    if "timeout" in args and not (type(args["timeout"]) is int and 1 <= args["timeout"] <= 600):
        return "timeout must be an integer from 1 to 600 seconds, or omitted"
    return None


def effective_tools(upstream: list[dict]) -> list[dict]:
    if len(upstream) != 1 or upstream[0].get("function", {}).get("name") != "terminal":
        raise ValueError("expected the installed Hermes terminal")
    return [{"type": "function", "function": {
        "name": "terminal",
        "description": ("Run a foreground AMBIT command in /work. Omit timeout for the default, "
                        "or specify a timeout in seconds. The workflow task describes the available operations."),
        "parameters": {"type": "object", "required": ["command"], "additionalProperties": False, "properties": {
            "command": {"type": "string", "description": "Command from the published workflow operations."},
            "timeout": {"type": "integer", "minimum": 1, "maximum": 600,
                        "description": "Foreground timeout in seconds. Omit to use the default."},
            "workdir": {"type": "string", "enum": ["/work"], "description": "Omit or use /work."},
        }},
    }}]


def bind_foreground_contract(binding, upstream: list[dict]) -> list[dict]:
    """Bind what the provider sees and retain refusals without changing the site action."""
    definitions = effective_tools(upstream)
    original = binding.guard
    binding.supported = lambda args: argument_error(args) is None

    def guard(tool_name: str, args: dict, **metadata) -> dict | None:
        result = original(tool_name, args, **metadata)
        if result and tool_name == "terminal" and not binding.integrity_error:
            reason = argument_error(args)
            if reason:
                binding._event("foreground-argument-refusal", api_request_id=binding.request_id, arguments=args,
                               contract=VERSION, reason=reason)
                return {**result, "message": reason}
        return result

    binding.guard = guard
    binding.schema = definitions
    return definitions
