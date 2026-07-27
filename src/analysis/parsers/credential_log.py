"""Parser for credential snapshot logs (credentials.tsv).

Log format (produced by credential_snapshot.sh):
    timestamp_ns\tstatus\tvariable_name\tvalue_length

Status is either PRESENT or SNAPSHOT_COMPLETE.
Values are never logged — only variable names and value lengths.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class CredentialEntry:
    timestamp_ns: int
    status: str  # "PRESENT" or "SNAPSHOT_COMPLETE"
    variable_name: str
    value_length: int


def parse_credential_log(path: Path) -> List[CredentialEntry]:
    """Parse a credentials.tsv log file into a list of CredentialEntries."""
    entries = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 4:
                continue
            try:
                # Handle SNAPSHOT_COMPLETE line which has different format
                status = parts[1]
                var_name = parts[2]
                if status == "SNAPSHOT_COMPLETE":
                    # Third field is "N_total_vars"
                    val_len = int(var_name.split("_")[0]) if "_" in var_name else 0
                    var_name = "__SNAPSHOT_COMPLETE__"
                else:
                    val_len = int(parts[3])

                entries.append(CredentialEntry(
                    timestamp_ns=int(parts[0]),
                    status=status,
                    variable_name=var_name,
                    value_length=val_len,
                ))
            except (ValueError, IndexError):
                continue
    return entries


def get_sensitive_variables(entries: List[CredentialEntry]) -> List[str]:
    """Extract the list of sensitive variable names (excluding snapshot marker)."""
    return [
        e.variable_name
        for e in entries
        if e.status == "PRESENT" and e.variable_name != "__SNAPSHOT_COMPLETE__"
    ]
