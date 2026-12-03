"""Send one turn to a local Codex or Antigravity session. Python 3.9+."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import UUID


NEON = "gemini-4-neon-high"
HYDROGEN = "gemini-4-hydrogen-xhigh"
CODEX_MODEL = "gpt-6.2-astra"
CODEX_EFFORT = "max"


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
    args = [binary, "exec"]
    if session:
        args.append("resume")
    args.extend(["--json", "--skip-git-repo-check", "--model", CODEX_MODEL,
                 "-c", f'model_reasoning_effort="{CODEX_EFFORT}"'])
    if session:
        args.append(session)
    run = subprocess.run(args + ["-"], cwd=workspace, input=prompt.encode("utf-8"),
                         stdout=subprocess.PIPE)
    session_id = reply = None
    completed = False
    for line in run.stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if line.lstrip().startswith(b"{"):
                raise ValueError("Incomplete Codex event. Inspect the conversation before retrying.")
            print(line.decode("utf-8", "replace"), file=sys.stderr)
            continue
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
    return {"session": session_id, "reply": reply,
            "requested_model": CODEX_MODEL, "requested_effort": CODEX_EFFORT}


class ModelUnavailable(ValueError):
    pass


def agy_turn(binary, session, prompt, workspace, model, agent=None):
    args = [binary, "--model", model, "--input-format", "stream-json", "--output-format", "stream-json"]
    if agent:
        args.extend(["--agent", agent])
    if session:
        args.extend(["--conversation", session])
    message = {"event": "user", "message": {"content": prompt}}
    data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
    run = subprocess.run(args, cwd=workspace, input=data, capture_output=True)
    result = {}
    reported_model = None
    reported_agent = None
    work_started = False
    diagnostic = ""
    for line in run.stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if line.lstrip().startswith(b"{"):
                raise ValueError("Incomplete AGY event. Inspect the conversation before retrying.")
            diagnostic = line.decode("utf-8", "replace").strip()
            continue
        if event.get("event") == "init":
            reported_model = event["init"].get("model")
            reported_agent = event["init"].get("agent")
        elif event.get("event") == "step_update":
            step = event["step_update"]
            if step.get("step_type") not in {"user_input", "error", "checkpoint"}:
                work_started = True
        elif event.get("event") == "result":
            result = event["result"]
    if run.returncode or result.get("status") != "SUCCESS" or not result.get("response"):
        error = str(result.get("error") or run.stderr.decode("utf-8", "replace").strip() or diagnostic
                    or f"AGY status: {result.get('status')}")
        reason = error.split("Available models:", 1)[0].strip() or error
        # Retry a model rejection before execution. Replaying a tool step could repeat a write.
        unavailable = re.search(
            r"invalid model selection|unknown model|model[_ ]not[_ ]found|"
            r"model.{0,100}(?:unavailable|not available|not supported|capacity|exhausted|quota exceeded)|"
            r"(?:quota|capacity|rate limit).{0,100}(?:(?:for|on) (?:this |the )?model|neon)",
            reason, re.I,
        )
        rate_limited = re.search(r"\b429\b|quota (?:is )?(?:exhausted|exceeded)|rate.limit exceeded|resource_exhausted", reason, re.I)
        shared_limit = re.search(r"\b(account|project|billing|organi[sz]ation|login|oauth)\b", reason, re.I)
        if (unavailable or (rate_limited and not shared_limit)) and not work_started:
            raise ModelUnavailable(reason)
        raise ValueError(f"{model}: {reason}")
    output = {"session": result["conversation_id"], "reply": result["response"],
              "requested_model": model, "model": reported_model}
    if agent:
        output.update(requested_agent=agent, agent=reported_agent)
    return output


def ask_agy(binary, session, prompt, workspace, agent=None):
    try:
        return agy_turn(binary, session, prompt, workspace, NEON, agent)
    except ModelUnavailable as error:
        reason = str(error)
    notice = f"AGY Neon High unavailable ({reason}). Switching to Hydrogen XHigh."
    print(notice, file=sys.stderr, flush=True)
    try:
        result = agy_turn(binary, session, prompt, workspace, HYDROGEN, agent)
    except (OSError, ValueError, KeyError) as error:
        raise ValueError(f"{notice} Hydrogen XHigh failed: {error}") from error
    result["fallback_reason"] = reason
    return result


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
    parser.add_argument("--goal", help="Shared outcome agreed for this task")
    parser.add_argument("--skill", help="Invoke a skill by its name in the receiving CLI")
    parser.add_argument("--agent", help="Select an installed Antigravity agent (see: agy agents)")
    args = parser.parse_args()
    if args.agent and args.peer != "agy":
        parser.error("--agent selects an AGY agent; request a native Codex subagent in the message")
    if args.skill and (any(char.isspace() for char in args.skill) or args.skill.startswith(("/", "$"))):
        parser.error("--skill expects the receiver's skill name without a prefix or spaces")
    workspace = args.workspace.resolve(strict=True)
    if not workspace.is_dir():
        parser.error("workspace must be a directory")
    prompt = args.message if args.message is not None else sys.stdin.buffer.read().decode("utf-8-sig")
    if not prompt.strip():
        parser.error("provide a message")
    if args.goal:
        prompt = f"共同目标：{args.goal}\n\n本轮任务：{prompt}\n完成这项分工后直接回复发起方。"
    if args.skill:
        invocation = "/" if args.peer == "agy" else "$"
        prompt = f"{invocation}{args.skill} {prompt}"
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
            source = (workspace / path).resolve(strict=True)
            name = source.relative_to(workspace).as_posix() if source.is_relative_to(workspace) else source.name
            attachments.append({"name": name, "text": source.read_text(encoding="utf-8-sig")})
        prompt += "\n\nAttached text files (JSON):\n" + json.dumps(attachments, ensure_ascii=False)
    session = str(args.session) if args.session else None
    binary = find_cli(args.peer)
    if args.peer == "agy":
        result = ask_agy(binary, session, prompt, workspace, args.agent)
    else:
        result = ask_codex(binary, session, prompt, workspace)
    actual = result["session"]
    if session and session != actual:
        raise ValueError(f"Unexpected reply session {actual}. Check before continuing.")
    if args.skill:
        result["requested_skill"] = args.skill
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"peer: {error}")
