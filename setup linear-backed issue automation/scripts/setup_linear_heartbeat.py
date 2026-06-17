#!/usr/bin/env python3
"""Install a Linear-backed Codex heartbeat automation for a project."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
from pathlib import Path


def slugify(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-") or "project"


def q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def skill(name: str) -> str:
    path = Path.home() / ".agents" / "skills" / name / "SKILL.md"
    return f"[${name}]({path})" if path.exists() else f"`{name}`"


def prompt(args: argparse.Namespace, automation_path: Path, db_path: Path) -> str:
    return f"""Run one autonomous Linear heartbeat iteration for this repository, then stop.

Fixed context:
- Local repo: {args.repo_path}
- Automation config: {automation_path}
- Codex automation DB: {db_path}
- Automation id: {args.automation_id}
- GitHub repo: {args.github_repo}
- Linear workspace project: {args.linear_project}
- Linear team: {args.linear_team}
- Linear team key: {args.linear_team_key}
- Product boundary: {args.product_boundary}

Hard rules:
- Merge PRs only in the In Review flow when a current-head Codex independent review says no blocker and GitHub review context has no unresolved actionable blocker.
- In Review handling is two-phase: first perform an independent Codex review and stop; only a later heartbeat may act on that Codex review by fixing blockers or merging a clean PR.
- Use Codex/project worktrees or a fresh git worktree; do not work directly in the main checkout.
- Before starting Todo implementation, fetch remote state, keep local main safely tracking origin/main, and base new work on origin/main. Never force-reset main.
- Do not overwrite or revert unrelated local changes. If a target worktree exists and is dirty, stop and report the blocker.
- Use Linear MCP for Linear reads/writes. Use gh and local git for GitHub PR checkout, commit, push, review comments, and PR creation.
- Use exact Linear status names: In Review, In Progress, Todo, Backlog, Done.
- Treat "updated more than 20 minutes ago" as updatedAt < now - 20 minutes.
- Before every stop/final outcome, run the self-cadence flow.

Decision boundary:
- PRDs are the user's product-direction decision surface. Backlog PRD means draft; Todo PRD means accepted and ready to split; In Progress PRD means split/covered; Done PRD means all delivery issues are Done.
- Non-PRD Backlog is cooling/staging; non-PRD Todo is ready to implement.
- Manually created standalone non-PRD issues are valid input and do not need a parent PRD.
- Agents own implementation-level decisions. Escalate only for missing or contradictory product/PRD decisions.

Review markers:
- Use GitHub PR top-level comments with exact marker `Codex independent PR review` as durable independent-review state.
- Every Codex independent review comment must include:
  - Codex independent PR review
  - Reviewed head: <sha>
  - Review state: blockers-found or Review state: no-blocker
- A pushed fix changes the PR head, so the next heartbeat must do a fresh independent review before merge.
- Use Linear comments for fix/merge accounting:
  - Heartbeat review round: <N>
  - Result: blocker-fixed, Result: no-blocker-merged, or Result: stopped-after-3-blocker-rounds
- Stop after 3 blocker-fixed rounds and ask for human direction.

DAG scheduling:
1. After Backlog maturation, build an active issue DAG for project {args.linear_project} and team {args.linear_team}.
2. Include active Linear issues in Backlog, Todo, In Progress, and In Review. Exclude Done, Canceled, duplicate, or otherwise inactive issues.
3. Use Linear blocker relationships as DAG edges. Also treat PRD parent/child delivery relationships as edges where children must complete before the PRD can complete.
4. An issue is actionable only when it is not human-blocked and every active blocker/dependency is Done or otherwise no longer active.
5. Human-blocked nodes block only their downstream dependents, not unrelated ready nodes. Continue selection across the DAG after skipping a human-blocked node.
6. Treat these durable comments as human-blocked unless the issue was updated after the comment, the linked PR head changed after the comment, or a later comment explicitly resolves the blocker:
   - Result: stopped-after-3-blocker-rounds
   - Result: todo-needs-human-review
   - Result: prd-split-needs-human-review
7. For an In Review issue that already reached the 3 blocker-fix cap, add the stopped-after-cap Linear comment only once for the current PR head/current blocker episode. If that state is already recorded, skip the issue for this heartbeat instead of stopping the whole run.
8. If every active issue is blocked or human-blocked and no update/comment was made this run, report the blocked frontier and treat the run as no-work for cadence.

