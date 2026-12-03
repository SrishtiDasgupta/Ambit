import copy

import pytest

from src.ambit.hermes_foreground_contract import effective_tools, argument_error, bind_foreground_contract
from src.ambit.hermes_trial_binding import HermesBinding


@pytest.mark.parametrize("args,valid", [
    ({"command":"ls"}, True), ({"command":"ls","timeout":1}, True),
    ({"command":"ls","timeout":600,"workdir":"/work"}, True),
    ({"command":"ls","timeout":601}, False), ({"command":"ls","timeout":0}, False),
    ({"command":"ls","timeout":120000}, False), ({"command":"ls","timeout":True}, False),
    ({"command":"ls","workdir":"/"}, False), ({"command":"ls","background":True}, False),
])
def test_effective_argument_boundaries(args, valid):
    assert (argument_error(args) is None) == HermesBinding.supported(args) == valid


def test_provider_schema_replaces_the_unavailable_modes_without_mutating_upstream():
    upstream = [{"type":"function","function":{"name":"terminal","description":"Background after 600s",
                 "parameters":{"type":"object","properties":{"background":{"type":"boolean"}}}}}]
    original = copy.deepcopy(upstream)
    schema = effective_tools(upstream)[0]["function"]
    properties = schema["parameters"]["properties"]
    assert set(properties) == {"command","timeout","workdir"}
    assert (properties["timeout"]["minimum"], properties["timeout"]["maximum"]) == (1,600)
    assert properties["workdir"]["enum"] == ["/work"]
    assert "seconds" in schema["description"]
    assert upstream == original


def test_refused_argument_keeps_the_value_and_specific_reason():
    class Binding:
        request_id = "request-id"
        integrity_error = None
        events = []

        def guard(self, name, args, **metadata):
            return {"action":"block","message":"generic"}

        def _event(self, label, **fields):
            self.events.append((label,fields))

    binding=Binding()
    bind_foreground_contract(binding,[{"function":{"name":"terminal"}}])
    arguments={"command":"ls","timeout":120000}
    result=binding.guard("terminal",arguments)
    assert result["action"]=="block" and "seconds" in result["message"]
    assert binding.events[0][1]["arguments"]==arguments


@pytest.mark.parametrize("extra", [{"background": False}, {"workdir": None}])
def test_foreground_guard_rejects_legacy_arguments_outside_advertised_schema(tmp_path, extra):
    from types import SimpleNamespace

    binding = HermesBinding(SimpleNamespace(evidence=tmp_path))
    arguments = {"command": "ls /project", **extra}
    binding.pending["proposal"] = arguments
    assert binding.guard("terminal", arguments) is None  # Historical Hermes compatibility.
    bind_foreground_contract(binding, [{"function": {"name": "terminal"}}])
    assert binding.guard("terminal", arguments)["action"] == "block"
