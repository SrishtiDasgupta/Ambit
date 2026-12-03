# ISC paper writing guide

Status: binding working convention for this manuscript. This file governs how the
paper is drafted and revised; it is not part of the submitted paper and does not
authorize any scientific claim.

The guide was prepared before drafting the introduction. It is based on close reading
of pre-2022 HPC systems papers, emphasizing papers recognized by their communities
as influential or outstanding. The purpose is to learn their argument construction,
not to imitate individual wording or dated stylistic habits.

## Reading corpus

The core sample covers different periods, venues, and kinds of systems contribution.

| Venue | Paper | Why it is in the sample |
|---|---|---|
| SC 2002 | *An Overview of the BlueGene/L Supercomputer* | SC Test of Time Award; architecture paper |
| SC 2005 | *A Power-Aware Run-Time System for High-Performance Computing* | SC Test of Time Award; runtime and measurement paper |
| SC 2012 | *Legion: Expressing Locality and Independence with Logical Regions* | influential programming-model and runtime paper |
| SC 2017 | *Charliecloud: Unprivileged Containers for User-Defined Software Stacks in HPC* | directly relevant HPC systems/security paper |
| HPDC 1997 | *Forecasting Network Performance to Support Dynamic Scheduling Using the Network Weather Service* | selected by HPDC among its influential first-20-year papers |
| HPDC 1998 | *Matchmaking: Distributed Resource Management for High Throughput Computing* | selected by HPDC among its influential first-20-year papers |
| HPDC 2001 | *Condor-G: A Computation Management Agent for Multi-Institutional Grids* | selected by HPDC among its influential first-20-year papers |
| HPDC 2003 | *Dynamic Virtual Clusters in a Grid Site Manager* | selected by HPDC among its influential first-20-year papers |
| HiPC 2019 | *Distributed Relational Algebra at Scale* | HiPC Best Paper; large-scale implementation and evaluation |
| HiPC 2019 | *uMMAP-IO: User-level Memory-mapped I/O for HPC* | HiPC Best Paper; systems and I/O work |
| ISC 2020 | *Load-Balancing Parallel Relational Algebra* | Hans Meuer Award; mechanism-driven argument |
| ISC 2021 | *A Performance Analysis of Modern Parallel Programming Models Using a Compute-Bound Application* | Hans Meuer Award; controlled comparative study |

The sample is not evidence that every paper uses one house style. It deliberately
includes architecture, resource management, runtime, container, I/O, and comparative
evaluation papers so that repeated habits can be separated from paper-specific choices.

