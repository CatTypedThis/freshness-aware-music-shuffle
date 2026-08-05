"""Server smoke test: boots the HTTP server and probes its endpoints.

Verifies the one thing the headless pipeline test cannot: that the server
serves audio with HTTP Range support (so the browser audio element can seek)
and serves artwork and the JSON API.
"""

import os
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))

from library import scan_library  # noqa: E402
from server import Handler, ThreadingHTTPServer  # noqa: E402
from state import DEFAULT_ROOT, AppState  # noqa: E402

PORT = 8767


def main() -> None:
    data_dir = os.path.join(os.path.dirname(__file__), "data")
    state = AppState(data_dir=data_dir, library_root=DEFAULT_ROOT)
    state.start()
    if not state.tracks:
        print("scanning library (one-off)...", flush=True)
        state.scan()
    print(f"library has {len(state.tracks)} tracks", flush=True)

    pool = state.create_pool("Smoke", list(state.tracks.keys())[:200])

    handler_class = type("BoundHandler", (Handler,), {"state": state})
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), handler_class)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.5)
    base = f"http://127.0.0.1:{PORT}"

    failures = 0

    def check(label, ok, detail=""):
        nonlocal failures
        status = "ok" if ok else "FAIL"
        print(f"  [{status}] {label} {detail}")
        if not ok:
            failures += 1

    # 1. Static index
    try:
        resp = urllib.request.urlopen(f"{base}/")
        check("GET / (index.html)", resp.status == 200 and b"Now Playing" in resp.read())
    except Exception as e:  # noqa: BLE001
        check("GET / (index.html)", False, str(e))

    # 2. State API
    try:
        resp = urllib.request.urlopen(f"{base}/api/state")
        data = __import__("json").loads(resp.read())
        check("GET /api/state", data.get("track_count", 0) > 0, f"tracks={data.get('track_count')}")
    except Exception as e:  # noqa: BLE001
        check("GET /api/state", False, str(e))

    # 3. Arm + shuffle + queue
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"{base}/api/arm", data=b'{"algorithm":"candidate_b"}',
            headers={"Content-Type": "application/json"}))
        resp = urllib.request.urlopen(urllib.request.Request(
            f"{base}/api/shuffle", data=__import__("json").dumps({"pool_id": pool.pool_id}).encode(),
            headers={"Content-Type": "application/json"}))
        qdata = __import__("json").loads(resp.read())
        check("POST /api/shuffle", len(qdata.get("queue", [])) > 0, f"queue_len={len(qdata.get('queue', []))}")
    except Exception as e:  # noqa: BLE001
        check("POST /api/shuffle", False, str(e))

    # 4. Audio range request (the critical seek-support test)
    any_track = list(state.tracks.values())[0]
    url = f"{base}/api/audio/{any_track.track_id}"
    try:
        req = urllib.request.Request(url, headers={"Range": "bytes=0-1023"})
        resp = urllib.request.urlopen(req)
        body = resp.read()
        check("GET /api/audio Range 0-1023",
              resp.status == 206 and len(body) == 1024,
              f"status={resp.status} cr={resp.headers.get('Content-Range')} len={len(body)}")
    except Exception as e:  # noqa: BLE001
        check("GET /api/audio Range 0-1023", False, str(e))

    # 5. Audio range request for a middle slice
    try:
        req = urllib.request.Request(url, headers={"Range": "bytes=100000-100999"})
        resp = urllib.request.urlopen(req)
        body = resp.read()
        check("GET /api/audio Range 100000-100999",
              resp.status == 206 and len(body) == 1000,
              f"len={len(body)}")
    except Exception as e:  # noqa: BLE001
        check("GET /api/audio Range 100000-100999", False, str(e))

    # 6. Artwork endpoint (may 404 if track has no art — not a failure)
    try:
        aresp = urllib.request.urlopen(f"{base}/api/artwork/{any_track.track_id}")
        data = aresp.read()
        check("GET /api/artwork", aresp.status == 200 and len(data) > 0,
              f"mime={aresp.headers.get('Content-Type')} len={len(data)}")
    except urllib.error.HTTPError as e:
        check(f"GET /api/artwork (track has no art, {e.code})", e.code == 404)
    except Exception as e:  # noqa: BLE001
        check("GET /api/artwork", False, str(e))

    srv.shutdown()
    state.close()
    print(f"\n{'All server checks passed.' if failures == 0 else f'{failures} server check(s) FAILED.'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
