# Celeste Loop v1 — Team Walkthrough (CL-034)

This is a 10-minute facilitator script for onboarding engineers to the full Celeste Loop workflow.

## Audience

- Engineers who will run roadmap tasks with Celeste Loop.
- Reviewers/auditors who will provide `note review` feedback.

## Goal

By the end of this walkthrough, attendees can run:

1. `init`
2. `task start`
3. `plan`
4. `test baseline` + `test sanity`
5. `bundle review`
6. `note review --stdin`
7. `gate status`
8. `close`

## v1 Ready Note (2026-02-23)

- Celeste Loop v1 is ready for standard team operation using the command flow in this walkthrough.
- Scope limits are unchanged: human-owned implementation/sequence decisions, copy/paste LLM handoffs, and local run artifacts.
- If gates are unmet, `close --override --reason` is an explicit exception path and must include clear human justification.

---

## 0) Prep (facilitator)

```bash
pip install -e .
celeste-loop --help
```

Optional clean start:

```bash
rm -rf .celeste-loop
# PowerShell: Remove-Item -Recurse -Force .celeste-loop
```

---

## 1) Live command script

Use these exact commands during the walkthrough:

```bash
celeste-loop init
celeste-loop task start CL-034-demo --prev M4
celeste-loop plan
celeste-loop test baseline
celeste-loop test sanity
celeste-loop bundle review
celeste-loop note review --stdin
celeste-loop gate status
celeste-loop close
```

When prompted for `note review --stdin`, paste a short reviewer note and end input.

---

## 2) Human checkpoints to call out

1. After `plan`: paste `PROMPT_IMPL.md` into Planner and implement in VS Code/Copilot.
2. After `bundle review`: paste `PROMPT_REVIEW.md` (or `BUNDLE_REVIEW.md`) into Auditor.
3. Before `close`: verify gates and decide if an override is justified.

---

## 3) Artifacts to verify on-screen

- `.celeste-loop/runs/<run_id>/PROMPT_IMPL.md`
- `.celeste-loop/runs/<run_id>/bundles/review_<ts>/BUNDLE_REVIEW.md`
- `.celeste-loop/runs/<run_id>/bundles/review_<ts>/PROMPT_REVIEW.md`
- `.celeste-loop/runs/<run_id>/notes/reviewer_<ts>.md`
- `.celeste-loop/runs/<run_id>/RUN_REPORT.md`

---

## 4) Wrap-up checklist

- [ ] Attendee can explain baseline/sanity/phase gate semantics.
- [ ] Attendee can identify where each prompt/bundle artifact is stored.
- [ ] Attendee can interpret `gate status` next action.
- [ ] Attendee can close normally and knows when to use `--override --reason`.

---

## Related docs

- `README.md`
- `docs/OPERATING_GUIDE.md`
- `docs/ARCHITECTURE.md`
- `ROADMAP.md` (CL-034 / CL-035)