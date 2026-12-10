# F2 restoration verification

Read-only inventory covered all 19 White Lion hosts. Login and nodes 1–9 match the frozen configuration. The nine remaining hosts were inventoried and are outside the qualified F2 cohort. Their reports do not establish this hash.

Frozen configuration SHA-256 `23e0feb316236c60d43b30253e7759953d95f899b8b4d396b2409731652cddd2`.

| Host | Scope | Final result |
| --- | --- | --- |
| white-lion-login | campaign | Exact frozen configuration hash |
| white-lion-mgmt | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node-small | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node1 | campaign | Exact frozen configuration hash |
| white-lion-node10 | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node11 | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node12 | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node13 | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node14 | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node15 | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node16 | outside-qualified-F2-cohort | Outside F2 qualification, no matching deployed runtime recipe attested |
| white-lion-node2 | campaign | Exact frozen configuration hash |
| white-lion-node3 | campaign | Exact frozen configuration hash |
| white-lion-node4 | campaign | Exact frozen configuration hash |
| white-lion-node5 | e3/e4-deployment | Exact frozen configuration hash |
| white-lion-node6 | e3/e4-deployment | Exact frozen configuration hash |
| white-lion-node7 | e3/e4-deployment | Exact frozen configuration hash |
| white-lion-node8 | e3/e4-deployment | Exact frozen configuration hash |
| white-lion-node9 | e3/e4-deployment | Exact frozen configuration hash |

The initial read found E3c collectors active on login. The final login read followed completion of the E3c campaign and the login E1 burst. Node9 already had the approved F2 artifacts. The exact polling adapter and launcher bytes were staged and verified there during the recheck.

The check reconstructs the canonical frozen hash only after checking the exact deployed artifact bytes, DEFAULT selection, 128 MiB filesystem ring, shared CPU placement, pinned poll and admission launchers, PrologFlags=Contain, the qualified Slurm configuration, the expected idle hook and the absence of an active AMBIT owner or collector. Poll and collector priority are checked as configured launch behavior on idle hosts.

[Per-host machine evidence](receipt.json)
