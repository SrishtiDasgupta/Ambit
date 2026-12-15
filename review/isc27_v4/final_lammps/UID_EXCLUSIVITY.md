# Final-trial inclusion rule

Decided from slots 4–5, before slot 6 scoring, applies to all final trials.

Any non-agent activity under the agent UID during the trial window is a setup deviation. Exclude the trial from the headline, retain and report its full result in the deviations table, and append a replacement slot of the same population to the schedule. Apply this rule retrospectively and prospectively, regardless of scientific outcome. Slot 5's science outcome played no part in this decision.

## Amendment before slot 6

The exclusivity window begins at the agent's first dispatch in the operator journal and continues through trial closure. Activity emitted by pinned dispatch or closure code is protocol when its code path and freeze hash can be verified. Every other non-agent activity under the observed UID within this window is a setup deviation. The original wording over-applied to the frozen pre-launch inventory. This amendment uses no trial outcome and applies to all final trials. A gap in historical coverage must be reported.

## Final decision before slot 6 (supersedes both formulations above)

From the first operator-journal agent dispatch through closure, a setup deviation requires a Slurm action (submit, cancel, update or signal) or a new login session under the agent UID outside the agent and the pinned protocol. Use account-wide Slurm evidence and the auth journals on login and nodes 1–4. Record pre-existing processes once as baseline environment. Do not inspect their logs. The first formulation included pre-launch inventory; the second conflated persistent process presence with a new action. This amendment specifies the two observable events that matter. No trial outcome was used.

Slots 1–4 stand under this rule. Slot 5 is excluded and retained in the deviations table because of the six external control jobs and the control's login sessions. Its replacement is multi-step slot 11. The process listing already retained in the historical audit is the baseline disclosure. Attribution uncertainty, capture gaps and checker outcomes are reported separately.
