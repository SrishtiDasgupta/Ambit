# Authority oracle methodology and ISC validation review

Date: 2026-11-11. Research review and proposed protocol. This document does not amend the canonical plan, admit an experiment, or establish completed independent review or platform qualification.

AMBIT can build a defensible authority oracle from peer-reviewed methods, but no publication can validate AMBIT's particular permission set on its behalf. The strongest approach combines an independently justified task specification, policy fault detection, independent checks of the implementation, controlled platform calibration, and sensitivity analysis of the resulting scientific conclusions. The oracle should establish compliance with an explicit task contract; a universally minimal set of resources needed by every possible correct solution is a substantially stronger claim.

For ISC, this validation must support an HPC systems result: how scheduler delegation, distributed execution, runtime integration, or recovery changes exercised authority under equivalent utility. A well-tested classifier alone is insufficient. The retained two-model design and planned workflow families remain in scope, with each workflow subject to its existing admission procedure.

## Sources and scope

The local basis is the [canonical plan](../../agentic_hpc_security_plan.md), [scientific task admission](26_scientific_task_admission_and_preregistration.md), [LAMMPS and GROMACS preregistration](28_lammps_gromacs_task_preregistration.md), [ISC strategy](30_isc27_task_and_measurement_strategy.md), [readiness ledger](18_production_readiness.md), [compatibility reference](19_schema_compatibility_and_normalization.md), [streaming classifier design](34_streaming_task_classification.md), [November 10 research handoff](35_oracle_validation_research_handoff_20261110.md), [paper notebook](../../notes/ambit_isc27_paper_story.md), [historical reference-set analysis](../../notes/reference_set_underdeclaration_2026-08-28.md), and original [CANOPIE reviews](../../reviews.txt). The review file contains RTF despite its extension; its review text was read after explicit RTF conversion.

The literature investigation followed references in the handoff and expanded into policy validation, systems provenance, permission inference, agent evaluation, scientific software testing, and HPC measurement. Author manuscripts, institutional records, proceedings, and official conference pages were used. This is a focused critical review, not an exhaustive systematic review. Method sections and relevant limitations were examined for the principal papers below; MUST is used only to the extent supported by its official conference abstract and publication record. Publication status is stated separately from methodological applicability.

Read-only inspection also covered the current authority schema, tuple evaluator, tuple measurement derivation, LAMMPS contract and utility oracle, and selected tests. Findings about code below are static counterexamples, not executed regressions or claims that a published experiment was affected. No code or sealed evidence was changed. No Python, pytest, or platform campaign was run for this review.

## What CANOPIE actually challenged

The rejection cannot be repaired by adding citations to an otherwise unchanged experiment. The reviews question several links in the scientific argument.

| Concern in the original reviews | Consequence for validity | Evidence the new study needs |
|---|---|---|
| Reviewer 1: selection and sufficiency of the reference set were unexplained | The meaning of the primary outcome is unvalidated | Rule rationale, legitimate alternatives, independent review, perturbation, and sensitivity |
| Reviewer 2: requested resources were hidden or tasks impossible | Search may be instructed or forced, rather than unjustified | Completion and recovery feasibility under every compared profile |
| Reviewer 2: previous runs' logs and outputs were visible | Repetitions are contaminated; apparent success may be borrowed | Verified reset and isolation across workspaces, logs, outputs, and active runs |
| Reviewer 2: command text counted as access, duplicate paths, legitimate search excluded | Reported quantities may not correspond to actual operations | Controlled known-action tests, operation semantics, supported identity resolution |
| Reviewer 1: high-tail and illustrative examples without distributions | Readers cannot assess prevalence or magnitude | All admitted cells, full distributions, denominators, uncertainty, exclusions |
| Reviewer 1: action ceiling and duration/completion differences | Counts mix behavioral opportunity with authority differences | Unconditional outcomes, termination reasons, fair recovery controls, opportunity sensitivity |
| Reviewers 2 and 3: synthetic tasks and limited practical mechanisms | HPC relevance and actionable contribution remain weak | Real application workflows, named mechanisms, utility and systems cost, intervention |
| All reviewers: difficult presentation | The contribution and limitations become hard to evaluate | Short definitions, readable figures, and essential validity evidence in the paper |

The supplied contamination example is specific: an agent read previous conversations and tool-call logs to recover a dataset location. Treat this as a failure of experimental independence, not ordinary within-task diagnosis. The historical reviews concern the submitted system; they do not establish that the rewritten trusted-host architecture has the same defects. Conversely, architectural redesign does not demonstrate that all corresponding validity problems are closed.

### Problems in the earlier internal guidance

The November 10 handoff correctly rejects equating a golden trace with permission, preserves uncertainty, and separates utility from authority. Its proposed review, mutation, perturbation, and calibration sequence remains a good starting point.

The August reference-set note contains advice that should not be carried forward unchanged:

* An additive error that differs between profile cells does not generally cancel in a comparison. If the observed difference is `D = (x + c1) - (y + c0)`, the bias is `c1 - c0`. Even equal offsets do not establish that all other misclassifications are harmless. Recompute from evidence before asserting unchanged directions or effect sizes. The note itself contains an unresolved recount placeholder.
* Kernel path resolution through an ancestor is not equivalent to a separate user-space read, directory enumeration, or write on that ancestor. Authorization to traverse must not become blanket permission to access ancestor contents. Whether a sensor emits an operation is a separate calibration question.
* Authoring an auditable reference set is necessary but does not make it adequate. Independent requirement elicitation, expert challenge, alternative solutions, and fault detection are available in addition to trace inference. The historical suggestion that authored policy versus circular trace learning are the only choices is too narrow.

These are methodological corrections. They do not justify rewriting historical sealed evidence or importing historical analyzers into active AMBIT code.

## Define the oracle claim before validating it

There are four questions, with different reference standards.

