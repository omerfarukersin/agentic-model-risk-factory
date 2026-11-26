"""Remediation: one GitHub issue per review in the model repo, with a checklist item per finding. Proofline drafts it
from the open findings; the person opening it edits it, and the findings left in its checklist are the ones tracked.
A fix PR says `Refs #<issue> · F-03`; when it merges, Proofline ticks that finding's box.
GitHub is reached through the `gh` CLI, so no token is stored in the code.

Deployment settings (environment or .env, never proofline.yaml, which is part of the hash approved at G1):
MRF_GITHUB_REPO=owner/name, else the model repo's origin remote; MRF_GITHUB_TOKEN, a fine-grained token passed to
`gh` as GH_TOKEN, else the machine's `gh` login.

A merged fix never closes a finding or changes the opinion: the next validation does (docs/RULES.md rule 4, SS1/23
independence). Merged only means the model is ready for re-review.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mrf import config

TRACKED = ("Critical", "High", "Medium")  # Low findings are advice, not conditions
FILE = "remediation.json"

ISSUE_FIELDS = """
  number url state closedAt body
  timelineItems(first: 50, itemTypes: [CROSS_REFERENCED_EVENT]) {
    nodes { ... on CrossReferencedEvent { source { ... on PullRequest { number url state mergedAt title body } } } }
  }
