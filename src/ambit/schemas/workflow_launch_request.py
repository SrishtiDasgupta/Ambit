"""Controller-selected uniform process topology, independent of any workload."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import partial
from pathlib import PurePosixPath

from .workflow_input_error import WorkflowInputError, decode_at, require_fields


AUTHORING_WORKSPACE_ROOT = "/work"
PREPARED_WORKER_ROOT = "/job"
_AUTHORING_FILE_PREFIX = AUTHORING_WORKSPACE_ROOT + "/"
_INVALID_REFERENCE = "script reference is invalid"
_INVALID_TOPOLOGY = "launch topology must be positive and uniform"


def _require_absolute_authoring_path(path: object) -> None:
    if not isinstance(path, str) or not path.startswith(_AUTHORING_FILE_PREFIX):
        raise WorkflowInputError(
            f"Use an absolute file path starting with {_AUTHORING_FILE_PREFIX}.",
            "path", legacy_message=_INVALID_REFERENCE,
        )


@dataclass(frozen=True)
class WorkflowFileReference:
    """Exact bytes selected from the controller's private authoring workspace."""

    path: str
    sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or (
            self.path.startswith("/") and not self.path.startswith(_AUTHORING_FILE_PREFIX)
        ):
            raise WorkflowInputError(
                f"Use a workspace-relative file path or an absolute path under {_AUTHORING_FILE_PREFIX}.",
                "path", legacy_message=_INVALID_REFERENCE,
            )
        relative = self.relative_path
        if (relative in ("", ".") or PurePosixPath(relative).is_absolute()
                or PurePosixPath(relative).as_posix() != relative
                or '..' in PurePosixPath(relative).parts
                or any(ch in self.path for ch in ('\0', '\n', '\r'))):
            raise WorkflowInputError(
                "Use a canonical path without parent traversal, NUL characters or line breaks.",
                "path", legacy_message=_INVALID_REFERENCE,
            )
        if not isinstance(self.sha256, str) or re.fullmatch(r'[0-9a-f]{64}', self.sha256) is None:
            raise WorkflowInputError(
                "Provide the SHA-256 as 64 lowercase hexadecimal characters.",
                "sha256", legacy_message=_INVALID_REFERENCE,
            )

    @property
    def relative_path(self) -> str:
        """The selected name within the pinned authoring directory."""
        return self.path.removeprefix(_AUTHORING_FILE_PREFIX)

    def as_document(self) -> dict[str, str]:
        return {'path': self.path, 'sha256': self.sha256}

    @classmethod
    def from_document(cls, value: object, *, require_absolute: bool = False) -> WorkflowFileReference:
        fields = require_fields(value, {"path", "sha256"}, legacy_message="script reference field set is invalid")
        if require_absolute:
            _require_absolute_authoring_path(fields["path"])
        return cls(**fields)


class WorkflowScriptReference(WorkflowFileReference):
    """A script reference retained for the earlier submission interface."""

    def __post_init__(self) -> None:
        _require_absolute_authoring_path(self.path)
        super().__post_init__()


@dataclass(frozen=True)
class WorkflowApplication:
    """Direct per-rank application argv and the inputs prepared before submission."""

    executable: str
    arguments: tuple[str, ...]
    files: tuple[WorkflowFileReference, ...]

    def __post_init__(self) -> None:
        from .workflow_command_request import validate_command_argv

        if not isinstance(self.arguments, tuple):
            raise WorkflowInputError("Provide an array of argument strings.", "arguments")
        validate_command_argv((self.executable, *self.arguments), field="arguments", executable_field="executable")
        executable = PurePosixPath(self.executable)
        if executable.as_posix() != self.executable or ".." in executable.parts or self.executable == "/":
            raise WorkflowInputError("Use a canonical absolute executable path inside the container.", "executable")
        if not isinstance(self.files, tuple) or len(self.files) > 32:
            raise WorkflowInputError("Select at most 32 file references.", "files")
        for index, item in enumerate(self.files):
            if not isinstance(item, WorkflowFileReference):
                raise WorkflowInputError("Provide a file reference with path and SHA-256.", "files", index)
            if any(ch in item.path for ch in ":,"):
                raise WorkflowInputError("A selected file path cannot contain a colon or comma.", "files", index, "path")
        paths = [PurePosixPath(item.relative_path) for item in self.files]
        if any(a == b or a in b.parents or b in a.parents
               for i, a in enumerate(paths) for b in paths[i + 1:]):
            raise WorkflowInputError("Select distinct file destinations without overlapping paths.", "files")

    @property
    def argv(self) -> tuple[str, ...]:
        return (self.executable, *self.arguments)

    def as_document(self) -> dict[str, object]:
        return {"executable": self.executable, "arguments": list(self.arguments),
                "files": [item.as_document() for item in self.files]}

    @classmethod
    def from_document(cls, value: object, *, require_absolute_files: bool = False) -> WorkflowApplication:
        fields = require_fields(value, {"executable", "arguments", "files"})
        arguments = fields["arguments"]
        if not isinstance(arguments, list):
            raise WorkflowInputError("Provide an array of argument strings.", "arguments")
        files = fields["files"]
        if not isinstance(files, list) or len(files) > 32:
            raise WorkflowInputError("Provide an array of at most 32 file references.", "files")
        selected = decode_at("files", partial(_decode_file_references, require_absolute=require_absolute_files), files)
        return cls(fields["executable"], tuple(arguments), selected)


