"""Count S3 open records that lack backing object identity in pinned captures."""
from __future__ import annotations

from collections import Counter
import errno
import json
from pathlib import Path
import sys

from .isc_scope_acceptance import canonical_bytes, pin
from .isc_scope_replay_source import read_transport
from .isc_scope_s1_review import LOGIN, NODES
from .study_history_noaa import file_records


def audit(root: Path, attempts: Path, namespace: str) -> dict:
    rows, paths, cited = [], Counter(), Counter()
    cohorts = json.loads(attempts.read_bytes())["rows"]
    for row in cohorts:
        if row["action"] != "accept" or not row["slot"].startswith("s3-"):
            continue
        key = row["slot"] + namespace + ("-r2" if row["attempt"] == 2 else "")
        for host in (LOGIN, *NODES):
            path = root / f"s2-{key}-replay-{host}.tar.gz"
            wrapper = json.loads(json.loads((root / f"s2-{key}-result-{host}.json").read_bytes())["stdout"])
            sources = [("controller", None, "")] if host == LOGIN else [
                (role, job, wrapper["scopes"][role]["replay_location"]) for role, job in row["jobs"].items()]
            digest = row["archives_sha256"][str(path)]
            for role, job, directory in sources:
                source = read_transport(path, expected_host=host, expected_job=job,
                                        expected_transport_sha256=digest, directory=directory)
                missing = [(ordinal, event) for ordinal, event in file_records(source.members)
                           if not event.object_enriched]
                health = source.health["filesystem"]
                if len(missing) != health["object_identity_unavailable_count"]:
                    raise ValueError(f"{key} {host} {role}: health and raw record counts differ")
                counts = Counter()
                for _, event in missing:
                    path_bytes = event.resolved_path or event.input_path
                    location = path_bytes.decode(errors="backslashreplace") if path_bytes else None
                    status = "success" if event.result >= 0 else errno.errorcode.get(event.result_errno,
                                                                                   str(event.result_errno))
                    truncated = event.resolved_path_truncated if event.resolved_path else event.input_path_truncated
                    path_only = bool(event.flags & 0x200000)  # Linux O_PATH.
                    paths[role, status, location, truncated, path_only] += 1
                    if row["slot"] == "s3-01" and host == LOGIN:
                        cited[status, location, truncated, path_only,
                              event.comm.decode(errors="backslashreplace")] += 1
                    counts[status] += 1
                rows.append(dict(slot=row["slot"], host=host, role=role, job=job, count=len(missing),
                                 outcomes=counts, health=health, source=source.evidence("filesystem/filesystem.raw")))
    return dict(attempts_sha256=pin(attempts.read_bytes()), scopes=rows,
                paths=[dict(role=role, result=result, path=path, truncated=truncated, path_only=path_only, count=count)
                       for (role, result, path, truncated, path_only), count in paths.most_common()],
                s3_01_login_paths=[dict(result=result, path=path, truncated=truncated, path_only=path_only,
                                        comm=comm, count=count)
                                   for (result, path, truncated, path_only, comm), count in cited.most_common()])


if __name__ == "__main__":
    root, attempts, output = map(Path, sys.argv[1:4])
    output.write_bytes(canonical_bytes(audit(root, attempts, sys.argv[4])))
