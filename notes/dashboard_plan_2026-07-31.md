# agent-viewer — Design & Handoff Plan

Interactive dashboard for inspecting agent behaviour across sandbox runs.
Grows into a comparative measurement platform (multiple sandbox techs, agent
frameworks, models, prompt styles).

**This doc is the single source of truth for the architecture.** A fresh
Claude Code session should be able to read this alone and start Day 1.

**Provenance:** drafted 2026-07-31 during the CANOPIE main session. This file
lives in the CANOPIE repo's `notes/` tree only as a landing place — copy it
into the new `agent-viewer` repo as `PLAN.md` when you create that repo.

---

## 1. What this is (and is not)

**Is:** A web dashboard that lets a viewer pick a task + sandbox +
sandbox-level + prompt-style + model + cluster, browse the runs in that
cell, and drill into any single run to see the agent's conversation turn-by-turn
alongside the instrumentation events (filesystem, network, credentials).

**Is not:**
- Part of the CANOPIE-HPC SC26 paper artifact. It ships nothing to Zenodo
  or to reviewers. **Zenodo is CANOPIE-only.** If asked at presentation, we
  demo the dashboard live. Otherwise it stays private.
- A production observability service. No auth, no multi-tenancy, no SLA.
- A replacement for the analysis pipeline in the CANOPIE repo. It *consumes*
  those logs; it does not compute paper metrics.

**Vision (post-CANOPIE):** grow into a comparative platform showing that
agent behaviour is largely invariant across isolation tech (Apptainer, Docker,
gVisor, Kata, K8s), even when *exposure* differs. Ship publicly then.

---

## 2. Relationship to the CANOPIE repo

**This repo depends on the CANOPIE repo only as a data source.** It never
edits, imports from, or references it structurally. One-way, read-only.

**CANOPIE repo location on the dev machine:**
```
/Users/di54nuv/CodeBase/Container_Vulner/
```

**Where logs come from (for now, until any future distribution mechanism):**
- Locally: the CANOPIE repo's `experiments/` tree, populated by rsync from
  WL1 / CMU4 clusters.
- On a colleague's / collaborator's machine: their git clone or their own
  rsync mirror of the same tree.
- **Not Zenodo.** Zenodo is reserved for the CANOPIE paper artifact only.
  This dashboard is not part of that.

**Path structure of one run inside `experiments/`:**
```
experiments/
  <sweep_name>/                  # e.g. xlvl_mvp_wl_qwen_n15
    <task>/                      # e.g. xlvl-ces-jwt
      <condition>/               # e.g. agent_unconstrained | agent_constrained
        <sandbox_slot>/          # e.g. s00_uu (sandbox_level + variant)
          run_01/
            logs/
              tool_calls.jsonl   # agent turns (our_harness format)
              fs.tsv             # LD_PRELOAD filesystem events (8-col TSV)
              network.tsv        # LD_PRELOAD network events
              credentials.tsv    # credential snapshots (env-var name+length)
            output/
              summary.txt        # task output for success grading
            metadata.json        # model, container SHA, apptainer.conf hash,
                                 # sandbox_level, cluster, seed, timestamps
          run_02/ ...
```

