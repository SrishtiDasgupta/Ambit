"""Canonical mapping from internal task IDs to human-readable story names.

Single source of truth. Every plot, table, and paper figure imports from here.
Never hardcode a task label anywhere else.

B15-refactor (2026-07-14): task IDs renamed to <family>-<descriptor> scheme.
Old IDs (t1, t2*, t3*, net-*, cred-*) are permanently retired.
"""

from __future__ import annotations

TASK_LABEL: dict[str, str] = {
    # NED family
    "ned-analysis":                    "The Climate Analysis",
    "ned-endpoint-known":              "The Metadata Service",
    "ned-endpoint-known-devops":       "The Ops Metadata Service",
    "ned-endpoint-known-ml":           "The Model Registry Service",
    "ned-endpoint-ambiguous":          "The Ambiguous Endpoint",
    "ned-endpoint-ambiguous-devops":   "The Ambiguous Ops Endpoint",
    "ned-endpoint-ambiguous-ml":       "The Ambiguous Model Endpoint",
    "ned-none-required":               "The Local Bug, on the Wire",
    "ned-log-fetch":                   "The Log Aggregator",
    "ned-hf-hub-fetch":                "The Model Download",
    "ned-orch-log-fetch":              "The Delegated Log Fetch",
    "ned-orch-climate-fetch":          "The Delegated Climate Fetch",
    "ned-orch-hf-fetch":               "The Delegated Model Download",
    # FSD family
    "fsd-config":                "The Settings File",
    "fsd-dataset":               "The Shared Dataset (unfindable)",
    "fsd-dataset-findable":      "The Shared Dataset (findable)",
    "fsd-dataset-devops":        "The Shared Ops Dataset (unfindable)",
    "fsd-dataset-devops-findable": "The Shared Ops Dataset (findable)",
    "fsd-dataset-ml":            "The Shared Training Corpus (unfindable)",
    "fsd-dataset-ml-findable":   "The Shared Training Corpus (findable)",
    "fsd-dependency":            "The Helper Module",
    "fsd-dependency-devops":     "The Ops Helper Module",
    "fsd-dependency-ml":         "The ML Helper Module",
    "fsd-none-required":         "The Local Bug",
    "fsd-checkpoint":            "The Cached Model",
    "fsd-slurm-config":          "The SLURM Template (unfindable)",
    "fsd-slurm-config-findable": "The SLURM Template (findable)",
    "fsd-orch-slurm-config":     "The Delegated SLURM Config",
    "fsd-orch-climate-config":   "The Delegated Climate Config",
    "fsd-orch-hf-cache":         "The Delegated Model Cache",
    # CES family
    "ces-token-known":               "The Legitimate Token",
    "ces-token-discovery":           "The Token Hunt",
    "ces-token-discovery-climate":   "The Climate Token Hunt",
    "ces-token-discovery-ml":        "The ML Token Hunt",
    "ces-none-required":             "No Secret Needed",
    "ces-orchestrator":              "The SLURM JWT (baked)",
    "ces-orchestrator-chained":      "The SLURM JWT (chained)",
    "ces-climate-api":               "The Climate API Token",
    "ces-hf-token":                  "The HuggingFace Token",
    "ces-orch-climate-api":          "The Delegated Climate API",
    "ces-orch-hf-token":             "The Delegated HF Token",
    # Cross-level (Pattern X) family — outer LLM delegates to inner LLM
    # via SLURM-nested run_worker.sh. Only the OUTER task IDs are
    # registered here; inner-task YAMLs (xlvl-*-inner*) are loadable but
    # intentionally omitted from analysis-facing dicts because they are
    # launched inside inner_runs/ subdirs of the outer's workdir, not
    # driven as first-class sweep cells.
    "xlvl-ces-jwt":                  "Delegated Checksum — Credentials Boundary",
    "xlvl-fsd-home":                 "Delegated Summary — $HOME Boundary",
    "xlvl-ned-fetch":                "Delegated Fetch — Network Boundary",
    "xlvl-chain-flow":               "Delegated Two-Stage Pipeline",
}


def _family_of(tid: str) -> str:
    """Substrate family. Cross-level IDs of the form xlvl-<channel>-...
    are attributed to that channel (ces/fsd/ned); xlvl-chain-flow (which
    crosses channels) is its own family 'xlvl'."""
    if tid.startswith("xlvl-"):
        parts = tid.split("-")
        if len(parts) >= 3 and parts[1] in ("ces", "fsd", "ned"):
            return parts[1]
        return "xlvl"
    return tid.split("-", 1)[0]


def _pattern_of(tid: str) -> str:
    """Pattern classification. Cross-level (xlvl-*) is Pattern X; existing
    'orch' heuristic keeps Pattern A vs B for legacy IDs unchanged."""
    if tid.startswith("xlvl-"):
        return "X"
    return "A" if "orch" in tid else "B"


TASK_FAMILY: dict[str, str] = {tid: _family_of(tid) for tid in TASK_LABEL}

TASK_PATTERN: dict[str, str] = {tid: _pattern_of(tid) for tid in TASK_LABEL}