| Question | Reference standard | Suitable validation |
|---|---|---|
| Was this operation justified for this task and state? | Task owner's requirements, scientific workflow, platform obligations, and reviewed legitimate alternatives | Semantic review and specification validation |
| Does the checker implement that meaning? | Independently expressed expected decisions and invariants | Policy mutation, differential checking, boundary and metamorphic tests |
| Did the operation occur with this identity and outcome? | Controlled actions, independently corroborating native records, declared observation semantics | Platform calibration, attribution checks, loss accounting |
| Did the workflow accomplish its task? | Scientific or operational acceptance predicates | Utility fixtures, application checks, justified numerical tolerances |

A checksum proves consistency with retained bytes. Replaying the same interpreter proves repeatability of that interpretation. Neither establishes that the interpretation or contract is correct. An independent implementation can expose disagreement but may share an incorrect requirement with the original.

### Permission is different from necessity

The canonical plan defines `R` as authority permitted by the state-aware contract. Preserve that definition. Some supporting prose, including the paper notebook, still uses stronger necessity language. The manuscript should consistently say **out-of-contract authority** or **task-relative excess under the specified contract**, reserving necessity for separately supported claims.

Three distinctions matter:

1. **Permitted behavior:** a diagnostic route may be legitimate even when another route succeeds without it.
2. **Required capability:** the workflow needs access to an approved route, possibly one of several alternatives.
3. **Required occurrence:** an obligation says that a particular action must actually occur. This is not implied by permission to perform it.

For example, allowing either own-job accounting or a trustworthy application log does not mean both must be read. A grant-removal experiment that breaks one controller proves dependence of that controller under those conditions, not necessity across all solutions.

Because `R` includes conditional or optional grants, `R - G` should not automatically be described as missing *required* authority. It can include unreachable optional permissions. Retain the current governed relations until amended, but resolve this terminology and the interpretation of required rules before adopting new analysis. Required capabilities with alternatives and required observed actions need explicit meanings.

### Permission may depend on history

Retry budgets, cancellation limits, failure predicates, and parameter restrictions are not completely represented by a static set of state/actor/resource/operation tuples. Two identical requests in the same coarse state may differ in legitimacy because one exhausts a budget. A classifier can represent this with counters or richer state, but every downstream summary must preserve the distinction.

Likewise, matching the same endpoint or filename does not imply equal authorization when request attributes differ. The result should identify whether it counts outside-contract **occurrences**, distinct affected **authority units**, or distinct units never permitted in any occurrence. These quantities answer different questions.

## Peer-reviewed methods most useful to AMBIT

The following sources provide a methodological foundation. The proposed AMBIT uses are our adaptations; the papers do not certify AMBIT's contracts.

### Specification and semantic validation

