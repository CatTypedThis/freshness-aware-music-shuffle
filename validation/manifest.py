"""Manifest loading, schema checking and source identity (av-manifest/3).

The repository has no JSON Schema library, so this validates the exact subset
the manifest schema uses: type, const, enum, required, properties,
additionalProperties, pattern, anyOf, allOf and if/then. A manifest that
validates is well-formed, not authorized: the example keeps its source digests
null and ``status: proposed`` by design.

Identity (scoped profile section 5):

- ``spec_sha256`` hashes a canonical sorted path/sha index of both active specs
- ``tree_sha256`` hashes the same kind of index over the complete effective
  source, including uncommitted files, never the Git commit alone
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .listener import canonical

SCHEMA_VERSION = "av-manifest/3"
EXPERIMENT_VERSION = "av/3-scoped"

# The effective source: the validation package (minus its runtime evidence and
# caches), the active specs, and the prototype sources the audit read.
SOURCE_GLOBS = (
    ("validation", "*.py"),
    ("specs", "*.md"),
    ("specs", "*.json"),
    ("prototype", "*.py"),
    ("prototype/app", "*.py"),
    ("prototype/app/static", "*"),
)
ACTIVE_SPECS = ("specs/automated-validation.md", "specs/automated-validation-snapshot.md")
EXCLUDED_PARTS = ("runs", "__pycache__")


class ManifestError(ValueError):
    pass


def _check(instance, schema: dict, path: str, errors: list[str]) -> None:
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected {schema['const']!r}, got {instance!r}")
        return
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} is not one of {schema['enum']!r}")
        return
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        types = {"object": dict, "string": str, "null": type(None), "array": list,
                 "number": (int, float), "integer": int, "boolean": bool}
        ok = any(isinstance(instance, types[k]) for k in kinds)
        if not ok:
            errors.append(f"{path}: expected type {kinds}, got {type(instance).__name__}")
            return
    if "anyOf" in schema:
        if not any(_passes(instance, s) for s in schema["anyOf"]):
            errors.append(f"{path}: matches none of anyOf")
    if isinstance(instance, str) and "pattern" in schema:
        # fullmatch: a trailing newline must not slip past an anchored pattern
        if not re.fullmatch(schema["pattern"].rstrip("$"), instance, re.DOTALL):
            errors.append(f"{path}: {instance!r} fails the path pattern")
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing {key}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unexpected property {key}")
        for key, sub_schema in props.items():
            if key in instance:
                _check(instance[key], sub_schema, f"{path}.{key}", errors)
    if isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            _check(item, schema["items"], f"{path}[{i}]", errors)
    for sub_schema in schema.get("allOf", []):
        _check(instance, sub_schema, path, errors)
    if "if" in schema and _passes(instance, schema["if"]):
        _check(instance, schema.get("then", {}), path, errors)


def _passes(instance, schema: dict) -> bool:
    errors: list[str] = []
    _check(instance, schema, "$", errors)
    return not errors


def validate(manifest: dict, schema: dict) -> list[str]:
    """Every way ``manifest`` departs from ``schema``, as readable strings."""
    errors: list[str] = []
    _check(manifest, schema, "manifest", errors)
    return errors


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _index(root: Path, relative_paths) -> dict[str, str]:
    return {p.replace("\\", "/"): _sha(root / p) for p in sorted(set(relative_paths))}


def source_files(root: Path) -> list[str]:
    """Effective source paths relative to the repository root."""
    files: list[str] = []
    for folder, pattern in SOURCE_GLOBS:
        base = root / folder
        for path in sorted(base.glob(pattern)):
            parts = path.relative_to(root).parts
            if path.is_file() and not any(part in EXCLUDED_PARTS for part in parts):
                files.append("/".join(parts))
    return files


def identity(root: Path) -> dict:
    """Spec and tree digests plus the path/sha index they are derived from."""
    root = Path(root)
    files = source_files(root)
    index = _index(root, files)
    spec_index = {p: index[p] for p in ACTIVE_SPECS}
    return {"spec_sha256": hashlib.sha256(canonical(spec_index).encode()).hexdigest(),
            "tree_sha256": hashlib.sha256(canonical(index).encode()).hexdigest(),
            "files": index}


def load(root: Path, relative: str) -> tuple[dict, list[str]]:
    """Load a manifest and check it against the schema beside the specs."""
    root = Path(root)
    path = root / relative
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestError(f"cannot read manifest {relative}: {exc}") from exc
    schema = json.loads((root / "specs" / "automated-validation.manifest.schema.json")
                        .read_text(encoding="utf-8"))
    return manifest, validate(manifest, schema)


def approval_record_resolved(root: Path, record: str | None) -> tuple[bool, str]:
    """Whether the planning record names a resolved, Kirill-approved ticket."""
    if not record:
        return False, "manifest names no approval record"
    path = root / record
    if not path.is_file():
        return False, f"approval record {record} is missing"
    text = path.read_text(encoding="utf-8")
    if not re.search(r"^Status:\s*resolved", text, re.M | re.I):
        return False, f"{record} is not a resolved ticket"
    if "Kirill approved" not in text and "approved by Kirill" not in text:
        return False, f"{record} does not record Kirill's approval"
    return True, "approval record is resolved and records Kirill's approval"
