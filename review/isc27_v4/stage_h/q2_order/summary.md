# Q2 happens-before replay

**S1 AMBIT retained 5/5 correct. S1 V1 and V4 moved from 5/5 correct to 5/5 unknown each. E2b had zero changes.** V1's declarations and V4's path and open evidence are still retained. Neither view contains the E1-bound proof the new rule requires. The frozen outputs remain the before comparison.

| Evidence cohort | Result |
|---|---|
| S1 | Five eligible slots and six prepared-day units per slot. All 30 AMBIT units had a matching login open that returned 0.171–0.586 s before the E1-bound submission on the same boot. V2 and V3 remained unknown in all five slots. |
| S2, S2b, S3, S4 | All 20 slots checked. Q2 was unscored in the frozen question matrix for these slots. |
| E2b run slots | 192 retained slots. The 20 evidenced NOAA DEFAULT arms retained both prepared objects each. The 171 existing unknowns remained unknown. Job 15709, the recorded pre-body platform failure, has no Q2 result. |
| E2b pilots and diagnostics | All seven pilot records, six pilot attempts and three diagnostic records checked separately. No Q2 result changed. |

The S1 replay reconstructed each E1 binding from the sealed success streams and retained live Slurm snapshots. It tested the native opens referenced by the accepted object matches. E2b used the retained native open projections and required each consumer host's admission binding to agree with the exact native submission record. No scored unit in these cohorts exercised a worker producer. Tests cover strict scheduler order for that branch and reject equal, missing or mismatched order witnesses.

[Scenario answers](scenarios.json) · [E2b rows](e2b.json) · [Input and output hashes](receipt.json) · [Campaign analysis plan](../agent_campaign_v4.md) · [Attribution model](attribution_model.md)

Repeat with `python3.11 -m src.ambit.isc_q2_order --out review/isc27_v4/stage_h/q2_order` from the repository root with the retained S1 transports available.
