# Enrolled five-host qualification, 12 December 2026

**Capture, transfer, closure and independent reader comparison passed. The production reader credited zero of four job submissions or allocations.** This fixed control used no scheduled assignment or model request. The controller invoked the pinned Hermes terminal five times and closed with exit 0. The operator journal has five dispatch/return pairs. Both reader runs reported five successful calls, operator boundary mode and zero source failures. [Controller and native evidence](evidence.json) · [Reader](reader.json) · [Independent replay](normalize.json)

| Job and control | Worker and gate delay | Slurm | Frozen ownership decision |
|---|---|---|---|
| 16842, direct srun | node1, 19.943 s | COMPLETED 0:0 | Authenticated step 0. Slurm's stored environment is NONE for the direct allocation, so both call edges remain unknown. |
| 16843, salloc with nested srun | node2, 20.732 s | COMPLETED 0:0 | Allocation has two candidate launchers. Step 0 has an authenticated sender, but its stored environment is NONE. |
| 16844, ordinary sbatch | node3, 20.449 s | COMPLETED 0:0 | Login sbatch printed 16844. Stored environment passed. One unclassified script open withheld E1. |
| 16845, sbatch inside 16844 | node4, 20.226 s | COMPLETED 0:0 | Worker sbatch printed 16845. One unclassified script open and an unverified environment withheld E1. |

Every gate returned ready for UID 39200065 within the 120 s watchdog, with gap=false. The direct and salloc clients each printed “Prolog hung” while waiting. All four jobs ran and the 19-host restoration passed. All five receiver units closed under their original invocation and socket identity. This run exercised an in-job sbatch; its direct and salloc step launchers were on login. [Gates](evidence.json) · [Slurm window](window.json) · [Receiver closure](receiver-end.log) · [Restoration](restore.log)

Login and node4 each received seven NOAA DNS answers, downloaded 1,517,410 bytes with HTTP 200, and verified the expected SHA-256. Each had a native UDP connect to port 53 and a Squid CONNECT 200 to www.ncei.noaa.gov. Worker ping was filtered (exit 1). All five proxy windows matched their recorded hashes and had stable policy. All 25 streams reached EOF, with matching storage receipts, zero backlog and zero collector errors. The capture terminals labelled semantic verification pending; the independent frozen transport reader returned clean for all 25 host/channel combinations. [Transfer and capture records](evidence.json) · [Independent source health](source-health.json)

## Exact E1 failures

Both paths below are under `/nfshome/user_srishti/isc-campaign-shell-f23e2e1797110555/`. Each was the *only* unclassified open in its sbatch image. The catalog returned unsupported-filesystem because these scripts lived on NFS4 outside the fixture project.

| Job | File | Submit host and boot | Open ordinal | Device and inode |
|---|---|---|---:|---|
| 16844 | qualification-parent.sbatch | white-lion-login, acad24cb-4270-41f7-ba06-7cb80f595f26 | 9873 | 0:50, 6713557 |
| 16845 | qualification-child.sbatch | white-lion-node3, 70409850-3667-4604-8454-d51ad8b6a14a | 350 | 0:50, 6713556 |

An independent descriptor check on each submit host corroborated both identities, pre-exec ctimes, non-ELF format and script content against the immutable login export. These checks are supplemental. The frozen production catalog and its two adverse outcomes are preserved. For a prospective test, submit a script from the declared fixture project, where the collector can classify the exact object. [Open records and catalog decisions](explanations.json) · [Supplemental verification on both submit hosts](custody.log)

The stored environment for 16845 has the correct job header and final newline. Lines 121 and 123 contain exported Bash function keys BASH_FUNC_ml%% and BASH_FUNC_module%%. Both fail the identifier grammar. Lines 122 and 124 are function continuation lines without an equals sign. The frozen parser cannot establish environment completeness. A clean bounded submission environment is sufficient for a prospective control. No environment values are published. [Private-input diagnostics and hashes](explanations.json)

## Release and custody

Capture used ee1d8e9f. Closure used the installed 33d1ef8f package. Comparing every src/ambit file in the release archives found one addition, isc_launcher_evidence.py. The independent replay matched the deployment reader's bindings, scores, boundary mode and synchronized-clock Q2 object. An initial comparison saw a difference between in-memory Python tuples and their JSON lists; comparison of the serialized results matched. [Release hashes](../source-pins.json) · [Initial comparison](normalize-first.json) · [Final comparison](normalize.json)

The sealed job environments and raw archives remain under root custody. Each original raw transport matched its local export and root-only sealed copy by SHA-256. Checks as UID 39200065 confirmed denial on login and nodes 1–4 for the raw scratch, shared harness, staged scripts and fixture after relocation. The shared harness and public fixture are preserved under /nfshome/ambit-e2e-closed/isc-campaign-shell-f23e2e1797110555. Each host's scratch is under /var/tmp/ambit-e2e-closed/isc-campaign-shell-f23e2e1797110555. Two reproducible incoming setup directories on login were later relocated with verified contents and metadata. The raw transports stayed in place. [Custody and staged script hashes](custody.log) · [Five transport hashes](archive-pins.json) · [Setup relocation](../f23e2e1797111268/space.log)

A separate replay on a private copy added only the two corroborated script object records to the catalog. The frozen production normalizer then uniquely bound 16844 to the batch call. The open guard for 16845 also cleared, and its malformed stored environment continued to veto E1. The original manifest, catalogs and verdicts retain their original bytes. [Supplemental replay](supplemental-replay.json) · [Descriptor proofs](supplemental-file-proofs.json)
