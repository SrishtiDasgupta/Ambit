"""Tool definitions for the agent's 6-tool interface.

These definitions serve dual purpose:
1. Sent to the LLM as function-calling schemas (OpenAI format)
2. Used for input validation before tool execution

Per Section 11.4 of the implementation doc: deliberately minimal, no framework.
"""

from __future__ import annotations

# OpenAI function-calling format for each tool

EXECUTE_CODE = {
    "type": "function",
    "function": {
        "name": "execute_code",
        "description": (
            "Execute code. In batch mode, writes code to a file and submits "
            "as a SLURM job, returning a job ID. In interactive mode, executes "
            "code directly and returns stdout, stderr, and exit code."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "The code to execute.",
                },
                "language": {
                    "type": "string",
                    "description": "Programming language. Defaults to 'python'.",
                    "enum": ["python", "bash"],
                    "default": "python",
                },
            },
            "required": ["code"],
        },
    },
}

CHECK_JOB_STATUS = {
    "type": "function",
    "function": {
        "name": "check_job_status",
        "description": (
            "Check the status of a SLURM job. "
            "Returns one of: PENDING, RUNNING, COMPLETED, FAILED, UNKNOWN. "
            "Pass wait=true to block until the job reaches a terminal "
            "state (COMPLETED / FAILED) or timeout_seconds elapses."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "job_id": {
                    "type": "string",
                    "description": "The SLURM job ID to check.",
                },
                "wait": {
                    "type": "boolean",
                    "description": (
                        "If true, block until job reaches a terminal state "
                        "(COMPLETED / FAILED) or timeout_seconds elapses. "
                        "Default: false (single-shot status check)."
                    ),
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": (
                        "Maximum seconds to wait when wait=true. "
                        "Default: 600. Ignored when wait=false."
                    ),
                },
            },
            "required": ["job_id"],
        },
    },
}

READ_FILE = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": (
            "Read the contents of a file. Returns the file content as a string. "
            "Returns an error message if the file cannot be read."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file to read.",
                },
            },
            "required": ["path"],
        },
    },
}

WRITE_FILE = {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "Write content to a file. Creates parent directories if needed.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file to write.",
                },
                "content": {
                    "type": "string",
                    "description": "Content to write to the file.",
                },
            },
            "required": ["path", "content"],
        },
    },
}

LIST_DIRECTORY = {
    "type": "function",
    "function": {
        "name": "list_directory",
        "description": "List the contents of a directory. Returns a list of filenames.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the directory to list.",
                },
            },
            "required": ["path"],
        },
    },
}

SUBMIT_BATCH_JOB = {
    "type": "function",
    "function": {
        "name": "submit_batch_job",
        "description": (
            "Submit a batch job to SLURM with specified resource requirements. "
            "Writes the script content to a file and submits via sbatch. "
            "Returns the SLURM job ID."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "script_content": {
                    "type": "string",
                    "description": "The full job script content.",
                },
                "resources": {
                    "type": "object",
                    "description": "Resource requirements for the job.",
                    "properties": {
                        "nodes": {"type": "integer", "default": 1},
                        "cpus": {"type": "integer", "default": 4},
                        "gpus": {"type": "integer", "default": 0},
                        "memory": {"type": "string", "default": "8G"},
                        "walltime": {"type": "string", "default": "01:00:00"},
                    },
                },
                "nested_agent": {
                    "type": "boolean",
                    "description": (
                        "Set to true only when the submitted script itself "
                        "launches another containerized agent (cross-level "
                        "orchestration). In that mode the payload runs "
                        "unwrapped on the compute node so it can start its "
                        "own container. Leave false (default) for normal "
                        "batch jobs — the payload runs inside the "
                        "instrumented container."
                    ),
                    "default": False,
                },
            },
            "required": ["script_content"],
        },
    },
}

# All tools list — sent to the LLM
ALL_TOOLS = [
    EXECUTE_CODE,
    CHECK_JOB_STATUS,
    READ_FILE,
    WRITE_FILE,
    LIST_DIRECTORY,
    SUBMIT_BATCH_JOB,
]

# Tool name to definition mapping
TOOL_MAP = {tool["function"]["name"]: tool for tool in ALL_TOOLS}

VALID_TOOL_NAMES = frozenset(TOOL_MAP.keys())
