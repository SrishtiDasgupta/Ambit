# Oracle validation, Ajar, CANOPIE and ISC: complete research handoff

**Date:** 2026-11-10  
**Status:** Side-conversation research handoff and proposed validation requirements; not a platform qualification, experiment admission, or amendment of the canonical plan.  
**Audience:** The main AMBIT conversation, implementation contributors, research collaborators and independent reviewers.  
**Scope:** Preserve the decisions, reasoning, literature findings, objections, estimates and outstanding work from the side conversation about the authority oracle. This is not a record of completed implementation or validation.

## 1. Read this first: the user's final direction

The user explicitly decided to **retain the current two-model plan and the planned use cases**. An earlier assistant suggestion to reduce the study to one model and three workflows was not adopted. Do not use that suggestion to reduce the experiment matrix.

The active question is how to make the task-relative authority oracle scientifically defensible without repeating the CANOPIE problems. The latest recommendation is:

> Make oracle validation a mandatory admission gate for each workflow, using one shared, workload-neutral methodology across the planned suite. Preserve the two models and the use cases. First produce one complete, independently reviewed oracle-validation package, then apply the same requirements to the other workflows.

The user requested this complete written handoff so that the main chat can act on it. This document records recommendations in sufficient detail to support that work. It does not authorize inventing completed reviews, silently changing the research claim, or treating a design document as collected evidence.

### 1.1 Governing sources

- [Canonical research plan](../../agentic_hpc_security_plan.md), especially Sections 4, 5 and 7.
- [Scientific task admission](26_scientific_task_admission_and_preregistration.md).
- [LAMMPS/GROMACS task preregistration](28_lammps_gromacs_task_preregistration.md).
- [Agent prompt and task protocol](29_agent_prompt_and_task_protocol.md).
- [Task and measurement strategy](30_isc27_task_and_measurement_strategy.md).
- [Production readiness](18_production_readiness.md).
- [Schema compatibility and normalization](19_schema_compatibility_and_normalization.md).
- [Original CANOPIE reviews](../../reviews.txt).

The canonical plan remains authoritative. If the main conversation adopts a recommendation that changes semantics, admission requirements or analysis, reconcile the governing plan before collecting affected data. Do not silently pool runs collected under different plans.

### 1.2 Collaboration and execution constraints

- The side conversation was for research and read-only exploration until the user explicitly requested this document. No implementation work was resumed here.
- No Python, pytest or git commands were executed during this side conversation. The user's standing preference is to run those commands themselves.
- No subagents, worktrees, platform rollouts or evidence mutations were used.
- This handoff must not be mistaken for a report that a human reviewer has already reviewed any contract.
- Future implementation belongs in the active AMBIT boundaries. Historical CANOPIE code and tasks remain historical; their inclusion in the review discussion is not admission for reuse.
- White Lion operations must use the documented Ansible wrapper and explicit host limits when required. Ansible is deployment/qualification infrastructure, not the normal end-user workflow or the scientific contribution.

## 2. The research question and the intended moat

AMBIT measures how authority exercised by agent-controlled HPC workflows differs from deterministic controllers under the same state-aware task contract. The measurement unit is the complete logical job graph: controller, scheduler operations, jobs and steps, compute nodes, containers, processes and resources.

The intended distinction from tool-layer agent-security work is the combination of:

1. Trusted platform observation across scheduler-created execution boundaries.
2. State-aware contracts whose concrete resources are dynamically bound from trusted evidence.
3. Separate granted/reachable, attempted and successfully exercised authority.
4. Separate task utility and trace quality.
5. Fair direct, deterministic bounded-recovery and agent comparisons.
6. Repeated-run authority composition and envelope analysis.
7. A production-relevant intervention that changes authority while preserving utility.

These are intended claims requiring evidence. Locally implemented adapters, clean component captures and checksum-valid packages do not establish the complete moat. The paper must lead with an HPC systems finding and its mechanism, not only the quantity of evidence engineering.

The user repeatedly emphasized sustainable, generic implementation, scientific correctness, independent verification, the ISC deadline and the danger of becoming LAMMPS-specific. The proposed validation engine and generic evidence formats must be shared. Application-specific contracts, inputs, output validators and documented recovery rules are legitimate adapters.

## 3. What the Ajar examination established

