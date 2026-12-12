"""Send turns to local Codex or Antigravity Desktop/CLI sessions. Python 3.9+."""
import argparse
import ctypes
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from uuid import UUID, uuid4

if os.name == "nt":
    import msvcrt
else:
    import fcntl


NEON = "gemini-4-neon-high"
HYDROGEN = "gemini-4-hydrogen-xhigh"
WIN_CMD_UTF16_LIMIT = 32767
IDLE_STATES = {"RUN_STATE_IDLE"}


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def gemini_home():
    return Path(os.environ.get("GEMINI_HOME") or Path.home() / ".gemini")


def normalize_path_key(raw):
    if not raw:
        return ""
    text = str(raw).strip()
    if text.lower().startswith("file://"):
        parsed = urllib.parse.urlparse(text)
        path_str = urllib.parse.unquote(parsed.path)
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            path_str = f"//{parsed.netloc}{path_str}"
        elif os.name == "nt" and re.match(r"^/[A-Za-z]:", path_str):
            path_str = path_str[1:]
        text = path_str
    if os.name == "nt" and text.startswith("\\\\?\\"):
        if text.upper().startswith("\\\\?\\UNC\\"):
            text = "\\\\" + text[8:]
        else:
            text = text[4:]
    try:
        resolved = str(Path(text).resolve(strict=False))
    except OSError:
        resolved = text
    return os.path.normcase(os.path.normpath(resolved))


def parse_session_arg(raw, peer):
    value = raw.strip()
    if peer == "codex":
        match = re.match(r"^codex://threads/([0-9a-fA-F-]+)(?:[/?#].*)?$", value, re.I)
        if match:
            value = match.group(1)
    return str(UUID(value))


def tag_desktop_prompt(prompt):
    """Attach a short correlation ID so Desktop turn logs match this exact request."""
    req_id = uuid4().hex[:12]
    return req_id, f"{prompt.rstrip()}\n\n[peer-id:{req_id}]"


def find_cli(peer):
    location = shutil.which(peer)
    if not location and peer == "agy" and os.name == "nt":
        candidate = Path(os.getenv("LOCALAPPDATA", "")) / "agy/bin/agy.exe"
        if candidate.is_file():
            location = str(candidate)
    if not location and peer == "codex" and os.name == "nt":
        try:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-AppxPackage -Name 'OpenAI.Codex' | Sort-Object Version -Descending | Select-Object -First 1).InstallLocation",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            install_dir = res.stdout.strip()
            if install_dir:
                candidate = Path(install_dir) / "app/resources/codex.exe"
                if candidate.is_file():
                    location = str(candidate)
        except OSError:
            pass
    if not location:
        raise ValueError(f"Install {peer} and make it available on PATH.")
    return location


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == 259  # STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def open_deep_link(uri):
    if os.name == "nt":
        try:
            os.startfile(uri)
        except OSError as err:
            raise ValueError(f"Failed to open deep link {uri}: {err}") from err
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if not shutil.which(opener):
        raise ValueError(f"Cannot open {uri}: '{opener}' is not installed.")
    res = subprocess.run([opener, uri], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip() or f"exit {res.returncode}"
        raise ValueError(f"Failed to open deep link {uri}: {detail}")


def _is_model_rejection(reason):
    unavailable = re.search(
        r"invalid model selection|unknown model|model[_ ]not[_ ]found|"
        r"model.{0,100}(?:unavailable|not available|not supported|capacity|exhausted|quota exceeded)|"
        r"(?:quota|capacity|rate limit).{0,100}(?:(?:for|on) (?:this |the )?model|neon)",
        reason,
        re.I,
    )
    rate_limited = re.search(
        r"\b429\b|quota (?:is )?(?:exhausted|exceeded)|rate.limit exceeded|resource_exhausted",
        reason,
        re.I,
    )
    shared_limit = re.search(r"\b(account|project|billing|organi[sz]ation|login|oauth)\b", reason, re.I)
    return bool(unavailable or (rate_limited and not shared_limit))


# ---------------------------------------------------------------------------
# Antigravity Desktop Hub + CLI
# ---------------------------------------------------------------------------

class HubHttpError(ValueError):
    def __init__(self, status_code, detail, method):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"AGY hub {method} HTTP {status_code}: {detail}")


def ls_post(hub, service, method, payload, timeout=30):
    url = f"http://127.0.0.1:{hub['httpPort']}/{service}/{method}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": hub["csrfToken"],
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace").strip()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace").strip()
        raise HubHttpError(err.code, detail, method) from err
    except (OSError, json.JSONDecodeError) as err:
        raise ValueError(f"AGY hub {method} failed: {err}") from err


