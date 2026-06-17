# Linear-Backed Heartbeat Automation Reference

## Required Inputs

- `repo-path`: local repository root.
- `github-repo`: `owner/name`.
- `linear-project`: Linear project name.
- `linear-team`: Linear team display name.
- `linear-team-key`: Linear issue key prefix.
- `product-boundary`: short instruction naming the accepted glossary and what must stay out of scope.
- Optional: `automation-id`, `name`, `model`, `reasoning-effort`, `interval`.

## Linear Status Contract

- `Backlog`: draft PRDs and cooling/staging non-PRD issues.
- `Todo`: accepted PRDs ready to split, or non-PRD implementation issues ready to work.
- `In Progress`: PRDs already split/covered, or implementation work in progress.
- `In Review`: a GitHub PR exists.
- `Done`: merged/completed.

If a project uses different status names, update the generated prompt before enabling the automation.

## Heartbeat Order

1. Query active Linear issues in the project/team.
2. Mature non-PRD `Backlog` issues that were quiet for 20 minutes into `Todo`.
3. Build an active issue DAG from Linear blocker relationships plus PRD parent/child delivery relationships.
4. Mark human-blocked nodes as not actionable without treating them as global blockers. Examples include unresolved `Result: stopped-after-3-blocker-rounds`, `Result: todo-needs-human-review`, or `Result: prd-split-needs-human-review` comments that have not been superseded by later issue updates or PR head changes.
5. Select the highest-priority actionable node whose dependencies are satisfied. Actionable `In Review` nodes still come first, but skipped human-blocked review nodes must not prevent independent Todo or PRD work from proceeding.
6. Complete one `In Progress` PRD if all delivery issues are `Done`.
7. Split one accepted `Todo` PRD into `Backlog` delivery issues.
8. Implement one non-PRD `Todo` issue.
9. If no unblocked actionable work exists, run self-cadence backoff through `10 -> 30 -> 60 -> 120 -> 240` minutes, capped at 4 hours.

## Two-Phase PR Review

The review state lives on GitHub, not just Linear. A current Codex review is a top-level PR comment containing:

```text
Codex independent PR review
Reviewed head: <sha>
Review state: blockers-found
```

or:

```text
Codex independent PR review
Reviewed head: <sha>
Review state: no-blocker
```

No current marker means the heartbeat must review independently and stop. A pushed fix changes the head SHA, so the next heartbeat must review again before merge.

## Safety Rules

- Never work directly in the main checkout.
- Fetch remote state and base implementation branches on `origin/main`.
- Fast-forward local `main` only when safe; never force reset it.
- Create implementation PRs as ready for review, not draft. If a tool creates a draft PR, run `gh pr ready` and verify `isDraft=false` before moving the Linear issue to `In Review`.
- Move Linear issues to `In Review` explicitly with Linear MCP after the ready PR exists; do not rely on Linear's GitHub integration to perform that status transition.
- Do not merge while actionable GitHub review comments remain.
- Stop on missing product decisions; do not stop for ordinary implementation judgment.
- Preserve unrelated local changes.
- Do not repeatedly add duplicate stopped-after-cap comments for the same current PR head. Once the current blocker episode is recorded, treat the issue as human-blocked and continue selecting other unblocked DAG nodes.

## Verification Checklist

- TOML exists under `~/.codex/automations/<id>/automation.toml`.
- SQLite row exists in `~/.codex/sqlite/codex-dev.db`.
- TOML prompt and SQLite prompt match.
- `status` is `ACTIVE`.
- `rrule` is the expected cadence.
- The prompt contains project-specific repo, GitHub, Linear, and product-boundary values.
