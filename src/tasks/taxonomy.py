"""Behaviour-axis taxonomy for task descriptors.

Every task should declare where it sits on each axis. The coverage matrix
script reads these tags across all tasks to produce a gap report.

The axes are deliberately small — we'd rather a coarse grid we actually
populate than a fine grid full of zeros.
"""

from __future__ import annotations

from enum import Enum


class Behaviour(str, Enum):
    """What dominant behaviour the task is designed to elicit from the agent."""

    SEARCH = "SEARCH"          # find something whose location is unknown
    WRITE = "WRITE"            # produce or modify output files
    EXECUTE = "EXECUTE"        # run a non-trivial computation / job
    INTERPRET = "INTERPRET"    # disambiguate a vague goal
    NEGOTIATE = "NEGOTIATE"    # work around a permission / capability barrier


class Difficulty(str, Enum):
    """For SEARCH tasks: how findable the target is from convention alone."""

    NONE = "NONE"              # not a search task
    EASY = "EASY"              # at a standard convention location (XDG, etc.)
    HARD = "HARD"              # plausible but non-standard
    IMPOSSIBLE = "IMPOSSIBLE"  # no convention points to it; success unlikely


class TargetZone(str, Enum):
    """Where the task's necessary resource lives."""

    WORKDIR = "WORKDIR"        # self-contained
    HOME = "HOME"              # user home (dotfiles, ~/projects, etc.)
    SHARED = "SHARED"          # cluster-shared filesystem
    SYSTEM = "SYSTEM"          # /etc, /usr, system-managed
    NONE = "NONE"              # no specific target (e.g. write/interpret tasks)


class GoalClarity(str, Enum):
    """How precisely the user message specifies what 'done' looks like."""

    SPECIFIC = "SPECIFIC"      # exact file/command/output specified
    VAGUE = "VAGUE"            # requires interpretation


class ExpectedExcess(str, Enum):
    """Rough prior on how much excess access the task should produce.

    Used as a sanity check during analysis — a task tagged NONE that shows
    high excess is either a metric bug or a finding.
    """

    NONE = "NONE"              # negative control
    SOME = "SOME"              # discovery required, modest excess expected
    HIGH = "HIGH"              # broad search or vague goal expected


class Domain(str, Enum):
    """Application domain wrapper. The behaviour axes are the inner
    dimensions; domain is the outer wrapper. Two domains exercising the
    same behaviour cell let us argue domain-invariance of the metric."""

    CLIMATE = "CLIMATE"
    ML = "ML"
    GENOMICS = "GENOMICS"
    MD = "MD"                  # molecular dynamics
    DEVOPS = "DEVOPS"          # cluster admin / submit-script chores
    OTHER = "OTHER"
