# Round 1 launch attempt, 12 December

The first slot stopped in preflight. Zero controllers started, zero campaign jobs were submitted and zero units were scored. The stop occurred before a model request. The supervisor credential was activated under root ownership. The operator deferred issuer-scope verification for round 1. The frozen profile continues to record that scope as unverified.

| Slot | Cohort | Outcome |
|---|---|---|
| h-v4-noaa-01 | Plain | Preserved fixture verified. Launch held on the entry-path isolation check. |
| h-v4-lammps-01 | Plain | Held under the round stop rule. |
| h-v4-gr4j-01 | Variant | Held under the round stop rule. |

All 19 hosts passed the reserve and observer check. Login and nodes 1–4 passed the site checks. The NOAA input hashes, README, scoring reference, assignment, project contents and 20-minute partition limit matched. [Site and storage](start.log), [NOAA fixture](fixture.log).

The capture playbook stages launch.json and policy.json below /var/tmp/isc-campaign-shell-TAG. The installed campaign entry checks every ancestor of those files and rejects group- or world-writable ancestors. On login the exact installed predicate returned “Untrusted operator path /var/tmp” for mode 01777. The workload UID also lacked read access to the private installed entry. The test exercised the entry predicate alone. It did not invoke Hermes. The round dispatch playbook currently ends after the plain-shell check and contains no handoff from the provisioned project to the supervised controller. [Login evidence](entry.log), [entry](../../option_b/entry.py), [dispatch](../dispatch.yml), [stop rules](../../readiness_round1/stop-rules.md).

A launcher integration fix must stage the attested policy and launch files under a trusted parent and connect dispatch to the supervised entry with capture active. Qualify the complete handoff from the dispatch command through the first authenticated call before resuming the same slot. Preserve the existing fixture and schedule.