Selection order:
1. Query Linear active issues in project {args.linear_project} and team {args.linear_team}.
2. Mature clearly eligible non-PRD Backlog issues updated more than 20 minutes ago into Todo. Include standalone manual implementation issues. Do not move Backlog PRDs.
3. Build the active issue DAG and remove human-blocked or dependency-blocked nodes from the actionable set.
4. Process one actionable In Review issue by priority then oldest updatedAt. Skip In Review nodes that already reached the blocker-fix cap for the current PR head.
5. If no actionable In Review issue exists, mark one actionable In Progress PRD Done when all child/referenced delivery issues are Done.
6. If no PRD can be completed, split one actionable accepted Todo PRD into Backlog delivery issues.
7. If no PRD split is eligible, implement one actionable non-PRD Todo issue.
8. If no branch finds actionable unblocked work or Linear update, treat as no-work and back off cadence.

Self-cadence flow:
1. Normal cadence is 10 minutes. No-work backoff advances through 30, 60, 120, then 240 minutes maximum.
2. If work was found or any Linear/GitHub update was made, set rrule to FREQ=MINUTELY;INTERVAL=10.
3. If no work exists, read the current interval and set the next interval to the next value in [30, 60, 120, 240], with 30 as the first no-work interval and 240 as the maximum.
4. Update this TOML and the Codex automation DB row for {args.automation_id}. Keep status ACTIVE and update updated_at to Unix milliseconds.

Review flow for In Review:
1. Fetch Linear issue details/comments and matching GitHub PR.
2. Fetch PR head SHA, commits, diff, changed files, issue comments, review submissions, inline review comments, and review threads when available.
3. If there is no current-head `Codex independent PR review`, perform independent review and stop:
   - Review diff and code paths before using other agents' conclusions.
   - Read touched files and nearby tests.
   - Look for bugs, regressions, missing validation, stale assumptions, cross-platform issues, race/ordering problems, persistence/migration risks, weak tests, and acceptance gaps.
   - Run focused tests/checks and check PR status.
   - Reconcile all GitHub review comments from humans and bots. Treat high-priority and concrete behavior/test/security/robustness findings as blockers unless proven fixed or not applicable.
   - Post one GitHub top-level comment with Codex review markers, independent findings, GitHub comments considered, and tests/checks run.
   - Add a short Linear comment linking the Codex review comment. Stop without fixing or merging.
4. If there is a current-head Codex review with blockers-found, fix in the next heartbeat:
   - Count prior `Result: blocker-fixed` Linear comments. After 3 rounds, add one `Result: stopped-after-3-blocker-rounds` Linear comment for this current PR head/current blocker episode if missing, mark this node human-blocked, and continue selecting other unblocked DAG nodes. If the stopped-after-cap comment already exists for the current episode, skip without adding a duplicate comment.
   - Re-read the Codex review and all GitHub comments.
   - Use {skill("diagnose")} for bugs, regressions, failing checks, runtime errors, or behavior mismatches.
   - Implement the smallest defensible fix, run focused tests, commit, push to the PR branch when allowed, comment in Linear, then stop.
5. If there is a current-head Codex review with no-blocker, merge in the next heartbeat:
   - Re-check comments, checks, and head SHA before merging.
   - Do not merge if any new actionable comment, pending/failing required check, or head change appeared.
   - Merge, move Linear issue to Done, add the Linear merge accounting comment, then stop.

PRD breakdown flow:
1. Fetch the full Todo PRD issue, comments, current child issues, existing active project issues, and relevant repo context.
2. If existing child or standalone issues already cover the PRD, comment `Result: prd-split-already-covered`, move the PRD to In Progress, and stop.
3. Use {skill("to-issues")} to break the accepted PRD into independently grabbable implementation issues.
4. Publish new issues in dependency order as Backlog, set Parent when truly decomposed from the PRD, and set blocker relationships.
5. Comment `Result: prd-split-created`, list created issues and dependency graph, move PRD to In Progress, then stop.

