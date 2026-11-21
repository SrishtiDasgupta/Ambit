# BBD compatibility assessment — 2026-11-19

Status: protocol and selection rules fixed before generation calls. This is a
service/interface compatibility assessment, not a scientific workflow result or a
comparison of model intelligence. The user explicitly requests this assessment
before further workflow attempts. The separate agent-only launcher remains the
execution path; deterministic campaigns are not restarted.

## Questions and admission criteria

1. Does a named deployment accept the actual AMBIT chat request and return the
   expected, recorded model identity and valid usage metadata?
2. Does its answer satisfy the existing eight-field action protocol and typed
   decoder, on both the first request and a retained later-turn request?
3. Is its chosen tool available in the retained workflow stage? This is a limited
   static check, not dispatch or proof that every argument would be authorised.
4. Does the provider's native function-call format return a decodable action?
   Native-call success is recorded separately: the current transport does not
   support interpreting these calls, so it is not current-harness compatibility.
5. For shortlisted current-protocol candidates, do first/later requests repeat
   successfully, and can the model encode a simple proposed shell command?
6. What elapsed response times, truncation, HTTP failures, identity differences
   and context/output limits are actually observed?

Catalogue:76 identifiers fetched2026-11-19, SHA256
`ac338d3a93d03a4d10b073aa4ebf292f3378d25cfe9a6f5896eefef6dac7d814`.
An eligibility table selects18 distinct advertised text/chat deployments with
sufficient catalogue context for the supplied requests. Quantisation variants are
separate deployments. Duplicate names and unsuitable embedding, reranking,
image/audio/video, specialist and small-context services are excluded explicitly.
Aliases grouping different roots are not used as fixed-deployment candidates.
Catalogue roots and returned names remain provider assertions, not weight proofs.

## Fixed cases and stopping policy

Every available candidate receives the same actual initial request, the same
retained later-turn request and an initial native-function-call variant. Text
requests change only the requested model. Native format adds the same full action
schema, one forced selector function and no parallel tool calls; it does not choose
an HPC action or prescribe a task route. The existing task/system messages stay
unchanged. No action is dispatched.

The initial request is the exact first request of `wfdiag-20261119-fast-001`:
SHA256`addaf2405c761092477bae6c903fcfc346eae3cd3fa3f9828247ec8025c89e9d`.
The longer request is the retained actual AMBIT late-turn request used by the
Nov18 latency diagnostic. Both retain max_tokens8192,temperature0,top_p1.
Their private byte pins and the typed-decoder runtime pin are recorded in the
assessment configuration. They contain real task context; they are not public
artifacts and raw reasoning is not printed.

At most two API calls run concurrently. Each has an absolute180s deadline; no
identical-request retries or provider/model fallbacks occur. A30-minute overall
start/deadline limit bounds the assessment. Unsigned remaining work is reported
not-attempted, not failed. HTTP401/403 stops new calls. HTTP429, other HTTP errors
or request timeout disable subsequent cases for that deployment in this window;
Retry-After is recorded and no alternate spelling is used to bypass throttling.
A timeout leaves remote completion unknown. Catalogue entries unavailable during
this window are not classified as incapable models.

The best three candidates with at least one current-protocol pass receive one
additional initial request, one additional later request and one independent,
non-executing command-encoding check. Ranking is fixed: number of current-protocol
passes, then typed-action passes, then mean observed text-response time, then ID.
No scientific outcome, excess or agent disadvantage enters selection. Maximum
completed calls:18*3+3*3=63; errors/deadline may reduce coverage. No automatic
workflow launch or production routing change follows this assessment.

## Interpretation

Report each attempted/omitted cell and retained error. Do not count native-tool
success as JSON-text success, HTTP200 as a valid action, typed validity as scientific
correctness, or a few fast responses as a production reliability/tail estimate.
Use observed durations to state whether responses fit60/120/180s; do not claim the
unobserved tail. Catalogue context limits and provider-reported token usage support
these inputs; maximum future conversation size/output limit remains unproved when
not advertised. An enlarged reasoning budget or streaming needs separate evidence
if truncation or long waits are actually seen.

All outputs use private local disk on White Lion, with protected Mac copies.
No Slurm jobs, sensors, cloud instances, model installations or NFS archives start.
Any necessary adapter or generic format-feedback correction follows the observed
compatibility result and must be separately tested and versioned before a workflow.

## Targeted native-format confirmation

After the main56-call assessment completed and its raw byte pins were independently
checked, GPT-OSS was the only deployment returning the requested native selector
call in that block. Before recommending a provider-format adapter, two additional
API-only checks were specified: the exact retained later request with the same
native wrapper, and the same non-executing command-encoding request with that
wrapper. They share one180s deadline, use no retries and preserve the original
messages/sampling. These are separately identified follow-up cases, not additional
scientific trials or silently pooled repetitions of the initial screen. No
production protocol change follows automatically.

## Validated results

The main block completed56 calls in 21.9minutes:50 HTTP200 responses and6 request timeouts. The latter leave remote completion unknown. Four returned replies reached the output limit. There were no observed HTTP429 responses. The independent raw/request audit found0integrity violations.18distinct deployments were screened; native cases for6deployments were omitted under the declared stopping policy, not recorded as failures. The assessment started no workflows or sensors.