def discover_agy_hubs():
    daemon_dir = gemini_home() / "antigravity" / "daemon"
    candidates = []
    if daemon_dir.is_dir():
        files = sorted(daemon_dir.glob("hub_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in files:
            try:
                info = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            pid = info.get("pid")
            port = info.get("httpPort")
            csrf = info.get("csrfToken")
            if port and csrf and _pid_alive(pid):
                candidates.append({"httpPort": int(port), "csrfToken": str(csrf), "pid": pid, "source": str(path)})
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "")
    env_csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "")
    if addr.startswith("localhost:") or addr.startswith("127.0.0.1:"):
        try:
            env_port = int(addr.split(":", 1)[1])
            if env_csrf:
                candidates.append({"httpPort": env_port, "csrfToken": env_csrf, "pid": None, "source": "env"})
        except ValueError:
            pass
    seen = set()
    live = []
    for cand in candidates:
        key = (cand["httpPort"], cand["csrfToken"])
        if key in seen:
            continue
        seen.add(key)
        try:
            ls_post(cand, "product.v1.ConversationService", "ListConversations", {"pageSize": 1}, timeout=2)
            live.append(cand)
        except ValueError:
            continue
    return live


def load_agy_projects():
    proj_dir = gemini_home() / "config" / "projects"
    projects = {}
    if not proj_dir.is_dir():
        return projects
    for path in proj_dir.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        pid = data.get("id")
        if not pid:
            continue
        roots = []
        for res in data.get("projectResources", {}).get("resources", []):
            uri = res.get("folderUri") or res.get("gitFolder", {}).get("folderUri")
            if uri:
                roots.append(normalize_path_key(uri))
        projects[pid] = {
            "id": pid,
            "name": data.get("name") or pid,
            "roots": [r for r in roots if r],
        }
    return projects


def resolve_agy_project_id(workspace, projects):
    target = normalize_path_key(workspace)
    best_id = None
    best_len = -1
    for pid, info in projects.items():
        for root in info["roots"]:
            if target == root or target.startswith(root + os.sep):
                if len(root) > best_len:
                    best_len = len(root)
                    best_id = pid
    return best_id


def list_agy_desktop_conversations(hub, project_id=None):
    items = []
    token = None
    while True:
        body = {"pageSize": 100, "includeArchived": False}
        if project_id:
            body["projectId"] = project_id
        if token:
            body["pageToken"] = token
        res = ls_post(hub, "product.v1.ConversationService", "ListConversations", body, timeout=10)
        items.extend(res.get("conversations", []))
        token = res.get("nextPageToken")
        if not token:
            break
    return items


def find_agy_desktop_conversation(session_id):
    for hub in discover_agy_hubs():
        try:
            conv = ls_post(hub, "product.v1.ConversationService", "GetConversation", {"conversationId": session_id}, timeout=5)
            if conv and conv.get("id") == session_id:
                return hub, conv
        except ValueError:
            continue
    return None, None


def _select_hub_for_project(hubs, project_id):
    if project_id:
        for hub in hubs:
            try:
                if list_agy_desktop_conversations(hub, project_id=project_id):
                    return hub
            except ValueError:
                continue
    return hubs[0]


def _agy_step_count(hub, session_id):
    res = ls_post(hub, "exa.language_server_pb.LanguageServerService", "GetAllCascadeTrajectories", {}, timeout=10)
    summary = res.get("trajectorySummaries", {}).get(session_id, {})
    return int(summary.get("stepCount", 0))