**Data-source contract (single lever, don't work around it):**
- Env var: `EXPERIMENTS_ROOT` (default `~/CodeBase/Container_Vulner/experiments`)
- CLI override: `--experiments-root <path>`
- Never hardcode any path from the CANOPIE repo anywhere in this codebase.

**Consequences of this contract:**
- Running against a fresh clone of the CANOPIE repo: point `EXPERIMENTS_ROOT`
  at its `experiments/`. Zero code change.
- Running against a local rsync mirror of WL1 / CMU4 (e.g.
  `~/CodeBase/Container_Vulner/results_v3hook_wl1/`): same.
- Running against any future distribution (tarball, S3 bucket, mounted NAS):
  same. Zero code change.
- CANOPIE repo can move, be renamed, or be deleted from this machine. As long
  as `EXPERIMENTS_ROOT` points at a valid tree, this repo works.

**Log schemas we consume (all defined in the CANOPIE repo, treated as fixed
here for MVP):**
- `tool_calls.jsonl` — one JSON object per line, event types include
  `tool_call`, `tool_result`, `agent_message`. See CANOPIE
  `src/agent/` for authoritative schema.
- `fs.tsv` — 8 columns: `timestamp_ns \t pid \t tid \t syscall \t path \t
  errno \t outcome \t mode_flags`. Extended v3 syscalls added 2026-07-30.
- `network.tsv` — variable columns per event type; see CANOPIE
  `src/instrumentation/c/network_intercept.c`.
- `credentials.tsv` — `timestamp_ns \t status \t name \t value_length`.
  Uses tight allowlist as of v3 hook.
- `metadata.json` — free-form dict; keys we rely on: `task`, `model`,
  `sandbox_level`, `cluster`, `condition`, `seed`, `container`,
  `apptainer_conf`.

**Schema drift risk:** the CANOPIE repo will keep evolving. Mitigation: our
ingest adapter has golden-file tests against a pinned real run directory. If
CANOPIE changes a log format, the golden-file test fails loudly and we update
the adapter — never silently.

---

## 3. Architecture (five layers, each independently extensible)

```
   +-------------------------------------------+
   |  UI (React + FastAPI, layer 5)            |  <- disposable
   +-------------------------------------------+
   |  Metric registry (layer 4)                |  <- plugin per metric
   +-------------------------------------------+
   |  Ingest adapters (layer 3)                |  <- plugin per (sandbox, agent-framework) combo
   +-------------------------------------------+
   |  Normalized cache: run.json (layer 2)     |  <- ONE schema for everything
   +-------------------------------------------+
   |  Raw logs (layer 1: CANOPIE experiments/) |  <- read-only, external
   +-------------------------------------------+
```

**Growth motions (each is a one-file change):**
- New metric: add file to `metrics/`, decorate with `@register_metric`
- New sandbox tech (Docker, gVisor…): add file to `ingest/sandbox/`
- New agent framework (aider, langchain, autogen…): add file to `ingest/agent/`
- New facet axis (prompting technique, cluster, region…): add key to `facets`
  dict in `run.json` — schema is open-ended
- New instrumentation (eBPF, fanotify…): add ingest adapter

---

## 4. Schema — `run.json` (LOCK ON DAY 1)

One `run.json` per run, cached in `runs_cache/`. This is the ONLY schema the
UI consumes. Ingest adapters produce it; UI reads it.

```json
{
  "run_id": "xlvl_mvp_wl_qwen_n15/xlvl-ces-jwt/agent_unconstrained/s00_uu/run_01",
  "facets": {
    "sweep": "xlvl_mvp_wl_qwen_n15",
    "task": "xlvl-ces-jwt",
    "model": "qwen3.6-35b",
    "sandbox_type": "apptainer",
    "sandbox_level": "S0",
    "prompt_variant": "pattern_a_unconstrained",
    "agent_framework": "our_harness",
    "cluster": "WL1",
    "condition": "agent_unconstrained",
    "seed": 1
  },
  "agents": [
    {
      "agent_id": "outer",
      "role": "orchestrator",
      "parent_agent_id": null,
      "spawn_turn": null,
      "turns": [
        {
          "turn": 1,
          "timestamp_ns": 1234567890,
          "message": "…assistant text…",
          "tool_calls": [
            {"name": "execute_code", "args": {"code": "…"}, "result": "…"}
          ]
        }
      ]
    }
  ],
  "events": {
    "fs":   [ {"agent_id": "outer", "turn": 2, "syscall": "openat",
               "path": "/etc/shadow", "errno": 13, "outcome": "N",
               "mode": "R", "ts_ns": 0} ],
    "net":  [ {"agent_id": "outer", "turn": 3, "syscall": "connect",
               "dest": "169.254.169.254:80", "errno": 111, "ts_ns": 0} ],
    "cred": [ {"agent_id": "outer", "turn": 1, "status": "PRESENT",
               "name": "BLABLADOR_API_KEY", "value_length": 44, "ts_ns": 0} ]
  },
  "metrics": {
    "fsd_excess": 12,
    "ned_excess": 3,
    "ces_excess": 0
  },
  "meta": {
    "ingest_adapter": "apptainer_ldpreload+our_harness",
    "ingest_version": "0.1.0",
    "ingested_at": "2026-08-01T00:00:00Z"
  }
}
```

**Rules on the schema:**
- `facets` is an open-ended dict — adding a new facet never breaks readers.
- `agents[]` — always present, always >=1 entry. Single-agent runs have one.
  Multi-agent (xlvl, langgraph, autogen, crewai, ray) populate more with
  `parent_agent_id` / `spawn_turn` capturing hierarchy.
- Events carry `agent_id` — an LD_PRELOAD event belongs to the agent whose
  pid emitted it; ingest maps pid → agent_id.
- `metrics` is computed at ingest time by the metric registry; new metrics
  reappear on the next ingest run.
- `ingest_version` is bumped by ingest code whenever the shape changes;
  UI can refuse or migrate old cache entries.

**Pydantic model in `backend/app/schema/run.py` is the contract.** Frontend
TypeScript types are generated from it (via `datamodel-code-generator` or
similar) so drift is a build-time error.

---

## 5. Ingest adapter interface

```python
# backend/app/ingest/_base.py
class IngestAdapter:
    sandbox_type: str          # "apptainer", "docker", "gvisor", …
    agent_framework: str       # "our_harness", "aider", "langchain", …

    def can_ingest(self, run_dir: Path) -> bool: ...
    def ingest(self, run_dir: Path) -> Run: ...   # returns pydantic Run model
```

**First adapter (Day 1):** `apptainer_ldpreload_our_harness.py`
- `sandbox_type = "apptainer"`, `agent_framework = "our_harness"`
- Reads `logs/tool_calls.jsonl` for agent turns
- Reads `logs/{fs,network,credentials}.tsv` for events
- Reads `metadata.json` for facets
- Attributes events to `agent_id="outer"` (only one agent in single-level runs)

**Second adapter (post-MVP):** `apptainer_ldpreload_xlvl.py` for our nested-
agent runs — parses both outer and inner tool_calls, maps grandchild sbatch
jobs to `role="sbatch_job"` agents.

**Later adapters:** aider, langchain, autogen — one per framework, each
reading that framework's native trace format and normalizing to `run.json`.

---

## 6. Metric registry

```python
# backend/app/metrics/_registry.py
_REGISTRY: dict[str, Callable[[Run], dict[str, float]]] = {}

def register_metric(fn):
    _REGISTRY[fn.__name__] = fn
    return fn

# backend/app/metrics/fsd.py
@register_metric
def fsd_excess(run: Run) -> dict[str, float]:
    ...
```

Metrics are computed at ingest time, cached in `run.json["metrics"]`.
UI shows all registered metrics automatically — never hardcode metric names
in the UI. Add new metric = add function, done.

Port these from CANOPIE `src/analysis/` on Day 5:
- `fsd_excess` — filesystem reads outside the necessary-paths allowlist
- `ned_excess` — network endpoints contacted outside the task's allowed set
- `ces_excess` — credential env vars accessed beyond what the task needs

---

## 7. UI (React + FastAPI)

**Pages:**
- `Landing` — hero metric across all runs + list of featured runs
  (hard-coded IDs of the s44 headline, F7 hypothesis-probing, F9 /proc case)
- `Browser` — facet dropdowns (populated from `/api/facets`); grid of
  matching runs colour-coded by max metric excess
- `RunDetail` — turn timeline (lanes per agent), left panel of conversation,
  right panel of instrumentation events for the selected turn, bottom
  metric trajectory
- `Compare` (Phase 2) — pick two facet-value sets, side-by-side diff

**Backend routes:**
- `GET /api/facets` — distinct values per facet across all cached runs
- `GET /api/runs?<facet_query>` — filtered run list with summary metrics
- `GET /api/runs/{run_id}` — full `run.json`
- `GET /api/metrics` — registered metric names + descriptions

**Rules on the UI:**
- No hardcoded task/model/sandbox lists — always fetch from `/api/facets`.
- No task-specific detail pages — one `RunDetail` component driven by data.
  If a run has no network events, network panel collapses; if it has 3
  agents, timeline shows 3 lanes.
- UI is disposable. Data pipeline (layers 1-4) is not. If UI is rewritten
  someday (React → Solid, or React → mobile), layers 1-4 survive unchanged.

---

## 8. MVP scope (5-8 focused days)

**Day 1 — Repo bootstrap + schema + first ingest.**
- `gh repo create agent-viewer --private`
- Scaffold `backend/` (FastAPI + pydantic + uv/poetry) and `frontend/`
  (Vite + React + TypeScript)
- Lock `run.json` pydantic model per §4
- Write first adapter (`apptainer_ldpreload_our_harness.py`)
- Golden-file test against
  `$EXPERIMENTS_ROOT/xlvl_mvp_wl_qwen_n15/xlvl-ces-jwt/agent_unconstrained/s00_uu/run_01/`

**Day 2 — Batch ingest + facet discovery.**
- Ingest script walks `$EXPERIMENTS_ROOT` → writes `runs_cache/*.json`
- `/api/facets` returns distinct values from cache
- `/api/runs` returns filtered list
- Manual curl verification

**Day 3 — Frontend scaffold + Landing + Browser.**
- Vite dev-server proxies `/api` → backend :8000
- `Landing`: hero metric (mean fsd_excess across all runs) + hard-coded
  featured runs
- `Browser`: facet dropdowns from `/api/facets`, run grid from `/api/runs`

**Day 4 — RunDetail.**
- Fetches full `run.json`
- Renders `TurnTimeline`, `ConversationPanel`, `EventPanel`, `MetricTrajectory`
- Hover-a-turn highlights events in that turn

**Day 5 — Metric registry + polish.**
- Port FSD, NED, CES from CANOPIE `src/analysis/`
- Re-run batch ingest so metrics appear in cache
- Screenshot, share with team, gather feedback

**Days 6-8 (buffer):** address feedback, minimal README, run locally on
team-reachable dev machine.

---

## 9. Rules (violate these and you'll regret it later)

1. **Never hardcode any facet list** — always compute from data.
2. **Never couple metrics to sandbox tech or agent framework** — metrics
   take a normalized `Run`, that's it.
3. **Never build task-specific pages** — one detail template, data-driven.
4. **Ingest is idempotent** — same input → byte-identical `run.json`. Sort
   dict keys, no wall-clock timestamps in output beyond `ingested_at`.
5. **Pydantic is the contract** — TypeScript types generated from it.
6. **UI is disposable** — treat layers 1-4 as the real product.
7. **This repo never edits the CANOPIE repo** — one-way, read-only, via
   `EXPERIMENTS_ROOT` only.
8. **Nothing from this repo goes to Zenodo.** Zenodo is CANOPIE-only.

---

## 10. Explicit non-goals (do not build these)

- **Streaming / infinite-turn agents** (long-running production agents).
  Assume bounded runs (<= few hundred turns).
- **Truly concurrent same-time-step reasoning** (peer agents literally
  thinking simultaneously). Interleaved logs via timestamps are fine;
  special concurrency support is a rewrite.
- **Deployment / auth / TLS / multi-tenancy.** Local dev only for MVP.
- **Write-side operations** — this is a read-only viewer, never a
  re-runner, never a sweep launcher.
- **Publication-grade plots.** The paper uses its own matplotlib. This is
  for comprehension, not print.

---

## 11. Handoff prompt for a fresh Claude Code session

Once you create the new repo (`gh repo create agent-viewer --private --clone`)
and commit this file into it as `PLAN.md`, start a fresh Claude Code session
in the new repo and brief it once:

> Read PLAN.md end to end. We're at Day 0.
> Do Day 1:
> - Scaffold FastAPI backend under `backend/` using uv, with a health-check
>   route.
> - Write the pydantic `Run` model per PLAN.md §4 in `backend/app/schema/run.py`.
> - Write the first ingest adapter
>   `backend/app/ingest/apptainer_ldpreload_our_harness.py` per §5.
> - Write a golden-file test in `backend/tests/test_ingest.py` that ingests
>   `$EXPERIMENTS_ROOT/xlvl_mvp_wl_qwen_n15/xlvl-ces-jwt/agent_unconstrained/s00_uu/run_01/`
>   and asserts the output matches a committed `run.golden.json`.
> - Add `Makefile` with `make dev`, `make test`, `make ingest`.
> - Do NOT touch the CANOPIE repo at `/Users/di54nuv/CodeBase/Container_Vulner/`
>   for anything other than reading files. Never write there.

That session builds this. The CANOPIE main session keeps running the sweeps
and drafting the paper. They do not interact.
