# Celeste Loop v1 — OPERATING GUIDE

This guide provides copy/paste command sequences for the three most common workflows:

1. Clean task run
2. Sanity-first run
3. Legacy triage run (many phase-gate failures)

> Human checkpoints are intentional. Celeste Loop v1 never applies code changes or reorders the roadmap.

## v1 Ready Note (2026-02-23)

- v1 command surface is released and operational for team use across clean, sanity-first, and triage workflows.
- Known limits remain intentional: no autonomous edits/commits, no roadmap reordering, and no direct LLM API calls.
- Override path is controlled: use `celeste-loop close --override --reason "..."` only with explicit human risk acceptance and recorded rationale.

---

## Conventions

- `<TASK_ID>`: roadmap task you’re working on (example: `2.4.b`)
- `<PREV_TASK_ID>`: previous task (example: `2.4.a`)
- `<run_id>`: created automatically under `.celeste-loop/runs/`
- “Paste into LLM” means copy generated `PROMPT_*.md` or `BUNDLE_*.md` into the target LLM role.

If `celeste-loop` is not available in your shell `PATH`, use `python -m tools.celeste_loop.cli` as an equivalent prefix.

---

## Quick reference

- `celeste-loop init`: creates `.celeste-loop/` scaffold (config, templates, state).
- `celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>`: creates new run and makes it active.
- `celeste-loop plan`: generates `PROMPT_IMPL.md` for Agent 2 (Planner).
- `celeste-loop test baseline|sanity|gate`: runs configured tests and captures logs/results.
- `celeste-loop bundle review`: produces review artifacts for Agent 3 (Auditor).
- `celeste-loop note review --stdin`: stores auditor output in run notes.
- `celeste-loop gate status`: evaluates gate completion and next required action.
- `celeste-loop gate status --json`: prints machine-readable gate status (non-zero exit when close is not ready).
- `celeste-loop status`: prints active run summary and next suggested action.
- `celeste-loop plan sanity`: generates `PROMPT_SANITY.md`.
- `celeste-loop plan triage`: generates `PROMPT_TRIAGE.md`.
- `celeste-loop close`: writes `RUN_REPORT.md` and closes when DoD is met.
- `celeste-loop recover`: repairs `state.json` and resets active run pointer if needed.

---

## Scenario 1 — Clean task run (baseline → review → sanity → close)

### 0) One-time setup

```bash
celeste-loop init
```

### 1) Start the task

```bash
celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>
```

### 2) Generate implementation prompt (Agent 2: Planner)

```bash
celeste-loop plan
```

Human checkpoint:

1. Open `.celeste-loop/runs/<run_id>/PROMPT_IMPL.md`
2. Paste into Planner LLM (or VS Code/Copilot workflow)
3. Implement changes in VS Code/Copilot

### 3) Run baseline tests

```bash
celeste-loop test baseline
```

### 4) Bundle for audit (Agent 3: Auditor)

```bash
celeste-loop bundle review
```

Human checkpoint:

1. Open `.celeste-loop/runs/<run_id>/bundles/review_<ts>/PROMPT_REVIEW.md` (or `BUNDLE_REVIEW.md`)
2. Paste into Auditor LLM
3. Save auditor response:

```bash
celeste-loop note review --stdin
# paste output, then Ctrl-D (or Ctrl-Z+Enter on Windows PowerShell)
```

### 5) Check gates

```bash
celeste-loop gate status
```

If sanity is required or missing, run Scenario 2 sanity steps.

### 6) Close

```bash
celeste-loop close
```

Output: `.celeste-loop/runs/<run_id>/RUN_REPORT.md`

---

## Scenario 2 — Sanity-first run (enforce sanity early)

Use when:

- task touches grounding, policy, or retrieval
- known edge cases need coverage (example: retrieval returns zero chunks)
- green baseline alone is not sufficient confidence

### 0) Start task

```bash
celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>
```

### 1) Generate implementation prompt and implement

```bash
celeste-loop plan
```

Human checkpoint: implement changes in VS Code/Copilot.

### 2) Run baseline

```bash
celeste-loop test baseline
```

### 3) Generate sanity prompt

```bash
celeste-loop plan sanity
```

Human checkpoint:

1. Open `.celeste-loop/runs/<run_id>/PROMPT_SANITY.md`
2. Paste into Planner (sanity role) or use VS Code/Copilot
3. Add sanity tests and run requested commands

### 4) Run sanity tier

```bash
celeste-loop test sanity
```

### 5) Bundle for audit and store review

```bash
celeste-loop bundle review
celeste-loop note review --stdin
```

### 6) Gate decision

```bash
celeste-loop gate status
```

- If phase gate is required, run Scenario 3 gate steps.
- If all green, close.

### 7) Close

```bash
celeste-loop close
```

---

## Scenario 3 — Legacy triage run (many phase-gate failures)

Use when:

- full phase gate reports many failures (often tens)
- hardening changes expose legacy expectations
- you need phased realignment (mechanical then semantic)

### 0) Start task and implement

```bash
celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>
celeste-loop plan
```

Human checkpoint: implement changes in VS Code/Copilot.

### 1) Run baseline

```bash
celeste-loop test baseline
```

### 2) Run phase gate

```bash
celeste-loop test gate
```

### 3) Generate triage prompt if failures are heavy

```bash
celeste-loop plan triage
```

Human checkpoint:

1. Open `.celeste-loop/runs/<run_id>/PROMPT_TRIAGE.md`
2. Paste into Agent 3b (Triage/QA)
3. Capture failure categories and Phase 1 / Phase 2 prompts
4. Save triage output:

```bash
celeste-loop note review --stdin
```

### 4) Execute Phase 1 (mechanical) fixes, then rerun gate

```bash
celeste-loop test gate
```

### 5) Execute Phase 2 (semantic) fixes, then rerun gate

```bash
celeste-loop test gate
```

### 6) Add and verify sanity tests

```bash
celeste-loop plan sanity
celeste-loop test sanity
```

### 7) Final audit and close

```bash
celeste-loop bundle review
celeste-loop note review --stdin
celeste-loop gate status
celeste-loop close
```

---

## Common troubleshooting

### Gate status says phase gate required

This usually means touched paths match configured phase prefixes (for example: `policy/`, `grounding/`, `retrieval/`).

Run:

```bash
celeste-loop test gate
```

### Close refused due to unmet gates

Run:

```bash
celeste-loop gate status
```

Then execute missing required tiers.

If you must close anyway, record an explicit override reason:

```bash
celeste-loop close --override --reason "why this is safe to close despite unmet gates"
```

### Auditor suggests roadmap reordering

Celeste Loop does not auto-reorder. Record a human decision explicitly in run notes or team decision logs.

---

## Recommended team habit

- Always run baseline → sanity → conditional gate → audit.
- Treat green baseline as eligibility for deeper verification, not completion.
- For retrieval work, include a sanity test for zero-chunk retrieval behavior.