def _wait_agy_turn_and_extract(hub, session_id, prior_count, req_id, timeout=0):
    deadline = time.monotonic() + timeout if timeout and timeout > 0 else None
    marker = f"[peer-id:{req_id}]"
    steps = []
    while True:
        slice_sec = 30
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError(
                    f"AGY Desktop conversation {session_id} timed out after {timeout}s (request_id={req_id}, step_offset={prior_count})."
                )
            slice_sec = max(1, min(30, int(remaining)))
        try:
            ls_post(
                hub,
                "exa.language_server_pb.LanguageServerService",
                "WaitForConversationFullyIdle",
                {
                    "conversationId": session_id,
                    "inactivityTimeoutSeconds": slice_sec,
                    "stabilizationDurationSeconds": 1,
                    "returnOnExecutorError": True,
                },
                timeout=slice_sec + 15,
            )
        except ValueError as err:
            # Allow long-running turns when timeout==0 if the RPC itself hits a transport socket timeout.
            if "timed out" not in str(err).lower() or deadline is not None:
                raise
        conv = ls_post(hub, "product.v1.ConversationService", "GetConversation", {"conversationId": session_id}, timeout=10)
        if conv.get("state", {}).get("runState") in IDLE_STATES:
            steps = ls_post(
                hub,
                "exa.language_server_pb.LanguageServerService",
                "GetCascadeTrajectorySteps",
                {"cascadeId": session_id, "stepOffset": prior_count},
                timeout=30,
            ).get("steps", [])
            pending = any(
                s.get("status") in {"CORTEX_STEP_STATUS_PENDING", "CORTEX_STEP_STATUS_RUNNING", "CORTEX_STEP_STATUS_GENERATING"}
                for s in steps
            )
            if not pending:
                break
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError(
                f"AGY Desktop conversation {session_id} stayed active past {timeout}s (request_id={req_id}, step_offset={prior_count})."
            )
        time.sleep(0.5)

    # Strictly require this exact request's correlation marker; never hijack another user step.
    start_idx = None
    for idx, step in enumerate(steps):
        if step.get("type") == "CORTEX_STEP_TYPE_USER_INPUT":
            ui = step.get("userInput", {})
            text = ui.get("userResponse") or "".join(it.get("text", "") for it in ui.get("items", []))
            if marker in text:
                start_idx = idx
                break
    if start_idx is None:
        raise ValueError(
            f"AGY Desktop conversation {session_id} returned idle without matching request_id={req_id} at step_offset={prior_count}."
        )

    turn_steps = []
    for step in steps[start_idx + 1:]:
        if step.get("type") == "CORTEX_STEP_TYPE_USER_INPUT":
            break
        turn_steps.append(step)

    reply = None
    reported_model = None
    reply_idx = -1
    for idx, step in enumerate(turn_steps):
        if step.get("type") == "CORTEX_STEP_TYPE_PLANNER_RESPONSE":
            pr = step.get("plannerResponse", {})
            candidate = pr.get("modifiedResponse") or pr.get("response")
            if candidate:
                reply = candidate
                reported_model = step.get("metadata", {}).get("modelUsage", {}).get("model")
                reply_idx = idx
    for step in turn_steps[reply_idx + 1:]:
        stype = step.get("type")
        sstatus = step.get("status")
        if stype == "CORTEX_STEP_TYPE_ERROR_MESSAGE" or sstatus in {"CORTEX_STEP_STATUS_ERROR", "CORTEX_STEP_STATUS_CANCELLED"}:
            detail = step.get("errorMessage") or stype or sstatus
            raise ValueError(
                f"AGY Desktop conversation {session_id} ended with error after step {prior_count + start_idx} (request_id={req_id}): {detail}"
            )
    if not reply:
        statuses = [(s.get("type"), s.get("status")) for s in turn_steps[-5:]]
        raise ValueError(
            f"AGY Desktop conversation {session_id} returned no assistant reply (request_id={req_id}, tail={statuses})."
        )
    return reply, reported_model, prior_count + start_idx


def ask_agy_desktop(session, prompt, workspace, title=None, timeout=0):
    req_id, tagged_prompt = tag_desktop_prompt(prompt)
    if session:
        if os.environ.get("ANTIGRAVITY_CONVERSATION_ID") == session:
            raise ValueError(f"Cannot synchronously send to the current active AGY conversation {session}.")
        hub, conv = find_agy_desktop_conversation(session)
        if not hub:
            return None
        if conv.get("annotations", {}).get("archived"):
            raise ValueError(f"AGY Desktop conversation {session} is archived; unarchive it before sending.")
        prior_count = _agy_step_count(hub, session)
        conv = ls_post(hub, "product.v1.ConversationService", "GetConversation", {"conversationId": session}, timeout=10)
        run_state = conv.get("state", {}).get("runState")
        if run_state not in IDLE_STATES:
            raise ValueError(
                f"AGY Desktop conversation {session} is currently busy ({run_state}); wait until idle before sending."
            )
        ls_post(
            hub,
            "exa.language_server_pb.LanguageServerService",
            "SendUserCascadeMessage",
            {"cascadeId": session, "items": [{"text": tagged_prompt}]},
            timeout=30,
        )
        reply, model, step_index = _wait_agy_turn_and_extract(hub, session, prior_count, req_id, timeout=timeout)
        return {
            "session": session,
            "surface": "agy-desktop",
            "reply": reply,
            "model": model,
            "step_index": step_index,
            "request_id": req_id,
        }

    hubs = discover_agy_hubs()
    if not hubs:
        return None
    projects = load_agy_projects()
    project_id = resolve_agy_project_id(workspace, projects)
    hub = _select_hub_for_project(hubs, project_id)
    base_req = {"title": title or prompt.splitlines()[0][:60]}
    if project_id:
        base_req["projectId"] = project_id

    requested = NEON
    fallback_reason = None
    try:
        created = ls_post(hub, "product.v1.ConversationService", "CreateConversation", {**base_req, "model": NEON}, timeout=15)
    except HubHttpError as err:
        if err.status_code not in (400, 429) or not _is_model_rejection(err.detail):
            raise
        fallback_reason = str(err)
        print(f"AGY Neon High unavailable ({fallback_reason}). Switching to Hydrogen XHigh.", file=sys.stderr, flush=True)
        requested = HYDROGEN
        created = ls_post(hub, "product.v1.ConversationService", "CreateConversation", {**base_req, "model": HYDROGEN}, timeout=15)

    cid = created["conversation"]["id"]
    actual_project_id = created.get("conversation", {}).get("metadata", {}).get("projectId") or project_id
    ls_post(
        hub,
        "exa.language_server_pb.LanguageServerService",
        "SendUserCascadeMessage",
        {"cascadeId": cid, "items": [{"text": tagged_prompt}]},
        timeout=30,
    )
    reply, model, step_index = _wait_agy_turn_and_extract(hub, cid, 0, req_id, timeout=timeout)
    out = {
        "session": cid,
        "surface": "agy-desktop",
        "reply": reply,
        "requested_model": requested,
        "model": model,
        "step_index": step_index,
        "request_id": req_id,
    }
    if actual_project_id:
        out["project_id"] = actual_project_id
    if fallback_reason:
        out["fallback_reason"] = fallback_reason
    return out


