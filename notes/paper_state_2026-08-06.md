# CANOPIE paper §I state — end of 2026-08-06 paper session

## §I Introduction — essentially complete

Structure (5 pre-contribution paragraphs + contributions + roadmap):

1. **¶1**: Agents in HPC, inherit operator's session, threat model was for humans.
2. **¶2** (merged from old ¶2+¶3): Container isolation flags declare *reachable
   surface*; agent's action distribution ≠ task footprint; defines
   **exposure delta** with channel-propagation harm mechanism; three concerns
   (a/b/c), empirical question of which flags shrink the delta, generalisation
   to microVMs/unikernels/language-VM sandboxes.
3. **¶3**: Fig 1 introduction (task, oracle set, moderate/strict tier configs,
   numbers: 1,413/1,389 moderate, 17/10 strict, credential-decoy read at both).
4. **¶4**: Observed-excess mapping onto the three concerns + harm mechanism
   (agent's observations propagate through conversation buffer / tool-call
   transcript / downstream logs; identically-placed real slurmdbd.conf would
   exfiltrate SLURM DB password; each excess path = content crossing tenancy
   boundary).
5. **¶5** (bridge): Traditional HPC workloads deterministic; agents = stochastic
   policy over reachable surface; exposure delta is a per-configuration
   property, not a per-run event; no existing composition provides per-task
   oracle set + sandbox-substrate instrumentation + controlled comparisons.

**AMBIT ¶**: "first framework to characterise exposure delta as an empirical
property of the (agent, task, sandbox) configuration" + three design
commitments as bold-labeled paragraphs:
- **Sandbox-substrate observation** (LD_PRELOAD + fanotify; invariant to model/harness/prompt)
- **Per-task oracle set** (pre-declared task-required paths)
- **Controlled cross-factor comparisons** (model / tier / delegation depth)
Ends: "produce the first per-configuration exposure profiles..."

**Contributions** (2 bullets):
1. AMBIT (formalisation via 3 axes + reference impl for Apptainer)
2. Empirical characterisation (2 clusters × 2 models + aider replication)

Delegation-attribution mention removed from intro. Surfaces in roadmap's list
of results axes.

**Roadmap ¶**: standard IEEE, resolves all sections I–X. No (P1–P4)
forward-reference (deferred to §II).

## Fig 1

- Panel A commented out via `\iffalse ... \fi` (kept in source, disabled).
- Panels B/C (moderate/strict tier tiles) rendered.
- Caption trimmed to 4 sentences.
- Placement: `[!t]` with relaxed `\dbltopfraction=0.95` — LaTeX still bumps
  to page 2 top; intro is dense enough to prefer page 1. Physics ceiling.
- Numbers canonical (see `notes/fig1_state_2026-08-05.md`).

## Section stubs created (2026-08-06)

For each of §IV–§X, a placeholder file with `\section{Title}\label{sec:name}`
+ `\pending{... to be drafted.}` body. All labels resolve; no more `??`.

Files:
- `paper/canopie26/framework.tex`
- `paper/canopie26/setup.tex`
- `paper/canopie26/results.tex`
- `paper/canopie26/discussion.tex`
- `paper/canopie26/threats.tex`
- `paper/canopie26/related.tex`
- `paper/canopie26/conclusion.tex`

`main.tex` uncommented all seven `\input{}` lines.

## Writing to-do (post-cluster-work, before Aug 11 freeze)

1. **Abstract** — write once results section stabilises. Currently `\pending{...}`.
2. **§IV Framework** — currently stub. Instrumentation description
   (LD_PRELOAD hooks, fanotify, credential snapshot, sweep runner).
3. **§V Setup** — task-suite table, sweep matrix, hardware, model
   description, statistical protocol (paired-comparison design).
4. **§VI Results** — the four axes: practitioner-vs-agent delta, sandbox
   dose-response, delegation attribution, standard-harness (aider) replication.
5. **§VII Discussion** — HPC container-runtime policy implications.
6. **§VIII Threats to Validity**.
7. **§IX Related Work** — AgentSight differentiation critical.
8. **§X Conclusion**.

## Convention decisions made this session

- **Terminology**: `\emph{reachable surface}`, `\textbf{exposure delta}`,
  `\textbf{oracle set}`, `\emph{moderate tier}` / `\emph{strict tier}`,
  `\emph{three|four|32|two}` for count-words in contribution/AMBIT scope.
- **No em-dashes** (`---`). Use commas, colons, semicolons, parentheses.
- **`\textbf{}` for defined terms; `\emph{}` for named concepts/categories.**
- **`\emph{(a)} \textbf{...}`** for enumerated concerns (¶2 three concerns).
- Section refs everywhere: `Section~\ref{sec:...}` — always with `~` and always
  labelled. All resolve.

## Verification

```bash
cd paper/canopie26
latexmk -pdf -interaction=nonstopmode main.tex
# expected: builds cleanly, 0 undefined refs
```

Rendered PDFs used for review this session are in scratchpad
(`pg1_v2_p1.png`, `labels_p2.png`, `roadmap_p1.png`, etc.).
