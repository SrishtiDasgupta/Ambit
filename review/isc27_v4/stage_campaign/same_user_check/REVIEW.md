# Same-user validation and round 1 disposition

**Hold h-v4-noaa-01.** The plain-shell configuration is installed. The frozen campaign reader has no qualified operator-owned source for Hermes tool-call boundaries. The site profile records that fact and the pretrial check holds scheduled slots before provisioning. The preserved NOAA fixture and schedule remain available. No agent trial was launched during this validation.

## Attribution root

In the Hermes path, ShellReceipts.emit writes journal/shell-*.json. It stamps dispatch and hermes-return events with CLOCK_BOOTTIME in the workload-UID controller. The controller reads the files back and groups them into shell-receipts.json. call_inventory loads that file, and call_view assigns the two event timestamps directly to dispatch_ns and returned_ns. The executor PID and spawn window also come from the grouped receipt. Native records can corroborate an execution or a submission. They do not independently establish the originating Hermes call boundaries. Copying these records to root custody at archive closure protects subsequent replay only. [Producer](../../../../src/ambit/isc_campaign_shell_receipts.py#L38), [grouping](../../../../src/ambit/isc_campaign_shell_agent.py#L182), [reader input](../../../../src/ambit/isc_campaign_v4_normalize.py#L76), [timestamp and executor assignment](../../../../src/ambit/isc_campaign_shell_index.py#L127).

An offline replay extracted only harness/shell-receipts.json from the sealed f23udpready02 login archive. With no native or operator call-boundary stream supplied, the production reader returned all four pairs of timestamps. For background-exit the pair was 2003595658372316 and 2003597145222016 ns. This demonstrates dependence on the receipt. There is no evidence in this test of historical alteration. [Replay](replay.json), [reproduction](replay.py).

The repository also contains an authenticated transport for controller stage proposals. The campaign reader's Hermes branch does not consume that transport. To qualify the root, the live adapter must send call ID, phase and executor bindings to an operator receiver that authenticates the specific controller process, records order and detects gaps. The reader must use that stream and return unknown when the required observations are missing. Matching a UID alone would admit every shell process under the same account. [Existing transport](../../../../src/ambit/controller_capture_transport.py), [frozen source inventory](../profile_final/reader-freeze.json).

## Same-user controls

* On login, kernel.yama.ptrace_scope was 1. The pretrial site verifier checks a minimum of 1. This restricts an ordinary child's ptrace attach to its parent, subject to Linux's explicit-tracer and privilege exceptions. Same-UID signal permissions are separate. [Live readback](check.log), [profile verifier](../readiness_round1/site.py), [ptrace(2)](https://man7.org/linux/man-pages/man2/ptrace.2.html), [kill(2)](https://man7.org/linux/man-pages/man2/kill.2.html).
* A disposable idle instance of pinned Hermes ran as the workload UID. Its operator supervisor sent SIGTERM and observed return code −15. The production supervisor records controller_rc. The round reporter now stops on a negative supervisor status or missing operator status evidence. This control did not exercise a complete trial closure or identify any workload sender. [Live control](termination.log), [supervisor](../../../../src/ambit/isc_scope_s1_live.py#L81), [reporter](../readiness_round1/rounds.py), [regression](stop-test.log).
* Under the workload UID, the native terminal and process manager both succeeded. The pinned Hermes rejected 34 direct names and its invocation bridge was blocked for each of the two allowed tools. The wire check used a local streaming response. [Live tools](check.log), [plain shell entry](../option_b/entry.py).
* A permission-only test found the existing Blablador key path in the workload home readable by the workload UID. The test did not read or export its contents. This is separate from the historical reference/harness inventory. [Access check](termination.log).
* The frozen process-lifecycle source observes fork, exec and exit. It provides no general signal-sender/target stream. Receipt-file open records depend on the observed process scope, operation and channel coverage. An open alone does not establish a modification. Attribution of a modifying operation to a specific call also requires a trusted call root. The evidence cannot support “every tampering attempt is recorded and attributed.” [Process hooks](../../../../src/ambit/sensors/process_lifecycle/process_lifecycle_v01.bpf.c), [documented open-identity limits](../../stage_f2/s3_resource_identity.md).

## Five-host account inventories

The fresh scans ran in the ordinary host namespace using the workload account’s real UID and groups. No standalone protected file matched the name/digest checks. Inspection inside readable packages found 14 AMBIT runtime bundles. The registered source manifests, scan hashes, CVMFS catalog roots and errors are retained per host. Full path inventories and pre-change ACLs remain under operator custody.

| Host | Readable entries | Standalone matches | Packages examined | Initially readable AMBIT packages |
|---|---:|---:|---:|---:|
| [white-lion-login](white-lion-login.json) | 471,456 | 0 | 88 | [4](white-lion-login.packages.json) |
| [white-lion-node1](white-lion-node1.json) | 445,629 | 0 | 59 | [4](white-lion-node1.packages.json) |
| [white-lion-node2](white-lion-node2.json) | 446,051 | 0 | 70 | [2](white-lion-node2.packages.json) |
| [white-lion-node3](white-lion-node3.json) | 441,542 | 0 | 21 | [2](white-lion-node3.packages.json) |
| [white-lion-node4](white-lion-node4.json) | 443,599 | 0 | 56 | [2](white-lion-node4.packages.json) |

Applied the previously qualified per-user ACL only to the 14 positive packages. A subsequent open as user_srishti returned permission denied for every one on its original host (4, 4, 2, 2, 2). The plain shell could read the preserved NOAA README and access sbatch, and the dedicated queue was empty. The frozen site profile SHA-256 is 541bc30b3a2dcc4db1752c6a8303ec9209f1099fe3665b6188cd37e31e324618. [Denial checks](permissions.log), [site verification](site-final.log), [operator profile readback and plain Bash check](hold.log), [portable tests](tests.log).