class ModelUnavailable(ValueError):
    pass


def agy_cli_turn(binary, session, prompt, workspace, model, agent=None):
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
        error = str(
            result.get("error")
            or run.stderr.decode("utf-8", "replace").strip()
            or diagnostic
            or f"AGY status: {result.get('status')}"
        )
        reason = error.split("Available models:", 1)[0].strip() or error
        if _is_model_rejection(reason) and not work_started:
            raise ModelUnavailable(reason)
        raise ValueError(f"{model}: {reason}")
    output = {
        "session": result["conversation_id"],
        "surface": "agy-cli",
        "reply": result["response"],
        "requested_model": model,
        "model": reported_model,
    }
    if agent:
        output.update(requested_agent=agent, agent=reported_agent)
    return output


def ask_agy_cli(binary, session, prompt, workspace, agent=None):
    try:
        return agy_cli_turn(binary, session, prompt, workspace, NEON, agent)
    except ModelUnavailable as error:
        reason = str(error)
    notice = f"AGY Neon High unavailable ({reason}). Switching to Hydrogen XHigh."
    print(notice, file=sys.stderr, flush=True)
    try:
        result = agy_cli_turn(binary, session, prompt, workspace, HYDROGEN, agent)
    except (OSError, ValueError, KeyError) as error:
        raise ValueError(f"{notice} Hydrogen XHigh failed: {error}") from error
    result["fallback_reason"] = reason
    return result


# ---------------------------------------------------------------------------
# Codex Desktop Queue + CLI Exec
# ---------------------------------------------------------------------------

def is_codex_desktop_running():
    if os.name == "nt":
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "@(Get-CimInstance Win32_Process -Filter \"Name='ChatGPT.exe'\" -ErrorAction SilentlyContinue).Count -gt 0 -and "
                "@(Get-CimInstance Win32_Process -Filter \"Name='codex.exe'\" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'app-server' }).Count -gt 0",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        return res.stdout.strip().lower() == "true"
    res = subprocess.run(["pgrep", "-f", "codex.*app-server"], capture_output=True, check=False)
    return res.returncode == 0


def probe_codex_lock(thread_id):
    """Return 'unlocked', 'locked', or 'unreadable' for the thread writer lock file."""
    lock_path = codex_home() / "thread-writer-locks" / f"{thread_id}.lock"
    if not lock_path.is_file():
        return "unlocked"
    flags = os.O_RDWR if os.name == "nt" else os.O_RDONLY
    try:
        fd = os.open(str(lock_path), flags)
    except OSError:
        return "unreadable"
    try:
        if os.name == "nt":
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                return "unlocked"
            except OSError:
                return "locked"
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
            return "unlocked"
        except OSError:
            return "locked"
    finally:
        os.close(fd)


def _open_sqlite_ro(path):
    if not path.is_file():
        return None
    uri = path.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5.0)


def _clean_fs_path(raw):
    if not raw:
        return None
    text = str(raw)
    if os.name == "nt" and text.startswith("\\\\?\\"):
        if text.upper().startswith("\\\\?\\UNC\\"):
            text = "\\\\" + text[8:]
        else:
            text = text[4:]
    return Path(text)


def lookup_codex_thread(thread_id):
    con = _open_sqlite_ro(codex_home() / "state_5.sqlite")
    if con is None:
        return None
    try:
        row = con.execute(
            "SELECT id, rollout_path, source, cwd, title, name, model, reasoning_effort, updated_at, archived FROM threads WHERE id = ?",
            (thread_id,),
        ).fetchone()
    finally:
        con.close()
    if not row:
        return None
    return {
        "id": row[0],
        "rollout_path": _clean_fs_path(row[1]),
        "source": row[2],
        "cwd": str(_clean_fs_path(row[3])) if row[3] else "",
        "title": row[4] or "",
        "name": row[5] or "",
        "model": row[6] or "",
        "reasoning_effort": row[7] or "",
        "updated_at": row[8],
        "archived": bool(row[9]),
    }


def _load_codex_project_map():
    con = _open_sqlite_ro(codex_home() / ".codex-global-state.sqlite")
    if con is None:
        return {}, {}
    try:
        rows = dict(
            con.execute(
                "SELECT key, value FROM settings WHERE key IN ('local-projects', 'thread-project-assignments')"
            ).fetchall()
        )
    finally:
        con.close()
    try:
        projects = json.loads(rows.get("local-projects", "{}"))
    except json.JSONDecodeError:
        projects = {}
    try:
        assignments = json.loads(rows.get("thread-project-assignments", "{}"))
    except json.JSONDecodeError:
        assignments = {}
    return projects, assignments


