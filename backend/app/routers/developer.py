from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from app.agents.base import AgentContext
from app.agents.devlab_agent import get_devlab_agent
from app.agents.tools import repo_provider
from app.agents.tools.ado_rest import AdoApiError
from app.core.roles import require_role
from app.models.developer import (
    BranchListResponse,
    DiscoverRequest,
    DiscoverResponse,
    PrReviewRequest,
    PrReviewResponse,
    PullRequestListResponse,
    RepoListResponse,
    ReviewRequest,
    ReviewResponse,
    SecurityScanRequest,
    SecurityScanResponse,
    WikiPublishRequest,
    WikiPublishResponse,
    WikifyRequest,
    WikifyResponse,
)
from app.services.code_review_service import review_branch
from app.services.pr_review_service import review_pull_request
from app.services.security_scanner_service import scan_branch
from app.services.wikify_service import wikify_branch

router = APIRouter(
    prefix="/api/developer",
    tags=["developer"],
    dependencies=[Depends(require_role("developer", "manager"))],
)


@router.get("/repos", response_model=RepoListResponse)
async def list_repos(project: str, provider: str = "azure") -> RepoListResponse:
    try:
        repos = await run_in_threadpool(repo_provider.list_repositories, provider, project)
    except AdoApiError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    names = [r.get("name", "") for r in repos if r.get("name")]
    return RepoListResponse(repositories=names)


@router.get("/branches", response_model=BranchListResponse)
async def list_branches(
    project: str, repository: str, provider: str = "azure"
) -> BranchListResponse:
    try:
        branches = await run_in_threadpool(
            repo_provider.list_branches, provider, project, repository
        )
    except AdoApiError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    return BranchListResponse(branches=branches)


@router.get("/pull-requests", response_model=PullRequestListResponse)
async def list_pull_requests(
    project: str, repository: str, provider: str = "azure"
) -> PullRequestListResponse:
    try:
        prs = await run_in_threadpool(
            repo_provider.list_pull_requests, provider, project, repository
        )
    except AdoApiError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    return PullRequestListResponse(pull_requests=prs)


@router.post("/review", response_model=ReviewResponse)
async def review(req: ReviewRequest) -> ReviewResponse:
    try:
        return await review_branch(req)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/security-scan", response_model=SecurityScanResponse)
async def security_scan(req: SecurityScanRequest) -> SecurityScanResponse:
    try:
        return await scan_branch(req)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/pr/review", response_model=PrReviewResponse)
async def pr_review(req: PrReviewRequest) -> PrReviewResponse:
    """Review a pull request and optionally post the findings as a PR comment."""
    try:
        return await review_pull_request(req)
    except AdoApiError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/wikify", response_model=WikifyResponse)
async def wikify(req: WikifyRequest) -> WikifyResponse:
    try:
        return await wikify_branch(req)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/wiki/publish", response_model=WikiPublishResponse)
async def wiki_publish(req: WikiPublishRequest) -> WikiPublishResponse:
    """Publish already-generated Markdown.

    Azure: create/update a project wiki page (auto-creating the wiki).
    GitHub: commit a Markdown doc file into the selected repository.
    """
    try:
        result = await run_in_threadpool(
            repo_provider.publish_doc,
            req.provider,
            req.project,
            req.repository,
            req.page_path,
            req.markdown,
            wiki_identifier=req.wiki_identifier,
            branch=req.branch,
        )
        return WikiPublishResponse(
            published_url=result.get("url"),
            wiki_identifier=result.get("wiki_identifier") or (req.repository or ""),
            page_path=result.get("page_path", req.page_path),
            action=result.get("action", "updated"),
        )
    except AdoApiError as exc:
        detail = exc.message
        # No wiki exists and the caller can't create one (needs Git CreateRepository).
        if exc.status in (403, 500) and "permission" in exc.message.lower():
            detail = (
                "You don't have permission to create the project wiki "
                "(Git 'Create Repository' is required). Ask a project admin to "
                "create the wiki once in Azure DevOps, then publishing pages will work. "
                f"Azure DevOps said: {exc.message}"
            )
        raise HTTPException(status_code=400, detail=detail) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/discover", response_model=DiscoverResponse)
async def discover(req: DiscoverRequest) -> DiscoverResponse:
    """DevLab agent lists repositories and branches for a project."""
    try:
        agent = get_devlab_agent()
        ctx = AgentContext(persona="DevLab", project=req.project)
        answer = await agent.discover(req.message, ctx)
        return DiscoverResponse(project=req.project, answer=answer)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
