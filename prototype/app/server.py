"""Local HTTP server for the Windows validation prototype.

Serves:
  - the static player-first frontend
  - a JSON API over app state (scan, pools, shuffle, queue, preferences)
  - lazy artwork
  - range-request audio so the browser audio element can seek

Local-only: binds to 127.0.0.1. No remote access.
"""

from __future__ import annotations

import json
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from state import AppState

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
AUDIO_MIME = {
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".wav": "audio/wav",
}


def _track_brief(track) -> dict:
    return {
        "track_id": track.track_id,
        "title": track.title,
        "artist": track.artist,
        "album": track.album,
        "duration": round(track.duration_seconds, 1),
        "container": track.container,
        "has_artwork": track.has_artwork,
    }


class Handler(BaseHTTPRequestHandler):
    state: AppState  # injected via the server factory

    # --- Utility -----------------------------------------------------------

    def log_message(self, *args):  # silence default stderr logging
        pass

    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status, message):
        self._send_json({"error": message}, status=status)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    # --- Routing -----------------------------------------------------------

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/" or path == "/index.html":
            self._serve_static("index.html", "text/html; charset=utf-8")
        elif path == "/styles.css":
            self._serve_static("styles.css", "text/css; charset=utf-8")
        elif path == "/app.js":
            self._serve_static("app.js", "application/javascript; charset=utf-8")
        elif path == "/api/state":
            self._api_state()
        elif path == "/api/tracks":
            self._api_tracks(parse_qs(parsed.query))
        elif path == "/api/pools":
            self._send_json(self._pools_view())
        elif path == "/api/queue":
            self._send_json({"queue": self.state.queue_view(),
                             "now_playing": self.state.now_playing()})
        elif path == "/api/history":
            self._send_json({"history": self.state.history_view()})
        elif path.startswith("/api/artwork/"):
            self._serve_artwork(path[len("/api/artwork/"):])
        elif path.startswith("/api/audio/"):
            self._serve_audio(path[len("/api/audio/"):])
        elif path == "/api/journal/events":
            self._send_json({"events": self.state.journal.all_events()[-200:]})
        else:
            self._send_error_json(404, "not_found")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            self._send_error_json(400, "invalid_json")
            return

        if path == "/api/scan":
            self._api_scan()
        elif path == "/api/pool":
            name = body.get("name", "Library")
            ids = body.get("track_ids")
            pool = self.state.create_pool(name, ids)
            self._send_json({"pool_id": pool.pool_id})
        elif path == "/api/shuffle":
            pool_id = body["pool_id"]
            session = self.state.shuffle(pool_id, seed=body.get("seed"))
            self._send_json({"session_id": session.session_id,
                             "queue": self.state.queue_view()})
        elif path == "/api/arm":
            self.state.arm_algorithm(body["algorithm"])
            self._send_json({"armed": self.state.armed_label()})
        elif path == "/api/blinded":
            self.state.toggle_blinded(bool(body["blinded"]))
            self._send_json({"blinded": self.state.blinded_mode})
        elif path == "/api/preference":
            self.state.set_preference(body["track_id"], body["preference"])
            self._send_json({"ok": True, "preference": body["preference"]})
        elif path == "/api/encounter/start":
            enc = self.state.start_encounter(body.get("source", "queue"))
            self._send_json({"encounter_id": enc.encounter_id} if enc else {"encounter_id": None})
        elif path == "/api/encounter/checkpoint":
            transitions = self.state.checkpoint(
                float(body.get("position", 0.0)),
                bool(body.get("playing", True)),
                seeked=bool(body.get("seeked", False)),
            )
            self._send_json({"transitions": transitions})
        elif path == "/api/encounter/state":
            self.state.record_state_change(body["kind"], body.get("detail"))
            self._send_json({"ok": True})
        elif path == "/api/encounter/end":
            final_pos = body.get("position")
            self.state.end_encounter(
                body.get("reason", "manual_change"),
                bool(body.get("natural_end", False)),
                final_position=float(final_pos) if final_pos is not None else None,
            )
            self._send_json({"ok": True})
        elif path == "/api/queue/goto":
            tid = self.state.go_to(int(body["index"]), cause=body.get("cause", "manual"))
            self._send_json({"track_id": tid})
        elif path == "/api/queue/next":
            tid = self.state.advance()
            self._send_json({"track_id": tid})
        elif path == "/api/queue/skip":
            tid = self.state.skip()
            self._send_json({"track_id": tid})
        elif path == "/api/queue/previous":
            tid = self.state.previous()
            self._send_json({"track_id": tid})
        elif path == "/api/queue/play_next":
            self.state.play_next(body["track_id"])
            self._send_json({"queue": self.state.queue_view()})
        elif path == "/api/queue/add":
            self.state.add_to_queue(body["track_id"])
            self._send_json({"queue": self.state.queue_view()})
        else:
            self._send_error_json(404, "not_found")

    # --- Endpoints ---------------------------------------------------------

    def _serve_static(self, name, content_type):
        filepath = os.path.join(STATIC_DIR, name)
        if not os.path.exists(filepath):
            self._send_error_json(404, "not_found")
            return
        body = open(filepath, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _api_state(self):
        scan = self.state.scan_result
        self._send_json({
            "library_root": os.path.basename(self.state.library_root),
            "track_count": len(self.state.tracks),
            "skipped_count": len(scan.skipped) if scan else 0,
            "duplicate_count": len(scan.duplicates) if scan else 0,
            "scanned": scan is not None,
            "armed_algorithm": self.state.armed_label(),
            "blinded": self.state.blinded_mode,
            "algorithms": [{"id": k, "label": v["label"]} for k, v in _algorithms_view().items()],
            "event_count": self.state.journal.event_count(),
        })

    def _api_scan(self):
        def progress(done, total, current):
            if done % 200 == 0:
                print(f"  scan {done}/{total} ...", flush=True)
        result = self.state.scan(progress=progress)
        self._send_json({
            "track_count": result.track_count,
            "skipped_count": len(result.skipped),
            "duplicate_count": len(result.duplicates),
        })

    def _api_tracks(self, query):
        search = query.get("search", [""])[0].lower()
        limit = int(query.get("limit", ["200"])[0])
        tracks = list(self.state.tracks.values())
        if search:
            tracks = [
                t for t in tracks
                if search in t.title.lower() or search in t.artist.lower()
                or search in t.album.lower()
            ]
        tracks.sort(key=lambda t: (t.artist.lower(), t.album.lower(), t.title.lower()))
        self._send_json({"tracks": [_track_brief(t) for t in tracks[:limit]]})

    def _pools_view(self):
        return {
            "pools": [
                {"pool_id": p.pool_id, "name": p.name, "track_count": len(p.track_ids)}
                for p in self.state.pools.values()
            ]
        }

    def _serve_artwork(self, track_id):
        art = self.state.artwork_for(track_id)
        if not art:
            self.send_response(404)
            self.end_headers()
            return
        data, mime = art
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=3600")
        self.end_headers()
        self.wfile.write(data)

    def _serve_audio(self, track_id):
        track = self.state.track(track_id)
        if not track:
            self._send_error_json(404, "track_not_found")
            return
        path = track.file_path
        size = os.path.getsize(path)
        ext = os.path.splitext(path)[1].lower()
        mime = AUDIO_MIME.get(ext, "application/octet-stream")
        range_header = self.headers.get("Range")

        if range_header:
            # Parse "bytes=start-end"
            unit, _, spec = range_header.partition("=")
            start_s, _, end_s = spec.partition("-")
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else size - 1
            end = min(end, size - 1)
            length = end - start + 1
            self.send_response(206)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.end_headers()
            with open(path, "rb") as handle:
                handle.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = handle.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        else:
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(size))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            with open(path, "rb") as handle:
                while True:
                    chunk = handle.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)


def _algorithms_view():
    from shuffle import ALGORITHMS
    return ALGORITHMS


def run(
    port: int = 8765,
    data_dir: str | None = None,
    library_root: str | None = None,
) -> None:
    from state import DEFAULT_ROOT

    if data_dir is None:
        data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    state = AppState(data_dir=data_dir, library_root=library_root or DEFAULT_ROOT)
    state.start()

    handler_class = type("BoundHandler", (Handler,), {"state": state})

    server = ThreadingHTTPServer(("127.0.0.1", port), handler_class)
    print(f"Freshness-Aware Shuffle prototype on http://127.0.0.1:{port}")
    print("Local-only. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        state.close()
        server.server_close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Windows validation prototype server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", default=None)
    parser.add_argument(
        "--library-root",
        default=None,
        help="music folder to scan (default: MUSIC_LIBRARY_ROOT or ~/Music)",
    )
    args = parser.parse_args()
    run(port=args.port, data_dir=args.data_dir, library_root=args.library_root)