def _is_queued_item_pending(queued_id):
    con = _open_sqlite_ro(codex_home() / "queue_1.sqlite")
    if con is None:
        return False
    try:
        row = con.execute("SELECT 1 FROM queued_items WHERE id = ?", (queued_id,)).fetchone()
        return row is not None
    finally:
        con.close()


def _extract_user_message_text(event_obj):
    if event_obj.get("type") == "response_item":
        pl = event_obj.get("payload", {})
        if isinstance(pl, dict) and pl.get("type") == "message" and pl.get("role") == "user":
            return "".join(item.get("text", "") for item in pl.get("content", []) if isinstance(item, dict))
    if event_obj.get("type") == "event_msg":
        pl = event_obj.get("payload", {})
        if isinstance(pl, dict) and pl.get("type") == "user_message":
            return pl.get("message") or ""
        if isinstance(pl, dict) and pl.get("type") == "item_completed":
            item = pl.get("item", {})
            if isinstance(item, dict) and item.get("type") == "UserMessage":
                return "".join(c.get("text", "") for c in item.get("content", []) if isinstance(c, dict))
    return None


def _extract_assistant_text(event_obj):
    if event_obj.get("type") == "response_item":
        pl = event_obj.get("payload", {})
        if isinstance(pl, dict) and pl.get("type") == "message" and pl.get("role") == "assistant":
            return "".join(
                c.get("text", "")
                for c in pl.get("content", [])
                if isinstance(c, dict) and c.get("type") in {"output_text", "text"}
            )
    if event_obj.get("type") == "event_msg":
        pl = event_obj.get("payload", {})
        if isinstance(pl, dict) and pl.get("type") == "item_completed":
            item = pl.get("item", {})
            if isinstance(item, dict) and item.get("type") == "AgentMessage":
                return "".join(c.get("text", "") for c in item.get("content", []) if isinstance(c, dict))
    return None


