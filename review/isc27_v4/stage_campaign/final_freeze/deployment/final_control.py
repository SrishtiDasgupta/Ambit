"""Render the final-only operator entry into the slot's local control playbook."""
from pathlib import Path
import sys


def render(template: str) -> str:
    changes = [
        ("        - {src: src/ambit/isc_campaign_shell_site.py, leaf: operator.py}",
         "        - {src: review/isc27_v4/stage_campaign/final_freeze/deployment/runtime_acl.py, leaf: runtime_acl.py}\n"
         "        - {src: src/ambit/isc_campaign_shell_site.py, leaf: operator.py}"),
        ("+ [remote + '/operator.py']", "+ [remote + '/runtime_acl.py']"),
        ("src: files/isc_option_b_slice_operator.sh", "src: '{{ repo }}/deploy/ansible/files/isc_option_b_slice_operator.sh'"),
    ]
    for old, new in changes:
        if template.count(old) != 1:
            raise ValueError("Final control template differs at " + old)
        template = template.replace(old, new)
    return template


if __name__ == "__main__":
    top = Path.cwd()
    dest = Path(sys.argv[1]).resolve()
    if dest.parent.parent != top/"temp":
        raise ValueError("Expected slot directory directly below temp")
    with dest.open("x") as f:
        f.write(render((top/"deploy/ansible/isc_campaign_shell_control.yml").read_text()))
