from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.models.common import Citation, Severity

Provider = Literal["azure", "github"]


# ---------- best-practice review ----------
class ReviewRequest(BaseModel):
    project: str
    repository: str
    branch: str
    base_branch: str = "main"
    provider: Provider = "azure"


class BestPracticeFinding(BaseModel):
    file: str
    line: Optional[int] = None
    rule: str
    severity: Severity
    message: str
    suggestion: Optional[str] = None
    citations: List[Citation] = Field(default_factory=list)


class ReviewResponse(BaseModel):
    branch: str
    summary: str
    findings: List[BestPracticeFinding]


# ---------- security scanner ----------
class SecurityScanRequest(BaseModel):
    project: str
    repository: str
    branch: str
    base_branch: str = "main"
    provider: Provider = "azure"


class SecurityFinding(BaseModel):
    file: str
    line: int
    category: str  # api_key, password, connection_string, private_key, sql_injection, ...
    severity: Severity
    masked_value: str
    remediation: str
    scan_type: str = "secret"  # "secret" | "code" | "dependency"
    cwe: Optional[str] = None  # e.g. "CWE-89" for SQL injection
    description: Optional[str] = None


class SecurityScanResponse(BaseModel):
    branch: str
    findings: List[SecurityFinding]


# ---------- wikify ----------
class WikifyRequest(BaseModel):
    project: str
    repository: str
    branch: str
    base_branch: str = "main"
    provider: Provider = "azure"
    publish_to_wiki: bool = False
    wiki_identifier: Optional[str] = None
    wiki_path: Optional[str] = None


class WikifyResponse(BaseModel):
    branch: str
    markdown: str
    published_url: Optional[str] = None
    publish_error: Optional[str] = None


# ---------- wiki publish (publish already-generated Markdown) ----------
class WikiPublishRequest(BaseModel):
    project: str
    markdown: str
    page_path: str
    provider: Provider = "azure"
    repository: Optional[str] = None  # required for GitHub (target repo)
    branch: Optional[str] = None      # GitHub: branch to commit to (default branch if omitted)
    wiki_identifier: Optional[str] = None


class WikiPublishResponse(BaseModel):
    published_url: Optional[str] = None
    wiki_identifier: str
    page_path: str
    action: str  # "created" | "updated"


# ---------- branch picker ----------
class BranchListRequest(BaseModel):
    project: str
    repository: str


class BranchListResponse(BaseModel):
    branches: List[str]


class RepoListResponse(BaseModel):
    repositories: List[str]


# ---------- DevLab discovery (agent-driven) ----------
class DiscoverRequest(BaseModel):
    project: str
    message: str = "List all repositories and their branches in this project."
    provider: Provider = "azure"


class DiscoverResponse(BaseModel):
    project: str
    answer: str


# ---------- pull request review ----------
class PullRequest(BaseModel):
    id: int
    title: str
    source_branch: str
    target_branch: str
    author: str = ""
    status: str = "active"
    url: str = ""


class PullRequestListResponse(BaseModel):
    pull_requests: List[PullRequest]


class PrReviewRequest(BaseModel):
    project: str
    repository: str
    pr_id: int
    source_branch: str
    target_branch: str = "main"
    title: str = ""
    provider: Provider = "azure"
    post_comment: bool = True


class PrReviewResponse(BaseModel):
    pr_id: int
    review: ReviewResponse
    security: SecurityScanResponse
    comment_markdown: str
    comment_posted: bool = False
    comment_url: Optional[str] = None
    comment_error: Optional[str] = None
