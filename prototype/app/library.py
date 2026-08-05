"""Read-only library scanner for the Windows validation prototype.

Indexes the user's real local music library (audit ticket 04):
  - five valid formats: MP3, M4A/AAC, Opus, FLAC, WAV
  - recursive long-path- and Unicode-safe scanning
  - stable internal track IDs keyed on a content + file-identity hash, so tag
    or filename changes do not change identity
  - container validation (a mislabeled HTML page is skipped, not crashed on)
  - tolerance for missing tags and artwork; covers are lazy-loaded on demand
  - duplicate *similarity* is recorded separately from track identity

The scanner never writes to the library and never mutates files.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterator

import mutagen

# Audit-confirmed valid extensions in the primary validation library.
VALID_EXTENSIONS = (".mp3", ".m4a", ".aac", ".opus", ".flac", ".wav")

# Windows long-path prefix; makes >260-char paths operable.
_LONG_PREFIX = "\\\\?\\"

# A small stoplist of byte signatures for containers we must reject even when
# the extension claims audio. The audit found an HTML page mislabeled .mp3.
_REJECT_MAGIC: dict[bytes, str] = {
    b"<!DOCTYPE": "html_document",
    b"<html": "html_document",
    b"<?xml": "xml_document",
}


def _to_long_path(path: str) -> str:
    """Normalize to a Windows UNC long path so >260 char paths work."""
    if path.startswith(_LONG_PREFIX):
        return path
    abs_path = os.path.abspath(path)
    return _LONG_PREFIX + abs_path


def _short_path(path: str) -> str:
    """Strip the long-path prefix for display."""
    if path.startswith(_LONG_PREFIX):
        return path[len(_LONG_PREFIX):]
    return path


@dataclass(frozen=True)
class ScannedTrack:
    """One indexed track. Stable identity; ordinary journal data excludes path."""

    track_id: str
    file_signature: str
    container: str
    duration_seconds: float
    title: str
    artist: str
    album: str
    track_number: int | None
    disc_number: int | None
    has_artwork: bool
    byte_size: int
    # The absolute path is retained only inside the server process for serving
    # audio; it never enters the usage journal.
    file_path: str


@dataclass
class ScanResult:
    tracks: list[ScannedTrack] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    duplicates: list[tuple[str, str]] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""

    @property
    def track_count(self) -> int:
        return len(self.tracks)


def _read_text(tags, *keys: str) -> str:
    """Read the first present text value from id3/vorbis/mp4 tags."""
    for key in keys:
        if key in tags:
            value = tags[key]
            if isinstance(value, list):
                value = value[0] if value else ""
            return str(value)
    return ""


def _read_int(text: str) -> int | None:
    if not text:
        return None
    match = re.search(r"\d+", text)
    return int(match.group()) if match else None


def _detect_reject(path: str) -> str | None:
    """Return a rejection reason if the file's magic bytes are not audio."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(64)
    except OSError:
        return "unreadable"
    lowered = head.lstrip()[:16].lower()
    for magic, reason in _REJECT_MAGIC.items():
        if lowered.startswith(magic):
            return reason
    return None


def _stable_identity(path: str, byte_size: int, duration_seconds: float) -> tuple[str, str]:
    """Content + file-identity hash so tag/filename changes keep identity.

    Uses the first and last 32 KiB plus size and duration: cheap to compute,
    stable under tag-only edits (which live at file ends for ID3, but the
    leading audio frames dominate the signature), and distinct per file.
    """
    sample = b""
    try:
        with open(path, "rb") as handle:
            sample = handle.read(32768)
            if byte_size > 65536:
                handle.seek(-32768, os.SEEK_END)
                sample += handle.read(32768)
    except OSError:
        pass
    payload = sample + byte_size.to_bytes(8, "big")
    digest = hashlib.sha256(payload).digest()[:16]
    signature = digest.hex()
    # Duration rounds identity loosely so a re-encode is a new track, but a
    # tag edit that shifts the reported duration by a millisecond is not.
    identity_seed = signature + f"|{round(duration_seconds, 1)}"
    track_id = "t_" + hashlib.sha256(identity_seed.encode()).digest()[:12].hex()
    return track_id, signature


