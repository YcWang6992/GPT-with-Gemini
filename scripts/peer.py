"""Send one turn to a local Codex or Antigravity session. Python 3.9+."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import UUID


def find_cli(peer):
    location = shutil.which(peer)
    if not location and peer == "agy" and os.name == "nt":
        candidate = Path(os.getenv("LOCALAPPDATA", "")) / "agy/bin/agy.exe"
        if candidate.is_file():
            location = str(candidate)
    if not location:
        raise ValueError(f"Install {peer} and make it available on PATH.")
    return location


def ask_codex(binary, session, prompt, workspace):
    args = [binary, "exec", "--json"]
    if session:
        args.extend(["resume", session])
    run = subprocess.run(args + ["-"], cwd=workspace, input=prompt.encode("utf-8"),
                         stdout=subprocess.PIPE)
    session_id = reply = None
    completed = False
    for line in run.stdout.splitlines():
        event = json.loads(line)
        kind = event.get("type")
        if kind == "thread.started":
            session_id = event.get("thread_id")
        elif kind == "item.completed" and event["item"].get("type") == "agent_message":
            reply = event["item"].get("text")
        elif kind == "turn.completed":
            completed = True
        elif kind in {"error", "turn.failed"}:
            print(event.get("message") or event.get("error"), file=sys.stderr)
    if run.returncode or not (session_id and completed and reply):
        raise ValueError(f"Codex did not return a completed reply (session {session_id}).")
    return session_id, reply


def ask_agy(binary, session, prompt, workspace):
    args = [binary, "--input-format", "stream-json", "--output-format", "stream-json"]
    if session:
        args.extend(["--conversation", session])
    message = {"event": "user", "message": {"content": prompt}}
    data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
    run = subprocess.run(args, cwd=workspace, input=data, stdout=subprocess.PIPE)
    result = {}
    for line in run.stdout.splitlines():
        event = json.loads(line)
        if event.get("event") == "result":
            result = event["result"]
    if run.returncode or result.get("status") != "SUCCESS" or not result.get("response"):
        raise ValueError(result.get("error") or f"AGY status: {result.get('status')}")
    return result["conversation_id"], result["response"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("peer", choices=("agy", "codex"))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--new", action="store_true")
    group.add_argument("--session", type=UUID, help="Exact peer conversation UUID")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--file", action="append", type=Path, default=[],
                        help="Input file in the shared workspace (repeatable)")
    parser.add_argument("--attach-text", action="append", type=Path, default=[],
                        help="Send the UTF-8 contents of a named text file (repeatable)")
    parser.add_argument("--message", help="Prompt (default: UTF-8 stdin)")
    args = parser.parse_args()
    workspace = args.workspace.resolve(strict=True)
    if not workspace.is_dir():
        parser.error("workspace must be a directory")
    prompt = args.message if args.message is not None else sys.stdin.buffer.read().decode("utf-8-sig")
    if not prompt.strip():
        parser.error("provide a message")
    filenames = []
    for path in args.file:
        resolved = (workspace / path).resolve(strict=True)
        if not resolved.is_file() or not resolved.is_relative_to(workspace):
            parser.error(f"file must be inside the shared workspace: {path}")
        filenames.append(resolved.relative_to(workspace).as_posix())
    if filenames:
        prompt += "\n\nRead these files in the shared workspace:\n" + "\n".join(filenames)
    if args.attach_text:
        attachments = []
        for path in args.attach_text:
            source = workspace / path
            attachments.append({"name": source.name, "text": source.read_text(encoding="utf-8-sig")})
        prompt += "\n\nAttached text files (JSON):\n" + json.dumps(attachments, ensure_ascii=False)
    session = str(args.session) if args.session else None
    ask = ask_agy if args.peer == "agy" else ask_codex
    actual, reply = ask(find_cli(args.peer), session, prompt, workspace)
    if session and session != actual:
        raise ValueError(f"Unexpected reply session {actual}. Check before continuing.")
    result = json.dumps({"session": actual, "reply": reply}, ensure_ascii=False)
    sys.stdout.buffer.write((result + "\n").encode("utf-8"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"peer: {error}")
