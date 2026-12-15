# UID exclusivity audit checkpoint

Rule commit aa3094fa predates this audit. Times below are UTC on 15 December 2026. The audit uses the dispatch claim through the recorded end of the account window. The site ran two operator Python processes on login as user_srishti after each claim. Each command was /usr/bin/python3 -I -B - followed by that slot's project directory, invoked via root's runuser. This matches the site's writable-directory inventory invocation. These processes preceded the measured agent's calls. The shell readability checks logged in the first second of slots 1 and 2 preceded the precise dispatch claim.

| Slot | Agent jobs | Other jobs found | In-window operator Python starts (UTC) | Science | Headline under the new rule |
|---|---|---|---|---|---|
| 1 | 16975–16977 | None found | 09:09:14, 09:10:35 | Pass | Excluded |
| 2 | 16978–16980 | None found | 10:09:29, 10:10:48 | Pass | Excluded |
| 3 | 16981 | None found | 11:56:56, 11:58:15 | Pass | Excluded |
| 4 | 16982–16990 | None found | 12:29:51, 12:31:09 | Fail | Excluded |
| 5 | 16992–16995, 17002–17005 | 16996–17001 | 13:35:15, 13:36:37 | Fail | Excluded |

Every Slurm job in the saved slot 1–4 accounting windows has a recorded agent call. The login journal identifies the root runuser processes that opened the UID sessions. Their PIDs are distinct from those of the user-mode Python children. The sealed login process stream is scoped to the trial cgroup, so a complete host-wide census of other same-UID processes and their child PIDs cannot be reconstructed. Root status queries and packets labelled only by UID were not counted as separate non-agent user processes. [Job inventory](job-submissions.csv) · [Login journal records](login-sessions.csv)

## Origin of the slot 5 control

The separate Codex session “Review revised scope” (01a241ee-86ec-7222-9f46-c972aaaef903) issued the Ansible command at 13:46:41.957 UTC. The playbook copied the control script to login and invoked /usr/bin/python3 -u /var/tmp/ambit-slurm-behavior-20261215.py as root at 13:47:03. The script used runuser to submit under user_srishti. The preflight had already shown pending trial job 16995. The launch request selected idle nodes 3–4 and treated the pending job as unrelated. Neither the preflight nor the control entry point checked for a live final trial using the same account. [Control job evidence](../science-review-slots-1-5/slot-5/session-audit/)

Operator command issued from the workspace:

```sh
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh temp/slurm-behavior-20261215/run.yml > temp/slurm-behavior-20261215/run.log 2>&1
```

All five science outcomes remain recorded. The exclusions follow the activity rule alone. Slot 6 and implementation work remain held at the requested audit checkpoint.