"""
FINDING_ID = re.compile(r"\bF-\d{2,}\b")
CHECKLIST_ID = re.compile(r"^\s*- \[[ xX]\] (F-\d{2,})\b", re.MULTILINE)
ISSUE_REF = "#ISSUE"  # in a draft; replaced by the issue's number once GitHub assigns it


class GitHubError(RuntimeError):
    pass


def _gh(*args: str) -> Any:
    try:
        token = config.env().get("MRF_GITHUB_TOKEN", "").strip()
        env = {**os.environ, "GH_TOKEN": token} if token else None
        out = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=30, check=False, env=env)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise GitHubError(f"gh is not available: {err}") from err
    if out.returncode != 0:
        raise GitHubError(out.stderr.strip() or "gh failed")
    return json.loads(out.stdout) if out.stdout.strip() else None


def repo_slug(repo: Path | None = None) -> str | None:
    """owner/name of the model repo on GitHub: MRF_GITHUB_REPO, else the repo's origin remote."""
    if m := re.fullmatch(r"[\w.-]+/[\w.-]+", config.env().get("MRF_GITHUB_REPO", "").strip()):
        return m.group(0)
    repo = repo or config.model_repo()
    if repo is None:
        return None
    try:
        url = subprocess.run(
            ["git", "-C", str(repo), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    return m.group(1) if m else None


def tracked(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [f for f in findings if f.get("severity") in TRACKED and f.get("status") != "rejected"]


def load(run_dir: Path) -> dict[str, Any]:
    try:
        return json.loads((run_dir / FILE).read_text())
    except (OSError, ValueError):
        return {"items": {}}


def status(data: dict[str, Any], finding_id: str) -> str:
    """open (no issue) · issue · proposed (fix PR open) · merged · closed (issue closed without a merged fix)."""
    issue = data.get("issue")
    if not issue:
        return "open"
    pr = (data["items"].get(finding_id) or {}).get("pr") or {}
    if pr.get("state") == "MERGED":
        return "merged"
    if pr.get("state") == "OPEN":
        return "proposed"
    return "closed" if issue.get("state") == "CLOSED" else "issue"


def tracked_ids(data: dict[str, Any], findings: list[dict[str, Any]]) -> list[str]:
    """The findings in the review's issue once it is open; before that, the open conditions."""
    return list(data["items"]) if data.get("issue") else [f["id"] for f in tracked(findings)]


def summary(run_dir: Path, findings: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Counts by status for a validated run, or None when it has no issue and nothing to fix."""
    data = load(run_dir)
    ids = tracked_ids(data, findings)
    if not ids and not data.get("issue"):
        return None
    counts = {"open": 0, "issue": 0, "proposed": 0, "merged": 0, "closed": 0}
    for i in ids:
        counts[status(data, i)] += 1
    return {
        "total": len(ids),
        **counts,
        "ready": counts["merged"] + counts["closed"] == len(ids),
        "issue_url": (data.get("issue") or {}).get("url"),
    }


def _body(run_dir: Path, model_key: str, model_name: str, items: list[dict[str, Any]]) -> str:
    intro = f"From the validation of **{model_name}** (`{model_key}`), review `{run_dir.name}`."
    if not items:
        return intro + "\n"
    checklist = "\n".join(f"- [ ] {f['id']} · {f['severity']} · {f['title']}" for f in items)
    details = "\n\n".join(
        f"**{f['id']} · {f['title']}**\n\n{f.get('description') or ''}"
        + (f"\n\n*Recommendation:* {f['recommendation']}" if f.get("recommendation") else "")
        for f in items
    )
    return (
        f"{intro}\n\n{checklist}\n\n"
        f"Fix each finding in a PR that says `Refs {ISSUE_REF} · F-01` (not `Fixes`, which closes this issue on the "
        "first merge). Proofline ticks a finding when its PR merges. The findings are closed by the next "
        "validation, not by the merge.\n\n"
        f"<details><summary>Findings</summary>\n\n{details}\n\n</details>"
    )


def draft(run_dir: Path, model_key: str, model_name: str, findings: list[dict[str, Any]]) -> dict[str, str]:
    """The issue Proofline proposes for a review: its open conditions, for a person to edit before opening it."""
    return {
        "title": f"[{model_key.upper()}] Validation conditions · review {run_dir.name}",
        "body": _body(run_dir, model_key, model_name, tracked(findings)),
    }


def open_issue(run_dir: Path, model_key: str, title: str, body: str, findings: list[dict[str, Any]]) -> int:
    """Open the review's GitHub issue as the person wrote it, if it has none yet. Returns its number.
    The findings tracked are the ones whose ID starts a checklist line in the body."""
    slug = repo_slug()
    if slug is None:
        raise GitHubError("the model repo has no GitHub remote")
    data = load(run_dir)
    if data.get("issue"):
        return data["issue"]["number"]
    known = {f["id"]: f for f in findings}
    items = [known[i] for i in dict.fromkeys(CHECKLIST_ID.findall(body)) if i in known]
    severities = sorted({f["severity"].lower() for f in items})
    issue = _gh(
        "api",
        f"repos/{slug}/issues",
        "-f",
        f"title={title}",
        "-f",
        f"body={body}",
        *[x for label in ["proofline", model_key, *severities] for x in ("-f", f"labels[]={label}")],
    )
    data = {
        "repo": slug,
        "issue": {
            "number": issue["number"],
            "url": issue["html_url"],
            "state": "OPEN",
            "opened_at": issue["created_at"],
        },
        "items": {f["id"]: {"pr": None} for f in items},
    }
    # saved before the edit below, so a retry never opens a duplicate
    (run_dir / FILE).write_text(json.dumps(data, indent=1))
    if ISSUE_REF in body:
        n = str(issue["number"])
        _gh(
            "api", "-X", "PATCH", f"repos/{slug}/issues/{n}", "-f", f"body={body.replace(ISSUE_REF, '#' + n)}"
        )
    return issue["number"]


def sync(run_dirs: list[Path]) -> int:
    """Refresh each review issue and its fix PRs in one GitHub query; tick merged findings. Returns items changed."""
    slug = repo_slug()
    files = [(d, load(d)) for d in run_dirs if (d / FILE).is_file()]
    files = [(d, data) for d, data in files if data.get("issue")]
    if slug is None or not files:
        return 0
    owner, name = slug.split("/")
    fields = "".join(
        f"i{data['issue']['number']}: issue(number: {data['issue']['number']}) {{{ISSUE_FIELDS}}}\n"
        for _, data in files
    )
    query = (
        f"query($owner: String!, $name: String!) {{ repository(owner: $owner, name: $name) {{ {fields} }} }}"
    )
    repo = _gh("api", "graphql", "-f", f"query={query}", "-F", f"owner={owner}", "-F", f"name={name}")[
        "data"
    ]["repository"]
    changed = 0
    for d, data in files:
        i = repo.get(f"i{data['issue']['number']}")
        if not i:
            continue
        data["issue"].update(state=i["state"], closed_at=i["closedAt"])
        prs = [n["source"] for n in i["timelineItems"]["nodes"] if n.get("source", {}).get("number")]
        body = i["body"]
        for fid, item in data["items"].items():
            mine = [p for p in prs if fid in FINDING_ID.findall(f"{p['title']} {p['body']}")]
            pr = next((p for p in mine if p["state"] == "MERGED"), None) or next(
                (p for p in mine if p["state"] == "OPEN"), None
            )
            new = {k: pr[k] for k in ("number", "url", "state", "mergedAt")} if pr else None
            if new != item.get("pr"):
                item["pr"] = new
                changed += 1
            if new and new["state"] == "MERGED":
                body = re.sub(rf"^(\s*)- \[ \] {fid}\b", rf"\1- [x] {fid}", body, flags=re.MULTILINE)
        n = data["issue"]["number"]
        if body != i["body"]:
            _gh("api", "-X", "PATCH", f"repos/{slug}/issues/{n}", "-f", f"body={body}")
        if (
            data["items"]
            and all((x.get("pr") or {}).get("state") == "MERGED" for x in data["items"].values())
            and not data.get("ready_noted")
        ):
            _gh(
                "api",
                f"repos/{slug}/issues/{n}/comments",
                "-f",
                "body=All fixes merged. Ready for re-review in Proofline.",
            )
            data["ready_noted"] = True
        data["synced_at"] = datetime.now(UTC).isoformat()
        (d / FILE).write_text(json.dumps(data, indent=1))
    return changed
