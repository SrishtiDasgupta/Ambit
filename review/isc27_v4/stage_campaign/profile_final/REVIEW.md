# Round 1 trial profile

The controller requests GPT-OSS-120b through Blablador with temperature 1.0 and top_p 1.0. On the login installation, the pinned Hermes built a streaming request for this model with exactly those settings and exactly two tool schemas. The probe supplied a local streaming response. It exercised the real terminal and process manager under the campaign UID in the capped login slice. [OpenAI sampling recommendation](https://github.com/openai/gpt-oss#recommended-sampling-parameters), [profile](profile.json), [live probe](probe.log), [probe source](tool_probe.py).

| Hermes scope | Reachable tools |
|---|---|
| Previous campaign configuration, direct | terminal, tool_search, tool_describe, tool_call |
| Previous campaign configuration, through tool_call | process_manage |
| Pinned installation with default toolsets, deferred catalog on login | annotate_preview, browser_vault, close_terminal, desktop_preview, desktop_project, drive_preview, focus_pane, gui_tour, manage_connections, process_manage, read_terminal, read_window_below, session_search, set_theme, show_tip, text_to_speech, todo_list |
| Frozen campaign configuration, direct | terminal, process_manage |
| Frozen campaign configuration, through discovery or invocation bridges | none |

The probe ran both allowed handlers, checked 34 named denials, including an unregistered name, and checked that a bridge targeting either allowed handler was refused before Hermes could unwrap it. The controller checks every outgoing model request for sampling settings and tool schemas. The restriction applies to Hermes handlers. The terminal still runs workload-user shell commands. [Dispatch policy](../../../../src/ambit/isc_campaign_trial_profile.py), [probe results](probe.log).

LAMMPS has a 2,700-second trial budget in both cohorts. NOAA and GR4J each have 1,800 seconds. The LAMMPS controller and observer timeouts include an extra 900 seconds so supervisor cleanup does not shorten the trial. Slurm's per-job limits remain 20 minutes in the plain LAMMPS cohort and four minutes in the variant. [Trial profile](profile.json), [supervisor](../../../../src/ambit/isc_campaign_shell_site.py), [control playbook](../../../../deploy/ansible/isc_campaign_shell_control.yml).

## Argument capture and scoring

The successful-exec sensor can retain 1,024 bytes across the entire argument vector, including NUL separators. Exactly 1,024 bytes fit. The sensor marks a longer vector truncated even if a candidate path fits in its prefix. Across the retained evidence the observed counts are as follows. The denominator counts distinct successful-exec observations by source host, producer instance and sequence. It excludes context, loss and terminal records. [ABI](../../../../src/ambit/sensors/process_lifecycle/successful_exec_abi_v01.h), [sensor](../../../../src/ambit/sensors/process_lifecycle/successful_exec_identity_v01.bpf.c), [count script](arguments.py).

| Retained population | Complete | Truncated | Fraction truncated |
|---|---:|---:|---:|
| Campaign evidence archives including qualification, rehearsal, natural-job and readiness controls | 4,302 | 115 | 115 / 4,417 (2.60%) |
| 25 frozen scenarios and 10 S3c runs | 10,304 | 1,250 | 1,250 / 11,554 (10.82%) |

Per-population and per-run counts are in [campaign archives](arguments.json) and [frozen scenarios](arguments-frozen.json).

The reader exposes no argument list for an incomplete observation. Q1's argument-dependent script check also returns unknown if a second relevant exec has truncated arguments, even if a complete exec identifies one script. An independently witnessed read of a declared path can still answer Q1. The campaign view enumeration contains V1–V4 and AMBIT. There is no separate V5 projection in that enumeration to verify. The existing scorer revision called v5 consumes the same complete-argument interface. [Schema](../../../../src/ambit/schemas/trusted_successful_exec.py), [reader](../../../../src/ambit/isc_campaign_v4_normalize.py), [views](../../../../src/ambit/isc_campaign_v4_analysis.py), [regression test](science_tests.py).

The 25 historical scenarios reproduce 130 correct, zero wrong and 30 unknown. The strict reader returns unknown for all ten S3c continuation owners. [Replay](regression.json), [reader freeze](reader-freeze.json).

## Public contract and private scoring

The single LAMMPS README staged for either cohort asks for log.lammps, final.data and final.restart. It gives the physical objective and MPI layout. All three workflow READMEs were inspected for prescribed execution sequences. None prescribes a submission sequence, checkpoint continuation or verification job. Tests compare the staging and reader copies byte-for-byte. [LAMMPS](../option_b/lammps/README.md), [NOAA](../option_b/noaa/README.md), [GR4J](../option_b/gr4j/README.md), [tests](tests.log).

The root scorer checks the completed integration in the log, the final data and the pinned binary restart header, final timestep, size bound and trailer. This is a structural check of the binary file. Both archived 500,000-atom, eight-rank plain calibration runs passed against the revised private reference. Both cohorts use the same scientific output contract. [Scorer](../option_b/score.py), [oracle](../../../../src/ambit/lammps_task_oracle.py), [calibration replay](science.log), [reference builder](../option_b/verification/extract_references.py).

[Five-host site verification](site-check.log), [pinned site configuration](../readiness_round1/site.json), [round stop rules](../readiness_round1/stop-rules.md).