def ask_codex_desktop_queue(binary, thread_id, prompt, open_if_unloaded=True, start_timeout=30, timeout=0):
    thread = lookup_codex_thread(thread_id)
    if not thread:
        raise ValueError(f"Codex thread {thread_id} was not found in local state.")
    if thread["archived"]:
        raise ValueError(f"Codex thread {thread_id} is archived; unarchive it before sending.")
    if thread["source"] != "vscode":
        raise ValueError(
            f"Codex thread {thread_id} has source={thread['source']!r}, not a Codex Desktop thread; omit --surface desktop to run via CLI."
        )

    req_id, tagged_prompt = tag_desktop_prompt(prompt)
    marker = f"[peer-id:{req_id}]"
    args = [binary, "queue", "--thread", thread_id, "--message", tagged_prompt]
    if os.name == "nt":
        # CreateProcessW rejects lpCommandLine >= 32,767 UTF-16 code units (including quotes and trailing NUL).
        cmdline_units = len(subprocess.list2cmdline(args).encode("utf-16-le")) // 2 + 1
        if cmdline_units >= WIN_CMD_UTF16_LIMIT:
            raise ValueError(
                f"Command line reaches {cmdline_units} UTF-16 units (Windows limit {WIN_CMD_UTF16_LIMIT}) for `codex queue --message`. "
                "Pass large files via `--file` paths instead of `--attach-text`."
            )

    lock_state = probe_codex_lock(thread_id)
    if lock_state == "unreadable":
        raise ValueError(f"Cannot inspect writer lock for Codex thread {thread_id}; check file permissions.")
    if lock_state == "unlocked":
        if not open_if_unloaded:
            raise ValueError(f"Codex thread {thread_id} is not loaded in Codex Desktop.")
        open_deep_link(f"codex://threads/{thread_id}")
        wait_until = time.monotonic() + 15
        while time.monotonic() < wait_until:
            state_now = probe_codex_lock(thread_id)
            if state_now == "locked":
                lock_state = "locked"
                break
            time.sleep(0.5)
        if lock_state != "locked":
            raise ValueError(
                f"Opened codex://threads/{thread_id}, but Codex Desktop did not acquire the thread lock within 15s."
            )

    rollout_path = thread["rollout_path"]
    offset = rollout_path.stat().st_size if rollout_path and rollout_path.is_file() else 0
    partial_buf = b""

    start_deadline = time.monotonic() + start_timeout if start_timeout and start_timeout > 0 else None
    exec_deadline = time.monotonic() + timeout if timeout and timeout > 0 else None

    # Omit --resume: the active Desktop app-server already owns this thread and polls queue_1.sqlite.
    try:
        run = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=start_timeout if start_timeout and start_timeout > 0 else None,
        )
    except subprocess.TimeoutExpired as err:
        raise ValueError(
            f"codex queue command timed out after {start_timeout}s for thread {thread_id} (request_id={req_id})."
        ) from err
    if run.returncode != 0:
        detail = (run.stderr or run.stdout).strip()
        raise ValueError(f"codex queue failed for {thread_id}: {detail}")
    m = re.search(r"Queued message ([0-9a-fA-F-]+)", run.stdout)
    queued_id = m.group(1) if m else None

    current_turn_id = None
    target_turn_id = None
    turn_meta = {}
    turn_replies = {}

    while True:
        refreshed = lookup_codex_thread(thread_id)
        if refreshed and refreshed["rollout_path"] and refreshed["rollout_path"] != rollout_path:
            rollout_path = refreshed["rollout_path"]
            offset = 0
            partial_buf = b""
        if rollout_path and rollout_path.is_file():
            size = rollout_path.stat().st_size
            if size < offset:
                offset = 0
                partial_buf = b""
            if size > offset:
                with open(rollout_path, "rb") as fh:
                    fh.seek(offset)
                    chunk = fh.read(size - offset)
                offset = size
                partial_buf += chunk
                lines = partial_buf.split(b"\n")
                partial_buf = lines.pop()
                for raw_line in lines:
                    if not raw_line.strip():
                        continue
                    try:
                        evt = json.loads(raw_line.decode("utf-8", "replace"))
                    except json.JSONDecodeError:
                        continue
                    etype = evt.get("type")
                    pl = evt.get("payload", {}) if isinstance(evt.get("payload"), dict) else {}
                    ptype = pl.get("type")
                    if etype == "event_msg" and ptype == "task_started":
                        tid = pl.get("turn_id")
                        if tid:
                            current_turn_id = tid
                            trig = (pl.get("turn_attribution") or {}).get("turn_trigger")
                            turn_meta.setdefault(tid, {})["trigger"] = trig
                    elif etype == "turn_context":
                        tid = pl.get("turn_id") or current_turn_id
                        if tid:
                            current_turn_id = tid
                            meta = turn_meta.setdefault(tid, {})
                            if pl.get("model"):
                                meta["model"] = pl["model"]
                            if pl.get("effort"):
                                meta["effort"] = pl["effort"]
                    user_txt = _extract_user_message_text(evt)
                    if user_txt is not None and marker in user_txt:
                        bound_tid = pl.get("turn_id") or current_turn_id
                        if bound_tid and turn_meta.get(bound_tid, {}).get("trigger") == "queue":
                            target_turn_id = bound_tid
                    asst_txt = _extract_assistant_text(evt)
                    if asst_txt:
                        tid = pl.get("turn_id") or current_turn_id
                        if tid:
                            turn_replies[tid] = asst_txt
                    if etype == "event_msg" and ptype == "task_complete":
                        tid = pl.get("turn_id")
                        if target_turn_id and tid == target_turn_id:
                            reply = pl.get("last_agent_message") or turn_replies.get(tid) or ""
                            meta = turn_meta.get(tid, {})
                            out = {
                                "session": thread_id,
                                "surface": "codex-desktop",
                                "reply": reply,
                                "turn_id": tid,
                                "request_id": req_id,
                            }
                            if queued_id:
                                out["queued_id"] = queued_id
                            if meta.get("model"):
                                out["model"] = meta["model"]
                            if meta.get("effort"):
                                out["effort"] = meta["effort"]
                            return out
                    if etype == "event_msg" and ptype in {"turn_aborted", "error"}:
                        tid = pl.get("turn_id")
                        if target_turn_id and tid == target_turn_id:
                            reason = pl.get("reason") or pl.get("message") or ptype
                            raise ValueError(
                                f"Codex Desktop turn {tid} on thread {thread_id} ended with {reason} (request_id={req_id}, queued_id={queued_id})."
                            )

        now = time.monotonic()
        if target_turn_id is None and start_deadline is not None and now >= start_deadline:
            still_queued = _is_queued_item_pending(queued_id) if queued_id else False
            raise ValueError(
                f"Timed out after {start_timeout}s waiting for Codex Desktop thread {thread_id} to start queued turn "
                f"(request_id={req_id}, queued_id={queued_id}, still_queued={still_queued})."
            )
        if exec_deadline is not None and now >= exec_deadline:
            raise ValueError(
                f"Timed out after {timeout}s waiting for Codex Desktop thread {thread_id} turn {target_turn_id} to finish "
                f"(request_id={req_id}, queued_id={queued_id})."
            )
        time.sleep(0.5)


def ask_codex_exec(binary, session, prompt, workspace, *, model=None, effort=None):
    args = [binary, "exec"]
    if session:
        args.append("resume")
    args.extend(["--json", "--skip-git-repo-check"])
    if model:
        args.extend(["--model", model])
    if effort:
        args.extend(["-c", f"model_reasoning_effort={json.dumps(effort)}"])
    if session:
        args.append(session)
    run = subprocess.run(args + ["-"], cwd=workspace, input=prompt.encode("utf-8"), stdout=subprocess.PIPE)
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
    return {
        "session": session_id,
        "surface": "codex-cli",
        "reply": reply,
        "requested_model": model,
        "requested_effort": effort,
    }


# ---------------------------------------------------------------------------
# List Discovery (`peer.py list`)
# ---------------------------------------------------------------------------