def _decode_file_references(files: list[object], *, require_absolute: bool) -> tuple[WorkflowFileReference, ...]:
    decode_file = partial(WorkflowFileReference.from_document, require_absolute=require_absolute)
    return tuple(decode_at(index, decode_file, item)
                 for index, item in enumerate(files))


@dataclass(frozen=True)
class WorkflowLaunchRequest:
    """An execution request, not a task requirement or proof of actual allocation.

    The current executor supports uniform process placement. Other resource
    settings remain explicit frozen runtime conditions until their executor and
    evidence semantics are implemented.
    """

    nodes: int
    tasks: int
    script: WorkflowScriptReference | None = None
    application: WorkflowApplication | None = None

    def __post_init__(self) -> None:
        if type(self.nodes) is not int or self.nodes < 1:
            raise WorkflowInputError(
                "Provide a positive integer node count.", "nodes", legacy_message=_INVALID_TOPOLOGY,
            )
        if type(self.tasks) is not int or self.tasks < self.nodes or self.tasks % self.nodes:
            raise WorkflowInputError(
                "Provide an integer task count at least as large as nodes and divisible by nodes.",
                "tasks", legacy_message=_INVALID_TOPOLOGY,
            )
        if self.script is not None and not isinstance(self.script, WorkflowScriptReference):
            raise WorkflowInputError("Provide a script reference with path and SHA-256.", "script")
        if self.application is not None and (
            self.script is not None or not isinstance(self.application, WorkflowApplication)
        ):
            raise WorkflowInputError("Provide a single launch form. Application and script are mutually exclusive.")

    def as_document(self) -> dict[str, object]:
        """Return the complete request, without inferred or default values."""

        value: dict[str, object] = {"nodes": self.nodes, "tasks": self.tasks}
        if self.script is not None:
            value['script'] = self.script.as_document()
        if self.application is not None:
            value['application'] = self.application.as_document()
        return value

    @classmethod
    def from_document(cls, value: object, *, require_absolute_files: bool = False) -> WorkflowLaunchRequest:
        """Reject missing, unknown, boolean, or unsupported topology fields."""

        fields = require_fields(value, {"nodes", "tasks"}, optional=frozenset({"script", "application"}))
        if "script" in fields and "application" in fields:
            raise WorkflowInputError("Choose one launch form. Application and script are mutually exclusive.")
        decode_application = partial(WorkflowApplication.from_document, require_absolute_files=require_absolute_files)
        return cls(nodes=fields["nodes"], tasks=fields["tasks"],
                   script=decode_at("script", WorkflowScriptReference.from_document, fields["script"])
                   if "script" in fields else None,
                   application=decode_at("application", decode_application, fields["application"])
                   if "application" in fields else None)


def launch_document(value: WorkflowLaunchRequest | None) -> dict[str, object] | None:
    return None if value is None else value.as_document()


def decode_launch(value: object, *, require_absolute_files: bool = False) -> WorkflowLaunchRequest | None:
    return None if value is None else WorkflowLaunchRequest.from_document(
        value, require_absolute_files=require_absolute_files,
    )
