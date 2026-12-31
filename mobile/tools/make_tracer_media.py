"""Disposable MP3 tones for the tracer's scripted runs (ticket 19).

Development only. Encodes short sine tones with the LAME encoder wheel that
stays under mobile/.local (lameenc, BSD-3-Clause; LAME, LGPL), so nothing is
installed user-wide and no real music is touched. Every file lands in the
output directory with a manifest of SHA-256 digests, so the copy on a device
can be checked against what was generated.

    python mobile/tools/make_tracer_media.py --out mobile/build/test-media --count 8 --seconds 75

The encoder must already be present under mobile/.local/py-tools (fetched once
with: python -m pip install --no-deps --target mobile/.local/py-tools
lameenc==1.9.0). Without it this reports the missing prerequisite and fails;
it never substitutes another encoder silently.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAMEENC_VERSION = "1.9.0"
SAMPLE_RATE = 44100
BIT_RATE_KBPS = 64


def encoder(tools: Path):
    if not tools.is_dir():
        return None
    sys.path.insert(0, str(tools))
    try:
        import lameenc  # type: ignore
    except Exception:  # noqa: BLE001 - reported below as a missing prerequisite
        return None
    return lameenc


def tone(index: int, seconds: int) -> bytes:
    frequency = 220.0 * (2.0 ** ((index - 1) / 12.0))  # one semitone up per track
    frames = SAMPLE_RATE * seconds
    fade = SAMPLE_RATE // 4
    samples = bytearray()
    for i in range(frames):
        envelope = min(1.0, i / fade, (frames - i) / fade)  # fades in and out, so nothing clicks
        value = int(9000.0 * envelope * math.sin(2.0 * math.pi * frequency * i / SAMPLE_RATE))
        samples += struct.pack("<h", value)
    return bytes(samples)


def encode(lameenc, pcm: bytes) -> bytes:
    enc = lameenc.Encoder()
    enc.set_bit_rate(BIT_RATE_KBPS)
    enc.set_in_sample_rate(SAMPLE_RATE)
    enc.set_channels(1)
    enc.set_quality(5)
    return enc.encode(pcm) + enc.flush()


def frame(identifier: bytes, text: str) -> bytes:
    body = bytes([1]) + text.encode("utf-16")  # 1: UTF-16 with a byte-order mark
    return identifier + struct.pack(">I", len(body)) + bytes([0, 0]) + body


def syncsafe(size: int) -> bytes:
    return bytes(((size >> 21) & 0x7F, (size >> 14) & 0x7F, (size >> 7) & 0x7F, size & 0x7F))


def id3v2(title: str, artist: str, album: str) -> bytes:
    """A minimal ID3v2.3 tag: the mutable metadata an audio payload must not depend on."""
    frames = frame(b"TIT2", title) + frame(b"TPE1", artist) + frame(b"TALB", album)
    return b"ID3" + bytes([3, 0]) + bytes([0]) + syncsafe(len(frames)) + frames


def tagged(lameenc, index: int, seconds: int, title: str, artist: str, album: str) -> bytes:
    return id3v2(title, artist, album) + encode(lameenc, tone(index, seconds))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Generate disposable MP3 tones for the tracer")
    parser.add_argument("--out", required=True)
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--seconds", type=int, default=75)
    parser.add_argument("--tools", default=str(ROOT / "mobile" / ".local" / "py-tools"))
    args = parser.parse_args(argv)

    lameenc = encoder(Path(args.tools))
    if lameenc is None:
        print(json.dumps({"ok": False, "missing_prerequisite": f"lameenc {LAMEENC_VERSION} under {args.tools}"}))
        return 2

    out = Path(args.out)
    if out.exists():
        print(json.dumps({"ok": False, "reason": f"{out} already exists; remove it deliberately first"}))
        return 2
    out.mkdir(parents=True)
    files = {}
    artist = "Fresh Shuffle Tracer"
    for index in range(1, args.count + 1):
        name = f"tone-{index:02d}.mp3"
        data = tagged(lameenc, index, args.seconds, f"Tone {index:02d}", artist, "Disposable")
        (out / name).write_bytes(data)
        files[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "title": f"Tone {index:02d}"}
        if index == 1:
            # The same audio with a different tag: for the identity check after a tag-only edit.
            retagged = tagged(lameenc, index, args.seconds, "Tone One Retagged", artist, "Edited")
            (out / "tone-01-retagged.mp3").write_bytes(retagged)
            files["tone-01-retagged.mp3"] = {
                "sha256": hashlib.sha256(retagged).hexdigest(), "bytes": len(retagged),
                "title": "Tone One Retagged", "same_audio_as": "tone-01.mp3",
            }
    manifest = {
        "schema": "tracer-media/1",
        "encoder": f"lameenc {LAMEENC_VERSION} (LAME), {BIT_RATE_KBPS} kbps mono {SAMPLE_RATE} Hz",
        "seconds": args.seconds,
        "files": files,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out), "files": len(files), "seconds": args.seconds}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
