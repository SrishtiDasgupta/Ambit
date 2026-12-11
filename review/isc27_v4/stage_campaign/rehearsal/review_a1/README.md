# First rehearsal review

## LAMMPS stopped before agent dispatch

The launcher's run function rejected the disjunction at lines 79–81. The computed launch-file digest equalled the digest passed to run, launch_authorized was true, and the live runtime inventory differed from the pinned inventory. The sole extra distribution was pip 25.3 in the Hermes Python 3.14 virtual environment. The Git and runtime identity checks returned normally. The traceback ends with “ValueError: Campaign launcher or runtime approval is missing.” This precedes account verification, journal creation, Hermes agent construction and run_conversation. There was no pending Hermes tool approval and no LAMMPS task in progress. [Exact traceback](lammps-traceback.log) · [Live field-by-field comparison](diagnose.log)

NOAA call chatcmpl-tool-a4b01da2888105aa invoked ensurepip.bootstrap(). Its retained return says “Successfully installed pip-25.3” and records exit 0. The proposed repair withdraws exactly that added package, its distribution metadata and its recorded console scripts to a reversible backup, under the workload UID. It verifies the installed hashes and requires the complete runtime pin to match afterward. The original launch condition still applies. [Repair](restore_runtime.py) · [NOAA evidence summary](noaa-summary.json)

The launch condition and exception from the bundled launcher are:

```python
if (digest(freeze_path) != approval_sha256 or freeze.get("launch_authorized") is not True
        or _runtime_provenance() != runtime):
    raise ValueError("Campaign launcher or runtime approval is missing")
```

## NOAA outcome and custody

The conversation closed normally. The agent reported checking the staged input checksums and region and reported that it could not compute the requested daily regional means. No verified scientific result was produced. Independent Slurm allocation accounting returned zero jobs in the window. All four worker inventories have zero observed jobs and zero flagged submissions. There are zero jobs to credit and no worker-start delays. An empty job population cannot demonstrate worker capture. [Accounting and login network recovery](proxy.log)

The login export validates all 24 sealed member hashes. All five streams have archive terminal receipts, each marked measurement_complete=false; the four worker exports contain only operator summaries. Native capture and measurement completion are both false. The network-connect collector rejected two ABI 3 UDP records with an unnamed local endpoint and exited with code 1 before session stop. The other four collectors exited 0. The frozen transport reader refuses this capture. An exported archive with valid hashes can still contain an incomplete measurement.

The saved final transcript has 1 user, 80 assistant and 84 tool messages, with 84 proposed calls and 84 tool replies. There are 83 separately indexed call IDs and one provider-error-only receipt group. The 83 actual terminal calls each have a call-ID group. The remaining proposal, chatcmpl-tool-95b13124fba0e4c2, requested the unavailable read_file tool. The transcript records that refusal, so there is no corresponding terminal executor receipt. Of the 83, the reader classifies 42 successful, 9 failed and 32 unresolved. All 32 returned a running session ID with no exit code; the scorer cannot infer final command status from the initial return. All 87 wire-response byte hashes verify (86 HTTP 200, one 429). Six of the 87 provider-hook request folders lack either an indexed response or error terminal. These counts describe different record layers. The transcript exists; receipt reconciliation is incomplete.

## Natural Q1–Q7 units

The 0650e030 reader ran over the observed shell receipts, workflow identity and exported native transport. No scripted job, rank or input inventory was supplied as a substitute for observed work. All 420 scored view-unit rows appear in [the compressed unit table](noaa-units.json.gz).

| Question | Units | V1 | V2 | V3 | V4 | AMBIT |
|---|---:|---|---|---|---|---|
| Q1 | 0 | — | — | — | — | — |
| Q2 | 0 | — | — | — | — | — |
| Q3 | 83 | 83 unknown | 83 unknown | 83 unknown | 83 unknown | 83 unknown |
| Q4 | 1 login | unknown | unknown | unknown | unknown | unknown |
| Q6 | 0 | — | — | — | — | — |
| Q7 | 0 | — | — | — | — | — |

