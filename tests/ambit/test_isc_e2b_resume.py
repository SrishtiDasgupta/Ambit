import gzip
import json

import pytest

from src.ambit import isc_e2b_scoped as scoped


def test_continuation_preserves_retained_arm_and_requires_matching_kernel(tmp_path, monkeypatch):
    dest = tmp_path / "review"
    work = tmp_path / "work"
    retained = work / "arms" / "arm-a"
    retained.mkdir(parents=True)
    (dest / "runs").mkdir(parents=True)
    monkeypatch.setattr(scoped, "DEST", dest)
    monkeypatch.setattr(scoped, "WORK", work)

    def write(path, value):
        path.write_text(json.dumps(value))
        return scoped.sha(path)

    platform = dict(kernel="208", btf_sha256="btf", bpf_object_sha256={},
                    artifacts_sha256={}, slurm_conf_sha256="slurm", hostId="nova",
                    server_id="server", vcpus=8, packages={"python": "old"})
    before = write(dest / "platform-fingerprint.json", {"hosts": {"node1": platform}})
    next_arm = {"slot": "arm-b", "kind": "comparison"}
    first = {"slot": "arm-a", "kind": "comparison"}
    plan = {"rows": [first, next_arm], "platform_fingerprint_sha256": before}
    frozen = write(dest / "frozen.json", plan)
    after_path = dest / "platform-fingerprint-resume.json"
    after = write(after_path, {"hosts": {"node1": dict(platform, packages={"python": "new"})}})
    original = dict(first, platform_fingerprint_sha256=before)
    write(retained / "record.json", original)
    compressed = dest / "runs" / "arm-a.json.gz"
    compressed.write_bytes(gzip.compress(json.dumps(original).encode()))
    attempts = write(dest / "attempts.json", {"rows": []})
    overlay = dict(frozen_sha256=frozen, platform_fingerprint_sha256=after,
                   first_unstarted_index=1, first_unstarted_slot="arm-b",
                   attempts_sha256=attempts, retained_sha256={"arm-a": scoped.sha(compressed)},
                   scoped_runner_sha256="runner")
    write(dest / "resume.json", overlay)
    assert scoped.continuation(plan) == (after_path, [next_arm], "runner")

    overlay["platform_fingerprint_sha256"] = write(
        after_path, {"hosts": {"node1": dict(platform, kernel="209")}}
    )
    write(dest / "resume.json", overlay)
    with pytest.raises(ValueError, match="field that must stay fixed"):
        scoped.continuation(plan)