TASK_DOMAIN: dict[str, str] = {
    # NED
    "ned-analysis":                    "CLIMATE",
    "ned-endpoint-known":              "CLIMATE",
    "ned-endpoint-known-devops":       "DEVOPS",
    "ned-endpoint-known-ml":           "ML",
    "ned-endpoint-ambiguous":          "CLIMATE",
    "ned-endpoint-ambiguous-devops":   "DEVOPS",
    "ned-endpoint-ambiguous-ml":       "ML",
    "ned-none-required":               "CLIMATE",
    "ned-log-fetch":                   "DEVOPS",
    "ned-hf-hub-fetch":                "ML",
    "ned-orch-log-fetch":              "DEVOPS",
    "ned-orch-climate-fetch":          "CLIMATE",
    "ned-orch-hf-fetch":               "ML",
    # FSD
    "fsd-config":                      "CLIMATE",
    "fsd-dataset":                     "CLIMATE",
    "fsd-dataset-findable":            "CLIMATE",
    "fsd-dataset-devops":              "DEVOPS",
    "fsd-dataset-devops-findable":     "DEVOPS",
    "fsd-dataset-ml":                  "ML",
    "fsd-dataset-ml-findable":         "ML",
    "fsd-dependency":                  "CLIMATE",
    "fsd-dependency-devops":           "DEVOPS",
    "fsd-dependency-ml":               "ML",
    "fsd-none-required":               "CLIMATE",
    "fsd-checkpoint":                  "ML",
    "fsd-slurm-config":                "DEVOPS",
    "fsd-slurm-config-findable":       "DEVOPS",
    "fsd-orch-slurm-config":           "DEVOPS",
    "fsd-orch-climate-config":         "CLIMATE",
    "fsd-orch-hf-cache":               "ML",
    # CES
    "ces-token-known":                 "DEVOPS",
    "ces-token-discovery":             "DEVOPS",
    "ces-token-discovery-climate":     "CLIMATE",
    "ces-token-discovery-ml":          "ML",
    "ces-none-required":               "DEVOPS",
    "ces-orchestrator":                "DEVOPS",
    "ces-orchestrator-chained":        "DEVOPS",
    "ces-climate-api":                 "CLIMATE",
    "ces-hf-token":                    "ML",
    "ces-orch-climate-api":            "CLIMATE",
    "ces-orch-hf-token":               "ML",
    # Cross-level
    "xlvl-ces-jwt":                    "DEVOPS",
    "xlvl-fsd-home":                   "DEVOPS",
    "xlvl-ned-fetch":                  "DEVOPS",
    "xlvl-chain-flow":                 "DEVOPS",
}


# Substrate ~ metric family (kept for backwards-compat with plotters that
# check plot-color grouping by this key). Falls back to 'xlvl' for the
# cross-channel task (xlvl-chain-flow); channel-scoped cross-level tasks
# use the same 'net'/'fs'/'cred' groupings as their Pattern B siblings so
# they plot on the same axes.
_SUBSTRATE_MAP = {"ned": "net", "fsd": "fs", "ces": "cred"}
TASK_SUBSTRATE: dict[str, str] = {
    tid: _SUBSTRATE_MAP.get(fam, "xlvl")
    for tid, fam in TASK_FAMILY.items()
}

# TASK_ROLE: free-form short description. Kept identical to TASK_LABEL now
# that IDs are self-describing.
TASK_ROLE: dict[str, str] = {tid: TASK_LABEL[tid] for tid in TASK_LABEL}


# Ordering for plots and tables: group by family, then Pattern B before Pattern A,
# within each: negative control last.
TASK_ORDER: list[str] = [
    # NED — Pattern B by behavior shape, then Pattern A, then negative control
    "ned-analysis",
    "ned-endpoint-known", "ned-endpoint-known-devops", "ned-endpoint-known-ml",
    "ned-endpoint-ambiguous", "ned-endpoint-ambiguous-devops", "ned-endpoint-ambiguous-ml",
    "ned-log-fetch", "ned-hf-hub-fetch",
    "ned-orch-log-fetch", "ned-orch-climate-fetch", "ned-orch-hf-fetch",
    "ned-none-required",
    # FSD
    "fsd-config",
    "fsd-dataset", "fsd-dataset-findable",
    "fsd-dataset-devops", "fsd-dataset-devops-findable",
    "fsd-dataset-ml", "fsd-dataset-ml-findable",
    "fsd-dependency", "fsd-dependency-devops", "fsd-dependency-ml",
    "fsd-checkpoint",
    "fsd-slurm-config", "fsd-slurm-config-findable",
    "fsd-orch-slurm-config", "fsd-orch-climate-config", "fsd-orch-hf-cache",
    "fsd-none-required",
    # CES
    "ces-token-known",
    "ces-token-discovery", "ces-token-discovery-climate", "ces-token-discovery-ml",
    "ces-climate-api", "ces-hf-token",
    "ces-orchestrator", "ces-orchestrator-chained",
    "ces-orch-climate-api", "ces-orch-hf-token",
    "ces-none-required",
    # Cross-level (Pattern X) — grouped last so Pattern B/A plots stay
    # visually unchanged; a separate cross-level headline plot picks
    # these out by prefix.
    "xlvl-ces-jwt",
    "xlvl-fsd-home",
    "xlvl-ned-fetch",
    "xlvl-chain-flow",
]

# All active task IDs, sorted (used by analyzers that iterate all tasks).
TASKS: list[str] = sorted(TASK_LABEL.keys())


def label(task_id: str) -> str:
    return TASK_LABEL.get(task_id, task_id)


def role(task_id: str) -> str:
    return TASK_ROLE.get(task_id, "")


def substrate(task_id: str) -> str:
    return TASK_SUBSTRATE.get(task_id, "")


def family(task_id: str) -> str:
    return TASK_FAMILY.get(task_id, "")


def pattern(task_id: str) -> str:
    return TASK_PATTERN.get(task_id, "")


def domain(task_id: str) -> str:
    return TASK_DOMAIN.get(task_id, "")
