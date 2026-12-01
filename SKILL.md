---
name: llm-collab
description: >-
  Coordinate cross-model collaboration between a local executor agent and web planner/reviewer
  LLMs over read-only workspace connectors and browser handoff. Use when delegating planning,
  independent code review, or full plan-execute-review loops while keeping execution local.
---

# `llm-collab` — Cross-Model Collaboration

Coordinate a **local executor agent** (edits, shell, git, tests) with **web planner/reviewer LLMs** (high-level design, review, acceptance) using browser handoff and authorized read-only workspace tools.

## 1. Role Split & Modes

The user chooses the **web model(s)** and **collaboration mode**—do not hardcode model preferences or cross into unrequested execution:

- **Plan-only**: Request a plan, verify DOM delivery, capture the returned plan, and **stop**—present it to the user without editing files or running implementation.
- **Review-only**: Start directly from the specified change scope without prior planning, submit for independent review, verify reported findings locally against the codebase, and deliver the verified verdict without modifying code unless authorized.
- **Full loop (plan + execute + review)**: Run planning, verify feasibility locally before implementing, run scoped verification, submit for review, locally verify findings (fixing only confirmed defects and re-verifying), and finish once verified or stop when blocked.

In all modes, the **Web LLM** grounds proposals and verdicts strictly in its authorized read-only workspace tools, while the **Local Agent** owns execution, verifies both plans and review critiques against local facts, and avoids blind compliance or over-defensive bloat.

## 2. Messaging Rules & Templates

- Send concise, natural paragraphs matching the user's conversation language. Avoid rigid wire wrappers, proprietary state machines, or arbitrary byte limits.
- Send only task intent, constraints, relevant paths or revision baselines, and brief verification summaries (commands run, pass/fail counts, key failing assertions). **Never** paste large file bodies, full diffs, or raw logs; instruct the web LLM to inspect details via read-only tools.
- Reference templates (adapt wording to the conversation language):
  - **Plan Request**: `Provide a plan for <task> in workspace <id> under constraints <constraints>. Inspect relevant files via read-only workspace tools and return key changes plus acceptance checks.`
  - **Review Request**: `Review <scope/version> for <task>. Relevant paths: <paths>; revision/baseline: <baseline>; local checks: <commands and results>. Inspect independently via read-only tools and return a verdict (Pass / Changes Requested / Insufficient Evidence) with evidence and coverage.`

## 3. Shared Execution & Evidence Rules

1. **Workspace Verification & Session Reuse**
   - Continue inside the existing task conversation when healthy; do not start fresh chats or reset active connectors merely because time passed.
   - Before planning or reviewing (on first contact, after switching directories, or whenever identity is uncertain), verify that the connected entrypoint matches the intended workspace (`workspace_info` or equivalent). **If the workspace mismatches, stop immediately and report the mismatch rather than reading or planning on the wrong codebase.**
   - Note that switching directories on a single shared connector updates all threads bound to that endpoint; use separate connectors when working across projects concurrently.
2. **Evidence Scoping by Actual Tool Capability**
   - Check which revisions and diff scopes the active read-only connector can actually inspect (for instance, whether its diff tool covers working-tree `unstaged` / `staged` / vs-`HEAD` changes only, committed diffs, or untracked new files).
   - Provide direct file paths (for `read_file`) when untracked/new files are outside diff output, and state explicit commit IDs, comparison baselines, and local verification summaries when changes are already committed.
   - Require the reviewer to state actual inspection coverage and return **Insufficient Evidence** whenever a requested revision or baseline is inaccessible via read-only tools—never guess unseen code.
3. **Honest Convergence**
   - Verify each review finding locally before editing; adopt valid fixes and defend sound code with observed evidence.
   - If objective read-only boundaries block full diff access on committed history, complete authorized local work and report clearly to the user which scope the web review actually covered.

## 4. Browser Dispatch & Boundaries

- Operate through the current environment's authorized browser tooling and authorized read-only workspace entrypoints. Keep connector setup, tunnel management, and local runtime scripts in the bridge's own runbooks rather than hardcoding host details here.
- **Verify DOM delivery before waiting**: After sending, confirm the prompt visibly appears in the target thread before waiting for that turn's reply. Re-send **only** if delivery visibly failed and the message is absent—never re-send solely due to model thinking delays.
- Keep active tabs intact in standby without disturbing unrelated tabs or accounts, and hand login, 2FA, CAPTCHA, or OAuth consent prompts to the user as a single explicit action.