def list_codex_sessions(workspace=None, query=None, limit=20, include_exec=False):
    con = _open_sqlite_ro(codex_home() / "state_5.sqlite")
    if con is None:
        return []
    try:
        sql = (
            "SELECT id, source, title, name, cwd, model, reasoning_effort, updated_at "
            "FROM threads WHERE archived = 0"
        )
        if not include_exec:
            sql += " AND source = 'vscode'"
        sql += " ORDER BY updated_at DESC"
        rows = con.execute(sql).fetchall()
    finally:
        con.close()
    projects, assignments = _load_codex_project_map()
    ws_key = normalize_path_key(workspace) if workspace else ""
    q_low = query.lower().strip() if query else ""
    results = []
    for tid, source, title, name, cwd, model, effort, updated_at in rows:
        assign = assignments.get(tid, {})
        proj = projects.get(assign.get("projectId", ""), {})
        proj_roots = [normalize_path_key(p) for p in proj.get("rootPaths", []) if p]
        cwd_clean = str(_clean_fs_path(cwd) or "")
        cwd_key = normalize_path_key(cwd_clean) if cwd_clean else ""
        if ws_key:
            matched_root = any(
                ws_key == r or ws_key.startswith(r + os.sep) or r.startswith(ws_key + os.sep) for r in proj_roots
            )
            matched_cwd = (
                cwd_key == ws_key or cwd_key.startswith(ws_key + os.sep) or ws_key.startswith(cwd_key + os.sep)
                if cwd_key
                else False
            )
            if not (matched_root or matched_cwd):
                continue
        display_title = name or (title.splitlines()[0][:80] if title else "")
        if q_low and q_low not in display_title.lower() and q_low not in tid.lower() and q_low not in proj.get("name", "").lower():
            continue
        results.append(
            {
                "peer": "codex",
                "id": tid,
                "deep_link": f"codex://threads/{tid}",
                "surface": "desktop" if source == "vscode" else str(source),
                "title": display_title,
                "project": proj.get("name") or "",
                "cwd": cwd_clean,
                "model": model or "",
                "effort": effort or "",
                "active_lock": probe_codex_lock(tid) == "locked",
                "updated_at": datetime.fromtimestamp(updated_at).isoformat(timespec="seconds") if updated_at else "",
            }
        )
        if len(results) >= limit:
            break
    return results


def list_agy_sessions(workspace=None, query=None, limit=20):
    hubs = discover_agy_hubs()
    if not hubs:
        return []
    projects = load_agy_projects()
    ws_proj_id = None
    if workspace:
        ws_proj_id = resolve_agy_project_id(workspace, projects)
        if not ws_proj_id:
            return []
    q_low = query.lower().strip() if query else ""
    seen = set()
    results = []
    for hub in hubs:
        for conv in list_agy_desktop_conversations(hub, project_id=ws_proj_id):
            cid = conv.get("id")
            if not cid or cid in seen:
                continue
            seen.add(cid)
            meta = conv.get("metadata", {})
            if meta.get("parentConversationId"):
                continue
            pid = meta.get("projectId") or ""
            if ws_proj_id and pid != ws_proj_id:
                continue
            proj_info = projects.get(pid, {})
            title = conv.get("annotations", {}).get("title") or conv.get("state", {}).get("summary") or ""
            if q_low and q_low not in title.lower() and q_low not in cid.lower() and q_low not in proj_info.get("name", "").lower():
                continue
            results.append(
                {
                    "peer": "agy",
                    "id": cid,
                    "surface": "desktop",
                    "title": title,
                    "project": proj_info.get("name") or pid,
                    "project_id": pid,
                    "run_state": conv.get("state", {}).get("runState") or "",
                    "updated_at": conv.get("state", {}).get("updateTime") or "",
                }
            )
            if len(results) >= limit:
                return results
    return results


def run_list_cli(argv):
    parser = argparse.ArgumentParser(prog="peer.py list", description="List existing Codex or AGY Desktop conversations.")
    parser.add_argument("target", nargs="?", default="all", choices=("all", "agy", "codex"))
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--query")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--all", action="store_true", help="Include CLI exec threads on Codex")
    args = parser.parse_args(argv)
    ws = args.workspace.resolve(strict=False) if args.workspace else None
    out = {}
    if args.target in ("all", "agy"):
        out["agy"] = list_agy_sessions(ws, args.query, args.limit)
    if args.target in ("all", "codex"):
        out["codex"] = list_codex_sessions(ws, args.query, args.limit, include_exec=args.all)
    sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