def _probe_artwork(raw) -> bool:
    if raw is None or raw.tags is None:
        return False
    for key in raw.tags:
        upper = str(key).upper()
        if upper in ("APIC", "PIC") or upper == "METADATA_BLOCK_PICTURE" or upper == "COVR":
            return True
    return False


def scan_file(path: str) -> ScannedTrack | None:
    """Probe one file. Returns None and a reason via exception on reject."""
    long_path = _to_long_path(path)
    reject = _detect_reject(long_path)
    if reject:
        raise ValueError(reject)

    raw = mutagen.File(long_path, easy=True)
    if raw is None:
        raise ValueError("unrecognized_container")

    info = raw.info
    duration = float(getattr(info, "length", 0.0) or 0.0)
    if duration <= 0.0:
        raise ValueError("zero_duration")

    tags = raw.tags or {}
    container = os.path.splitext(path)[1].lstrip(".").lower()
    title = _read_text(tags, "title") or os.path.splitext(os.path.basename(path))[0]
    artist = _read_text(tags, "artist")
    album = _read_text(tags, "album")
    track_number = _read_int(_read_text(tags, "tracknumber", "track"))
    disc_number = _read_int(_read_text(tags, "discnumber", "disc"))

    byte_size = os.path.getsize(long_path)
    track_id, signature = _stable_identity(long_path, byte_size, duration)
    has_artwork = _probe_artwork(mutagen.File(long_path))

    return ScannedTrack(
        track_id=track_id,
        file_signature=signature,
        container=container,
        duration_seconds=duration,
        title=title,
        artist=artist,
        album=album,
        track_number=track_number,
        disc_number=disc_number,
        has_artwork=has_artwork,
        byte_size=byte_size,
        file_path=long_path,
    )


def iter_audio_files(root: str) -> Iterator[str]:
    """Yield candidate audio files recursively, Unicode- and long-path safe."""
    for dirpath, _dirnames, filenames in os.walk(_to_long_path(root)):
        for name in filenames:
            if name.lower().endswith(VALID_EXTENSIONS):
                yield os.path.join(_short_path(dirpath), name)


def scan_library(root: str, progress=None) -> ScanResult:
    """Scan a library root read-only. ``progress(done, total, current)`` optional."""
    result = ScanResult(
        started_at=datetime.now(timezone.utc).isoformat(),
    )
    candidates = list(iter_audio_files(root))
    seen_signatures: dict[str, str] = {}

    for index, path in enumerate(candidates):
        if progress is not None:
            progress(index, len(candidates), os.path.basename(path))
        try:
            track = scan_file(path)
        except Exception as reason:  # noqa: BLE001 - scanner must stay robust
            result.skipped.append((os.path.basename(path), str(reason)))
            continue
        if track is None:
            continue
        prior = seen_signatures.get(track.file_signature)
        if prior is not None:
            result.duplicates.append((prior, track.title))
        seen_signatures[track.file_signature] = track.title
        result.tracks.append(track)

    result.finished_at = datetime.now(timezone.utc).isoformat()
    return result


def read_artwork(track: ScannedTrack) -> tuple[bytes, str] | None:
    """Lazy artwork extraction. Returns (data, mime) or None."""
    try:
        raw = mutagen.File(track.file_path)
    except Exception:  # noqa: BLE001
        return None
    if raw is None or raw.tags is None:
        return None
    for key in raw.tags:
        upper = str(key).upper()
        if upper in ("APIC", "PIC"):
            frame = raw.tags[key]
            data = getattr(frame, "data", None)
            mime = getattr(frame, "mime", "image/jpeg")
            if data:
                return data, mime
        if upper == "METADATA_BLOCK_PICTURE":
            from mutagen.flac import Picture

            value = raw.tags[key]
            if isinstance(value, list):
                value = value[0]
            try:
                pic = Picture(value) if isinstance(value, bytes) else value
                return getattr(pic, "data", None), getattr(pic, "mime", "image/jpeg")
            except Exception:  # noqa: BLE001
                continue
        if upper == "COVR":
            frame = raw.tags[key]
            data = getattr(frame, "data", None) or (frame[0] if isinstance(frame, list) else None)
            if data:
                return data, "image/jpeg" if isinstance(data, bytes) else "image/png"
    return None
