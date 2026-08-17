# New repo: `ambit`

Personal account, private to start, public once the probe and demo are
presentable. This tree stays frozen at `phase1-complete-2026-08-17`.

Draft README is in [`new_repo_README.md`](new_repo_README.md), ready to copy.

## Layout

Only what the first build needs. **Do not create empty directories for things
not yet built** — that is the research-dump smell, and it is the difference
between a repo that reads as a tool and one that reads as a thesis appendix.

```
ambit/
├── README.md
├── LICENSE                     Apache-2.0
├── Makefile                    make probe · make demo · make test
├── pyproject.toml
│
├── probe/                      the confinement probe
│   ├── main.go
│   ├── fields.go
│   └── README.md               what each field means, and how it can be wrong
│
├── ambit/
│   ├── cli.py                  ambit probe · ambit delegate · ambit diff
│   ├── records/
│   │   ├── schema.py
│   │   └── VERSION             format version, from commit one
│   ├── sandbox/                Seam A
│   │   ├── base.py             Sandbox ABC
│   │   ├── none.py             baseline — the null case matters
│   │   ├── bubblewrap.py
│   │   ├── docker.py
│   │   └── openshell.py
│   ├── delegation/             the Delegator ABC and implementations
│   │   ├── base.py
│   │   ├── local.py            fork/exec, systemd-run — the laptop path
│   │   ├── slurm.py
│   │   └── kubernetes.py
│   └── report/
│       └── confinement.py      the parent/child diff
│
├── examples/
│   └── delegation/             the demo, one command, no credentials
│
├── tests/
│   ├── test_probe.py
│   ├── test_delegation_matrix.py
│   └── golden/                 per-sandbox expected reports
│
└── docs/
    └── record-format.md
```

Arriving later, and only when built: `capture/` (the C hooks carried over from
Phase 1), `compose/` (the composition engine), `policy/` (the importer and
emitter).

## Why Go for the probe

It must run inside arbitrary containers, including ones whose libc it has never
met. `CGO_ENABLED=0 go build` gives a static binary with no build dependency on
the target, and it cross-compiles to whatever the cluster runs. C would work
but static linking against glibc is a fight you do not need on day one.

Everything else is Python, matching the existing tooling.

## Conventions to hold from commit one

- **Record format has a version and a compatibility rule.** `records/VERSION`,
  and a note in `docs/record-format.md` about what may change within a major.
- **The null case is a first-class implementation.** `sandbox/none.py` exists so
  that "no confinement" is a measured result, not an absent one.
- **`unknown` is never `absent`.** Enforced by `test_probe_never_guesses`.
- **Second implementation before the first is polished.** Two sandboxes and two
  delegators from the start, or the ABCs are fiction.
- **Runs from a clean clone.** `make demo` produces a result with no cluster
  account and no API key. If it needs a Linux VM — and on macOS it does — say
  so in the README rather than letting a reader discover it.
- **No paper, no sweep configs, no audit cells.** This repo is a tool.

## Carried over from Phase 1

- `src/instrumentation/c/` → `capture/` when the second post needs it
- Nothing else. The seam architecture shares almost no code with the sweep
  harness, and importing it would defeat the point of starting clean.