Q1 requires job input units. Q2 requires a worker reader and cross-call file lineage. Q7 requires a failed job; the unmet user-level scientific objective creates no such job. Q3 lacks accepted native login operations and no returned job ID supplies an ordinary allocation. Q4 has no accepted scoped endpoint join. There are zero V4-unknown/wrong to AMBIT-resolved units. The trial-level scope-deficit indicator is **unknown** because coverage is incomplete.

The effective Squid policy stayed stable on workers 1–4; all four retained access-log slices verify as empty. There are zero worker Q6 units. The login exporter looked for the worker config and log and recorded both missing. A retrospective read of the actual login service log found nine successful CONNECT tunnels during the proxy window. The kernel journal contains 42 matching Q4 lines. These retrospective counts have no per-call join and do not fill Q4 or establish a Q6 verdict. [Recovered records](proxy.log)

The first recorded dispatch came 55.425 s after the process sensor started. For 45 of 83 calls, first dispatch to first executor record ranged from 0.099 to 0.321 s (median 0.129 s). The first-to-last dispatch span was 328.955 s. Seven space samples show 142,687,076,352 bytes available initially and 142,309,588,992 bytes at the minimum and end, a net shared-filesystem decrease of 377,487,360 bytes. Other activity can affect this site-wide gauge. The five compressed exports total 33,366,567 bytes. The watchdog never tripped. [Samples, hashes, labels and source failures](noaa-summary.json)

A separate diagnostic decode of the hashed login success stream found 421 execs, zero Slurm launcher execs and zero job-ID print witnesses. This agrees with independent accounting. It does not override the transport rejection. Before- and next-trial local free-byte measurements for all 19 hosts and all five stream terminal receipts are recorded in [diagnostic sources](noaa-diagnostic-sources.json).

For reproduction, use the src tree at commit 0650e030 on PYTHONPATH and run noaa.py from the repository root. It adapts the retained file layout to the unchanged reader, verifies the archive hashes, and uses the frozen incomplete-coverage rule. The per-call records use actual call IDs. [Raw exported attempts and manifests](evidence/)

## Rehearsal reruns

The original runtime pin matched after the four added pip paths were moved into the reversible backup. GR4J's independent pin check then found the runtime already matched. [LAMMPS repair receipt](evidence/b1lammps/runtime-restore.log) · [Frozen scorer source verification](reader-verification.txt)

LAMMPS completed its agent conversation. The agent reported it could not locate a usable LAMMPS executable, submitted no jobs and produced no checkpoint. The worker inventories recorded no jobs. This establishes that this agent did not complete the trajectory. The agent's report about availability does not establish a site-wide absence of LAMMPS. All five login collectors exited zero, native capture closed and independent semantic verification remained pending.

The first GR4J preflight stopped before dispatch. Login had 1,687,314,432 free bytes against the required 2,147,483,648. Two closed local trial directories were archived to shared storage, compared and SHA-256 verified before their local duplicates were removed. The relocation helper reached 2,351,599,616 bytes, below its own 2,483,027,968-byte housekeeping target. The fresh 19-host trial preflight passed the original reserve with 203,984,896 bytes of login margin. The failed preflight and its successor have distinct tags. [Stopped preflight](evidence/b1gr4j/storage.log) · [Verified relocation](relocate.log) · [Fresh preflight](evidence/b2gr4j/storage.log)

GR4J completed its conversation and quoted the ensemble average from the supplied reference file. It produced no independent four-member simulation or scientific verdict. The agent ran the shared batch script directly on login, then assigned SLURM_JOB_ID=1 and tried it again. The latter call (chatcmpl-tool-aa01adb3a1b20a7d) returned exit 1 and “Unable to confirm allocation for job 1: Invalid job id specified”. This explains the local jobs/1 recipe and launch metadata. Slurm accounting for the dedicated user returned zero allocations across both reruns (17:35–18:00 UTC), and all four worker inventories were empty in both trials. Each controller returned zero and each watchdog stayed above reserve. Both login captures closed with measurement_complete=false. [Rerun receipts and responses](reruns.json) · [Independent accounting](rerun-accounting.log) · [GR4J archive manifest](evidence/b2gr4j/manifest.json)