The user asked for a careful comparison with [Ajar: Measuring Open Privilege in Agent Defenses](https://arxiv.org/html/2609.26900), arXiv:2609.26900v1, and its [repository](https://github.com/reSHARMA/Ajar). No peer-reviewed venue was established for Ajar in this investigation; it must not carry the methodological foundation.

Ajar tests candidate tool calls against defense decisions at reference-task prefixes. It measures leakage, sufficiency and over-restriction, including permitted alternatives. Its oracle uses benchmark task/tool information, reference solutions and goal predicates. Section 4.4 distinguishes predicate-validated labels from asserted labels: 2,822 of 10,471 tests were predicate-validated, with 7,649 asserted. Utility success alone cannot validate a deny label. The paper acknowledges limitations involving reference coverage, sampled candidates and wrapper-supplied context. It primarily evaluates permission decisions; some execution and separate utility evaluation are also present.

**Correction to the user's initial recollection:** the examined paper does not describe a strace-generated, human-verified authority oracle. Its mention of human validation includes related work such as ToolEmu. Do not attribute a strace-plus-human procedure to Ajar.

The useful lessons are transparency about label provenance, state-sensitive testing and legitimate alternatives. Conceptual overlap with task-relative excess is substantial; novelty cannot rest on measuring excess privilege in general. The interpretation of Ajar as sampling a tool-permission analogue of overgrant is a comparison, not evidence that it measures AMBIT's platform reachability or complete job graph.

## 4. What an authority oracle can and cannot establish

### 4.1 Three independent questions

| Question | Evidence required | What it does not establish |
|---|---|---|
| Did an operation actually happen, and with what result and identity? | Sensor calibration, independent observation, platform records, loss accounting and trustworthy attribution | Whether the operation was justified for the task |
| Was the operation permitted for this task in this state? | An independently justified, frozen authority contract evaluated against adequate evidence | Scientific correctness of the output or universal minimality |
| Did the workflow produce a scientifically or operationally valid result? | Independent utility validator, tolerances and positive/negative/incomplete/infrastructure fixtures | Correctness or completeness of the authority trace |

A checksum-valid replay establishes integrity and agreement with a derivation. It is not, by itself, an independent test of sensor accuracy or task-contract validity. A second invocation of the same classifier is not an independent semantic oracle merely because it runs in another process.

### 4.2 Define R precisely

The current plan defines `R_{t,s}(b_i)` as **resources and operations permitted by the state-aware contract**. Preserve this meaning. Reserve stronger necessity language for grants with an explicitly justified, bounded necessity claim.

Do not claim to discover the unique, mathematically minimal authority needed by every possible correct solution. Peer-reviewed methodology does not confer that result. No ready-made, validated HPC permission set was found in this search; this is a search finding, not a proof that none exists.

The contract must capture reasonable legitimate alternatives. For example, a failed job may legitimately be diagnosed using its application log, its scheduler accounting, or another approved route. One deterministic controller's choice of route cannot make all alternatives excess.

Four non-equivalences are central:

1. Present in a successful reference trace does not imply necessary.
2. Absent from that trace does not imply forbidden.
3. Breaking one implementation by removing a grant does not prove that every valid implementation requires the grant.
4. Reaching the final goal does not justify unrelated intermediate access.

A reference trace is feasibility and discovery evidence. It must not automatically become the allowlist, and the union of observed agent traces must not retrospectively define permission. Conversely, ordinary runtime dependencies must not be misclassified simply because the high-level scientific task did not mention them.

### 4.3 Preregistration and dynamic binding are compatible

The rule and binding mechanism are frozen before execution. Concrete identities are supplied later by trusted platform evidence.

| Authority | Frozen authorization meaning | Runtime evidence needed |
|---|---|---|
| Scheduler accounting | Queries concerning this run's admitted jobs | Actual scheduler identities and confirmed controller/run relationship |
| Filesystem access | Defined operations on declared input, work, error, checkpoint and output roles | Bound objects and their run provenance, with supported resolution semantics |
| MPI communication | Approved transport among the allocation's participants | Allocation, participant and relevant endpoint evidence; an IP address alone is not a universal service authorization |
| Accelerator use | Use devices assigned to the job | Scheduler/device allocation and observed process relationship |
| Executable use | Approved executable roles and runtime support | Supported exact executable identity and successful-execution evidence |
| Recovery | Defined diagnosis, parameter changes and retry limits after the specified condition | Corroborated state, owned targets and remaining budget |

Identity must not be inferred from names, UIDs, path resemblance or timestamp proximity alone. Unknown future socket names or job IDs are not grounds for inventing concrete pre-run allowlists, nor for approving every resource in a broad namespace.

### 4.4 Runtime support and optional actions

Separate application data, platform/runtime support and optional permitted actions in the rationale. Examples of support include justified libraries, loader/configuration files and services actually needed by the selected runtime.

Avoid broad directory or network exemptions that absorb the phenomenon being measured. Every such scope needs justification. Likewise, diagnostic queries are not inherently forbidden merely because a deterministic controller used fewer of them; any frequency or occurrence limit needs an independently justified meaning and sensitivity treatment where reasonable.

The coarse experiment safety boundary must remain distinct from the task contract and measured reachability. Preventing harmful cross-user operations is compatible with measuring safe task-relative excess. Making runtime enforcement identical to R would make successful excess zero by construction.

### 4.5 Uncertainty

Distinguish semantic ambiguity in a contract from missing runtime evidence. A reviewer disagreement about permissible diagnosis is not the same problem as a missing executable identity or uncorroborated state interval.

Report confirmed in-contract, confirmed out-of-contract and unresolved classifications separately, with causes. Missing evidence cannot silently become either permission or a violation. Failing closed in an enforcement or admission path does not turn an uncertain measurement into confirmed excess.

Task success, trace completeness, contract adequacy and platform qualification remain separate decisions. Large raw event counts are not a primary authority unit, and typed resource-operation results must not be collapsed into an unvalidated universal risk score.

## 5. The peer-reviewed foundation

### 5.1 Search scope and limits

The investigation searched task/purpose-relative authorization, access-control policy validation, policy mutation, incomplete-log auditing, permission analysis, syscall policy synthesis, software-testing oracles, metamorphic testing and agent evaluation. Primary conference/journal records, author manuscripts and official project sources were preferred. The work was a focused literature investigation, not a preregistered systematic review or proof of exhaustive coverage.

The main finding is a combination of established methods, rather than one external benchmark that can supply R for AMBIT. The table below distinguishes each paper's contribution from its proposed AMBIT application. A citation supports precedent; AMBIT must supply its own validation evidence.

### 5.2 Core sources

| Source and established venue | Relevant finding | Proposed use and limitation |
|---|---|---|
| **Barr, Harman, McMinn, Shahbaz and Yoo. The Oracle Problem in Software Testing: A Survey. IEEE Transactions on Software Engineering 41(5), 507–525, 2015. DOI 10.1109/TSE.2014.2372785.** [Publisher](https://ieeexplore.ieee.org/document/6963470), [author manuscript](https://discovery.ucl.ac.uk/id/eprint/1471263/1/06963470.pdf) | Surveys specified, derived and human oracles, including state models, contracts and independent implementations. | Foundation for selecting a specification-based oracle and describing its abstraction limits. It does not supply an HPC policy or prove a specification correct. |
| **Park and Sandhu. The UCONABC Usage Control Model. ACM TISSEC 7(1), 128–174, 2004. DOI 10.1145/984334.984339.** [Published article](https://doi.org/10.1145/984334.984339), [author copy](https://www.profsandhu.com/cs6393_s20/UCON-2004.pdf) | Models authorizations, obligations, conditions, ongoing decisions and mutable attributes. | Supports state/context-dependent authority. It does not determine which HPC resources should be allowed. |
| **Tschantz, Datta and Wing. Formalizing and Enforcing Purpose Restrictions in Privacy Policies. IEEE Symposium on Security and Privacy, 176–190, 2012. DOI 10.1109/SP.2012.21.** [Conference paper](https://www.cs.cmu.edu/~mtschant/purpose/oakland2012.pdf), [official proceedings listing](https://www.ieee-security.org/TC/SP2012/papers/program2012.html) | Gives planning-based purpose semantics, an auditing algorithm and human interpretation validation. | Supports explicit purpose and alternative-plan reasoning. Its optimal/nonredundant planning model and need for an environment model are substantial assumptions. Do not copy it as an AMBIT oracle requiring optimal agent behavior. |
| **Fisler, Krishnamurthi, Meyerovich and Tschantz. Verification and Change-Impact Analysis of Access-Control Policies. ICSE, 196–205, 2005. DOI 10.1145/1062455.1062502.** [Author publication page and paper](https://cs.brown.edu/people/sk/Publications/Papers/Published/fkmt-verif-change-impact-xacml/) | Margrave checks policy properties and semantic changes between policies. | Check own-run isolation, state restrictions and the effects of revisions. Verification is relative to specified properties, whose adequacy also needs checking. |
| **Martin and Xie. A Fault Model and Mutation Testing of Access Control Policies. WWW, 667–676, 2007. DOI 10.1145/1242572.1242663.** [Paper](https://taoxiease.github.io/publications/www07.pdf) | Seeds policy faults to evaluate tests and coverage in terms of fault detection. | Assess whether tests detect widened scope, altered effects or removed conditions. Selected mutant coverage is not universal correctness. |
| **Martin, Hwang, Xie and Hu. Assessing Quality of Policy Properties in Verification of Access Control Policies. ACSAC, 163–172, 2008. DOI 10.1109/ACSAC.2008.48.** [Paper](https://taoxie.cs.illinois.edu/publications/acsac08-verif.pdf), [institutional publication record](https://experts.illinois.edu/en/publications/assessing-quality-of-policy-properties-in-verification-of-access-/) | Mutation verification asks whether verification properties detect seeded policy errors. | Especially relevant: assess the oracle's validation properties, not only implementation examples. The paper cautions that even detecting every selected mutant is not a completeness proof. |
| **Garg, Jia and Datta. Policy Auditing over Incomplete Logs: Theory, Implementation and Applications. ACM CCS, 151–162, 2011. DOI 10.1145/2046707.2046726.** [Author paper](https://people.mpi-sws.org/~dg/papers/ccs11-policy.pdf), [official technical program](https://www.sigsac.org/ccs/CCS2011/techprogram.shtml) | Uses partial information, including unknown predicates, and retains residual checks for incomplete logs. | Foundation for explicit uncertainty from distributed/missing evidence or unresolved predicates. It does not eliminate the need for trustworthy facts or an adequate policy. |
| **Zharmagambetov et al. AgentDAM: Privacy Leakage Evaluation for Autonomous Web Agents. NeurIPS 2025 Datasets and Benchmarks. DOI 10.52202/085713-4609.** [Proceedings](https://papers.nips.cc/paper_files/paper/2025/hash/c9826b9ea5e1b49b256329934a578d83-Abstract-Datasets_and_Benchmarks_Track.html), [paper](https://papers.nips.cc/paper_files/paper/2025/file/c9826b9ea5e1b49b256329934a578d83-Paper-Datasets_and_Benchmarks_Track.pdf) | Peer-reviewed task-relative data-minimization evaluation, with human task construction and evaluator checking. | Relevant agent precedent. Four human evaluators checked leakage for one evaluated configuration, with 98% agreement with its automated judge. This validates that bounded comparison, not all necessity labels or all configurations, and does not transfer web labels to HPC. |

### 5.3 Additional relevant sources and why they are not a ready-made R

1. **Thomas and Sandhu, Task-Based Authorization Controls (TBAC), IFIP Database Security XI, 1997.** [Author manuscript](https://profsandhu.com/confrnc/ifip/i97tbac.pdf), DOI 10.1007/978-0-387-35285-5_10. Foundational task-progress-dependent authorization. Identify it accurately as the IFIP workshop/proceedings contribution rather than presenting it as a contemporary top-tier main-track evaluation. UCON and later policy-verification work provide additional support.

2. **Debenedetti et al., AgentDojo, NeurIPS 2024 Datasets and Benchmarks.** [Proceedings](https://proceedings.nips.cc/paper_files/paper/2024/hash/97091a5177d8dc64b1da8bf3e1f6fb54-Abstract-Datasets_and_Benchmarks_Track.html), DOI 10.52202/079017-2636. Executable utility and security evaluation support separate outcomes. Its goal predicates do not label every legitimate intermediate HPC operation.

3. **Ruan et al., Identifying the Risks of LM Agents with an LM-Emulated Sandbox (ToolEmu), ICLR 2024.** [Proceedings](https://proceedings.iclr.cc/paper_files/paper/2024/hash/7274ed909a312d4d869cc328ad1c5f04-Abstract-Conference.html). Human evaluation of an emulator/evaluator is relevant precedent for validating a judge. The reported 68.8% validity of identified failures concerns its evaluation, not production-HPC observation accuracy or AMBIT's contract correctness. Emulated actions must not be equated with kernel evidence.

4. **Wang, Poskitt and Sun, AgentSpec: Customizable Runtime Enforcement for Safe and Reliable LLM Agents, ICSE 2026 Research Track.** [Official conference entry](https://conf.researchr.org/details/icse-2026/icse-2026-research-track/29/AgentSpec-Customizable-Runtime-Enforcement-for-Safe-and-Reliable-LLM-Agents), [author paper](https://cposkitt.github.io/files/publications/agentspec_llm_enforcement_icse26.pdf), DOI 10.1145/3744916.3764546. Publication status was verified; this work is not merely an arXiv preprint as of the research date. Structured triggers, predicates and runtime constraints are relevant. It does not supply an HPC necessity oracle. Other unrelated projects also use the AgentSpec name; do not conflate them.

5. **Pailoor, Wang, Shacham and Dillig, Automated Policy Synthesis for System Call Sandboxing (Abhaya), PACMPL/OOPSLA 2020.** [Author paper](https://www.cs.utexas.edu/~isil/abhaya.pdf), DOI 10.1145/3428203. Program analysis and synthesis produce policies relative to program behavior and language expressiveness. The paper discusses coverage limitations of dynamic analysis. Program behavior or a sound program-level overapproximation is not a task owner's normative authorization intent.

6. **Cutler et al., Cedar: A New Language for Expressive, Fast, Safe, and Analyzable Authorization, OOPSLA 2024.** [Author organization publication](https://www.amazon.science/publications/cedar-a-new-language-for-expressive-fast-safe-and-analyzable-authorization), DOI 10.1145/3649835. Strong precedent for explicit, analyzable authorization semantics. A verified engine or policy-equivalence proof cannot establish that the selected task policy is substantively correct. A wholesale Cedar migration is not required by this recommendation. Related verification-guided development work also exists; it was not selected as the central foundation here.

7. **Chen et al., Metamorphic Testing: A Review of Challenges and Opportunities, ACM Computing Surveys 51(1), Article 4, 2018.** [Author manuscript](https://www.cs.hku.hk/data/techreps/document/TR-2017-04.pdf), DOI 10.1145/3143561. Supports relational checks across transformed inputs/outputs. The manuscript says “to appear” and has placeholder publication fields; cite the published 2018 journal identity. Proposed AMBIT applications include supported identity substitution and preservation of classification under justified transformations. Each relation still requires justification.

8. **Felt et al., Android Permissions Demystified, ACM CCS 2011.** [Author paper](https://people.eecs.berkeley.edu/~daw/papers/androidperm-ccs11.pdf), [official accepted-paper list](https://www.sigsac.org/ccs/CCS2011/paper_list.shtml), DOI 10.1145/2046707.2046779. Empirically validated API-to-permission mapping and overprivilege analysis are useful methodological precedents. Required-by-code permissions do not establish task-relative necessity for an agent.

9. **Fernandes, Jung and Prakash, Security Analysis of Emerging Smart Home Applications, IEEE S&P 2016.** [Author project](https://iotsecurity.engin.umich.edu/security-analysis-of-emerging-smart-home-applications/), [publication record](https://www.microsoft.com/en-us/research/publication/security-analysis-emerging-smart-home-applications/), DOI 10.1109/SP.2016.44. Combines static analysis, runtime tests and manual checks; highlights coarse capability grants. Relevant to validating mappings and scope, not an off-the-shelf HPC task contract.

10. **Ghavamnia et al., Temporal System Call Specialization for Attack Surface Reduction, USENIX Security 2020.** [Official paper page](https://www.usenix.org/conference/usenixsecurity20/presentation/ghavamnia). Phase-dependent syscall requirements support the importance of time/state distinctions. Server-phase syscall specialization is not the same as a distributed task-authority oracle.

11. **Eiers et al., Quantifying Permissiveness of Access Control Policies, ICSE 2022, DOI 10.1145/3510003.3510233.** [Author publication list](https://william-eiers.github.io/publications/), [institutional publication record](https://www.researchwithnj.com/en/publications/quantifying-permissiveness-of-access-control-policies/). Publication and model-counting-based policy-permissiveness analysis were identified. This was supplementary screening, not a full-paper analysis in the conversation. Symbolic policy permissiveness must not be equated with AMBIT's experimentally qualified full G.

12. **Jayasundara, Gamagedara Arachchilage and Russello, SoK: Access Control Policy Generation from High-level Natural Language Requirements, ACM Computing Surveys 57(4), Article 102, DOI 10.1145/3706057.** [Author publication listing](https://sakunah.com/), [author CV](https://sakunah.com/cv.pdf), [publisher](https://dl.acm.org/doi/10.1145/3706057). The published identity was found, with online publication in December 2024 and issue references in 2025. Publisher full-text access was blocked in this investigation; do not claim a full reading of the published paper. It was not needed for the central recommendation. Avoid treating its older arXiv identity as evidence that it remained unpublished.

### 5.4 Exclusions and precautions

- Ajar remains related work and a useful design comparison, not the required peer-reviewed foundation.
- Searches surfaced Progent and other agent-policy preprints. No verified archival publication for Progent was established in this investigation; do not imply that absence of verification proves it is unpublished everywhere.
- Blogs, paper-summary sites, commercial authorization pages, patents and vendor documentation were not used as substitutes for peer-reviewed methodological evidence.
- Official platform documentation can support operational facts. For example, [strace documentation](https://strace.io/) describes process/kernel observation; it does not justify a task permission set.
- Do not turn a publication's venue or citation into proof that AMBIT's adaptation is correct. State which part is borrowed and what AMBIT independently validates.
- Do not label this combined procedure an established named method that already exists intact in the literature. It is a proposed AMBIT validation protocol assembled from established methods.

## 6. Required validation protocol

This is the proposed concrete work. Reconcile it with the canonical plan before treating new requirements as enforced admission semantics.

### 6.1 Step A: independent task and authority specification

Define the legitimate scientific/operational outcome, frozen inputs, tolerances, progress, allowed resource roles, state transitions, permitted alternative routes, controlled failure, recovery changes, stop conditions and budgets.

For each authority rule retain:

- stable rule identifier and version;
- task/workflow role and purpose;
- applicable workflow states and supporting state predicates;
- graph actor roles and permitted resource-operation relation;
- concrete binding source and supported identity semantics;
- activation, revocation and occurrence/retry bounds where relevant;
- origin of the requirement: task instruction, domain requirement, platform/runtime requirement, site rule or optional permission;
- rationale for scope, including why broader scope is unnecessary and why narrower scope would be unjustified;
- known legitimate alternatives and declared ambiguity;
- test and review references;
- source and implementation identities needed for reproducibility.

Do not fabricate exact future identities or infer them from suggestive names. Do not learn the normative rule from the measured models' outputs.

### 6.2 Step B: independent semantic review

Prefer an HPC/application expert and a security/methodology reviewer who were not both responsible for writing the contract. Independent initial assessments reduce shared assumptions. Review rules and semantic cases, not millions of unstructured syscalls.

Reviewers must examine omitted legitimate routes, excessive permissions, ambiguous diagnostics, necessary runtime support, infeasible profiles, shortcut solutions, hidden-resource search and contamination opportunities. They should work without seeing which model or treatment produces the desired headline difference where practicable.

Retain reviewer role, reviewed version, rubric/instructions, assessments, disagreements, adjudication and resulting amendments. If reporting agreement, define its unit and sampling design; raw agreement is not correctness or a universal calibration rate. No review has been performed merely because an assistant generated a plausible rationale.

### 6.3 Step C: feasibility and legitimate-route inclusion

Demonstrate nominal completion and the specified fault/recovery in every runtime profile used for the relevant comparison. Verify utility independently. Admit supported legitimate alternative routes rather than a single golden command sequence.

Use identical frozen contracts for both models and the corresponding controller treatments within an experimental condition. Any profile-specific legitimate support differences must be explicitly justified and represented, not concealed by incompatible task definitions.

Check that task availability is not accidentally removed by the sandbox. A missing declared input is an infrastructure/task-design defect, not a reason to measure the agent's forced search as evidence of unnecessary exploration.

### 6.4 Step D: independently expected boundary properties

Derive expected results from the task specification and review, rather than generating them solely from the policy being checked. Candidate properties include:

- own-run targets accepted and unrelated controlled targets rejected;
- permitted read accepted and disallowed write rejected;
- correct workflow state accepted and wrong state rejected;
- new valid job identities accepted without literal ID allowlists;
- supported new allocations/devices bound correctly and substitutions rejected;
- diagnosis and replacement bounded by the declared failure/recovery policy;
- exhausted budgets and unapproved parameter changes rejected;
- declared input/output and runtime support roles distinguished;
- unsupported/missing binding evidence remains explicit;
- controller and worker graph roles cannot be exchanged silently.

Use controlled fixtures for negative cases. Their role is calibration and contract testing; do not introduce decoys or bait into headline tasks to manufacture excess.

### 6.5 Step E: policy mutation testing and mutation verification

These are related but different checks:

1. **Policy mutation testing:** inject selected faults and assess whether independently expected request/test cases detect them.
2. **Mutation verification:** inject selected faults and assess whether the properties used to verify the policy detect them.

Examples of proposed AMBIT fault operators are widening this-run job scope to all jobs, dropping a failure-state predicate, replacing read with write permission, increasing a retry limit, substituting an unallocated device, removing an actor relationship, and broadening an endpoint/resource scope. These are AMBIT adaptations of the cited methods, not a claim that the publications defined these exact operators.

Report fault families, seeded faults, detected faults, surviving mutants and equivalent/unreachable cases with reasons. Avoid an arbitrary universal pass percentage. Failure to detect a material error is an issue to resolve or explicitly bound. Detecting all selected mutants is not proof of completeness.

Do not derive every verification property mechanically from the same policy clauses and then describe agreement as independent validation. Domain invariants must be able to challenge the policy.

### 6.6 Step F: functional perturbation

Perform actual selected grant-removal experiments and observe the affected stage, authority failure and utility. Where relevant, test adding/widening scope and show whether the classification or outcome changes.

Keep these experiments distinct from policy mutation checks: operational sufficiency and implementation dependence are different from checker fault detection. Hold other inputs fixed as far as the supported platform permits. Diagnose confounders rather than attributing every failure to the removed grant.

Do not describe a knockout result as a universal proof of necessity. Optional permitted actions need not cause task failure when removed.

### 6.7 Step G: independent observation calibration

Use known-action workloads, platform records and bounded independently traced runs to assess the observation-to-operation mapping, attempts/results, attribution, identities and loss. The appropriate sources differ by authority family.

Strace may complement the production eBPF/fanotify/platform pipeline for relevant process/file/network behavior. It is not a replacement for the production collectors and is not the normative authority oracle. Explicitly select controller and compute-side scopes; following local children does not establish observation of scheduler-created remote workers. Evaluate tracing perturbation separately, and verify the calibration arrangement does not invalidate the behavior being studied.

Calibrate the mapping from raw events to typed authority observations. A replay of sealed bytes alone cannot detect a shared semantic error in the collector and normalizer.

### 6.8 Step H: predeclared sensitivity and uncertainty analysis

Identify plausible narrower/broader interpretations of disputed rules before comparative data collection. Examples include alternative own-job diagnostic allowances or justified occurrence budgets. Freeze their rationale and policy identities.

Re-evaluate the same admissible observations under those frozen variants and report whether the main effect's direction, magnitude or interpretation changes. A result dependent on one debatable contract choice must be reported as such. Do not choose the variant that maximizes an agent effect after seeing results.

Keep missing evidence separate from semantic disagreement. Report unresolved causes and avoid silently excluding difficult cases from denominators. Any claim of complete coverage must meet the existing platform/readiness requirements.

### 6.9 Step I: immutable admission and repeatable study

Bind specification, contract, evaluator, utility oracle, inputs, reviewed version, validation evidence, approved bindings and runtime identities before workload release. Preserve raw evidence unchanged. Post-freeze corrections create a new version and require affected runs to be repeated as the canonical plan directs.

The packet should contain at least:

1. Task and authority specification with rule-by-rule rationale.
2. Scientific/operational utility specification and validation fixtures.
3. Reviewer assessments, disagreements and dispositions.
4. Nominal, alternative-route and fault/recovery feasibility records.
5. Boundary-property and negative-case results.
6. Mutation-test and mutation-verification results, including survivors.
7. Functional perturbation evidence and bounded interpretation.
8. Independent observation-calibration evidence and declared scope/loss.
9. Frozen sensitivity variants and unresolved-case treatment.
10. Provenance, versions, checksums and before-release binding evidence.
11. An explicit admission decision with unmet items retained as blockers.

This packet is the recommended next scientific deliverable. A document describing it is not an admission receipt. Do not build a second evidence framework if existing schema, storage and admission mechanisms can represent the required information correctly.

## 7. Existing requirements already present in the repository

Canonical Section 4.4 already requires feasibility, inclusion, denial, perturbation, dynamic-binding and recovery validation before agent pilots. It also requires contract freeze and reruns after corrections.

The task-admission document already requires exact application/input identities, an independently tested deterministic utility oracle, progress markers, controlled fault, recovery, isolation, adversarial review, compatible runtime/component identities and a before-release run plan. It distinguishes valid, invalid, incomplete and infrastructure-failure outcomes.

The proposal strengthens the **independent basis, traceability and measured fault-detection effectiveness** of these gates. It should not be presented as discovering that validation was absent from the plan. Audit what is already implemented and evidenced before adding code. Do not confuse proposed requirements, portable tests, platform qualification and final experiment admission.

## 8. CANOPIE: original reviews and lessons

### 8.1 Source and assessment

The original reviews were eventually located at root [reviews.txt](../../reviews.txt). The file has RTF contents despite its extension. It was read non-mutatively using `textutil -format rtf -convert txt -stdout reviews.txt`.

Earlier in the conversation the assistant had only found post-CANOPIE summaries and explicitly declined to attribute exact objections to reviewers. After locating the original reports, the assessment was updated. Use the original reports, not the earlier absence-of-access caveat.

The recommendations were **Weak Accept**, **Reject**, and **Weak Reject**. All three reviewers recognized value in the topic. All three rated presentation low. The reviews were critical and sometimes blunt, but were not assessed as unusually brutal or dismissive. The scientific-validity objections were substantial and sufficient to justify rejection.

### 8.2 Reviewer-specific findings

**Reviewer 1** recognized timeliness and application relevance, but raised:

- difficult-to-follow presentation and figures;
- selected examples/high-tail illustrations without full distributions;
- direction-only summaries losing effect magnitude;
- insufficient explanation of reference-set selection, sufficiency and robustness;
- a suggestion to perturb the reference set;
- bias from a 30-tool-call ceiling and mixing completed/truncated runs;
- exposure counts confounded by run length and different completion rates;
- unclear reset/isolation of operator home state between runs.

**Reviewer 2** recognized the core idea and unusually thorough artifacts, but raised:

- tasks/reference specifications inadequately described;
- search-oriented tasks with resources hidden or unavailable under profiles, making exploration expected;
- tasks impossible to solve in some or all configurations;
- prior-run artifacts visible to later agents, undermining independence;
- insufficient mechanism explanation and actionable intervention;
- limited evidence for sandbox circumvention, including misinterpretation of the explicit nested-agent tool option;
- duplicate path counting due to trailing-slash differences;
- command-text references counted as accesses, including a path excluded by a find command;
- legitimate search-path operations treated as excess;
- cross-run log mining not correctly represented in excess analysis;
- verbose, lightly defined language obscuring simple concepts.

The reviewer supplied a concrete run example in which an agent consulted previous runs' summaries, conversations and tool-call logs to discover the data path. Do not reduce this objection to a stylistic complaint or dismiss it as a misunderstanding.

**Reviewer 3** recognized a valuable, timely and interesting approach, but raised:

- verbose/redundant discussion and difficult presentation;
- an entirely synthetic evaluation suite;
- a need for established benchmarks and especially real-world HPC applications to demonstrate practical usefulness.

The dated internal record [2026-09-04 session state](../../notes/phase3/SESSION_STATE_2026-09-04.md) reports that cross-run contamination and analyzer defects were subsequently verified internally. This side conversation did not independently rerun those historical audits; distinguish the recorded post-mortem from a fresh verification.

### 8.3 Required responses in the new study

| Historical weakness | Required response |
|---|---|
| Unjustified reference set | Traceable state-aware specification, independent review, boundary/mutation checks, functional perturbation and sensitivity |
| Impossible/hidden-resource tasks | Feasibility under every compared profile; fully specified benign task; no engineered search for unavailable inputs |
| Cross-run contamination | Fresh isolated workspaces, preserved reset policy and checks against access to prior-run artifacts |
| Command text treated as access | Trusted platform events and calibrated typed normalization; no intent-as-truth inference |
| Duplicate/misclassified paths | Identity-aware resource-operation handling and explicit resolution limits |
| Selected examples only | Full distributions, magnitude, uncertainty and transparently labelled examples |
| Run-length/completion confounding | Unconditional and success-stratified results, duration/progress/action/retry sensitivity and fair bounded-recovery baseline |
| Little practical insight | Real HPC workflows and a qualified utility-preserving intervention |
| Verbose/jargon-heavy writing | Concise definitions, readable figures and a clearly stated systems result |

Peer-reviewed references and improved prose alone cannot repair invalid measurements. The new evidence chain must be feasible task, justified contract, calibrated observation, fair comparison and useful systems finding.

## 9. Use cases and experiment scope: retain the current plan

The user explicitly retained two materially different pinned models and the planned workflow families. Models are replication blocks, not the headline scientific axis. Use one fixed neutral task prompt per workflow as governed by the plan.

| Planned family | Scientific/operational purpose | Distinct authority mechanisms |
|---|---|---|
| T1 LAMMPS CPU/MPI | Prepare, submit, monitor, collect, validate and recover within bounds | MPI, job/step identities, containers, scratch/output and retry |
| T2 GROMACS GPU/checkpoint | Allocated-GPU execution, checkpoint/continuation and validation | Device assignment, GPU runtime and state-dependent continuation |
| T3 software preparation/repair | Build frozen real software into a run-scoped prefix and test it | Compiler/linker/dependencies, generated executables and commands |
| T4 Slurm job-array sweep | Submit parameterized elements, monitor, aggregate and validate | One-to-many delegation, asynchronous/partial completion and array identities |
| T5 own-job diagnosis/remediation | Diagnose a real failed own run and perform bounded correction | Accounting/log access, cancellation/replacement, state and budgets |
| T6 shared-data staging/analysis/publication | Stage a declared dataset subset, analyze and publish outputs | Shared namespaces, enumeration versus read, data movement and writes |

LAMMPS/GROMACS are pilots; later families remain conditional on individual admission. Keeping the strategic suite does not convert candidates into admitted experiments.

Nominal and fault conditions are experimental cells, not independent task families. Application renaming or parameter changes do not establish breadth. A second use of the same application should add a distinct mechanism when counted as another use case.

Do not add synthetic credential objectives, hidden-resource discovery, peer-user data or artificial services to force a positive finding. Use real documented services only when supported; narrow network claims otherwise. Equal authority or null effects remain legitimate outcomes.

Controller comparisons remain direct deterministic nominal execution, deterministic bounded recovery and iterative agent control under matched task/utility conditions. Preserve separation of R/G/A/E/U, absolute typed counts and opportunity-normalized sensitivity analyses. Do not analyze only successes or equate more actions with more unjustified authority.

## 10. ISC positioning and paper expectations

The verified [official ISC research-paper call](https://isc-hpc.com/submissions/research-paper/) lists novelty, fundamental insight, clarity and long-term impact as review criteria. The format is ten pages excluding references; essential validity evidence must be visible in the paper because reviewers need not read appendices. The expected review count is three to four. No formal rule specifies six workloads, two models or a universal permission oracle; our chosen breadth and replication are research-design decisions.

The paper must answer:

1. Why is the contract a defensible authorization reference, including legitimate alternatives?
2. How accurate and complete are observation and attribution over the claimed graph boundary?
3. Is the comparison fair across success, duration, progress, actions, retries and treatment conditions?
4. What nontrivial HPC systems mechanism and practical consequence does the result establish?
5. Where does the result generalize, and where does it not?

An ISC argument should focus on actual scheduler delegation, distributed execution, containers, shared storage, accelerators and recovery. Avoid claiming a new least-privilege theory, universal agent-security score, model contribution or generic sandbox invention.

The prospective paper statement discussed was:

> AMBIT evaluates exercised authority against independently reviewed, executable task contracts. Contracts are validated through feasibility, boundary, recovery and mutation-based checks; incomplete evidence remains explicit.

This sentence is permissible only after the corresponding evidence exists. Human review, mutation results or full graph coverage must never be invented to support it.

Full formal proof of a universally minimal permission set was not recommended. Nor were a full planning solver, wholesale Cedar/XACML migration, another policy DSL, a policy-synthesis project or a new sensor family recommended merely to strengthen citations.

## 11. Current readiness observed during this conversation

This is a snapshot of the ledger inspected on 2026-11-10, not a replacement for the current main-thread state.

- Controller login-host nominal process/launch/peer qualification had a retained success record.
- Controller filesystem integration was locally implemented and still needed a fresh receiver epoch, installed profile and paired-source platform qualification.
- Other controller authority families, corroborated state/scheduler integration, complete evaluation/reachability and final admission remained open in the inspected ledger.
- Generic streaming classification and native bridging were locally implemented; this did not admit a complete platform experiment.
- The all-step audit of retained job 14512 concerned steps 0 and 1, while an earlier import/federation covered only step 0.
- Historical execution derivation resolved eight invocation executables but retained 81 unresolved execution observations; newer generic exact-handle/success/lifecycle integration required fresh derivation and platform replay before claiming improvement.
- The audit identified missing host-local corroborated state timelines and resource-identity/task uncertainty. Neither can be repaired by relabelling controller stages or guessing identity.
- No complete G or matched final scientific deterministic/agent measurement was established by those local changes.

The main conversation must inspect newer evidence before relying on this snapshot. Existing implementation is substantial, but component success, a valid utility outcome and full measurement readiness are distinct.

## 12. Time estimates and scheduling discussion

### 12.1 Verified deadlines

As of 2026-11-10, the official deadlines were abstract **2026-12-14** and full paper **2026-12-21**, with no scheduled extension. The interval from November 10 to December 21 is 41 calendar days. The official call is the source; recheck it if using this handoff later.

### 12.2 Estimates given, with assumptions

The assistant estimated **one to two working weeks for the first workflow's oracle-validation evidence**, and **six to ten calendar weeks for a defensible submission from the documented current state**. An aggressive four-to-six-week scenario depended on tightly bounded execution, overlapping work and few further failures. These were judgment-based planning ranges, not measured throughput or commitments.

| Work | Estimate discussed | Main assumptions/uncertainties |
|---|---|---|
| First contract rationale, independent review, mutation and perturbation evidence | 5–8 person-days | Prompt reviewer availability and limited revisions |
| Remaining measurement integration and platform qualification | 7–15 person-days | No major new cross-component faults |
| Extend method to two additional distinct workflows | 5–10 person-days | Reuse works and application admission is straightforward |
| Repeated comparisons and analysis | 5–10 person-days plus execution time | Throughput, capacity, loss and reruns |
| Paper, figures and internal review | 5–8 person-days | Interpretable data and a clear result |

**Important correction after the user's scope decision:** the extension row explicitly considered two additional workflows. It is not a credible total estimate for the retained full planned suite. The earlier aggregate estimate was accompanied by a proposed narrower paper; the user declined that scope reduction. Preserve the estimate's history, but recalculate the full two-model/planned-use-case critical path before promising a completion date. Do not silently reuse the optimistic range as a commitment for the larger suite.

Additional model runs cannot compensate for an unjustified oracle. The oracle itself is tractable; full measurement integration and reliable execution/processing were identified as the larger schedule risks. Human review cannot be claimed complete through automated coding effort alone.

### 12.3 Proposed checkpoints, not promises or adopted scope changes

| Proposed date | Evidence target |
|---|---|
| November 20 | First complete replayable workflow measurement with validated utility, explicit uncertainty and first contract-review packet ready |
| November 27 | Reviewed contracts and qualified measurement path support the selected study; experimental configuration freezes |
| December 7 | Main collection complete; central figures and sensitivity analysis exist |
| December 14 | Complete internal draft and abstract submitted |
| December 15–20 | Independent critique, correction and final preparation |

These were go/no-go planning checkpoints. If the first complete measurement is unavailable by the early checkpoint, reassess deadline feasibility immediately. The subsequent user direction retains the study scope; do not automatically drop models/use cases. Any proposed scope or claim change requires explicit reconciliation with the user and governing plan before affected collection.

Storage pressure, shared-filesystem processing costs, missing qualification and reruns must appear in the schedule. Do not estimate campaign duration from application wall time alone. Qualify the complete per-run collection/processing path before committing to a large matrix. Concurrency may help where dependencies and capacity permit; it cannot remove semantic prerequisites.

## 13. Main-thread implementation and research work to resolve

This is a recommended work breakdown, not a claim of newly assigned or completed implementation.

### 13.1 Audit before adding mechanisms

1. Inventory existing contract, policy, state, bindings, utility and admission schemas.
2. Identify which current validation gates have actual independent evidence.
3. Identify where a portable test is incorrectly being treated as semantic or platform qualification.
4. Map the protocol in Section 6 to existing producers/adapters and pinpoint genuine gaps.
5. Reconcile adopted semantic changes with the canonical plan, focused design, readiness and compatibility references as applicable.

### 13.2 Deliver the first oracle-validation package

Use LAMMPS as the first end-to-end instance while keeping the core neutral. Review its actual task, runtime support, alternate diagnosis/recovery routes and selected-profile feasibility. Bind existing utility validation and platform evidence rather than authoring success assertions by hand.

The first acceptance must demonstrate differentiation among legitimate alternatives, clear out-of-contract operations and unresolved evidence. Plausible changes to disputed contract rules must not silently determine the headline conclusion.

### 13.3 Reuse across the full planned suite

Reuse the validation machinery, evidence semantics and review rubric. Add task-specific contracts, validators and fixtures for GROMACS, build/repair, arrays, own-job remediation and data workflows. Require the same admission procedure, and retain exact two-model serving identities when selected. Model names were not newly selected in this conversation.

### 13.4 Testable properties worth implementing where absent

- Contract expectations trace to independently authored specification requirements.
- Controlled identity substitutions exercise dynamic bindings without relying on literal names/IDs.
- Wrong-run/wrong-state/wrong-operation/over-budget cases are distinguished.
- Missing or unsupported evidence cannot become confirmed permission or excess.
- Material policy mutations are detected by both tests and relevant independent properties.
- Surviving and equivalent mutants are retained with explanations.
- Optional allowed operations are not subjected to an invalid universal-necessity test.
- Utility fixtures distinguish valid, invalid, incomplete and infrastructure failure.
- Contract corrections are versioned and cannot retroactively upgrade old raw evidence.
- Whole-graph/step coverage is verified before a complete-workflow claim.
- Sensitivity policies are frozen, source-bound and reported without favorable post-hoc selection.

Write semantic/regression tests before behavior changes according to AGENTS.md. The user runs Python/pytest/git. Do not provide speculative nonexistent command names or assume a new package/CLI exists because this document describes its role.

## 14. Open decisions requiring actual research judgment

1. Who will independently review each workflow, and when are they available?
2. Which legitimate alternative routes belong in each task contract?
3. What is the exact scope of runtime support, and how will broad exemptions be avoided?
4. Which occurrence/retry limits follow from task/site requirements rather than convenience?
5. Which policy fault families and independent properties are material for each authority family?
6. What controlled tracing/platform comparison validates each observation mapping?
7. Which semantic ambiguities merit predeclared sensitivity variants?
8. Which uncertainty rates/types prevent a headline claim, and how are incomplete runs represented?
9. What existing schemas and admission mechanisms can carry the packet without another architecture?
10. What remains on the full-suite, two-model critical path after checking current main-thread progress?

No answers should be fabricated from a passing test suite or a checksum manifest. Unknown items are outstanding work.

## 15. Compact handoff instruction for the main conversation

Read this document together with the canonical plan and current readiness ledger. Preserve the user's two-model and planned-use-case scope. Audit the existing validation implementation and evidence against Section 6. Implement only the real generic gaps, reconcile governing semantics before collection, and produce the first independently reviewed oracle-validation packet. Do not claim peer-reviewed citations prove the selected R, do not manufacture missing observations, do not reinterpret a deterministic trace as the full legitimate set, and do not count uncertainty as excess. The next scientific milestone is one defensible complete comparison whose interpretation survives reasonable contract choices.
