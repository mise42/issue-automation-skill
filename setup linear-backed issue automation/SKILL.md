---
name: setup-linear-backed-issue-automation
description: Set up reusable Codex heartbeat automations that drive work from Linear issues through GitHub PRs. Use when a user wants project-level automation, Linear-backed issue loops, PRD-to-issue decomposition, autonomous Todo implementation, or two-phase PR review/merge workflows.
---

# Setup Linear-Backed Issue Automation

Create a project-level Codex automation that repeatedly checks Linear, advances issues, works in git worktrees, opens GitHub PRs, performs two-phase Codex PR review, and adjusts its own cadence when idle.

## Quick Start

Run the installer with the target project values:

```bash
python3 ~/.agents/skills/setup-linear-backed-issue-automation/scripts/setup_linear_heartbeat.py \
  --repo-path /path/to/repo \
  --github-repo owner/repo \
  --linear-project "Project name" \
  --linear-team "Team name" \
  --linear-team-key TEAM \
  --product-boundary "Use this project's accepted glossary and avoid out-of-scope product names."
```

Then verify:

```bash
sqlite3 ~/.codex/sqlite/codex-dev.db \
  "select id,status,rrule,cwds from automations where id like '%linear-heartbeat%';"
```

## Workflow

1. Gather the target repo path, GitHub repo, Linear project, Linear team, team key, product vocabulary/boundary, and desired automation id if the default is not right.
2. Run the installer. It creates `~/.codex/automations/<id>/automation.toml` and upserts the same prompt into `~/.codex/sqlite/codex-dev.db`.
3. Inspect the generated prompt before trusting unattended runs. Tune status names, product boundary, and review policy for the project.
4. Confirm Linear MCP and GitHub CLI/app auth work from the repo.
5. Let the heartbeat run. It should process at most one major work branch per run and report cadence updates.

## Default Model

The generated automation uses this model:

- `Backlog` PRD: draft product decision; humans move it to `Todo` when accepted.
- `Todo` PRD: ready to split into delivery issues using `to-issues`.
- Split delivery issues start in `Backlog`, mature to `Todo` after 20 quiet minutes, then implementation can pick them up.
- Standalone manually created non-PRD issues are valid input and do not require a parent PRD.
- `In Review` uses two phases: one heartbeat posts a `Codex independent PR review` GitHub comment, later heartbeats fix blockers or merge.
- Selection is DAG-aware: blocked issues block only their dependents, not the whole queue. The heartbeat skips human-blocked nodes such as an `In Review` PR that already reached the 3 blocker-fix round cap, then continues to the next unblocked actionable issue.
- Idle runs back off from 10 to 30 minutes, 1 hour, 2 hours, and 4 hours; any work resets to 10 minutes.

## Customize

Use [REFERENCE.md](REFERENCE.md) for the full behavior contract and the prompt sections to review after setup.