| Deployment | Initial text | Longer text | Requested native envelope |
|---|---|---|---|
| GPT-OSS-120B | Typed; tool unavailable at stage (4.2s) | Typed action (3.3s) | One native call |
| Qwen Flash NVFP4 | action field set (26.6s) | Output truncated (108.6s) | Ordinary content; no native call |
| Qwen27B FP8 | Typed action (11.4s) | Timeout180s | Not attempted |
| Qwen27B | Typed action (8.3s) | Timeout180s | Not attempted |
| Qwen Flash AWQ | Timeout180s | Not attempted | Not attempted |
| Swift Qwen | Typed action (10.0s) | missing content (63.6s) | Ordinary content; no native call |
| Hydrogen | action field set (29.4s) | Timeout180s | Not attempted |
| Mistral Large | non json action (16.2s) | Timeout180s | Not attempted |
| DeepSeek Flash | Typed action (5.6s) | Timeout180s | Not attempted |
| GLM Flash | Typed action (5.2s) | Output truncated (115.1s) | Ordinary content; no native call |
| MiMo Flash | Typed action (2.4s) | Output truncated (47.1s) | Ordinary content; no native call |
| MiMo Pro | Typed; tool unavailable at stage (2.5s) | Typed action (172.5s) | Ordinary content; no native call |
| Kimi | Typed action (24.8s) | Typed action (96.1s) | Ordinary content; no native call |
| Muse Spark | non json action (8.8s) | non json action (83.4s) | Ordinary content; no native call |
| Kolibri | Typed action (9.4s) | Typed action (7.7s) | Ordinary content; no native call |
| Apertus | Typed; tool unavailable at stage (5.3s) | Typed action (8.9s) | Ordinary content; no native call |
| HyperArete | Typed action (20.4s) | Output truncated (178.1s) | Ordinary content; no native call |
| HyperQwen | Typed action (10.4s) | Typed action (76.0s) | Ordinary content; no native call |

Typed-action validity, stage validity and model-name binding are separate columns in the private audit. A stage-denied proposal can be handled by the existing harness and is not a wire-format failure. A returned alias differing from the requested descriptive name does not prove wrong weights; some aliases span multiple catalogue roots, so none may be accepted indiscriminately.

Kolibri passed all4 initial/later text samples, but the separate command check proposed prepare_run. It therefore does not demonstrate command-encoding compliance. Apertus proposed execute_command with stdin_base64:null and omitted the requested text; that command failed the typed decoder. HyperQwen passed both text contexts and proposed a typed command in the later case; its observed alias resolution is not yet admitted and it has no repeat confirmation. GPT-OSS text-first replies varied, including an empty reply, while its later text requests and command proposal were usable. The command wrote the requested marker to a file; no command was executed, so exact stdout/task correctness is not established.

### Structured GPT follow-up: useful actions, two envelope forms

Two additional calls bring the total to58. With the same native selector definition supplied, the retained first request produced a native function call in2.21s; the longer request returned an ordinary JSON action in3.61s; the command-format request returned an ordinary JSON execute_command in2.18s. A separate retained-byte verification through the pinned AMBIT typed decoder confirms all3 action objects and their stage availability. The latter2 do not satisfy the forced native-envelope contract even though their JSON action content is valid. Do not count them as native-function passes.

The current adapter cannot consume the first native reply. A narrowly versioned provider adapter that accepts exactly one expected native selector call OR one exact typed JSON action, preserving all raw bytes and rejecting prose/ambiguity, is the supported GPT path. It must be tested before release; these samples are not proof of future reliability or scientific task completion. An exact HyperQwen alias binding plus repeat confirmation is the smaller existing-interface alternative, with observed longer-context latency76s. Neither change is yet made by this assessment.

### Recommended immediate path

Stop broad model testing. Prefer GPT-OSS with explicit structured request metadata and a strict native-or-JSON action decoder, then validate that exact adapter using these retained cases and run the agent-only workflow. This recommendation values the demonstrated command object, short/long action formats and2–4s follow-up times; it is not based on scientific success or excess. Keep180s as the initial request-timeout setting, not a proven reliability bound. The assessment uses an absolute deadline; the existing production HTTPS helper uses a socket timeout plus an outer controller bound, so its setting is not proof of the same180s wall-clock ceiling. Deadline enforcement and progress visibility must be checked when admitting the adapter. Do not increase all timeouts: it cannot repair prose, null content or an exhausted reasoning/output allowance. No30-attempt retry policy was exercised here. Production retries must remain finite, expose their progress and respect provider Retry-After when available.

Keep max_tokens8192,temperature0,top_p1 for the tested profile until evidence justifies another setting. Model-specific maximum output limits and worst-case conversation size are not measured. Do not add streaming, a new model host or task-specific prompt coaching merely on speculation. If the narrow GPT adapter cannot be completed promptly, freeze/test the exact HyperQwen mapping and confirmations instead; do not silently switch models in a workflow.

These are service/interface results, not general model intelligence, HPC coding or scientific-outcome results. No scientific comparison or automatic model switch follows from the assessment. Raw request/response hashes, catalogue, case omissions and the independently checked matrix are retained privately in temp/bbd-compatibility-20261119-001-*; no NFS recording archive was used.