Use Pasqualoni et al.'s *PICO* as a guide to building an argument throughout the paper.
On page 8, the authors first establish what two broadcast schedules have in common.
Once the reader understands why the usual cost model treats them alike, the arrows
in Figure 8 show the difference in the order of long-distance transfers.
Introduce AMBIT comparisons with the same care. Open with a declarative system
fact that follows from the preceding paragraph. Establish what the operator can
already infer before asking the reader to interpret a figure. Follow one input or
computational step far enough to explain what the additional observation establishes.
A motivating case illustrates a mechanism. The comparison with prior work establishes
the research gap, and repeated trials support claims about recurrence.
[Pasqualoni et al., *PICO*, p. 8](https://spcl.inf.ethz.ch/Publications/.pdf/2026_pico.pdf#page=8)

## Main finding: the argument is mechanical, not promotional

Strong systems introductions usually form the following causal chain:

1. State a concrete change or condition in the target system.
2. Explain the technical consequence of that condition.
3. Identify the assumption in existing systems that no longer holds.
4. State the resulting systems problem in operational terms.
5. Introduce one central abstraction or design decision.
6. Explain why that decision addresses the identified mechanism.
7. State what was built and how it was evaluated.
8. Give the principal result, with its scale and comparison, when results are available.
9. List only the contributions that the rest of the paper actually proves.

The sequence is not a rigid paragraph template. Its important property is causality:
each claim creates the need for the next one. A paragraph should not exist merely to
sound important.

## Paragraph construction

Each paragraph has one argumentative job. Its first sentence states that job in terms
of a system fact, limitation, design decision, or finding. The remaining sentences do
one or more of the following: explain the mechanism, give a concrete example, bound
the claim, or connect it to the next paragraph.

Use this paragraph test:

- The first sentence should still be informative when read alone.
- Every later sentence should have an identifiable relationship to the first.
- The final sentence should either close the point or create a specific unresolved
  question; it should not end with a generic statement of importance.
- If a paragraph contains two independent claims, split it.

The papers often repeat a key noun rather than replacing it with elegant synonyms.
This is useful. Terminological consistency is more important than literary variety.

## Sentence construction

Preferred sentence properties:

- Put the actor or system component near the beginning: the scheduler allocates,
  the controller submits, the sensor observes, the experiment measures.
- Give a sentence one main claim. A qualification may narrow that claim, but a second
  claim normally deserves another sentence.
- Use active voice for our choices and actions: "we define," "we compare," and "we
  measure." Use the system name for implemented behavior. Passive voice is acceptable
  when the actor is irrelevant, especially in experimental procedure.
- Prefer concrete verbs over noun-heavy constructions: "Slurm launches the step" is
  clearer than "step launch is performed through Slurm."
- Express causal relations explicitly with words such as *because*, *therefore*,
  *however*, and *as a result*. Use them only when the stated relation is actually
  causal or contrastive.
- Keep conditions beside the claims they limit. Do not make a broad claim and repair
  it several sentences later.
- Use present tense for definitions, system behavior, and what the paper shows. Use
  past tense for experiments that were performed. Use future tense rarely.
- Prefer a short definition followed by an example over a dense definition containing
  every edge case.

Long sentences are not forbidden. The successful long sentences in the corpus have
visible internal logic: a condition, a mechanism, and a consequence. Length caused by
stacked adjectives, parenthetical caveats, or lists of loosely related claims is not
acceptable.

## Scientific manuscript register

Write for a reviewer of a peer-reviewed HPC systems paper from the first draft.
The opening paragraph should state a concrete system condition whose technical
consequence motivates the study. Give each paragraph a substantive claim and make
its significance explicit through the mechanism, the evidence, or the decision it
supports. Use direct syntax and established technical vocabulary. Give the same
attention to precision in the introduction and captions as in the methods.

The following examples illustrate how to express different kinds of claims when
the stated conditions or evidence apply.

- **Mechanism.** “In the staged route, the controller retrieves archive inputs on
  the submission host, and Slurm tasks read the staged files from the shared file
  system.” Specify the operation at each host and the resource through which the
  stages exchange data.
- **Measured outcome.** “Independent validation confirmed that both routes met the
  same numerical acceptance criteria.” State what the validator established and
  identify the criterion used to judge completion.
- **Instrument capability.** “AMBIT links a successful file open to the Slurm task
  whose process performed it.” State the relation the instrument establishes and
  name the observation on which it depends.

## Terminology and experimental labels

Use descriptive names for experimental settings in the manuscript, including in
figures, captions, and tables. Introduce a setting by describing what it permits
before naming its implementation. Use “project bind mount present” and “project
bind mount omitted” once readers know what those settings let workers access.
Keep identifiers such as A and D in run plans and retained evidence. When a
reader needs to reproduce a comparison, map each descriptive name to its run
identifier and exact configuration in the experimental methods or artifact.
When multiple controls vary, identify each control and its setting.

Use established HPC and computer science terms at the level they describe.

- **Scientific task** means the computation the user requests, such as
  computing daily temperature anomalies.
- **Workflow** means the coordinated operations that carry out the task, such
  as acquiring inputs, submitting work, executing the computation, and
  validating its output.
- **Trial** means one experimental attempt under specified conditions. A trial
  can end before submission or issue multiple job submissions.
- **Slurm job** means the unit of work submitted to Slurm. A job step executes
  within a job allocation. Use **Slurm task** when referring to a unit of
  process launch by Slurm. Use **process** for an operating-system process and
  **MPI rank** for its rank within an MPI communicator.

Name the unit in every reported count. For example, “Ten trials began, and nine
produced a Slurm job.” Define a specialized term near its first use and use it
consistently in prose and figures. In a motivation example, give the reader the
scientific task, the changed setting, and its consequence. Put the full
configuration and experimental procedure in the methods.

## Scientific semantics

Every important sentence must be identifiable as one of the following:

- an externally supported fact;
- a definition made by this paper;
- a design decision and its rationale;
- an observation from the evaluation;
- an inference from named observations; or
- a limitation or boundary.

Do not allow these categories to blur. In particular:

- Motivation is not evidence.
- A plausible mechanism is not an observed result.
- Controller intent is not platform behavior.
- A successful task does not prove that every intermediate operation was required.
- Absence from the trace does not prove impossibility or absence outside the qualified
  observation boundary.
- An implementation feature is not automatically a research contribution.

Claims should follow a visible ladder: observation, interpretation, implication. If a
sentence jumps directly from observation to a large implication, state the missing
reasoning or reduce the claim.

## Scope lock and review discipline

The paper has a fixed research scope. Review is meant to make that argument more
correct, legible, and defensible; review must not silently enlarge the work.

The following items form the scope lock once agreed:

- the research question;
- the unit of measurement;
- the system and trust boundaries;
- the threat model and excluded actors;
- the comparison being made;
- the admitted workloads, platform, and evidence boundary;
- the meaning of each reported quantity; and
- the strength and domain of the claims.

Changing any of these is a research decision, not a prose edit. A reviewer or drafting
assistant may identify a possible change, but must present it separately with its cost
and must not incorporate it without an explicit author decision.

Reviews must classify every proposed change as one of four kinds:

1. **Correctness required:** the current text is false, internally inconsistent, or
   unsupported within the agreed scope.
2. **Clarity required:** two reasonable readings would materially change the meaning
   of an in-scope claim.
3. **Readability improvement:** the same meaning can be conveyed more directly or with
   less cognitive load.
4. **Scope expansion:** the proposal adds a new adversary, platform, workload,
   guarantee, research question, experiment, comparison, or evidence obligation.

Only the first three categories belong in an ordinary revision. Category four must
remain outside the manuscript unless the author deliberately changes the scope.

Do not manufacture ambiguity. A sentence needs clarification only when a reasonable
domain reader could adopt a materially different interpretation. The mere possibility
of an adversarial or highly literal reading is not enough. Do not add qualifications
for interpretations that contradict definitions already given in the paper.

Do not manufacture limitations. Include a limitation only when it changes how a reader
should interpret the principal result, its validity, or its applicability inside the
stated scope. The following do not automatically require manuscript text:

- every system, workload, model, or attack not evaluated;
- every future extension of the implementation;
- a guarantee the paper never claims to provide;
- an alternative research question outside the scope lock; or
- a hypothetical objection already excluded by the threat model or observation
  boundary.

Limitations should normally be stated once, at the narrowest useful location. Do not
repeat the same qualification in the introduction, design, evaluation, discussion,
and conclusion merely to make the paper sound cautious.

Before adding a counterargument, require all three conditions:

1. a reasonable reviewer is likely to raise it;
2. it targets a claim the paper actually makes; and
3. leaving it unanswered would materially weaken that claim.

If any condition fails, do not add the counterargument. If all hold, answer it with the
smallest necessary change: a corrected claim, one definition, one piece of evidence,
or one bounded limitation.

Clarification should usually replace text rather than accumulate after it. When a
sentence is unclear, rewrite the sentence. When a paragraph contains hidden
assumptions, restructure the paragraph. Do not append defensive sentences until every
possible interpretation has been discussed.

An ordinary review must not increase manuscript length unless it adds necessary
evidence or replaces a genuinely missing part of the argument. For clarity changes,
the default expectation is equal or lower word count.

## Terminology

Use established HPC and systems terms whenever they express the idea accurately.
Introduce a new term only when it provides compression that will be used repeatedly
or marks a genuinely new concept.

For every manuscript-specific term:

1. Give the ordinary-language idea first.
2. State an operational definition: what is included, excluded, and measured.
3. Introduce the short name only after the definition.
4. Use exactly that name afterward.

Repository vocabulary is not automatically paper vocabulary. Terms such as
"repeated-run envelope," "runtime profile," "admission," "qualification," and
"evidence package" must either be replaced with ordinary systems language or defined
operationally before use.

Maintain the following distinctions throughout the paper:

- controller, scheduler, job, allocation, job step, compute node, MPI rank, process,
  and container invocation;
- permission, reachability, attempted operation, successful operation, and task
  outcome;
- task contract, observation boundary, and enforcement policy;
- operation, resource, event, and aggregated measurement;
- logical workflow relationship and operating-system parentage.

Do not alternate among "agent," "controller," "workflow," and "system" when the
actor matters. Name the actor that performed or initiated the operation.

## Notation

Notation is introduced to remove ambiguity or compress reasoning, not to make the
work appear formal.

- Explain the object in prose before assigning a symbol.
- Introduce a symbol only if it is used repeatedly in definitions, algorithms, or
  analysis.
- State the type or domain of the object and the meaning of its indices.
- Keep one symbol for one concept across the paper.
- Put equations near the claim they support and interpret them immediately afterward.
- Use examples to test whether a formal definition matches the operational system.
- Do not put formal notation in the introduction unless the reader needs it to
  understand the research question or principal result.

## Evaluation writing

The better papers make the evaluation read like a sequence of questions rather than
a tour of plots.

For each experiment, state in this order:

1. the question or hypothesis;
2. the comparison and what is held constant;
3. the workload, platform, and measurement boundary needed to interpret it;
4. the metric and why it answers the question;
5. the result, including uncertainty or variation where applicable;
6. the mechanism supported by the data; and
7. the limit of the conclusion.

Describe the result before offering the explanation. Distinguish a mechanism measured
directly from one merely consistent with the data. Report negative and null results in
the same factual style as positive results.

Figures should carry an argument. A caption must say what is being compared and the
main fact the reader should see, without claiming more than the figure establishes.

## Contributions

A contribution is a new idea, method, system capability, dataset or evaluation result
that the paper substantiates. Engineering effort is supporting evidence unless it
creates a generalizable capability or enables a measurement that was previously not
possible.

Contribution bullets should:

- begin with the object contributed, not an adjective;
- state the new capability or knowledge;
- identify the relevant scope;
- avoid repeating the same contribution as model, implementation, and evaluation;
- avoid "first" unless the literature search can defend the exact claim; and
- avoid promising results that are still pending.

## Patterns to avoid

These patterns are common in synthetic prose and weaken systems arguments:

- a grand opening about a broad technological transformation;
- several paragraphs of importance before naming the technical problem;
- repeated "not merely X, but Y" or "from X to Y" constructions;
- ornamental triads and long adjective strings;
- calling every distinction "fundamental," "critical," or "key";
- vague subjects such as "this," "it," or "the approach" when several antecedents
  are possible;
- invented umbrella terms introduced before the underlying phenomenon is clear;
- citations attached to an entire paragraph containing several different claims;
- roadmap prose that substitutes for a contribution or result;
- claims of completeness, necessity, minimality, production readiness, or generality
  that exceed the qualified evidence.

Also avoid defensive accretion during revision:

- adding a caveat after every claim instead of stating the claim at the correct scope;
- inserting definitions for terms that have only one reasonable contextual meaning;
- answering objections to claims the paper does not make;
- repeating the threat model wherever a result is reported;
- turning excluded cases into new evaluation obligations;
- presenting future work as a present deficiency; and
- retaining an unclear sentence and appending several sentences to explain it.

The older papers sometimes use long scene-setting sections, strong novelty language,
or dated terms. Their impact does not make every local writing choice exemplary. We
retain their causal argument construction, concrete mechanisms, and evaluation
discipline; we do not copy their era-specific verbosity or unsupported confidence.

## Readability and cognitive load

Technical precision is not permission to make the reader reconstruct the argument.
The paper should be readable on a first pass by an HPC systems reviewer who does not
already know the repository vocabulary or implementation history.

- Introduce a concept at the first point where it is needed, not several paragraphs
  before its use.
- Introduce the ordinary-language idea before its specialized name, abbreviation, or
  notation.
- Keep the main clause visible. Move secondary conditions after it or into a separate
  sentence.
- Avoid nested parentheses and definitions inside definitions.
- Prefer one concrete example when it removes more explanation than it adds.
- Keep lists parallel: each item should name the same kind of object and operate at
  the same level of abstraction.
- Repeat the established technical noun instead of using a synonym that forces the
  reader to decide whether a new concept was introduced.
- Use forward references sparingly. A reader should not need a later section to
  understand the present paragraph's main claim.
- Place qualifications beside the exact claim they limit, but do not interrupt the
  main clause with a chain of qualifications.
- Separate platform facts, AMBIT design choices, and evaluation findings. Mixing them
  in one paragraph makes the source of each claim difficult to track.

Use the compression test during revision: if removing a sentence leaves the argument
unchanged, remove it. Use the reconstruction test as well: after reading a section,
the reader should be able to state its question, answer, evidence, and boundary without
consulting implementation documents.

Readability problems must be repaired structurally. Shortening individual sentences
is insufficient when the real problem is an undefined term, a paragraph with several
jobs, evidence presented before the question, or qualifications scattered across the
section.

## Paper-wide revision protocol

Before drafting any section:

1. State the section's one job in a private note.
2. List the claims the section must establish and the evidence available for each.
3. Reuse the terminology already defined; add a term only through the procedure above.
4. Decide whether a figure, notation, or example materially reduces explanation.

After drafting any section:

1. Read only the first sentence of every paragraph; they should form a coherent
   argument.
2. Label every substantive sentence by semantic category: fact, definition, design,
   observation, inference, or limitation.
3. Search for manuscript-specific terminology and verify that every term is defined.
4. Remove implementation chronology unless it explains the final design.
5. Verify every comparative, quantitative, priority, and generality claim.
6. Check that the stated evaluation question is answered by the reported metric.
7. Remove any sentence whose only function is emphasis.
8. Check the scope lock; flag rather than silently incorporate any proposed expansion.
9. For every new caveat or limitation, identify the in-scope claim whose interpretation
   it materially changes.
10. Compare word count before and after a clarity review; investigate growth that does
    not add evidence or a missing argumentative step.
11. Check the register of the manuscript aloud. Replace conversational phrasing and
    generic statements of significance with the technical claim they stand for.

This protocol applies to the abstract, introduction, system design, methodology,
evaluation, discussion, and conclusion. The prose can become more technical after the
introduction, but its causal and evidentiary structure should not change.