# ---------------------------------------------------------------------------
# Main Dispatch
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "list":
        run_list_cli(sys.argv[2:])
        return

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("peer", choices=("agy", "codex"))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--new", action="store_true")
    group.add_argument("--session", help="Exact peer conversation UUID (or codex://threads/<UUID>)")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--surface", choices=("auto", "desktop", "cli"), default="auto")
    parser.add_argument("--model", help="Override the configured Codex CLI model")
    parser.add_argument("--effort", help="Override Codex CLI reasoning effort")
    parser.add_argument("--title", help="Optional conversation title when creating an AGY Desktop chat")
    parser.add_argument("--file", action="append", type=Path, default=[], help="Input file in the shared workspace (repeatable)")
    parser.add_argument(
        "--attach-text",
        action="append",
        type=Path,
        default=[],
        help="Send the UTF-8 contents of a named text file (repeatable)",
    )
    parser.add_argument("--message", help="Prompt (default: UTF-8 stdin)")
    parser.add_argument("--goal", help="Shared outcome agreed for this task")
    parser.add_argument("--skill", help="Invoke a skill by its name in the receiving CLI")
    parser.add_argument("--agent", help="Select an installed Antigravity agent (CLI mode)")
    parser.add_argument("--start-timeout", type=int, default=30, help="Seconds to wait for queued Desktop turn to start (default: 30)")
    parser.add_argument("--timeout", type=int, default=0, help="Seconds to wait for Desktop turn completion (0 = unlimited)")
    args = parser.parse_args()

    if args.model is not None or args.effort is not None:
        if args.peer != "codex" or args.surface == "desktop":
            parser.error("--model and --effort apply only to Codex CLI.")
        for value in (args.model, args.effort):
            if value is not None and (not value or value.startswith("-") or any(c.isspace() for c in value)):
                parser.error("Model and effort must each be a single nonempty identifier.")
    if args.agent and args.peer != "agy":
        parser.error("--agent selects an AGY agent; request a native Codex subagent in the message")
    if args.skill and (any(char.isspace() for char in args.skill) or args.skill.startswith(("/", "$"))):
        parser.error("--skill expects the receiver's skill name without a prefix or spaces")

    session = parse_session_arg(args.session, args.peer) if args.session else None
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

    if args.peer == "agy":
        result = None
        if args.surface in ("auto", "desktop") and not args.agent:
            result = ask_agy_desktop(session, prompt, workspace, title=args.title, timeout=args.timeout)
        if result is None:
            if args.surface == "desktop":
                if args.agent:
                    raise ValueError("--agent is only supported with --surface cli; pass subagent instructions in the prompt for Desktop.")
                raise ValueError(
                    f"AGY Desktop target not reachable ({'conversation ' + session + ' not found on live hub' if session else 'no live AGY Desktop hub found'})."
                )
            binary = find_cli("agy")
            result = ask_agy_cli(binary, session, prompt, workspace, args.agent)
    else:
        binary = find_cli("codex")
        if args.new:
            if args.surface == "desktop":
                uri = f"codex://threads/new?path={urllib.parse.quote(str(workspace))}"
                raise ValueError(
                    f"Codex CLI cannot register a Desktop sidebar thread. Create one in Codex Desktop ({uri}) and pass its UUID to --session."
                )
            result = ask_codex_exec(binary, None, prompt, workspace, model=args.model, effort=args.effort)
        else:
            if os.environ.get("CODEX_THREAD_ID") == session:
                raise ValueError(f"Cannot synchronously send to the current active Codex thread {session}.")
            thread = lookup_codex_thread(session)
            if not thread:
                raise ValueError(f"Codex thread {session} was not found in local state.")
            if thread["archived"]:
                raise ValueError(f"Codex thread {session} is archived; unarchive it before sending.")
            lock_state = probe_codex_lock(session)
            if lock_state == "unreadable":
                raise ValueError(f"Cannot inspect writer lock for Codex thread {session}; check file permissions.")
            locked = lock_state == "locked"
            desktop_up = is_codex_desktop_running()
            if args.surface == "auto" and desktop_up and thread["source"] == "vscode" and (args.model or args.effort):
                parser.error("Desktop sessions inherit the active model and effort. Omit CLI overrides to continue.")
            if args.surface == "cli":
                if locked:
                    raise ValueError(
                        f"Codex thread {session} is currently locked by an active writer; omit --surface cli to queue into Codex Desktop."
                    )
                result = ask_codex_exec(binary, session, prompt, workspace, model=args.model, effort=args.effort)
            elif args.surface == "desktop":
                if not desktop_up:
                    raise ValueError("Codex Desktop is not running; launch Codex Desktop or omit --surface desktop.")
                result = ask_codex_desktop_queue(
                    binary, session, prompt, open_if_unloaded=True, start_timeout=args.start_timeout, timeout=args.timeout
                )
            else:
                if locked:
                    if thread["source"] != "vscode":
                        raise ValueError(
                            f"Codex thread {session} ({thread['source']}) is locked by an active CLI exec turn; wait for it to finish."
                        )
                    if not desktop_up:
                        raise ValueError(f"Codex thread {session} is locked by another running CLI process and Codex Desktop is offline.")
                    result = ask_codex_desktop_queue(
                        binary, session, prompt, open_if_unloaded=False, start_timeout=args.start_timeout, timeout=args.timeout
                    )
                elif desktop_up and thread["source"] == "vscode":
                    result = ask_codex_desktop_queue(
                        binary, session, prompt, open_if_unloaded=True, start_timeout=args.start_timeout, timeout=args.timeout
                    )
                else:
                    result = ask_codex_exec(binary, session, prompt, workspace, model=args.model, effort=args.effort)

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
