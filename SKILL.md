---
name: gpt-with-gemini
description: Coordinate Codex and Antigravity (AGY) through named sessions and shared files. Set up or repair stable Cloudflare HTTPS addresses and OAuth workspace connectors for ChatGPT Web and Gemini Web. Use for cross-agent implementation, planning, visual editing, or independent review.
---

# GPT-with-Gemini

GPT and Codex own facts, the plan, backend implementation and verification. Gemini and AGY own frontend implementation, interaction and visual design, and language editing. Ask Gemini which caveats or fallback branches can go and why. Ask GPT to check proposed paths, interfaces and factual claims against the repository or a test. Resolve disagreements against the task and evidence.

## Choose the conversation

Honor the requested peer and surface. AGY refers to the local agent. If “Gemini” or “GPT” could mean a local agent or a web conversation and the distinction matters, ask. Continue an established task in its known session. Resolve a supplied title against the account and project, then retain its UUID or URL. Create a new chat when requested or already authorized. If the destination is unclear, ask once, e.g. “新开一个会话，还是继续这个项目里的《首页改版》？” If a named session cannot be found, ask before substituting a different chat.

## Local agents

Either local agent can call [the peer CLI](scripts/peer.py) from its shell. Use Python 3.9+, the agreed workspace and exactly one of `--new` or `--session UUID`. The destination CLI must be installed and signed in. Adapt the executable and skill path to the host.

```sh
python /path/to/gpt-with-gemini/scripts/peer.py agy --new --workspace . --file README.md --message "请读首页，给第一次安装的读者改写第一段。直接回稿。"
python /path/to/gpt-with-gemini/scripts/peer.py codex --session CODEX_UUID --workspace . --file README.md --message "核对安装命令和仓库结构，指出依据。"
```

The JSON reply includes the destination’s `session` and its `reply`. Keep each provider’s ID with its project. For AGY candidates use `agy conversations list`; use AGY’s import/resume facility if the requested desktop chat is absent from the CLI. For Codex use the host’s chat list or `codex resume` picker. Use synchronous resume on idle peers. For a busy Codex chat, where supported, use `codex queue --thread UUID --message "…"`. Queue acceptance confirms delivery to the queue; read the eventual response before reporting completion. Return directly to the caller and avoid starting a synchronous call back into a waiting parent.

Both agents need access to the same files. Repeat `--file` to share workspace-relative paths. To send the actual contents of a specific UTF-8 text file with the message, use `--attach-text PATH`. Only attach material the user has authorized for that peer. Across machines, provide the same revision or transfer the agreed inputs first. Assign each changed file to one writer at a time. For a generated file, agree on the output path and open the result locally. Record session IDs, remaining work and accepted decisions privately when the task spans several turns.

Bring the peer's answer back to the user's current chat. Name the actual surface (for example, AGY CLI), quote or summarize a concrete suggestion, and say what it changed. Provide the full reply here if asked. For history lookup, give the recognizable conversation title and the ordinary navigation path (AGY CLI → `/resume` → CLI); a UUID or deep link alone is insufficient. A local AGY print-mode turn may be absent from the desktop sidebar. Importing a desktop chat into the CLI copies its history. When the user wants the original desktop conversation updated, verify delivery there or explain the available destination before substituting it. Attribute a specific model or quota charge only when observed.

## Web conversations

For first-time web access, a fixed Cloudflare address, pairing, or recovery after a restart, follow [网页端连接指南](references/web-setup.md). Inspect the existing project binding first. Reuse a working endpoint or provision the selected bridge, then pair each requested web account with its matching URL. Verify the project and a real file from each web conversation. Report which checks ran.

Either local agent can contact ChatGPT Web or Gemini Web through an authorized conversation integration or browser. A workspace connector grants the web peer read access. Sending the question requires a separate conversation channel. When UI control is excluded, use an available non-UI channel or report which web step is unavailable.

Send the goal, relevant paths, revision and a short verification summary. For file-dependent questions, have the web peer verify workspace identity on first contact and after switches. Resolve a mismatch before inspection. Switching a shared connector may redirect other conversations. Give explicit paths for untracked files and a comparison revision for committed changes. Have the reviewer state what it could actually inspect and identify inaccessible baselines. Verify delivery in the intended thread before waiting. Resend only after confirming the message is absent.

## Finish at the requested scope

- **Plan only.** Verify feasibility and return the plan and acceptance checks.
- **Review only.** Start from the specified change, verify findings locally and report the verdict and coverage. Only edit when implementation is authorized.
- **Implement and review.** Agree on the plan and file ownership, make the changes, run scoped checks, send the result for peer review, and resolve confirmed issues. State any remaining evidence gap.
