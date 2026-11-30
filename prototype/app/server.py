"""Local HTTP server for the Windows validation prototype.

Serves:
  - the static player-first frontend
  - a JSON API over app state (scan, pools, shuffle, queue, preferences)
  - the scored-study API (ticket 16): every study response is participant-safe
    and carries no algorithm name until the protocol permits a reveal
  - lazy artwork
  - range-request audio so the browser audio element can seek

Local-only: binds to 127.0.0.1. No remote access.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import study_export
from state import AppState
from study import WITHHELD_NOTE, WITHHELD_USAGE_TYPES, StudyError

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
        self._guarded(self._route_get)

    def do_POST(self):
        self._guarded(self._route_post)

    def send_response(self, *args, **kwargs):
        # Lets the safety net below tell "nothing sent yet" from "mid-stream".
        self._replied = True
        super().send_response(*args, **kwargs)

    def _guarded(self, route) -> None:
        """Answer every request, even when its handler fails.

        A failed journal write used to drop the connection with no response at
        all. The client now gets a generic error and the failure is journaled
        (the failure family of ticket 13), while playback carries on.
        """
        try:
            route()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            raise  # the client went away mid-response; there is nothing to answer
        except Exception as err:  # noqa: BLE001 - the client must get an answer
            if getattr(self, "_replied", False):
                return
            try:
                self.state.journal.record_failure(
                    "http", "request", "internal_error", "major",
                    "The request did not complete.",
                    {"exception_type": type(err).__name__, "method": self.command,
                     "route": self.path.split("?")[0]})
            except Exception:  # noqa: BLE001
                pass
            self._send_json({"error": "internal_error",
                             "message": "The request did not complete."}, status=500)

    def _route_get(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/" or path == "/index.html":
            self._serve_static("index.html", "text/html; charset=utf-8")
        elif path == "/styles.css":
            self._serve_static("styles.css", "text/css; charset=utf-8")
        elif path == "/app.js":
            self._serve_static("app.js", "application/javascript; charset=utf-8")
        elif path == "/study.js":
            self._serve_static("study.js", "application/javascript; charset=utf-8")
        elif path == "/study.css":
            self._serve_static("study.css", "text/css; charset=utf-8")
        elif path == "/api/study":
            self._study(lambda study: study.public_view())
        elif path == "/api/study/scorecard":
            self._study(self._scorecard_response)
        elif path == "/api/study/export":
            self._study_export()
        elif re.fullmatch(r"/api/study/sessions/[A-Za-z0-9_]+/questionnaire", path):
            session_id = path.split("/")[4]
            self._study(lambda study: study.questionnaire(session_id))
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
            # Participant view: payloads that would name a blinded session's
            # algorithm are withheld here, on the server, never in the client.
            self._send_json({"events": self.state.public_journal_events(200)})
        else:
            self._send_error_json(404, "not_found")

    def _route_post(self):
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
            self._study(lambda _study: self._shuffle_response(body))
        elif path == "/api/arm":
            self._study(lambda _study: self._arm_response(body.get("algorithm")))
        elif path == "/api/study/preregister":
            self._study(lambda study: {"study": study.preregister(body.get("pool_id"))["study"]})
        elif path == "/api/study/extend":
            self._study(lambda study: {"study": study.extend()["study"]})
        elif path == "/api/study/sessions/start":
            self._study(lambda study: {
                "session": study.start_session(
                    body.get("context"), body.get("output"), body.get("output_detail")),
                "queue_length": len(self.state.queue_view()),
            })
        elif path == "/api/study/sessions/interruption":
            self._study(lambda study: {"session": study.record_interruption(
                body.get("kind"), body.get("note"))})
        elif path == "/api/study/sessions/end":
            self._study(lambda study: {"session": study.end_session()})
        elif path == "/api/study/sessions/keep":
            self._study(lambda study: {"session": study.keep_session(
                body.get("session_id"), body.get("note"))})
        elif path == "/api/study/sessions/feedback":
            self._study(lambda study: {"session": study.submit_feedback(
                body.get("session_id"), body.get("answers"))})
        elif path == "/api/study/sessions/feedback/skip":
            self._study(lambda study: {"session": study.skip_feedback(
                body.get("session_id"), body.get("reason"))})
        elif path == "/api/study/sessions/feedback/correct":
            self._study(lambda study: {"session": study.correct_feedback(
                body.get("session_id"), body.get("answers"), body.get("reason"))})
        elif path == "/api/study/sessions/exclude":
            self._study(lambda study: {"session": study.exclude(
                body.get("session_id"), body.get("reason"), body.get("note"))})
        elif path == "/api/study/blocks/choice":
            self._study(lambda study: {"block": study.submit_block_choice(
                body.get("block"), body.get("chosen_session_id"))})
        elif path == "/api/study/blocks/choice/correct":
            self._study(lambda study: {"block": study.correct_block_choice(
                body.get("block"), body.get("chosen_session_id"), body.get("reason"))})
        elif path == "/api/study/blocks/reveal":
            self._study(lambda study: {"block": study.reveal_block(body.get("block"))})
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
        # Always revalidate: during prototype iteration the static files change
        # often, and without this header browsers heuristically cache them and
        # keep showing a stale player bar / app.js after edits.
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _api_state(self):
        scan = self.state.scan_result
        study = self.state.study
        active = study.has_active_session()
        self._send_json({
            "library_root": os.path.basename(self.state.library_root),
            "track_count": len(self.state.tracks),
            "skipped_count": len(scan.skipped) if scan else 0,
            "duplicate_count": len(scan.duplicates) if scan else 0,
            "scanned": scan is not None,
            # Inside a scored session the study assigns the behavior, so the
            # selector shows no algorithm name at all until the session ends.
            "armed_algorithm": "Assigned by study" if active else self.state.armed_label(),
            "armed_algorithm_id": None if active else self.state.armed_algorithm,
            "blinded": self.state.blinded_mode,
            "algorithms": [] if active else [
                {"id": k, "label": v["label"]} for k, v in _algorithms_view().items()],
            "event_count": self.state.journal.event_count(),
            "scored_session_active": active,
        })

    def _shuffle_response(self, body):
        study = self.state.study
        linked = {}
        if study.has_active_session():
            # Inside a scored session the study owns both the behavior and the
            # pool: a shuffle is an early reshuffle with the same assigned
            # behavior, and it is logged as part of the session.
            pool_id = body.get("pool_id")
            if pool_id and study.study and pool_id != study.study["pool"]["pool_id"]:
                raise StudyError(
                    "study_pool_fixed",
                    "The study keeps its shuffle pool fixed for the whole session. Other "
                    "pools can be shuffled again once the scored session ends.")
            linked = study.reshuffle() or {}
        else:
            session = self.state.shuffle(body["pool_id"], seed=body.get("seed"))
        session = self.state.active_session
        return {
            "session_id": session.session_id if session else None,
            "queue": self.state.queue_view(),
            **linked,
        }

    def _arm_response(self, algorithm):
        if self.state.study.has_active_session():
            # Refused rather than ignored: the session's queue must never change
            # behavior, and the refusal names no algorithm.
            raise StudyError(
                "study_session_active",
                "The queue behavior is assigned by the study while a scored session is in "
                "progress. It can be chosen again once the session ends.")
        self.state.arm_algorithm(algorithm)
        return {"armed": self.state.armed_label()}

    def _scorecard_response(self, study):
        data = study.scorecard_data()
        return {"markdown": study_export.render_scorecard(data), "data": data}

    def _study_export(self):
        study = self.state.study
        bundle = study.export_bundle()
        blob = study_export.build_package(bundle, study.scorecard_data())
        stamped = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition",
                         f'attachment; filename="scored-study-{stamped}.zip"')
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(blob)

    def _study(self, handler):
        """Run one study request. Every refusal is a stable code plus a fixed
        sentence; an unexpected failure is journaled and answered generically,
        because an exception text could name a blinded session's algorithm."""
        try:
            self._send_json(handler(self.state.study))
        except StudyError as err:
            self._send_json({"error": err.code, "message": err.message}, status=err.status)
        except Exception as err:  # noqa: BLE001 - never echo an error text here
            try:
                self.state.journal.record_failure(
                    "study", "request", "internal_error", "major",
                    "The study action did not complete.",
                    {"exception_type": type(err).__name__},
                )
            except Exception:  # noqa: BLE001
                pass
            self._send_json({
                "error": "internal_error",
                "message": "The study action did not complete. Check the Study page for the "
                           "current state before trying again.",
            }, status=500)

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
