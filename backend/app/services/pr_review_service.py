"""DevLab — pull request reviewer.

For an active pull request, runs the best-practice adviser and the security
scanner over the PR's changed files (source vs. target branch), then composes a
single Markdown comment and posts it back to the PR when violations are found.
"""
from __future__ import annotations

import logging

from fastapi.concurrency import run_in_threadpool

from app.agents.tools import repo_provider
from app.models.developer import (
    BestPracticeFinding,
    PrReviewRequest,
    PrReviewResponse,
    ReviewRequest,
    ReviewResponse,
    SecurityFinding,
    SecurityScanRequest,
    SecurityScanResponse,
)
from app.services.code_review_service import review_branch
from app.services.security_scanner_service import scan_branch

log = logging.getLogger(__name__)

_SEVERITY_ICON = {
    "critical": "🟥",
    "high": "🟧",
    "medium": "🟨",
    "low": "🟩",
}


def _review_table(findings: list[BestPracticeFinding]) -> str:
    lines = [
        "| Severity | File | Rule | Issue | Suggested fix |",
        "| --- | --- | --- | --- | --- |",
    ]
    for f in findings:
        icon = _SEVERITY_ICON.get(str(f.severity), "")
        loc = f"`{f.file}{f':{f.line}' if f.line else ''}`"
        fix = (f.suggestion or "").replace("\n", " ")
        msg = (f.message or "").replace("\n", " ")
        lines.append(f"| {icon} {f.severity} | {loc} | {f.rule} | {msg} | {fix} |")
    return "\n".join(lines)


def _security_table(findings: list[SecurityFinding]) -> str:
    lines = [
        "| Severity | Type | File | Category | CWE | Detail |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for f in findings:
        icon = _SEVERITY_ICON.get(str(f.severity), "")
        loc = f"`{f.file}:{f.line}`"
        cwe = f.cwe or ""
        detail = (f.description or f.masked_value or "").replace("\n", " ")
        lines.append(
            f"| {icon} {f.severity} | {f.scan_type} | {loc} | {f.category} | {cwe} | {detail} |"
        )
    return "\n".join(lines)


def _build_comment(
    req: PrReviewRequest,
    review: ReviewResponse,
    security: SecurityScanResponse,
) -> str:
    parts: list[str] = [
        "## 🤖 DevLab automated PR review",
        "",
        f"**Source:** `{req.source_branch}` → **Target:** `{req.target_branch}`",
        "",
    ]

    if review.summary:
        parts += ["### Best-practice summary", "", review.summary, ""]

    if review.findings:
        parts += [
            f"### ⚠️ Best-practice violations ({len(review.findings)})",
            "",
            _review_table(review.findings),
            "",
        ]
    else:
        parts += ["### ✅ Best practices", "", "No best-practice violations found.", ""]

    if security.findings:
        parts += [
            f"### 🔒 Security findings ({len(security.findings)})",
            "",
            _security_table(security.findings),
            "",
        ]
    else:
        parts += ["### ✅ Security", "", "No security issues detected.", ""]

    parts += ["---", "_Posted automatically by DevLab. Please review before merging._"]
    return "\n".join(parts)


async def review_pull_request(req: PrReviewRequest) -> PrReviewResponse:
    # Run the existing best-practice + security analyses against the PR diff
    # (source branch compared with the target branch).
    review = await review_branch(
        ReviewRequest(
            provider=req.provider,
            project=req.project,
            repository=req.repository,
            branch=req.source_branch,
            base_branch=req.target_branch,
        )
    )
    security = await scan_branch(
        SecurityScanRequest(
            provider=req.provider,
            project=req.project,
            repository=req.repository,
            branch=req.source_branch,
            base_branch=req.target_branch,
        )
    )

    comment_md = _build_comment(req, review, security)

    comment_posted = False
    comment_url: str | None = None
    comment_error: str | None = None

    has_violations = bool(review.findings or security.findings)
    if req.post_comment and has_violations:
        try:
            result = await run_in_threadpool(
                repo_provider.add_pr_comment,
                req.provider,
                req.project,
                req.repository,
                req.pr_id,
                comment_md,
            )
            comment_posted = True
            comment_url = result.get("url") or None
        except Exception as exc:  # noqa: BLE001
            comment_error = str(exc)
            log.warning("failed to post PR comment: %s", exc)

    return PrReviewResponse(
        pr_id=req.pr_id,
        review=review,
        security=security,
        comment_markdown=comment_md,
        comment_posted=comment_posted,
        comment_url=comment_url,
        comment_error=comment_error,
    )
