# Causal parentage and Q2

The analysis assigns each observed node at most one causal parent. It records the source evidence for a resolved parent, and retains missing and conflicting candidates. Processes observed at capture start can be roots with unknown ancestry.

| Node | Causal creator |
|---|---|
| Process lifetime | The process lifetime that forked it. An exec changes the image of the existing lifetime. |
| Slurm job | The submitting process lifetime, identified by the unique E1-bound `sbatch` exec that printed that job ID. |
| Explicit Slurm workload step | The process lifetime whose `srun` launch is bound to the exact job and step. If an `srun` launch cannot be established, the parent stays unresolved. |

Store job, step, rank and cgroup membership as attributes. Rank or step membership alone cannot establish a creator. Controller calls can be linked through the existing Hermes receipt and verified process lineage. Dependencies, allocation reuse, and references to existing jobs are separately typed relationships. A later `srun --jobid` can create another step without changing the existing job's parent. Scheduler-managed batch or extern steps can be recorded with membership and unresolved launcher. [Process identity](../../../../src/ambit/pilot_task_process_projection.py#L589) · [E1 binding](../../../../src/ambit/isc_e1_native.py#L89) · [Retained scheduler topology](../../../../src/ambit/pilot_job_graph_input.py#L419)

Q2 applies after the frozen eligibility and object matching. Evaluate the order on the evidence available to each view.

- **Controller producer.** Join the producer open's successful return to the exact E1-bound `sbatch` exec by strict ordering on the submitter's host and boot. The matched consumer operation must belong to the job allocated by that exec.
- **Worker producer.** First attribute the producing open to a specific producer job. Use authoritative scheduler state or dependency history to establish that job's completion before the E1-bound consumer submission. With scheduler time bounds, compare the latest possible completion against the earliest possible submission. A dependency such as `afterok` can hold a submitted job pending. Clearing it or observing a completed parent afterwards proves neither precedence to submission nor an exact completion time at submission. Uncertain or overlapping scheduler bounds leave Q2 unknown.

Missing joins or order witnesses yield unknown on an eligible unit. Keep the conventional view masks, and retain declarations as evidence of intent. Cross-host raw clocks never supply Q2 order. [Frozen eligibility](../../../../docs/ambit/isc_view_questions_v3.json#L88) · [Replay implementation](../../../../src/ambit/isc_q2_order.py)