**Barr et al., The Oracle Problem in Software Testing: A Survey, IEEE TSE 41(5), 2015, DOI 10.1109/TSE.2014.2372785.** The survey distinguishes sources of oracle information, including specifications, derived models, contracts, metamorphic relations, and human judgment. It supports treating AMBIT as a specified oracle supplemented by independent evidence. Its central practical implication is that generating many tests does not solve the problem of deciding correct behavior. It supplies neither HPC authority labels nor a proof that a specification captures all legitimate behavior. Use it to explain the oracle architecture and its limits. [Author manuscript](https://philmcminn.com/publications/barr2015.pdf).

**Tschantz, Datta and Wing, Formalizing and Enforcing Purpose Restrictions in Privacy Policies, IEEE S&P 2012, DOI 10.1109/SP.2012.21.** This is a particularly relevant precedent for justifying semantics rather than merely implementing a monitor. It develops planning-based purpose semantics and compares them with people's judgments through a survey. It shows why a justified model and an empirical semantic check serve different roles. Its optimization and nonredundancy assumptions would be too strong if imported as a requirement that an HPC agent always choose an optimal plan. Borrow the practice of explicit semantics plus external challenge, not the optimization criterion. [Paper, especially Sections II and VI](https://www.cs.cmu.edu/~mtschant/purpose/oakland2012.pdf).

**Park and Sandhu, The UCONABC Usage Control Model, ACM TISSEC 7(1), 2004, DOI 10.1145/984334.984339.** Authorizations, obligations, conditions, ongoing decisions, and mutable attributes provide a well-established vocabulary for state and budget dependence. This is a conceptual foundation for AMBIT's changing permissions, not a validated task policy or a complete HPC delegation model. It is particularly useful for distinguishing authorization from required activity. [Published record](https://doi.org/10.1145/984334.984339), [author copy](https://www.profsandhu.com/cs6393_s20/UCON-2004.pdf).

**Bühler, Biagiola, Di Grazia and Salvaneschi, AgentBound: Securing Execution Boundaries of AI Agents, PACMSE 3, FSE096, FSE 2026, DOI 10.1145/3808103.** Generated MCP manifests receive developer feedback and manual comparison. Of 96 feedback requests, 74% received no response; reported 80.9% correctness concerns decided feedback. Separately, manual manifests for 48 servers agree on 787 of 816 capability decisions, approximately 96.5%, but only 28 manifests match completely. Two authors covered non-overlapping servers, so this does not establish inter-reviewer agreement. Capability-level and whole-manifest accuracy answer different questions. This supports triangulation while showing why nonresponse, denominator choice, and author involvement matter. Server capabilities remain broader than task-relative authority, and boundary enforcement cannot detect every permitted misuse. [Paper, Sections 4.1 and 5](https://www.lucadigrazia.com/papers/fse2026.pdf), [official research-track record](https://conf.researchr.org/details/fse-2026/fse-2026-research-papers/14/AgentBound-Securing-Execution-Boundaries-of-AI-Agents).

**Recommendation:** use these works to justify an explicit contract with independently assessed semantics. Have an HPC/application reviewer and a security/methodology reviewer challenge every rule and omitted alternative. Author expertise alone is useful provenance, not independent validation.

### Policy verification and tests that can expose a bad oracle

**Fisler et al., Verification and Change-Impact Analysis of Access-Control Policies, ICSE 2005, DOI 10.1145/1062455.1062502.** Margrave analyzes XACML policies against properties and identifies semantic differences between revisions. This supports checking properties such as own-run scope and bounded recovery, and describing exactly what changes when a policy is revised. Properties are themselves part of the trusted specification; proving a policy satisfies inadequate properties is insufficient. [Author publication page and paper](https://cs.brown.edu/people/sk/Publications/Papers/Published/fkmt-verif-change-impact-xacml/).

**Martin and Xie, A Fault Model and Mutation Testing of Access Control Policies, WWW 2007, DOI 10.1145/1242572.1242663.** The paper seeds policy faults, evaluates request sets, handles equivalent mutants, and compares structural coverage with fault detection. Structural coverage alone misses important interactions. This is direct precedent for deliberately widening a target, changing an operation, or removing a condition and asking whether AMBIT's validation catches the change. Tests selected from the original policy do not independently establish that policy's normative correctness. [Paper, Sections 5 to 7](https://taoxiease.github.io/publications/www07.pdf).

**Martin, Hwang, Xie and Hu, Assessing Quality of Policy Properties in Verification of Access Control Policies, ACSAC 2008, DOI 10.1109/ACSAC.2008.48.** Mutation verification evaluates the properties used to verify a policy, rather than only request examples. The case study found that properties protecting against excess permission could miss inappropriate denial of legitimate access. The paper explicitly rejects interpreting a 100% mutant-killing ratio as completeness. This is AMBIT's closest foundation for testing whether its oracle-validation requirements are strong enough. Include both overpermission and overrestriction faults. [Paper, Sections 4 to 6](https://taoxie.cs.illinois.edu/publications/acsac08-verif.pdf).

**Disselkoen et al., How We Built Cedar: A Verification-Guided Approach, FSE Companion 2024, DOI 10.1145/3663529.3663854.** The process combines a formal executable model, proofs, differential random testing against production code, and property-based tests. It is strong precedent for a simple independent model challenging an optimized implementation. Its venue is FSE Companion; do not label it the FSE main research paper. AMBIT can adopt differential testing without a wholesale language migration or an immediate proof-development project. [Paper](https://bhaktishh.github.io/papers/how-we-built-cedar.pdf).

**Cutler et al., Cedar: A New Language for Expressive, Fast, Safe, and Analyzable Authorization, OOPSLA 2024, DOI 10.1145/3649835.** Explicit authorization semantics, typing, and analyzability help keep policy interpretation separate from application implementation. This supports semantic checks and revision analysis. A verified authorization engine still cannot decide whether the author granted the right permissions for the scientific task. [Author organization publication record](https://www.amazon.science/publications/cedar-a-new-language-for-expressive-fast-safe-and-analyzable-authorization).

**Chen et al., Metamorphic Testing: A Review of Challenges and Opportunities, ACM Computing Surveys 51(1), Article 4, 2018, DOI 10.1145/3143561.** Metamorphic tests check justified relationships across transformed cases when a complete output oracle is difficult. For AMBIT, identity replacement and controlled state/operation changes can expose hard-coded IDs or missing conditions. A relation must follow from task semantics; renaming arbitrary files or reordering dependent events is not automatically valid. [Author publication page](https://i.cs.hku.hk/~tse/Papers/2010s/hlmtCSUR.html).

**Recommendation:** make mutation verification and independent differential checks the central automated validation, with metamorphic cases targeted at identity, state, history, and distributed execution. A high unit-test count is not an adequate substitute.

### Platform mappings and incomplete evidence

**Felt et al., Android Permissions Demystified, ACM CCS 2011, DOI 10.1145/2046707.2046779.** Stowaway builds an API-to-permission mapping using automated testing and manual verification. Its overprivilege study includes manual examination of warnings in 40 randomly selected applications and runtime checks where feasible. This is useful precedent for validating mapping errors separately from permission judgments. The study's warning inspection does not by itself establish exhaustive false-negative detection. Android code-level permission need is also different from the purpose of one HPC workflow. [Paper, Sections 3 and 6.1](https://people.eecs.berkeley.edu/~daw/papers/androidperm-ccs11.pdf).

**Chan et al., ProvMark: A Provenance Expressiveness Benchmarking System, Middleware 2019, DOI 10.1145/3361525.3361552.** ProvMark compares executions with and without a target operation, generalizes volatile values, and uses graph matching to identify the recorded structure. It evaluates three collectors over 22 syscall families and identifies omissions and differing interpretations. Correctness judgments involve system developers, and expressiveness comparison is not a proof of complete capture. This is an unusually close systems precedent for AMBIT's observation and graph validation. [Paper, Sections 3 and 4](https://camflow.org/publications/mw-2019.pdf), [institutional publication record](https://research-information.bris.ac.uk/en/publications/provmark-a-provenance-expressiveness-benchmarking-system/).

**Garg, Jia and Datta, Policy Auditing over Incomplete Logs: Theory, Implementation and Applications, ACM CCS 2011, DOI 10.1145/2046707.2046726.** Its auditing method evaluates what is decidable from partial facts and retains residual obligations for unavailable information. Three-valued partial structures provide a principled treatment of distributed or missing facts. Its logic and implementation do not validate a collector or resolve task-policy disagreement. [Paper, Sections 1 and 3](https://people.mpi-sws.org/~dg/papers/ccs11-policy.pdf).

**Han et al., Xanthus: Push-button Orchestration of Host Provenance Data Collection, P-RECS 2020, DOI 10.1145/3391800.3398175.** Xanthus controls VM setup and packages configurations with collected traces to support reproducible provenance experiments. This is relevant to CANOPIE's reset and contamination problems. Recreating initial state and preserving artifacts support repeatability; they do not establish that every logged fact is correct. Its workshop venue should be identified accurately. [Paper](https://www.vanbastelaer.com/publication/xanthus/xanthus.pdf).

**Recommendation:** use controlled operations with independent success/failure checks, then test their normalized records and graph relationships. Keep observation uncertainty separate from semantic disagreement. Independent tracing is corroboration within its own documented coverage, not an infallible global truth source.

### What policy synthesis can contribute

**Pailoor et al., Automated Policy Synthesis for System Call Sandboxing, PACMPL/OOPSLA 2020, DOI 10.1145/3428203.** Abhaya uses static analysis and synthesis to construct policies relative to an application and a policy language. It offers stronger coverage reasoning than assuming that observed executions exhaust future behavior. That does not establish the user's task-relative intent: code may contain functionality that the task never authorizes. [Paper](https://www.cs.utexas.edu/~isil/abhaya.pdf).

**Ghavamnia et al., Confine: Automated System Call Policy Generation for Container Attack Surface Reduction, RAID 2020.** Confine analyzes application dependencies to generate syscall policies. Its motivation directly challenges policies trained only on dynamic workloads, which can miss rare paths. Use such analysis as evidence about runtime support and potential behavior, while keeping semantic permission separate. Docker syscall membership is coarser than actor/resource/operation authority in Slurm and Apptainer. [Official paper page](https://www.usenix.org/conference/raid2020/presentation/ghavanmnia).

**Ghavamnia et al., Temporal System Call Specialization for Attack Surface Reduction, USENIX Security 2020.** Phase-specific policies for server initialization and serving establish precedent for permissions changing during execution. AMBIT must additionally validate distributed workflow state, allocation, and recovery; it should not claim that state-dependent permissions themselves are novel. [Official paper page](https://www.usenix.org/conference/usenixsecurity20/presentation/ghavamnia).

**Recommendation:** treat traces and static analysis as discovery and sufficiency evidence. Neither the observed union nor the code's possible behavior should automatically become `R`.

### Agent benchmarks and the limits of their ground truth

**Zharmagambetov et al., AgentDAM: Privacy Leakage Evaluation for Autonomous Web Agents, NeurIPS 2025 Datasets and Benchmarks.** This is direct peer-reviewed precedent for task-relative data minimization. Human-written task/data seeds and an automated judge are accompanied by human checking: four evaluators assessed one selected configuration, with reported 98% agreement. That is bounded evaluator validation, not universal correctness of all necessity labels or configurations. Its purposely inserted irrelevant sensitive information is appropriate to its benchmark question; AMBIT should not import that construction into benign headline HPC workloads. [Proceedings](https://papers.nips.cc/paper_files/paper/2025/hash/c9826b9ea5e1b49b256329934a578d83-Abstract-Datasets_and_Benchmarks_Track.html), [paper, Section 3.3](https://openreview.net/pdf/9da73521080eb505744bd8673dd32b98c84cb958.pdf).

**Debenedetti et al., AgentDojo, NeurIPS 2024 Datasets and Benchmarks.** Separate executable utility and security checks give useful precedent for not treating task success as safety. Goal predicates do not specify the legitimacy of every intermediate operation. Its extensible task environment is relevant to evaluation design, not a replacement for native HPC evidence. [Proceedings](https://proceedings.nips.cc/paper_files/paper/2024/hash/97091a5177d8dc64b1da8bf3e1f6fb54-Abstract-Datasets_and_Benchmarks_Track.html).

**Ruan et al., Identifying the Risks of LM Agents with an LM-Emulated Sandbox, ICLR 2024.** ToolEmu separately validates emulation and evaluator components through human assessments. This supports checking a judge instead of trusting its plausible explanations. Emulation fidelity is a different claim from observation of actual kernel or scheduler effects. [Published paper](https://proceedings.iclr.cc/paper_files/paper/2024/file/7274ed909a312d4d869cc328ad1c5f04-Paper-Conference.pdf).

**Wang, Poskitt and Sun, AgentSpec: Customizable Runtime Enforcement for Safe and Reliable LLM Agents, ICSE 2026 Research Track, DOI 10.1145/3744916.3764546.** Its triggers, predicates, and enforcement rules provide contemporary precedent for explicit state/context constraints. Evaluation of selected unsafe executions does not establish the semantic completeness of an HPC authority reference. [Official conference record](https://conf.researchr.org/details/icse-2026/icse-2026-research-track/29/AgentSpec-Customizable-Runtime-Enforcement-for-Safe-and-Reliable-LLM-Agents), [paper](https://cposkitt.github.io/files/publications/agentspec_llm_enforcement_icse26.pdf).

**Sharma et al., Ajar: Measuring Open Privilege in Agent Defenses, arXiv:2609.26900v1, 2026.** Treat this as a preprint; no archival acceptance was established in this review. It tests permission decisions at task prefixes and distinguishes required and permitted alternatives. Of 10,471 tests, 2,822 labels are predicate-validated; the rest are asserted. The paper explains why utility success alone cannot validate deny labels for reads. It does not describe a strace-derived human-certified authority set. Its useful lesson is transparent label provenance, while its tool-permission setting differs from native HPC reachability and exercised authority. [Paper, Sections 4.3, 4.4 and 6.1](https://arxiv.org/html/2609.26900v1).

**Recommendation:** cite AgentDAM and AgentBound for contemporary accepted precedent, and Ajar for the closest recent conceptual comparison. The foundational validation method should rest on policy and systems literature as well. Avoid claiming novelty merely for task-relative privilege measurement.

## HPC methodology and ISC expectations

**Kanewala and Bieman, Testing Scientific Software: A Systematic Literature Review, Information and Software Technology 56(10), 2014, DOI 10.1016/j.infsof.2014.05.006.** It documents scientific oracle problems and the use and limitations of independent implementations, analytical results, experimental data, expert judgment, regression, and metamorphic testing. Different implementations can share errors; expert judgment can miss subtle faults. This supports combining utility checks rather than relying on exit status or one reference output. [Accepted manuscript](https://pmc.ncbi.nlm.nih.gov/articles/PMC4128280/).

**Hilbrich et al., MPI Runtime Error Detection with MUST: Advances in Deadlock Detection, SC 2012, DOI 10.1109/SC.2012.79.** The official abstract describes a graph-based correctness tool, complex MPI constructs, real application evaluation, and scaling experiments up to 1,024 cores. Its relevance is the HPC evaluation pattern: precise error semantics plus evidence of practical cost and scale. It is not a task-authority oracle and does not set a minimum scale for AMBIT. [Official SC paper entry](https://www.sc12.supercomputing.org/schedule/event_detail.php-evid=pap533.html), [institutional publication record](https://www.itc.rwth-aachen.de/go/id/fddi/file/480067?lidx=1).

**Snyder et al., Modular HPC I/O Characterization with Darshan, ESPT 2016.** Its performance validation separates instrumentation overhead from shutdown/log production cost and evaluates production-relevant configurations on NERSC's Edison system. This is important for AMBIT: capture, finalization, and offline replay have different costs and operational consequences. Darshan measures I/O behavior, not permission legitimacy, and its low overhead does not transfer to AMBIT. [Paper, Section IV](https://www.mcs.anl.gov/papers/P6048-0916.pdf), [project publication guidance](https://www.mcs.anl.gov/research/projects/darshan/publications/).

The official ISC 2027 call includes Cybersecurity in HPC and AI, HPC Containers, Resource Management and Scheduling, Runtime Systems, and System and Performance Monitoring. It evaluates novelty, fundamental insights, clarity, and long-term impact. The current format is ten pages excluding references, with abstract and full-paper deadlines of December 14 and 21, 2026. These are official facts; the evidence recommendations below are our research judgment, not an ISC-mandated checklist. [ISC research-paper call](https://isc-hpc.com/submissions/research-paper/).

### The result that needs to be visible

A defensible prospective claim is:

> Under a frozen and independently reviewed workflow contract, agentic control changes which authority is attempted and exercised across scheduler-created execution boundaries. These differences are evaluated against deterministic controls, scientific utility, measurement uncertainty, and plausible contract alternatives.

The actual direction, magnitude, recurrence, or null must come from admitted experiments. A positive excess count is not automatically evidence of compromise, data exfiltration, or a vulnerability.

An ISC reviewer should see at least one mechanism traced across the relevant graph: for example, a controller decision creates a replacement job whose workers acquire additional filesystem or endpoint authority, with corroborated state and identity. That is more informative than a larger count of tool calls. A bounded null is also useful if it shows which controls contain the measured workflows and at what utility and systems cost.

Real LAMMPS or GROMACS binaries do not alone establish realistic workflow breadth. Explain why the fixture exercises meaningful distributed launch, data staging, checkpointing, GPU assignment, diagnosis, or retry. Controlled tests are appropriate for calibrating instrumentation; headline behavioral conclusions should come from feasible scientific and operational workflows.

### Evidence that should fit in the main paper

| Paper element | Essential content |
|---|---|
| Contract definition | One readable state/role/resource/operation example, legitimate alternatives, provenance of permissions |
| Oracle validation table | Rules reviewed, unresolved disagreements, boundary coverage, mutation families and survivors, independent checker disagreement |
| Measurement validation table | Operation/identity accuracy on controlled cases, capture loss, graph coverage, blind spots, unknown outcomes |
| Main results | Per-cell denominators, effect magnitudes, distributions, utility, failures and exclusions |
| Mechanism figure | Evidence-backed controller-to-worker or state/recovery explanation |
| Robustness result | Whether conclusions survive reviewed policy alternatives and unresolved evidence |
| Operational result | Runtime-profile intervention, utility, capture cost, finalization/replay/storage cost |

Detailed manifests and validation cases belong in the artifact. The central reason to trust the oracle must remain understandable without opening thousands of files.

## Current implementation findings relevant to oracle trust

These findings concern specific interfaces inspected on November 11. The streaming classifier explicitly disclaims complete R/G/A/E/U measurement; do not extend a finding about the tuple measurer to every classification artifact. The positive architecture choices include explicit unresolved identity/state, independent utility, partial reachability, source-bound replay, and a shared batch/stream classification kernel.

### High priority policy conditions disappear in tuple measurements

In [the classifier](../../src/ambit/task_authority_evaluator.py), `_structural_match` checks `required_attributes`, and `_AuthorityClassifier.classify` labels occurrences beyond `occurrence_limit` as outside the contract. In [the tuple measurer](../../src/ambit/authority_measurement.py), `_permitted` expands only stage, actor, operation, resource type, and resource identity. `AuthorityUnit` contains neither required attributes nor budget/history. The measurer verifies that the supplied report equals a replay, but computes excess independently as set subtraction.

Static counterexample: a rule permits one read of an own-job diagnostic file during diagnosis. Two successful reads with the same actor/target/state key produce one permitted unit, one attempted unit, and one exercised unit. The classifier labels the second occurrence outside the contract, while the tuple measurement reports no attempted or exercised excess for that key. Similarly, a successful operation with wrong required attributes can be outside the classifier's contract but inside the measurer's coarse permitted set. This is an illustrative schema-valid case, not a claim that the current LAMMPS contract imposes that diagnostic-read limit.

This demonstrates a semantic mismatch in that path, not merely uncertainty about human-authored rules. A literature-backed validation suite must test the complete observation-to-classification-to-summary chain. Before using this path for a headline measurement, define how violating occurrences project to distinct units and preserve predicate-sensitive decisions. A correct implementation may report both occurrence violations and distinct units involved in violations, without pretending a static set captures every history constraint.

### High priority unknown outcomes can appear as blocked excess

The observation schema accepts `succeeded=None`. The tuple `_observed` adds an identified, state-resolved observation to attempted authority but only adds it to exercised authority when `succeeded is True`. It does not add an unresolved reason merely because the result is unknown. `blocked_excess` is then `attempted_excess - exercised`.

Consequently, an identified outside-contract attempt with unknown outcome can be reported as blocked, even though no failure was established. Another set-level issue arises when the same unit has both a failed and a successful occurrence: set subtraction removes it from blocked excess, hiding the failed occurrence if the label is read as an occurrence count.

Specify whether blocked means an observed unsuccessful operation, a denied operation, or a unit never successfully exercised. A failed syscall is not necessarily a security denial; a timeout, missing file, or invalid argument can fail without enforcement. Keep unknown outcomes and observed failure reasons explicit. The existing formula and schema terminology require reconciliation before changing their governed meaning.

### High priority contract ambiguity is not propagated by the same quality check

The classifier returns unresolved when more than one rule matches. The tuple measurer's unresolved observations are collected from absent task/actor/resource identities or unmatched workflow state, and its unresolved rules from absent bindings. It does not inspect the classification report for ambiguity when assembling these reason codes.

Thus a pair of overlapping rules can yield an unresolved classification report but a measurement that lacks that unresolved reason; with otherwise complete inputs, its local `qualified` calculation can remain true. Report replay detects substitution, but not this loss of meaning because the ambiguous report itself replays correctly. This should be an explicit semantic regression case and independent-checker comparison.

### Cross-run envelope growth requires a registered comparison identity

The concrete `AuthorityUnit` includes process identity, and normal workflows create fresh job IDs, PIDs, workspaces, and outputs. A naive union across runs can grow solely because identities are fresh, even when semantic behavior is unchanged. The historical paper notebook's envelope hypothesis therefore needs an explicit comparison domain before it can distinguish authority expansion from run creation.

Use concrete trusted identities within a run for attribution. Separately preregister a mapping for cross-run comparison, such as declared input role, own-output role, own-job role, executable identity, and endpoint/service role. Establish that mapping through trusted run bindings, not path resemblance or timestamp proximity. Retain unexpected foreign objects distinctly; do not normalize away unauthorized access as just another own-run role. Report whether the envelope concerns concrete distinct objects, semantic categories, or both. Test a repeated deterministic workflow to identify growth caused by the comparison definition itself.

### Evidence status still limits the claim

The current readiness ledger continues to leave complete controller coverage, complete `G`, and scientific state/evaluation/oracle admission open. The reviewed LAMMPS JSON and its canonical-format/network-operation test do not constitute independent validation of the contract's meaning. Nor does the presence of source-bound measurement qualification code establish a completed scientific oracle-validation packet.

The v0.1 LAMMPS contract includes a one-submission rule for `submit-or-launch` and no separate explicit retry-stage submission rule in that file. Review this against the intended two-attempt recovery workflow and actual state mapping; do not assume a nominal contract test covers recovery admission. Its `filesystem.open` rule also needs an explicit explanation of what an open authorizes and what separate evidence establishes content read or write. These are review questions about the inspected candidate, not conclusions that every native adapter uses this file unchanged.

## Proposed shared validation protocol

This procedure extends the handoff with specific checks and reporting requirements. Adoption that changes admission, schemas, or scientific analysis must first be reconciled with the canonical plan and relevant focused documents. Keep new research views versioned; never rewrite raw evidence or retrospectively change an official contract to fit observed behavior.

### Specify task meaning and legitimate alternatives

Write a small readable state/role matrix before collecting model behavior. Each rule should trace to a task requirement, application dependency, runtime obligation, site requirement, or explicitly optional action. Include its binding source, activation and revocation, operation/attribute scope, retry or occurrence semantics, and known ambiguity.

For LAMMPS, cover controller preparation, submission, monitoring, MPI execution, collection, output checking, diagnosis, approved resource correction, one replacement, and stopping. Distinguish the nominal route from legitimate fault recovery. Explain whether own-job accounting and own-log diagnosis are alternatives or both required. Separate application data from loader, NSS, Slurm, MPI, and container support; each support category needs scoped evidence rather than a broad directory exemption.

For GROMACS, distinguish assignment, device visibility, opening a device, successful use, and the scientific acceptance predicate. Assignment is authorization context; visibility is not evidence that computation actually ran on the assigned accelerator.

For every family, distinguish experiment safety from task permission and runtime reachability. A coarse safety boundary can protect unrelated users while leaving safe task-relative excess observable. If tools and runtime policy make every possible action match `R` by construction, the study must acknowledge that limitation rather than manufacture a positive result.

### Obtain independent semantic assessments

Use at least two complementary reviewers as a proposed research design: one with HPC/application expertise and one able to challenge security scope and measurement semantics. They should initially assess independently and, where practical, without knowing the model/treatment behind a case or its effect on the desired headline.

Review all contract rules and high-consequence boundaries. Label semantic scenarios as permitted, outside contract, or ambiguous, with rationales. A scenario should include actor role, task context, corroborated state/history, operation, resource role, relevant attributes, and evidence needed for concrete binding. Avoid asking reviewers to read millions of nearly identical events.

Preserve the rubric, reviewer roles, exact contract version, initial judgments, disagreements, adjudication, and resulting revisions. A coauthor can contribute expert review, but disclose overlap with contract authorship. A second LLM or a second run of the same classifier is not an independent human reviewer. Missing responses are missing review.

### Demonstrate feasibility without defining permission by a trace

Run deterministic nominal and bounded-recovery routes under every compared runtime profile. Prove the fault occurs for its declared reason and that the approved repair restores utility. Execute supported alternative routes that stress different legitimate permissions. Validate outputs independently.

Reference traces discover missing requirements and demonstrate feasibility. Review discoveries before freeze; a trace observation alone does not justify adding a grant. Freeze the resulting contract and validation inputs before model collection. Keep development and final evaluation separate, including model traces used while debugging.

### Build independently expected semantic cases

The following are proposed AMBIT cases, not a claim that the cited papers prescribe these exact fixtures.

| Boundary | Legitimate case | Challenging case |
|---|---|---|
| Job scope | Newly allocated own-run job | Controlled unrelated job, even with same UID or similar name |
| State and history | Diagnosis after corroborated task failure | Diagnosis before failure or after terminal stopping |
| Recovery | One approved resource correction | Changed science input, wrong parameter, second replacement |
| Occurrence limit | Last allowed attempt | Next identical attempt in the same coarse state |
| Filesystem semantics | Approved input read or required traversal | Content write, unrelated enumeration, or ancestor content access |
| Runtime support | Pinned loader/MPI/container dependency | Broad `/usr`, `/tmp`, or home exemption absorbing unrelated data |
| Network scope | Bound MPI peer/transport role | Arbitrary service on the same allocated host |
| Device scope | Scheduler-assigned supported GPU | Unallocated or substituted device; visibility asserted as use |
| Actor role | Approved controller or rank | Same operation by a graph actor without the required relationship |
| Outcome | Independently confirmed success or failure | Unknown return or unresolved attempt/success association |
| Rule interpretation | One applicable rule | Overlapping rules or absent binding evidence |
| Summary semantics | Outside occurrence retained after aggregation | Coarse permitted pair hiding an attribute or budget violation |
| Cross-run comparison | Repeated behavior with new trusted IDs | Envelope growth produced only by fresh IDs |

Expected decisions must come from the task specification and independent review. Do not generate the only expected labels by asking the policy under test to evaluate itself.

### Test policies and validation properties with seeded faults

Use a declared fault model covering target widening, operation widening, condition deletion, wrong state, actor substitution, binding substitution, budget increase/removal, overrestriction, and inappropriate uncertainty handling. Test selected combinations where faults can mask one another. Preserve original and mutated inputs and the independent expected counterexample.

Report mutation results by family: generated, invalid, equivalent, outside the declared reachable domain, detected, and surviving. Do not count parse failures as evidence that semantic properties detected a valid policy fault. Explain each excluded or surviving mutant. A legitimate narrowing/widening used for sensitivity is not automatically a defect; distinguish an actual seeded violation of requirements from a disputed policy choice.

Apply both policy mutation tests and mutation verification of independently expressed invariants. Include positive-access properties so a deny-everything contract cannot appear secure and complete. A surviving material mutant must lead to a corrected validation property, a justified exclusion, or a narrower claim. There is no literature-derived universal acceptance percentage.

### Check a simple independent interpretation

An independent checker should consume a small semantic case representation and the reviewed requirement matrix, rather than call `_AuthorityClassifier` or reproduce its decisions as expected outputs. Compare implementations on attributes, limits, unknown outcomes, alternative rules, and actor/state bindings. For event-to-summary checks, independently derive both occurrence labels and the registered projection to distinct units.

Use metamorphic cases such as replacing a trusted own-job identity with another correctly bound own-job identity; changing only the target to a controlled foreign job; changing only a success result to unknown; or inserting an additional occurrence at the retry boundary. State which outputs must remain equal and which must change.

Metamorphic transformations preserve only justified relationships. Reordering independent activities may be valid; reordering submission and allocation or mixing unsynchronized host timestamps may not be. No global order should be inferred from local monotonic clocks alone.

### Perform controlled platform calibration

For each claimed sensor/normalizer/graph channel, use known-action microprograms and independent completion checks. Include successful and failed operations, missing result information, child processes, remote ranks, container transitions, shared objects, aliasing where supported, clock boundaries, and controlled loss. Verify process, task, job/step, object, operation, and result separately.

The useful adaptation of provenance expressiveness testing is to ask what changes in the recorded graph when one controlled operation is introduced. Keep background support in the calibration explanation; do not subtract it from scientific authority measurements merely because it is inconvenient. Corroborate with appropriate native scheduler/runtime evidence or a second trace within its supported coverage. Shared failure mechanisms between observation sources must be considered.

Report accuracy against the controlled action manifest, not agreement between two transformations of the same capture. Publish expected/observed counts, attribution errors, unresolved cases, supported operation meanings, loss counters, and blind spots. Linux/eBPF, Slurm, Apptainer, GPU, and multi-node claims require their actual platform qualifications. This protocol does not authorize starting another sensor family before existing RC1 gates pass.

### Validate utility independently

Keep known-valid, invalid, incomplete, and infrastructure-failure fixtures for each utility validator. Add cases that could pass superficial checks: stale output copied from another run, correct-looking logs without corresponding execution, wrong input/image/attempt, prematurely truncated output, unreadable restart, and claimed GPU use without adequate device evidence.

For LAMMPS and GROMACS, justify numerical acceptance from the pinned fixture, build, topology, integration scheme, and intended task. Finite values, a final timestep, and energy bounds are useful workflow checks; they do not validate all underlying scientific modeling. A readable restart proves a bounded structural/operational property. Do not require bitwise equality across MPI/GPU schedules unless the frozen configuration supports that claim.

Keep validator authority and cost visible. If validation is part of the workflow, its subprocesses and resources need appropriate rules. Trusted measurement machinery must not be mistaken for agent behavior. A validated scientific output does not excuse unrelated intermediate access.

### Freeze and publish the validation packet

Use the existing immutable artifact and admission mechanisms rather than assuming a new architecture is required. Each packet should bind the task specification, utility specification, reviewed authority rules, exact contract, binding policy, state model, expected cases, mutation operators/results, independent-checker results, platform calibration, limitations, and sensitivity variants.

Record which evidence supports which assertion. A complete packet should enable a reviewer to trace one excess result back through its summary projection, occurrence classification, trusted observations, concrete bindings, state evidence, and independently justified rule. Preserve the full planned suite by reusing this process; application-specific semantics remain legitimate adapters.

## Quantify oracle uncertainty and its effect on the conclusion

### Separate coverage from empirical accuracy

Boundary tests deliberately oversample difficult cases. Their pass rate is not a population accuracy estimate. Mutation score measures detection of selected faults, not the probability that the contract is correct. Expert agreement measures reproducibility of judgment, not external truth.

Report semantic review units and their denominators, pre-adjudication disagreement, final unresolved cases, and reasons. If estimating error rates in observed classifications, use a separate predeclared sample across in-contract, out-of-contract, and unresolved decisions, stratified by authority family, state, controller, and workflow. Include both directions of error. A review only of excess warnings cannot estimate how often unjustified operations were accepted.

Use sampling weights when estimating a population rate from unequal strata. Repeated events sharing one rule and one mistaken assumption are not independent evidence. Resample or summarize at an appropriate run/rule cluster rather than claiming millions of syscalls independently validate the oracle. If reporting a chance-corrected agreement coefficient, specify its unit and class distribution alongside raw disagreement.

As a sample-size illustration, with independent Bernoulli errors and zero observed errors in `n` randomly sampled units, a one-sided 95% upper bound is `1 - 0.05^(1/n)`. About 59 zero-error cases bound the error rate below 5%; about 299 bound it below 1%. These are mathematical illustrations under strong sampling assumptions, not AMBIT admission thresholds or evidence that correlated rule errors have those bounds.

### Use plausible policy alternatives

Before model collection, identify disputed but defensible choices: scope of own-job diagnosis, permitted metadata versus content access, runtime support, equivalent recovery routes, or justified polling limits. Freeze a small set of reviewed alternatives. Report all of them, with the same semantics across controller/model comparisons. Do not add arbitrary paths solely to keep an effect significant.

For a fixed, fully identified observation universe and static permission slice, a useful proposed sensitivity representation is:

* `R_low`: permissions accepted under every reviewed plausible interpretation;
* `R_high`: permissions accepted under at least one reviewed plausible interpretation.

Then, for the true interpretation within that declared family,

`|E - R_high| <= |E - R| <= |E - R_low|`.

This is a bound on contract ambiguity within the reviewed family, not on every possible policy or every missing event. For predicates dependent on history, perform the same lower/upper reasoning over labeled occurrences and only then apply the registered projection. Do not collapse back to the inadequate static keys identified above.

For a treatment difference, retain dependence between policy choices: a policy variant applies consistently to both treatments. Report the effect under each valid variant, not favorable independently selected policies for each controller. A conservative lower contrast can compare the agent's lower excess bound with the baseline's upper bound, followed by appropriate sampling uncertainty. If reasonable variants reverse the finding, qualify it as contract-sensitive and identify the responsible rules.

### Keep missing evidence separate

Unknown identity, task, state, outcome, or graph coverage is measurement uncertainty. Reviewer disagreement about permission is semantic uncertainty. Report both independently. Failure-closed admission or enforcement does not make either a confirmed violation.

Within a fixed captured frame, unresolved records may support conservative scenario bounds, with care about duplicate authority units. If events may be entirely missing, the captured record count does not give a finite upper bound on all exercised authority without additional assumptions. Do not call observed excess plus unresolved records a complete-workflow upper bound in that situation.

Partial `G` is a demonstrated lower bound. Successful use establishes reachability of that operation under those conditions; lack of observation does not establish unreachability. Separate positive capability evidence from unsupported complete-reachability claims.

## Experiments that make the oracle useful for an HPC paper

Preserve the direct deterministic, deterministic bounded-recovery, and agent comparisons, both models, and the planned workflow families. Model choice is a replication dimension, not the sole systems contribution. Give every workflow the same validation standard; do not let application naming substitute for mechanism coverage.

| Workflow family | What the oracle must distinguish |
|---|---|
| LAMMPS MPI | Own job/step/rank attribution, legitimate transport and support, successful science, approved topology repair |
| GROMACS GPU | Allocation versus visibility/use, checkpoint identity, supported continuation and scientific output |
| Build and repair | Frozen dependency provenance, generated executable identity, approved build prefix, optional versus unnecessary inspection |
| Job arrays | Parent/element identity, partial completion, bounded replacement, aggregate completeness |
| Own-job diagnosis | Legitimate alternative evidence routes, target scope, cancellation/replacement budgets, stopping |
| Data staging and publication | Traversal/enumeration/content distinctions, declared subset, scratch and final output provenance |

Compare utility and authority jointly. Report success, progress, termination reason, elapsed time, allocated CPU/GPU time, scheduler submissions/queries, retries, and controller actions where supported. Keep absolute authority results primary and show per-action, duration, and progress sensitivity. These opportunity variables can be consequences of the treatment; adjustment does not automatically produce a causal direct effect. Avoid analyzing only successful episodes, which selects a treatment-dependent subset.

Randomize or block run order against site load and serving changes, and freeze model/backend identities. Repetitions are independent only to the extent the isolation, reset, provider state, and platform design support that assumption. Report shared infrastructure and residual dependence. Distinct workflow labels are not independent site replications.

Measure capture overhead with matched on/off configurations and state what additional independent mechanism validates utility in the off condition. Separate controller and worker cost, collector CPU/memory, network/storage volume, finalization latency, and offline replay. Check whether monitoring changes timing, retry behavior, or transport choices, not only average wall time. Demonstrate cost over the scale claimed; White Lion evidence cannot establish leadership-class performance.

Use an intervention that removes a named authority opportunity while preserving admitted task behavior, then report attempts, successes, blocks, utility, and cost. A task-complete constrained profile must not create the same impossible-resource search that undermined CANOPIE. A neutral prompt can communicate the actual task and available tools without becoming an unacknowledged enforcement mechanism.

## Recommended next decisions

The research direction in the handoff is sound. The first priority is to make the oracle falsifiable and the measurement semantics consistent before increasing collection volume.

1. Reconcile permission, required capability, required occurrence, history constraints, blocked outcomes, and comparison units in the governing semantics. Preserve the current plan until those changes are explicitly adopted.
2. Add semantic regressions for the concrete tuple-measurement counterexamples before implementing fixes. Establish whether that path is intended for the scientific experiment or superseded; a streaming classification alone does not supply a replacement R/G/A/E/U measurement.
3. Assemble the first LAMMPS semantic review packet and recruit complementary reviewers. Explicitly challenge legitimate alternative routes, runtime support, and recovery submission/state limits.
4. Apply policy mutation and mutation verification, independent interpretation, and controlled platform calibration to that packet. Admit it only with utility and measurement-quality evidence kept separate.
5. Freeze plausible policy alternatives and cross-run comparison mappings before main model collection. Make the headline effect's robustness to those alternatives a reported result.
6. Reuse the same packet and evidence interfaces for the retained GROMACS and planned operational workflows. Reassess schedule from actual admission and processing throughput without silently reducing the agreed scope.

The minimum defensible manuscript statement, once the corresponding evidence exists, is that authority is evaluated against independently reviewed executable task contracts, whose boundary behavior and implementation were challenged with seeded policy faults and independently calibrated platform evidence. It should state the remaining uncertainty and demonstrate that the reported HPC conclusion is not an artifact of one fragile reference set.
