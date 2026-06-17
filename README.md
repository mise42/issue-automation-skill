# Issue Automation Skill

This repository packages a Codex skill for setting up Linear-backed issue automation.

The skill lives in:

```text
setup linear-backed issue automation/
```

## What It Does

`setup-linear-backed-issue-automation` installs a reusable Codex heartbeat automation for a project. The generated automation can:

- read Linear project issues and status
- mature implementation issues from `Backlog` to `Todo`
- split accepted PRDs into delivery issues
- implement one ready issue at a time in a worktree
- open GitHub PRs
- run a two-phase independent Codex PR review flow
- merge only after a current-head no-blocker review
- back off its idle cadence from 10 minutes to 30, 60, 120, and 240 minutes

## Layout

```text
setup linear-backed issue automation/
  SKILL.md
  REFERENCE.md
  scripts/
    setup_linear_heartbeat.py
```

## Requirements

- Codex desktop or a Codex environment with automations enabled
- Linear MCP access
- GitHub CLI authenticated with access to the target repo
- A local project repo that uses Linear issues and GitHub PRs

## Usage

After installing the skill, run the installer with project-specific values:

```bash
python3 ~/.agents/skills/setup-linear-backed-issue-automation/scripts/setup_linear_heartbeat.py \
  --repo-path /path/to/repo \
  --github-repo owner/repo \
  --linear-project "Project name" \
  --linear-team "Team name" \
  --linear-team-key TEAM \
  --product-boundary "Use this project's accepted glossary and avoid out-of-scope product names."
```

Then verify that both Codex automation stores were updated:

```bash
sqlite3 ~/.codex/sqlite/codex-dev.db \
  "select id,status,rrule,cwds from automations where id like '%linear-heartbeat%';"
```

## Skill References

The generated automation prompt references these companion skills when they are installed:

- `diagnose`
- `to-issues`
- `tdd`

If a companion skill is not installed, the installer leaves the skill name as plain inline text in the generated prompt.

## Publishing

This repository is intended to be published as a skill package for skills.sh.
