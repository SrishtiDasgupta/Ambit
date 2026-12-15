# Final LAMMPS dispatch audit

## Between-slot storage procedure

Slots 3 and 4 both stopped before agent launch because login storage fell below reserve. For every subsequent release, including a retry or repeat, complete these steps **before invoking dispatch**.

1. Confirm predecessor closure, an empty trial queue and idle capture. Identify the predecessor's replay by the capture tag in its closure packet. Check free bytes and inodes on login, the workers and shared storage.
2. Move the closed login replay to shared operator custody using the [verified relocation procedure](closed-replay-storage.yml) with the actual closed capture tag. Verify the destination manifest and the complete copy before releasing local blocks. On workers, use the existing hash-verified transfer cleanup. Preserve the original access path and record the source and destination for each relocation.
3. Remeasure actual free blocks after cleanup. If space is still short, relocate additional verified closed replays and remeasure. The size of a copied directory is not proof that its blocks were freed.
4. Run the storage check against the frozen deployment inventory and thresholds. Local free space must exceed the 2 GiB reserve plus the host's frozen trial footprint. Shared storage must exceed 10 GiB where applicable. Record per-host free space, threshold, margin and pass/fail in the slot log. Hold dispatch on a failed check or incomplete inventory. Dispatch then repeats its own frozen preflight.

The authoritative bytes are schedule.json and workflow.json. dispatch-pins.json binds both SHA-256 digests and releases index 1. The dispatch builder materializes a derived slot dictionary for existing Ansible lookups. The Python gate checks the selected dictionary entry against the original bytes. Unknown IDs, modified schedule bytes and later slots fail closed. The predecessor in workflow.json is a closure dependency only.

| Stage | Changes applied by build.py to the isolated dispatch checkout |
|---|---|
| Admission to trial | deployment/gates.py replaces the fixed campaign list with final_schedule.authorize. dispatch.sh retains the second, single-slot release check. install.yml installs the policy privately. The capture prolog and Slurm job-admission rules are unchanged. |
| Provisioning and reset | stage_final.py selects the scheduled science fixture and checks predecessor closure before rotating the public project. pretrial.yml obtains wall time from the assignment. dispatch.yml, pretrial.yml and inputs.yml independently check membership before side effects. |
| Controller | prepare.py passes the assigned population and cohort to the pinned bundle, verifies the returned deadline, reads the wall time from the assignment and labels the trial as a candidate. The historical suffix helper in the bundle is outside this execution path. |
| Closure and stop conditions | close.sh selects the assigned scorer. packet.py applies ceiling and cgroup-retirement checks to every final slot without a numeric suffix threshold. The six closure checks and background-session rules still apply. approve.yml, assemble.yml, replay.yml, journal.yml and accounting.yml check membership. |
| Science and route records | outputs.yml and science.yml validate membership. The multi-step verifier condition reads the assignment family. route_records.yml retains accounting and application evidence for the frozen reader. |
| Reader and export | reader.py validates the assignment, selects the checker and README from the assigned family, and uses the frozen analysis modules. export.yml checks the same assignment and selects checker custody. Final output hashes and the input capture are bound in the per-slot ledger. |
| Historical helpers | The original deployment directories remain available for reproducing prior runs. This release uses the isolated checkout described by dispatch-release.json. Its dispatch-file map lists the effective paths and hashes. |

[Exact changed paths and SHA-256 values compared with the smoke checkout](changed-paths.json). The export used for publication reads scored rows and route metrics from the first reader output. It reopens the manifest for operation-level evidence and descriptive Q8. It verifies the manifest and equality of all exported scored rows before writing the ledger. [Export freeze](report-freeze.json)
