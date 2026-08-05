#!/usr/bin/env python3
"""Read-only aggregate audit of local music-library roots."""

from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import os
import re
import statistics
import sys
import unicodedata
from pathlib import Path
from typing import Any

import mutagen
from PIL import Image


AUDIO_EXTENSIONS = {".mp3", ".flac", ".wav", ".wma", ".m4a", ".aac", ".ogg", ".opus"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
TAG_FIELDS = ("title", "artist", "album", "albumartist", "tracknumber", "discnumber", "date", "genre")
MOJIBAKE_MARKERS = ("Ã", "Â", "â€", "ï¿½", "\ufffd")


def rel(path: Path, root: Path) -> str:
    return str(path.relative_to(root)).replace("\\", "/")


def values(tags: Any, key: str) -> list[str]:
    if not tags:
        return []
    raw = tags.get(key, [])
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raw = [raw]
    result = []
    for value in raw:
        text = str(value).strip()
        if text:
            result.append(text)
    return result


def artwork_present(full_audio: Any) -> bool:
    if full_audio is None:
        return False
    if getattr(full_audio, "pictures", None):
        return True
    tags = getattr(full_audio, "tags", None)
    if not tags:
        return False
    try:
        if hasattr(tags, "getall") and tags.getall("APIC"):
            return True
    except Exception:
        pass
    lowered = {str(key).lower() for key in tags.keys()}
    return any(
        key == "covr"
        or key.startswith("wm/picture")
        or key.startswith("cover art")
        or key.startswith("metadata_block_picture")
        for key in lowered
    )


def inspect_artwork(full_audio: Any) -> dict[str, Any]:
    payloads: list[tuple[bytes, str]] = []
    if full_audio is None:
        return {"present": False, "items": []}
    for picture in getattr(full_audio, "pictures", []) or []:
        payloads.append((bytes(picture.data), str(getattr(picture, "mime", "") or "")))
    tags = getattr(full_audio, "tags", None)
    if tags and hasattr(tags, "getall"):
        try:
            for picture in tags.getall("APIC"):
                payloads.append((bytes(picture.data), str(getattr(picture, "mime", "") or "")))
        except Exception:
            pass
    if tags:
        try:
            for picture in tags.get("covr", []) or []:
                payloads.append((bytes(picture), ""))
        except Exception:
            pass
    items = []
    for data, declared_mime in payloads:
        item: dict[str, Any] = {"bytes": len(data), "declared_mime": declared_mime or "unknown"}
        try:
            with Image.open(io.BytesIO(data)) as image:
                item.update(
                    {
                        "decoded": True,
                        "format": str(image.format or "unknown"),
                        "width": int(image.width),
                        "height": int(image.height),
                    }
                )
        except Exception as exc:
            item.update({"decoded": False, "decode_error": f"{type(exc).__name__}: {exc}"})
        items.append(item)
    return {"present": bool(items) or artwork_present(full_audio), "items": items}


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(character for character in text if character.isalnum())


def counter_dict(counter: collections.Counter[Any]) -> dict[str, int]:
    return {str(key): value for key, value in counter.most_common()}


def sample_paths(paths: list[str], limit: int = 12) -> list[str]:
    return sorted(paths, key=str.casefold)[:limit]


def sampled_digest(path: Path, size: int) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        digest.update(handle.read(64 * 1024))
        if size > 64 * 1024:
            handle.seek(max(0, size - 64 * 1024))
            digest.update(handle.read(64 * 1024))
    return digest.hexdigest()


def full_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_root(root: Path) -> dict[str, Any]:
    audio_files: list[Path] = []
    image_files: list[Path] = []
    other_files: list[Path] = []
    directories: set[Path] = set()
    for current, directory_names, file_names in os.walk(root):
        current_path = Path(current)
        directories.add(current_path)
        directory_names.sort(key=str.casefold)
        file_names.sort(key=str.casefold)
        for filename in file_names:
            path = current_path / filename
            extension = path.suffix.lower()
            if extension in AUDIO_EXTENSIONS:
                audio_files.append(path)
            elif extension in IMAGE_EXTENSIONS:
                image_files.append(path)
            else:
                other_files.append(path)

    records: list[dict[str, Any]] = []
    parse_errors: list[dict[str, str]] = []
    for path in audio_files:
        relative = rel(path, root)
        try:
            stat = path.stat()
            easy_audio = mutagen.File(path, easy=True)
            full_audio = mutagen.File(path, easy=False)
            if easy_audio is None or full_audio is None:
                raise ValueError("Mutagen could not identify the audio container")
            info = getattr(full_audio, "info", None)
            tags = getattr(easy_audio, "tags", None)
            tag_values = {field: values(tags, field) for field in TAG_FIELDS}
            artwork = inspect_artwork(full_audio)
            records.append(
                {
                    "path": relative,
                    "absolute_path_length": len(str(path)),
                    "extension": path.suffix.lower(),
                    "size": stat.st_size,
                    "mtime_year": __import__("datetime").datetime.fromtimestamp(stat.st_mtime).year,
                    "depth": len(path.relative_to(root).parts) - 1,
                    "tags": tag_values,
                    "artwork": artwork["present"],
                    "artwork_items": artwork["items"],
                    "duration": float(getattr(info, "length", 0.0) or 0.0),
                    "bitrate": int(getattr(info, "bitrate", 0) or 0),
                    "sample_rate": int(getattr(info, "sample_rate", 0) or 0),
                    "channels": int(getattr(info, "channels", 0) or 0),
                    "codec": type(full_audio).__name__,
                }
            )
        except Exception as exc:
            parse_errors.append({"path": relative, "error": f"{type(exc).__name__}: {exc}"})

    extension_counts = collections.Counter(path.suffix.lower() for path in audio_files)
    extension_bytes = collections.Counter()
    for path in audio_files:
        extension_bytes[path.suffix.lower()] += path.stat().st_size

    missing_tags: dict[str, list[str]] = {}
    for field in TAG_FIELDS:
        missing_tags[field] = [record["path"] for record in records if not record["tags"][field]]

    placeholder_by_field: dict[str, list[str]] = collections.defaultdict(list)
    multi_value_by_field: dict[str, list[str]] = collections.defaultdict(list)
    mojibake_paths: list[str] = []
    non_ascii_paths: list[str] = []
    special_character_paths: list[str] = []
    for record in records:
        if any(ord(character) > 127 for character in record["path"]):
            non_ascii_paths.append(record["path"])
        if re.search(r"[\[\](){}&'!,+;#]", record["path"]):
            special_character_paths.append(record["path"])
        all_text = [record["path"]]
        for field, field_values in record["tags"].items():
            all_text.extend(field_values)
            if len(field_values) > 1:
                multi_value_by_field[field].append(record["path"])
            if any(normalized(value) in {"unknown", "unknownartist", "unknownalbum", "variousartists"} for value in field_values):
                placeholder_by_field[field].append(record["path"])
        if any(marker in text for marker in MOJIBAKE_MARKERS for text in all_text):
            mojibake_paths.append(record["path"])

    # Candidate duplicate groups by exact bytes, hashing only equal-size candidates.
    by_size: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    for record in records:
        by_size[record["size"]].append(record)
    sampled_groups: dict[tuple[int, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for size_group in by_size.values():
        if len(size_group) < 2:
            continue
        for record in size_group:
            path = root / record["path"]
            sampled_groups[(record["size"], sampled_digest(path, record["size"]))].append(record)
    exact_hash_groups: dict[str, list[str]] = collections.defaultdict(list)
    for sample_group in sampled_groups.values():
        if len(sample_group) < 2:
            continue
        for record in sample_group:
            path = root / record["path"]
            exact_hash_groups[full_digest(path)].append(record["path"])
    exact_duplicates = [sorted(group, key=str.casefold) for group in exact_hash_groups.values() if len(group) > 1]
    exact_duplicates.sort(key=lambda group: (-len(group), group[0].casefold()))

    metadata_groups: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    basename_groups: dict[str, list[str]] = collections.defaultdict(list)
    format_variant_groups: dict[str, list[str]] = collections.defaultdict(list)
    format_variant_marker = re.compile(r"\s*\(\d+kbit_(?:AAC|Opus)\)$", re.IGNORECASE)
    for record in records:
        artists = record["tags"]["artist"]
        titles = record["tags"]["title"]
        if artists and titles:
            key = (normalized(artists[0]), normalized(titles[0]))
            if all(key):
                metadata_groups[key].append(record["path"])
        basename_groups[normalized(Path(record["path"]).stem)].append(record["path"])
        stem = Path(record["path"]).stem
        format_variant_groups[normalized(format_variant_marker.sub("", stem))].append(record["path"])
    metadata_duplicates = [sorted(group, key=str.casefold) for group in metadata_groups.values() if len(group) > 1]
    metadata_duplicates.sort(key=lambda group: (-len(group), group[0].casefold()))
    basename_duplicates = [sorted(group, key=str.casefold) for group in basename_groups.values() if len(group) > 1]
    basename_duplicates.sort(key=lambda group: (-len(group), group[0].casefold()))
    format_variants = [
        sorted(group, key=str.casefold)
        for group in format_variant_groups.values()
        if len(group) > 1 and any(format_variant_marker.search(Path(path).stem) for path in group)
    ]
    format_variants.sort(key=lambda group: (-len(group), group[0].casefold()))

    album_groups: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for record in records:
        albums = record["tags"]["album"]
        album_artists = record["tags"]["albumartist"] or record["tags"]["artist"]
        if albums:
            album_groups[(normalized(album_artists[0]) if album_artists else "", normalized(albums[0]))].append(record)
    album_art_states = collections.Counter()
    for group in album_groups.values():
        count = sum(1 for record in group if record["artwork"])
        if count == len(group):
            album_art_states["all_tracks"] += 1
        elif count:
            album_art_states["partial"] += 1
        else:
            album_art_states["none"] += 1

    artwork_items = [
        {"path": record["path"], **item}
        for record in records
        for item in record["artwork_items"]
    ]
    decoded_artwork = [item for item in artwork_items if item["decoded"]]
    largest_artwork = sorted(artwork_items, key=lambda item: item["bytes"], reverse=True)[:10]
    largest_dimensions = sorted(
        decoded_artwork,
        key=lambda item: item["width"] * item["height"],
        reverse=True,
    )[:10]

    top_level = collections.Counter()
    for record in records:
        parts = Path(record["path"]).parts
        top_level[parts[0] if len(parts) > 1 else "<root>"] += 1

    duration_records = [record for record in records if record["duration"] > 0]
    duration_values = [record["duration"] for record in duration_records]
    longest = sorted(duration_records, key=lambda item: item["duration"], reverse=True)[:10]
    shortest = sorted(duration_records, key=lambda item: item["duration"])[:10]
    long_paths = sorted(records, key=lambda item: item["absolute_path_length"], reverse=True)[:10]

    def technical_distribution(field: str, transform=lambda value: value) -> dict[str, int]:
        return counter_dict(collections.Counter(transform(record[field]) for record in records if record[field]))

    return {
        "root": str(root),
        "file_inventory": {
            "audio_files": len(audio_files),
            "parsed_audio_files": len(records),
            "parse_failures": len(parse_errors),
            "audio_bytes": sum(path.stat().st_size for path in audio_files),
            "parsed_audio_bytes": sum(record["size"] for record in records),
            "formats": {
                extension: {"files": extension_counts[extension], "bytes": extension_bytes[extension]}
                for extension in sorted(extension_counts)
            },
            "external_image_files": len(image_files),
            "other_files": len(other_files),
            "directories_including_root": len(directories),
        },
        "parse_errors": parse_errors,
        "metadata": {
            "missing": {
                field: {"count": len(paths), "examples": sample_paths(paths)} for field, paths in missing_tags.items()
            },
            "placeholder_values": {
                field: {"count": len(paths), "examples": sample_paths(paths)}
                for field, paths in sorted(placeholder_by_field.items())
            },
            "multiple_values": {
                field: {"count": len(paths), "examples": sample_paths(paths)}
                for field, paths in sorted(multi_value_by_field.items())
            },
            "mojibake_suspects": {"count": len(mojibake_paths), "examples": sample_paths(mojibake_paths)},
            "missing_title_or_artist": sum(
                1 for record in records if not record["tags"]["title"] or not record["tags"]["artist"]
            ),
            "missing_both_title_and_artist": sum(
                1 for record in records if not record["tags"]["title"] and not record["tags"]["artist"]
            ),
        },
        "artwork": {
            "tracks_with_embedded_art": sum(1 for record in records if record["artwork"]),
            "tracks_without_embedded_art": sum(1 for record in records if not record["artwork"]),
            "external_images": sample_paths([rel(path, root) for path in image_files], 25),
            "tagged_album_groups": len(album_groups),
            "tagged_album_art_coverage": counter_dict(album_art_states),
            "embedded_image_objects": len(artwork_items),
            "tracks_with_multiple_embedded_images": sum(
                1 for record in records if len(record["artwork_items"]) > 1
            ),
            "embedded_image_bytes": sum(item["bytes"] for item in artwork_items),
            "largest_embedded_images": largest_artwork,
            "largest_embedded_dimensions": largest_dimensions,
            "undecodable_embedded_images": sum(1 for item in artwork_items if not item["decoded"]),
            "decoded_image_formats": counter_dict(
                collections.Counter(item["format"] for item in decoded_artwork)
            ),
        },
        "structure": {
            "depth_distribution": counter_dict(collections.Counter(record["depth"] for record in records)),
            "top_level_audio_counts": counter_dict(top_level),
            "audio_files_at_root": sum(1 for record in records if record["depth"] == 0),
            "max_absolute_path_length": max((record["absolute_path_length"] for record in records), default=0),
            "longest_paths": [
                {"length": record["absolute_path_length"], "path": record["path"]} for record in long_paths
            ],
        },
        "technical": {
            "total_duration_seconds": sum(duration_values),
            "median_duration_seconds": statistics.median(duration_values) if duration_values else 0,
            "shorter_than_30_seconds": sum(1 for value in duration_values if value < 30),
            "longer_than_20_minutes": sum(1 for value in duration_values if value > 1200),
            "longest": [{"seconds": record["duration"], "path": record["path"]} for record in longest],
            "shortest": [{"seconds": record["duration"], "path": record["path"]} for record in shortest],
            "codecs": technical_distribution("codec"),
            "bitrates_kbps": technical_distribution("bitrate", lambda value: round(value / 1000)),
            "sample_rates_hz": technical_distribution("sample_rate"),
            "channels": technical_distribution("channels"),
            "mtime_years": technical_distribution("mtime_year"),
        },
        "duplicates": {
            "exact_hash_groups": len(exact_duplicates),
            "exact_extra_copies": sum(len(group) - 1 for group in exact_duplicates),
            "exact_groups": exact_duplicates[:25],
            "artist_title_groups": len(metadata_duplicates),
            "artist_title_extra_entries": sum(len(group) - 1 for group in metadata_duplicates),
            "artist_title_groups_examples": metadata_duplicates[:25],
            "normalized_basename_groups": len(basename_duplicates),
            "normalized_basename_extra_entries": sum(len(group) - 1 for group in basename_duplicates),
            "normalized_basename_groups_examples": basename_duplicates[:25],
            "format_variant_groups": len(format_variants),
            "format_variant_extra_entries": sum(len(group) - 1 for group in format_variants),
            "format_variant_groups_examples": format_variants[:25],
        },
        "path_edge_cases": {
            "non_ascii": {"count": len(non_ascii_paths), "examples": sample_paths(non_ascii_paths)},
            "special_characters": {"count": len(special_character_paths), "examples": sample_paths(special_character_paths)},
        },
    }


def compare_roots(roots: list[Path]) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for root in roots:
        resolved_root = root.resolve()
        for current, _, file_names in os.walk(resolved_root):
            for filename in file_names:
                path = Path(current) / filename
                if path.suffix.lower() not in AUDIO_EXTENSIONS:
                    continue
                try:
                    easy_audio = mutagen.File(path, easy=True)
                    tag_values = {
                        field: values(getattr(easy_audio, "tags", None), field) if easy_audio else []
                        for field in ("artist", "title")
                    }
                except Exception:
                    tag_values = {"artist": [], "title": []}
                files.append(
                    {
                        "root": str(resolved_root),
                        "path": path,
                        "relative": rel(path, resolved_root),
                        "size": path.stat().st_size,
                        "artist": tag_values["artist"],
                        "title": tag_values["title"],
                    }
                )

    size_groups: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    for record in files:
        size_groups[record["size"]].append(record)
    sampled_groups: dict[tuple[int, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for group in size_groups.values():
        if len({record["root"] for record in group}) < 2:
            continue
        for record in group:
            sampled_groups[(record["size"], sampled_digest(record["path"], record["size"]))].append(record)
    hash_groups: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for group in sampled_groups.values():
        if len({record["root"] for record in group}) < 2:
            continue
        for record in group:
            hash_groups[full_digest(record["path"])].append(record)

    metadata_groups: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    basename_groups: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for record in files:
        if record["artist"] and record["title"]:
            key = (normalized(record["artist"][0]), normalized(record["title"][0]))
            if all(key):
                metadata_groups[key].append(record)
        basename_groups[normalized(Path(record["relative"]).stem)].append(record)

    def spanning(groups: Any) -> list[list[dict[str, Any]]]:
        result = []
        for group in groups.values():
            if len({record["root"] for record in group}) > 1:
                result.append(group)
        result.sort(key=lambda group: (-len(group), group[0]["relative"].casefold()))
        return result

    def printable(groups: list[list[dict[str, Any]]]) -> list[list[str]]:
        return [
            sorted(
                [f'{record["root"]} :: {record["relative"]}' for record in group],
                key=str.casefold,
            )
            for group in groups[:25]
        ]

    exact = spanning(hash_groups)
    metadata = spanning(metadata_groups)
    basenames = spanning(basename_groups)
    return {
        "exact_hash_groups": len(exact),
        "exact_extra_entries": sum(len(group) - 1 for group in exact),
        "exact_groups": printable(exact),
        "artist_title_groups": len(metadata),
        "artist_title_extra_entries": sum(len(group) - 1 for group in metadata),
        "artist_title_groups_examples": printable(metadata),
        "normalized_basename_groups": len(basenames),
        "normalized_basename_extra_entries": sum(len(group) - 1 for group in basenames),
        "normalized_basename_groups_examples": printable(basenames),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", action="append", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = {"schema_version": 2, "roots": []}
    for root in args.root:
        if not root.is_dir():
            raise SystemExit(f"Not a directory: {root}")
        result["roots"].append(audit_root(root.resolve()))
    if len(args.root) > 1:
        result["cross_root_comparison"] = compare_roots(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
