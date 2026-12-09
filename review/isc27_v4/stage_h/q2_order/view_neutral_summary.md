# View-neutral Q2 replay

The producer open must return before the consumer submission on the same host and boot. A witnessed identifier links the submission to the job with the matching consumer operation. The proof is evaluated within each view.

## Five S1 slots

| View | Workflow order | E1-only | View-neutral |
|---|---|---|---|
| V1 | 5 correct, declared | 5 unknown | 5 unknown |
| V2 | 5 unknown | 5 unknown | 5 unknown |
| V3 | 5 unknown | 5 unknown | 5 unknown |
| V4 | 5 correct | 5 unknown | 5 correct |
| AMBIT | 5 correct | 5 correct | 5 correct |

V4 independently resolves jobs 15547–15551 using the job ID in the fixed tool-result text (J1) and exactly one observed `sbatch` exec within the corresponding call window and executor lineage (J2). The retained child fork identifies the executor as its parent. Dispatch and return records identify the executor lifetime even though its own fork was outside the capture. For each of the 30 prepared-day units, the V4 path translation matches one successful writable login open. The replay uses the login trace's open-return timestamp and write mode for that operation. All 30 opens returned before the corresponding exec. V4 uses its existing per-rank consumer opens and path joins. It receives no E1 stdout binding or worker object-identity join. V1's declarations contain no checkable producer-open order.

## E2b

| View | Workflow order | E1-only | View-neutral |
|---|---|---|---|
| V1 | Not scored | Not scored | 191 unknown |
| V2 | Not scored | Not scored | 191 unknown |
| V3 | Not scored | Not scored | 191 unknown |
| V4 | Not scored | Not scored | 191 unknown |
| AMBIT | 20 evidenced, 171 unknown | 20 evidenced, 171 unknown | 20 evidenced, 171 unknown |

E2b retained fixed-controller measurement receipts with no agent call-result and executor-window pair for J1/J2. The conventional entries record that the necessary chain is unavailable. The 20 evidenced NOAA DEFAULT arms retain both prepared objects each. The failed slot for job 15709 has no Q2 result in any version. The separate pilot and diagnostic records show the same pattern, with one evidenced AMBIT pilot and no changed AMBIT results. No scored S1 or E2b unit exercises the worker-producer branch.

[Per-slot S1 comparison](comparison_s1.json) · [Per-arm E2b comparison](comparison_e2b.json) · [Replay receipt](view_neutral_receipt.json) · [Earlier replay](summary.md) · [Campaign analysis plan](../agent_campaign_v4.md)

Run the comparison from the repository root with `python3.11 -m src.ambit.isc_q2_view_neutral --out review/isc27_v4/stage_h/q2_order` and the retained S1 transports available.
