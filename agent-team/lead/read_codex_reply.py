"""Read a Codex session's replies from its session record.

Usage:
  python agent-team/lead/read_codex_reply.py <session id> [--turn N]
  python agent-team/lead/read_codex_reply.py <session id> --info

Codex stores each session as one JSONL record under
%USERPROFILE%\\.codex\\sessions\\YYYY\\MM\\DD\\, named rollout-<timestamp>-<session id>.jsonl.
Each finished turn ends with an "event_msg" whose payload type is "task_complete".
Its "last_agent_message" is the reply. --turn N selects the Nth most recent
finished turn (default 0, the latest). --info prints the session's effective
settings and token use instead of the reply.

Exit codes: 0 ok, 1 no record found for the id, 2 no finished turn.
"""

import glob
import json
import os
import sys


def find_record(session_id):
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    pattern = os.path.join(home, ".codex", "sessions", "*", "*", "*", f"*{session_id}*.jsonl")
    files = glob.glob(pattern)
    return max(files, key=os.path.getmtime) if files else None


def read(path):
    replies, contexts, usage = [], [], []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict) or not isinstance(record.get("payload"), dict):
                continue
            kind, payload = record["type"], record["payload"]
            if kind == "event_msg" and payload.get("type") == "task_complete":
                replies.append(payload.get("last_agent_message") or "")
            elif kind == "turn_context":
                contexts.append(payload)
            elif kind == "token_usage_record":
                usage.append(payload)
    return replies, contexts, usage


def show_info(path, replies, contexts, usage):
    last = contexts[-1] if contexts else {}
    for key in ("model", "effort", "approval_policy", "cwd"):
        print(f"{key}: {last.get(key)}")
    print("sandbox_policy:", json.dumps(last.get("sandbox_policy"), ensure_ascii=False))
    print("disabled_plugin_ids:", json.dumps(last.get("disabled_plugin_ids"), ensure_ascii=False))
    print(f"finished turns: {len(replies)}")
    print("last token usage:", json.dumps(usage[-1].get("usage") if usage else None, ensure_ascii=False))
    print(f"record: {path}")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    session_id = argv[0]
    path = find_record(session_id)
    if path is None:
        print(f"no session record found for {session_id}", file=sys.stderr)
        return 1
    replies, contexts, usage = read(path)
    if "--info" in argv:
        show_info(path, replies, contexts, usage)
        return 0
    turn = int(argv[argv.index("--turn") + 1]) if "--turn" in argv else 0
    if turn < 0 or turn >= len(replies):
        print(f"no finished turn {turn}: the session has {len(replies)}", file=sys.stderr)
        return 2
    message = replies[-1 - turn]
    sys.stdout.write(message)
    if not message.endswith("\n"):
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
