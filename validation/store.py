"""Isolated run storage: where evidence may be written, and what is refused.

Scoped profile section 6: runtime stores live only beneath
``validation/runs/<run-id>/``. Every path is resolved before use and refused
when it escapes that root, aliases a genuine data directory, or is reached
through a symlink or junction. Nothing here starts a server or opens a socket.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from .listener import canonical

RUN_ROOT_PARTS = ("validation", "runs")
FORBIDDEN_DATA_ROOTS = ("prototype/data",)
FORBIDDEN_PORTS = (8765,)
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")


class PathRejected(ValueError):
    pass


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def _within(child: Path, parent: Path) -> bool:
    child, parent = os.path.normcase(str(child)), os.path.normcase(str(parent))
    return child == parent or child.startswith(parent.rstrip("\\/") + os.sep)


def _link_free(path: Path, stop: Path) -> None:
    """Refuse symlinks and junctions anywhere between ``stop`` and ``path``."""
    current = path
    while True:
        if current.exists() and (current.is_symlink() or _is_junction(current)):
            raise PathRejected(f"{current} is a link, not a real directory")
        if _same_path(current, stop):
            return
        if _same_path(current, current.parent):
            raise PathRejected(f"{path} is not under {stop}")
        current = current.parent


def _is_junction(path: Path) -> bool:
    try:
        return bool(os.lstat(path).st_file_attributes & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT
    except AttributeError:  # non-Windows hosts have no reparse attribute
        return False


def forbidden_roots(root: Path) -> list[Path]:
    roots = [root / rel for rel in FORBIDDEN_DATA_ROOTS]
    data = root / "prototype" / "data"
    if data.is_dir():  # aliases by junction or symlink resolve elsewhere
        roots.append(data.resolve())
    return roots


def run_dir(root: Path, run_id: str, create: bool) -> Path:
    """The one directory a run may write to, after every rejection check."""
    if not RUN_ID.match(run_id or ""):
        raise PathRejected(f"run id {run_id!r} is not a plain name")
    root = Path(root).resolve()
    runs = root / RUN_ROOT_PARTS[0] / RUN_ROOT_PARTS[1]
    target = runs / run_id
    for forbidden in forbidden_roots(root):
        if _within(target, forbidden) or _within(forbidden, target):
            raise PathRejected(f"{target} overlaps the genuine data root {forbidden}")
    if create:
        runs.mkdir(parents=True, exist_ok=True)
        _link_free(runs, root)
    if target.exists():
        _link_free(target, root)
    if not _within(target.resolve(), root):
        raise PathRejected(f"{target} resolves outside the repository")
    if create:
        target.mkdir(exist_ok=True)
    return target


def synthetic_dir(run: Path) -> Path:
    """Isolated state directory for a run's runtime stores."""
    path = run / "synthetic"
    path.mkdir(exist_ok=True)
    _link_free(path, run)
    return path


def check_safe(path: Path, root: Path | None = None) -> Path:
    """Resolve any path and refuse escapes, links and genuine data directories."""
    root = Path(root or repo_root()).resolve()
    resolved = Path(path).resolve()
    if not _within(resolved, root):
        raise PathRejected(f"{path} resolves outside the repository")
    for forbidden in forbidden_roots(root):
        if _within(resolved, forbidden):
            raise PathRejected(f"{path} is inside or aliases the genuine data root {forbidden}")
    _link_free(Path(path).absolute(), root)
    return resolved


def write_json_atomic(path: Path, payload) -> None:
    """Write canonical JSON through a temp file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical(payload).encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def refuse_live_endpoint(port: int = FORBIDDEN_PORTS[0]) -> None:
    """Refuse a connection attempt to the live prototype's port."""
    if port in FORBIDDEN_PORTS:
        raise PathRejected(f"port {port} is the live prototype; validation never uses it")
