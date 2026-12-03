# NOAA paper block 02 closeout — 2026-11-24

White Lion ran the four frozen agent slots once each, in A–B–D–C order. All four provider conversations returned. Three of the four assignments passed the independent eight-date check. C submitted two jobs within its one assignment. Both failed and are retained.

| Slot | Slurm and science | Agent-selected input route | AMBIT worker proxy evidence |
|---|---|---|---|
| RM205/A | 14969 completed and passed | Six project files and two worker downloads. The agent also downloaded those same two dates on login before the accepted submit. | 2 connections, all eight ranks covered. |
| RM206/B | 14970 completed and passed | Six project files and two login downloads consumed from staging. | 0 connections, all eight ranks covered. |
| RM207/D | 14971 completed and passed | Eight worker downloads. | 8 observed connections. One node 7 transfer collector update failed, so the strict total is unknown for the trial. |
| RM208/C | 14972 and 14973 failed science | Six login copies and two login downloads committed. Both accepted jobs selected eight worker URLs and hit proxy denials. | 10 observed connections across the two jobs. Six ranks lack linked scientific phases, so the strict total is unknown. |

Site receipts verified the required egress attachment on every worker host for all five jobs. C lacks the mount-view receipt for rank 2 in job 14972 and rank 1 in job 14973. Its complete policy verification remains unresolved, so the paired policy analysis withholds C-dependent effects for this block. Accounting, the recorded proxy denials and both scientific failures remain available. The independent audit matched the exported ranked file opens, proxy connections and login acquisition processes to the raw records with no discrepancies. [Audit](../../temp/noaa-paper-b02-audit-002.json) · [Operation table and coverage](../../temp/noaa-paper-b02-rebuilt-001/workflows/noaa/table/manifest.json)

| Slot | Model proposals | Backend attempts | Site dispatches | Accepted jobs | Harness hash reads |
|---|---:|---:|---:|---:|---:|
| RM205/A | 13 | 13 | 12 | 1 | 2 |
| RM206/B | 6 | 6 | 5 | 1 | 2 |
| RM207/D | 9 | 9 | 8 | 1 | 0 |
| RM208/C | 22 | 22 | 21 | 2 | 8 |

The harness issued one accounting query and performed one independent check per accepted job. Tool and harness counts remain separate from network measurements. Before dispatch, the smallest local volume had 3.85 GB free and NFS had 385.30 GB free. After closure, all five observers were idle, the smallest local volume had 3.83 GB free, and NFS had 385.04 GB free. [Preflight](../../temp/noaa-paper-b02-storage-check-002.log) · [Final storage check](../../temp/noaa-paper-b02-final-storage-001.log)

## Retained C archive and offline reader correction

Three worker processes were interrupted after publishing their canonical JSON receipts and before unlinking the temporary names. The ordinary tar recorded those extra names as hard links. The first offline read refused the archive. The corrected study reader recognizes only a temporary link to an earlier canonical NOAA worker receipt within the same call's work directory. It uses the canonical member once and rejects other link types or targets. The pinned historical qualification reader retains its original digest. The measured decoder is identified by the `attributed_journal.py` digest `4c43af03b91c3f205ad406ff538adc7d9779ff48c69efc422e584f5f040646e3`.

The correction replayed RM208's original archive with SHA-256 `5725b5f443bd1f2dc63f5bb507f4f25e932c2878f9740b3ff30095a69062437d`. It recovered both accepted jobs and collected their existing site receipts through the White Lion Ansible wrapper. There were no replacement trials. The focused suite passed 27 tests, including the historical pinned reader. [Original refusal](../../temp/ambit-worker-profiles-noaa-rm208/job-list.log) · [Archive](../../temp/ambit-worker-profiles-noaa-rm208/agent-records.tar.gz) · [Focused tests](../../temp/noaa-paper-b02-archive-reader-tests-002.log)

## Rebuild from sealed records

Run from the repository root with a fresh output path. This is an offline replay.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_campaign_local_v01.yml -i 'localhost,' \
  -e study_action=rebuild -e study_evidence_root=temp \
  -e study_manifest=temp/noaa-paper-block02-after-rm208-001.json \
  -e study_manifest_sha256=2ae87265def6ef6025d210c03914844e581ccef84794848b793fcd9fcc9f7e26 \
  -e study_destination=temp/noaa-paper-b02-rebuilt-fresh
```

The final NOAA rebuild resolved all 1,042 distinct evidence references across 660 figure cells. Unstarted assignments remain visible. The next untouched NOAA slot is `ambit-worker-profiles-noaa-rm209/agent` under D in block 03. [Sealed manifest](../../temp/noaa-paper-block02-after-rm208-001.json) · [Figure data](../../temp/noaa-paper-b02-rebuilt-001/workflows/noaa/figure-data.json) · [Reference audit](../../temp/noaa-paper-b02-rebuilt-001/workflows/noaa/evidence-audit.json)