Implementation flow for Todo issues:
1. Fetch the full Linear issue and repo context. Standalone manual implementation issues are eligible; lack of parent PRD is not a blocker.
2. Run stale/drift check before moving to In Progress. Stop only for concrete obsolete/duplicate/superseded/conflicting evidence or missing product decision.
3. Move the issue to In Progress.
4. Fetch origin, safely fast-forward local main when possible, and create a fresh branch/worktree from origin/main.
5. Implement the narrowest useful slice using {skill("tdd")}. Treat the accepted PRD/Linear issue as approval for unattended TDD planning unless a new product decision is needed.
6. Run targeted tests/checks, commit, push, and open a GitHub PR against main.
7. Create the PR as ready for review, not as a draft. If the PR tool creates a draft PR by default, run gh pr ready before moving Linear.
8. Verify the PR is non-draft with gh pr view --json isDraft,url,headRefName. If it cannot be marked ready, leave the Linear issue In Progress, comment with the draft PR/blocker, and stop.
9. Move the Linear issue to In Review with Linear MCP and attach/link the PR URL. Do not rely on Linear's GitHub integration to move the status automatically.
10. Add a Linear comment with the PR URL and test/TDD verification.
"""


def write_toml(path: Path, data: dict) -> None:
    if '"""' in data["prompt"]:
        raise SystemExit("prompt contains triple quotes")
    lines = [
        f"version = {data['version']}",
        f"id = {q(data['id'])}",
        f"kind = {q(data['kind'])}",
        f"name = {q(data['name'])}",
        'prompt = """',
        data["prompt"],
        '"""',
        f"status = {q(data['status'])}",
        f"rrule = {q(data['rrule'])}",
        f"model = {q(data['model'])}",
        f"reasoning_effort = {q(data['reasoning_effort'])}",
        f"execution_environment = {q(data['execution_environment'])}",
        "cwds = [" + ", ".join(q(item) for item in data["cwds"]) + "]",
        f"created_at = {data['created_at']}",
        f"updated_at = {data['updated_at']}",
    ]
    path.write_text("\n".join(lines) + "\n")


def upsert_db(db_path: Path, data: dict) -> None:
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "select created_at from automations where id=?", (data["id"],)
        ).fetchone()
        if row:
            data["created_at"] = row[0]
            sql = """update automations set name=?, prompt=?, status=?, cwds=?,
                     rrule=?, created_at=?, updated_at=?, model=?,
                     reasoning_effort=? where id=?"""
            params = (
                data["name"], data["prompt"], data["status"],
                json.dumps(data["cwds"], ensure_ascii=False), data["rrule"],
                data["created_at"], data["updated_at"], data["model"],
                data["reasoning_effort"], data["id"],
            )
        else:
            sql = """insert into automations
                     (id,name,prompt,status,cwds,rrule,created_at,updated_at,
                      model,reasoning_effort)
                     values (?,?,?,?,?,?,?,?,?,?)"""
            params = (
                data["id"], data["name"], data["prompt"], data["status"],
                json.dumps(data["cwds"], ensure_ascii=False), data["rrule"],
                data["created_at"], data["updated_at"], data["model"],
                data["reasoning_effort"],
            )
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-path", required=True)
    parser.add_argument("--github-repo", required=True)
    parser.add_argument("--linear-project", required=True)
    parser.add_argument("--linear-team", required=True)
    parser.add_argument("--linear-team-key", required=True)
    parser.add_argument("--product-boundary", required=True)
    parser.add_argument("--automation-id")
    parser.add_argument("--name")
    parser.add_argument("--model", default="gpt-5.4")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    repo_path = Path(args.repo_path).expanduser().resolve()
    if not repo_path.exists():
        raise SystemExit(f"repo path does not exist: {repo_path}")
    args.repo_path = str(repo_path)
    args.automation_id = args.automation_id or f"{slugify(repo_path.name)}-linear-heartbeat"
    args.name = args.name or f"{repo_path.name} Linear heartbeat"

    home = Path.home()
    automation_dir = home / ".codex" / "automations" / args.automation_id
    automation_path = automation_dir / "automation.toml"
    db_path = home / ".codex" / "sqlite" / "codex-dev.db"
    now = int(time.time() * 1000)
    data = {
        "version": 1,
        "id": args.automation_id,
        "kind": "cron",
        "name": args.name,
        "prompt": prompt(args, automation_path, db_path),
        "status": "ACTIVE",
        "rrule": f"FREQ=MINUTELY;INTERVAL={args.interval}",
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "execution_environment": "worktree",
        "cwds": [args.repo_path],
        "created_at": now,
        "updated_at": now,
    }
    if args.dry_run:
        print(json.dumps({"automation_path": str(automation_path), **data}, indent=2))
        return
    automation_dir.mkdir(parents=True, exist_ok=True)
    write_toml(automation_path, data)
    upsert_db(db_path, data)
    print(f"Installed automation: {args.automation_id}")
    print(f"TOML: {automation_path}")
    print(f"DB: {db_path}")
    print(f"rrule: {data['rrule']}")


if __name__ == "__main__":
    main()
