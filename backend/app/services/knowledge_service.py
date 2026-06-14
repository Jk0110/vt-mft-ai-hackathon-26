"""Foundry IQ — Azure AI Search index for the active DevOps project.

Builds and queries a single hybrid (vector + keyword) index that grounds the
chat assistants in current Azure DevOps content: work items, pull requests,
wiki pages, sprint/iteration metadata, and key repo files (READMEs).

Public entry points:
    - ``refresh_knowledge()``  — pulls fresh content from Azure DevOps and
      upserts it into the index. Stores the run summary in Cosmos so the UI
      can show "Knowledge updated 1h ago".
    - ``get_status()``         — returns last run summary + age + in-progress
      flag for the freshness badge.
    - ``search_knowledge()``   — hybrid search used by the assistants before
      they answer. Returns lightly-formatted snippets with citations.
"""
from __future__ import annotations

import asyncio
import json
import logging
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from azure.core.credentials import AzureKeyCredential
from azure.search.documents.aio import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)

from app.config import get_settings
from app.core.auth import get_credential
from app.core.cosmos import get_cosmos

log = logging.getLogger(__name__)

# Single Cosmos doc that stores the most recent refresh result.
_STATUS_DOC_ID = "knowledge::status"
_STATUS_DOC_TYPE = "knowledge_status"

# In-process flag — refresh is synchronous-blocking-from-the-user's-POV but
# happens on a worker task; the API kicks it off and returns immediately.
_refresh_lock = asyncio.Lock()
_in_progress = False

# Embedding cache used by ``search_knowledge`` to avoid hammering AOAI on the
# hot path. Keyed by query string.
_embed_cache: Dict[str, List[float]] = {}
_EMBED_CACHE_MAX = 256

_SEMANTIC_CONFIG_NAME = "default-semantic"
_VECTOR_PROFILE = "default-vector-profile"
_VECTOR_ALGORITHM = "default-hnsw"


# ---------------------------------------------------------------------------
# Index schema
# ---------------------------------------------------------------------------
def _build_index() -> SearchIndex:
    s = get_settings()
    fields: List[Any] = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True, filterable=True),
        SimpleField(name="kind", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="project", type=SearchFieldDataType.String, filterable=True),
        SearchableField(name="title", type=SearchFieldDataType.String, analyzer_name="en.microsoft"),
        SearchableField(name="content", type=SearchFieldDataType.String, analyzer_name="en.microsoft"),
        SimpleField(name="url", type=SearchFieldDataType.String),
        SimpleField(name="state", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="iteration", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="assigned_to", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="tags", type=SearchFieldDataType.Collection(SearchFieldDataType.String), filterable=True),
        SimpleField(name="updated_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
        SimpleField(name="indexed_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
    ]

    if s.azure_search_embedding_deployment:
        fields.append(
            SearchField(
                name="content_vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=s.azure_search_embedding_dimensions,
                vector_search_profile_name=_VECTOR_PROFILE,
            )
        )

    vector_search = (
        VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name=_VECTOR_ALGORITHM)],
            profiles=[
                VectorSearchProfile(name=_VECTOR_PROFILE, algorithm_configuration_name=_VECTOR_ALGORITHM)
            ],
        )
        if s.azure_search_embedding_deployment
        else None
    )

    semantic_search = SemanticSearch(
        configurations=[
            SemanticConfiguration(
                name=_SEMANTIC_CONFIG_NAME,
                prioritized_fields=SemanticPrioritizedFields(
                    title_field=SemanticField(field_name="title"),
                    content_fields=[SemanticField(field_name="content")],
                ),
            )
        ]
    )

    return SearchIndex(
        name=s.azure_search_index_name,
        fields=fields,
        vector_search=vector_search,
        semantic_search=semantic_search,
    )


def _index_client() -> SearchIndexClient:
    s = get_settings()
    if not s.azure_search_endpoint or not s.azure_search_key:
        raise RuntimeError(
            "Azure AI Search is not configured. Set AZURE_SEARCH_ENDPOINT and "
            "AZURE_SEARCH_KEY in .env to enable Foundry IQ."
        )
    return SearchIndexClient(s.azure_search_endpoint, AzureKeyCredential(s.azure_search_key))


def _search_client() -> SearchClient:
    s = get_settings()
    if not s.azure_search_endpoint or not s.azure_search_key:
        raise RuntimeError(
            "Azure AI Search is not configured. Set AZURE_SEARCH_ENDPOINT and "
            "AZURE_SEARCH_KEY in .env to enable Foundry IQ."
        )
    return SearchClient(
        endpoint=s.azure_search_endpoint,
        index_name=s.azure_search_index_name,
        credential=AzureKeyCredential(s.azure_search_key),
    )


def ensure_index_exists() -> None:
    """Create or update the index. Idempotent."""
    client = _index_client()
    desired = _build_index()
    try:
        client.create_or_update_index(desired)
    finally:
        client.close()


# ---------------------------------------------------------------------------
# Embeddings — uses Foundry/AOAI deployment via Azure AD
# ---------------------------------------------------------------------------
_FOUNDRY_AOAI_SCOPE = "https://cognitiveservices.azure.com/.default"


def _foundry_aoai_base() -> str:
    """Derive the Azure OpenAI base URL from the Foundry project endpoint.

    Foundry endpoint looks like::
        https://<resource>.services.ai.azure.com/api/projects/<project>
    Embeddings are served by the underlying OpenAI subdomain::
        https://<resource>.openai.azure.com
    """
    s = get_settings()
    ep = (s.foundry_project_endpoint or "").rstrip("/")
    if not ep:
        return ""
    # Strip "/api/projects/<project>" suffix if present.
    base = ep.split("/api/")[0]
    if ".services.ai.azure.com" in base:
        base = base.replace(".services.ai.azure.com", ".openai.azure.com")
    return base


def _embed(texts: List[str]) -> List[List[float]]:
    """Generate embeddings via Azure OpenAI (synchronous; called from worker)."""
    s = get_settings()
    deployment = s.azure_search_embedding_deployment
    if not deployment:
        return [[] for _ in texts]

    base = _foundry_aoai_base()
    if not base:
        return [[] for _ in texts]

    token = get_credential().get_token(_FOUNDRY_AOAI_SCOPE).token
    url = f"{base}/openai/deployments/{deployment}/embeddings?api-version=2024-02-01"
    body = json.dumps({"input": texts}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read())
        return [item["embedding"] for item in payload.get("data", [])]
    except Exception as exc:  # noqa: BLE001
        log.warning("Embedding generation failed (will index without vectors): %s", exc)
        return [[] for _ in texts]


# ---------------------------------------------------------------------------
# Azure DevOps content gathering (REST, synchronous helpers)
# ---------------------------------------------------------------------------
_ADO_SCOPE = "499b84ac-1321-427f-aa17-267ca6975798/.default"


def _ado_org_url() -> str:
    s = get_settings()
    org = (s.ado_organization or "").rstrip("/")
    if org.startswith("http"):
        return org
    return f"https://dev.azure.com/{org}"


def _ado_get(path: str) -> Any:
    token = get_credential().get_token(_ADO_SCOPE).token
    url = f"{_ado_org_url()}/{path.lstrip('/')}"
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read())
    except Exception as exc:  # noqa: BLE001
        log.warning("ADO GET %s failed: %s", path, exc)
        return None


def _ado_post(path: str, body: Dict[str, Any]) -> Any:
    token = get_credential().get_token(_ADO_SCOPE).token
    url = f"{_ado_org_url()}/{path.lstrip('/')}"
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except Exception as exc:  # noqa: BLE001
        log.warning("ADO POST %s failed: %s", path, exc)
        return None


def _enc(part: str) -> str:
    return urllib.parse.quote(part, safe="")


def _strip_html(html: str | None) -> str:
    if not html:
        return ""
    import re

    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"</p>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _ts(value: str | None) -> str:
    if not value:
        return datetime.now(timezone.utc).isoformat()
    try:
        # Azure DevOps returns dates ending in 'Z'
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat()
    except Exception:  # noqa: BLE001
        return datetime.now(timezone.utc).isoformat()


# ----- Work items via WIQL -----
def _gather_work_items(project: str) -> List[Dict[str, Any]]:
    wiql = {
        "query": (
            "SELECT [System.Id] FROM WorkItems "
            f"WHERE [System.TeamProject] = '{project}' "
            "AND [System.ChangedDate] >= @Today - 365 "
            "ORDER BY [System.ChangedDate] DESC"
        )
    }
    res = _ado_post(f"{_enc(project)}/_apis/wit/wiql?api-version=7.1", wiql)
    if not res:
        return []
    ids = [r.get("id") for r in (res.get("workItems") or []) if r.get("id")][:500]
    if not ids:
        return []

    docs: List[Dict[str, Any]] = []
    for chunk_start in range(0, len(ids), 200):
        chunk = ids[chunk_start : chunk_start + 200]
        id_csv = ",".join(str(i) for i in chunk)
        items = _ado_get(
            f"{_enc(project)}/_apis/wit/workitems?ids={id_csv}"
            "&fields=System.Id,System.Title,System.WorkItemType,System.State,"
            "System.AssignedTo,System.IterationPath,System.AreaPath,System.Tags,"
            "System.ChangedDate,System.Description,Microsoft.VSTS.Common.Priority,"
            "Microsoft.VSTS.TCM.ReproSteps,Microsoft.VSTS.Common.AcceptanceCriteria"
            "&api-version=7.1"
        )
        for wi in (items or {}).get("value", []) or []:
            f = wi.get("fields", {})
            wi_id = wi.get("id")
            assignee = f.get("System.AssignedTo") or {}
            assignee_name = assignee.get("displayName") if isinstance(assignee, dict) else str(assignee)
            description = _strip_html(f.get("System.Description"))
            repro = _strip_html(f.get("Microsoft.VSTS.TCM.ReproSteps"))
            acceptance = _strip_html(f.get("Microsoft.VSTS.Common.AcceptanceCriteria"))
            content_parts = [
                f"Type: {f.get('System.WorkItemType', '')}",
                f"State: {f.get('System.State', '')}",
                f"Iteration: {f.get('System.IterationPath', '')}",
                f"Area: {f.get('System.AreaPath', '')}",
                f"Owner: {assignee_name or 'Unassigned'}",
            ]
            if description:
                content_parts.append("\nDescription:\n" + description)
            if acceptance:
                content_parts.append("\nAcceptance Criteria:\n" + acceptance)
            if repro:
                content_parts.append("\nRepro Steps:\n" + repro)
            tags_raw = f.get("System.Tags") or ""
            tag_list = [t.strip() for t in tags_raw.split(";") if t.strip()] if tags_raw else []

            docs.append(
                {
                    "id": f"wi-{wi_id}",
                    "kind": "work_item",
                    "project": project,
                    "title": f"AB#{wi_id} — {f.get('System.Title') or 'Untitled'}",
                    "content": "\n".join(content_parts),
                    "url": f"{_ado_org_url()}/{_enc(project)}/_workitems/edit/{wi_id}",
                    "state": f.get("System.State") or "",
                    "iteration": f.get("System.IterationPath") or "",
                    "assigned_to": assignee_name or "",
                    "tags": tag_list,
                    "updated_at": _ts(f.get("System.ChangedDate")),
                }
            )
    return docs


# ----- Pull requests -----
def _gather_pull_requests(project: str) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    repos = _ado_get(f"{_enc(project)}/_apis/git/repositories?api-version=7.1") or {}
    for repo in repos.get("value", [])[:20]:
        repo_id = repo.get("id")
        repo_name = repo.get("name", "")
        if not repo_id:
            continue
        prs = _ado_get(
            f"{_enc(project)}/_apis/git/repositories/{repo_id}/pullrequests"
            "?searchCriteria.status=all&$top=50&api-version=7.1"
        )
        for pr in (prs or {}).get("value", [])[:50]:
            pr_id = pr.get("pullRequestId")
            description = pr.get("description") or ""
            content_parts = [
                f"Repo: {repo_name}",
                f"Status: {pr.get('status', '')}",
                f"Source: {pr.get('sourceRefName', '')} → {pr.get('targetRefName', '')}",
                f"Author: {(pr.get('createdBy') or {}).get('displayName', '')}",
            ]
            if description:
                content_parts.append("\nDescription:\n" + description)
            docs.append(
                {
                    "id": f"pr-{pr_id}",
                    "kind": "pull_request",
                    "project": project,
                    "title": f"PR !{pr_id} — {pr.get('title') or 'Untitled'}",
                    "content": "\n".join(content_parts),
                    "url": (
                        f"{_ado_org_url()}/{_enc(project)}/_git/{_enc(repo_name)}"
                        f"/pullrequest/{pr_id}"
                    ),
                    "state": pr.get("status") or "",
                    "iteration": "",
                    "assigned_to": (pr.get("createdBy") or {}).get("displayName") or "",
                    "tags": [repo_name],
                    "updated_at": _ts(pr.get("creationDate")),
                }
            )
    return docs


# ----- Wiki pages -----
def _gather_wiki(project: str) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    wikis = _ado_get(f"{_enc(project)}/_apis/wiki/wikis?api-version=7.1") or {}
    for wiki in wikis.get("value", []):
        wiki_id = wiki.get("id")
        if not wiki_id:
            continue
        # List pages with content
        pages = _ado_get(
            f"{_enc(project)}/_apis/wiki/wikis/{wiki_id}/pages"
            "?path=/&recursionLevel=full&includeContent=true&api-version=7.1"
        )
        if not pages:
            continue
        # Pages can be a single dict (root) or have a subPages tree.
        flat: List[Dict[str, Any]] = []

        def _flatten(node: Dict[str, Any]) -> None:
            flat.append(node)
            for child in node.get("subPages") or []:
                _flatten(child)

        _flatten(pages)
        for page in flat[:200]:
            path = page.get("path") or "/"
            content = page.get("content") or ""
            if not content.strip():
                continue
            docs.append(
                {
                    "id": f"wiki-{wiki_id}-{abs(hash(path))}",
                    "kind": "wiki_page",
                    "project": project,
                    "title": f"Wiki — {path}",
                    "content": content,
                    "url": f"{_ado_org_url()}/{_enc(project)}/_wiki/wikis/{wiki_id}?pagePath={_enc(path)}",
                    "state": "",
                    "iteration": "",
                    "assigned_to": "",
                    "tags": [(wiki.get("name") or "wiki")],
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )
    return docs


# ----- Sprint / iteration metadata -----
def _gather_iterations(project: str, team: str) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    if not team:
        return docs
    iters = _ado_get(
        f"{_enc(project)}/{_enc(team)}/_apis/work/teamsettings/iterations?api-version=7.1"
    )
    for it in (iters or {}).get("value", []):
        attrs = it.get("attributes") or {}
        iter_id = it.get("id") or it.get("path") or ""
        content_parts = [
            f"Path: {it.get('path', '')}",
            f"Start: {attrs.get('startDate') or '—'}",
            f"Finish: {attrs.get('finishDate') or '—'}",
            f"Time frame: {attrs.get('timeFrame') or '—'}",
        ]
        docs.append(
            {
                "id": f"iter-{abs(hash(iter_id))}",
                "kind": "iteration",
                "project": project,
                "title": f"Sprint — {it.get('name') or it.get('path', '')}",
                "content": "\n".join(content_parts),
                "url": f"{_ado_org_url()}/{_enc(project)}/_sprints/taskboard",
                "state": attrs.get("timeFrame") or "",
                "iteration": it.get("path") or "",
                "assigned_to": "",
                "tags": [team],
                "updated_at": _ts(attrs.get("finishDate")),
            }
        )
    return docs


# ----- Repository README files -----
def _gather_repo_readmes(project: str) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    repos = _ado_get(f"{_enc(project)}/_apis/git/repositories?api-version=7.1") or {}
    for repo in repos.get("value", [])[:20]:
        repo_id = repo.get("id")
        repo_name = repo.get("name", "")
        default_branch = (repo.get("defaultBranch") or "").replace("refs/heads/", "") or "main"
        if not repo_id:
            continue
        for path in ("/README.md", "/Readme.md", "/readme.md"):
            content_url = (
                f"{_enc(project)}/_apis/git/repositories/{repo_id}/items"
                f"?path={_enc(path)}&versionDescriptor.version={_enc(default_branch)}"
                "&versionDescriptor.versionType=branch&includeContent=true"
                "&$format=json&api-version=7.1"
            )
            data = _ado_get(content_url)
            if not data or not data.get("content"):
                continue
            docs.append(
                {
                    "id": f"repo-{repo_id}-readme",
                    "kind": "repo_file",
                    "project": project,
                    "title": f"{repo_name} — README",
                    "content": data.get("content") or "",
                    "url": (
                        f"{_ado_org_url()}/{_enc(project)}/_git/{_enc(repo_name)}"
                        f"?path={_enc(path)}"
                    ),
                    "state": "",
                    "iteration": "",
                    "assigned_to": "",
                    "tags": [repo_name],
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            break
    return docs


# ---------------------------------------------------------------------------
# Index upload
# ---------------------------------------------------------------------------
def _truncate(text: str, limit: int = 32_000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n…[truncated]"


def _refresh_blocking(project: str, team: str) -> Dict[str, Any]:
    """Synchronous worker that does the actual indexing. Run in a thread."""
    started = datetime.now(timezone.utc)

    ensure_index_exists()

    log.info("Foundry IQ refresh starting (project=%s)", project)
    counts: Dict[str, int] = {}
    docs: List[Dict[str, Any]] = []
    for label, fetch in (
        ("work_items", lambda: _gather_work_items(project)),
        ("pull_requests", lambda: _gather_pull_requests(project)),
        ("iterations", lambda: _gather_iterations(project, team)),
        ("wiki_pages", lambda: _gather_wiki(project)),
        ("repo_readmes", lambda: _gather_repo_readmes(project)),
    ):
        try:
            chunk = fetch() or []
        except Exception as exc:  # noqa: BLE001
            log.warning("Foundry IQ — gather %s failed: %s", label, exc)
            chunk = []
        counts[label] = len(chunk)
        docs.extend(chunk)

    if not docs:
        return {
            "status": "empty",
            "started_at": started.isoformat(),
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "doc_count": 0,
            "by_kind": counts,
            "project": project,
        }

    # Truncate and stamp.
    indexed_at = datetime.now(timezone.utc).isoformat()
    for d in docs:
        d["content"] = _truncate(d.get("content") or "")
        d["indexed_at"] = indexed_at

    # Embed in batches if a deployment is configured.
    s = get_settings()
    if s.azure_search_embedding_deployment:
        BATCH = 16
        for i in range(0, len(docs), BATCH):
            batch = docs[i : i + BATCH]
            texts = [f"{d.get('title', '')}\n\n{d.get('content', '')}" for d in batch]
            vectors = _embed(texts)
            for doc, vec in zip(batch, vectors):
                if vec:
                    doc["content_vector"] = vec

    # Upload in batches.
    from azure.search.documents import SearchClient as _SyncSearchClient

    sync = _SyncSearchClient(
        endpoint=s.azure_search_endpoint,
        index_name=s.azure_search_index_name,
        credential=AzureKeyCredential(s.azure_search_key),
    )
    try:
        BATCH = 100
        for i in range(0, len(docs), BATCH):
            sync.upload_documents(documents=docs[i : i + BATCH])
    finally:
        sync.close()

    completed = datetime.now(timezone.utc)
    summary = {
        "status": "ok",
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "doc_count": len(docs),
        "by_kind": counts,
        "project": project,
    }
    log.info("Foundry IQ refresh done: %s", summary)
    return summary


# ---------------------------------------------------------------------------
# Status persistence (Cosmos)
# ---------------------------------------------------------------------------
async def _save_status(summary: Dict[str, Any]) -> None:
    try:
        cosmos = get_cosmos()
        doc = {
            "id": _STATUS_DOC_ID,
            "type": _STATUS_DOC_TYPE,
            **summary,
        }
        await cosmos.upsert(cosmos._settings.cosmos_container, doc)
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not persist knowledge status to Cosmos: %s", exc)


async def _load_status() -> Optional[Dict[str, Any]]:
    try:
        cosmos = get_cosmos()
        async for item in cosmos.query(
            cosmos._settings.cosmos_container,
            "SELECT * FROM c WHERE c.id = @id AND c.type = @t",
            [
                {"name": "@id", "value": _STATUS_DOC_ID},
                {"name": "@t", "value": _STATUS_DOC_TYPE},
            ],
        ):
            return item
        return None
    except Exception as exc:  # noqa: BLE001
        log.info("Could not load knowledge status: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
async def refresh_knowledge() -> Dict[str, Any]:
    """Trigger a refresh. Returns status snapshot (kicks off in background)."""
    global _in_progress
    if _in_progress:
        status = await get_status()
        status["already_running"] = True
        return status

    s = get_settings()
    project = s.ado_default_project
    team = s.ado_default_team
    if not project:
        raise RuntimeError("ADO_DEFAULT_PROJECT must be configured to refresh knowledge.")

    async def _runner() -> None:
        global _in_progress
        async with _refresh_lock:
            _in_progress = True
            try:
                summary = await asyncio.to_thread(_refresh_blocking, project, team)
                await _save_status(summary)
            except Exception as exc:  # noqa: BLE001
                log.exception("Foundry IQ refresh failed")
                await _save_status(
                    {
                        "status": "error",
                        "error": str(exc),
                        "started_at": datetime.now(timezone.utc).isoformat(),
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "doc_count": 0,
                        "project": project,
                    }
                )
            finally:
                _in_progress = False

    asyncio.create_task(_runner())

    status = await get_status() or {"status": "starting"}
    status["in_progress"] = True
    return status


async def get_status() -> Dict[str, Any]:
    """Return the current knowledge status for the UI badge."""
    s = get_settings()
    summary = await _load_status() or {}
    out: Dict[str, Any] = {
        "configured": bool(s.azure_search_endpoint and s.azure_search_key),
        "in_progress": _in_progress,
        "status": summary.get("status") or "never",
        "doc_count": int(summary.get("doc_count") or 0),
        "by_kind": summary.get("by_kind") or {},
        "completed_at": summary.get("completed_at"),
        "started_at": summary.get("started_at"),
        "project": summary.get("project") or s.ado_default_project,
        "index_name": s.azure_search_index_name,
        "error": summary.get("error"),
    }
    return out


async def search_knowledge(query: str, *, top: int = 6) -> List[Dict[str, Any]]:
    """Hybrid search over the index. Returns lightly-formatted hits.

    Each hit has: id, kind, title, snippet, url, score, updated_at.
    Empty list on any error so the assistant can fall back to live tools.
    """
    s = get_settings()
    if not (s.azure_search_endpoint and s.azure_search_key):
        return []
    if not query or not query.strip():
        return []

    client = _search_client()
    try:
        select = ["id", "kind", "title", "content", "url", "updated_at", "iteration", "state", "assigned_to"]

        # Try hybrid (vector + keyword) when embeddings are configured.
        vector_queries = None
        if s.azure_search_embedding_deployment:
            cached = _embed_cache.get(query)
            if cached is None:
                vectors = await asyncio.to_thread(_embed, [query])
                cached = vectors[0] if vectors else []
                if cached:
                    if len(_embed_cache) >= _EMBED_CACHE_MAX:
                        _embed_cache.pop(next(iter(_embed_cache)))
                    _embed_cache[query] = cached
            if cached:
                from azure.search.documents.models import VectorizedQuery

                vector_queries = [
                    VectorizedQuery(vector=cached, k_nearest_neighbors=top * 2, fields="content_vector")
                ]

        results = await client.search(
            search_text=query,
            top=top,
            select=select,
            vector_queries=vector_queries,
            query_type="semantic" if vector_queries is None else "simple",
            semantic_configuration_name=_SEMANTIC_CONFIG_NAME if vector_queries is None else None,
        )

        hits: List[Dict[str, Any]] = []
        async for row in results:
            content = (row.get("content") or "").strip()
            snippet = content if len(content) <= 800 else content[:800] + "…"
            hits.append(
                {
                    "id": row.get("id"),
                    "kind": row.get("kind"),
                    "title": row.get("title"),
                    "snippet": snippet,
                    "url": row.get("url"),
                    "score": row.get("@search.score"),
                    "updated_at": row.get("updated_at"),
                    "iteration": row.get("iteration"),
                    "state": row.get("state"),
                    "assigned_to": row.get("assigned_to"),
                }
            )
        return hits
    except Exception as exc:  # noqa: BLE001
        log.info("Foundry IQ search failed (falling back to live tools): %s", exc)
        return []
    finally:
        await client.close()


def format_hits_for_prompt(hits: List[Dict[str, Any]]) -> str:
    """Render hits as a compact context block to inject into the system prompt."""
    if not hits:
        return ""
    lines = ["The following knowledge was retrieved from the indexed Azure DevOps project:"]
    for i, h in enumerate(hits, start=1):
        title = h.get("title") or "(untitled)"
        url = h.get("url") or ""
        snippet = (h.get("snippet") or "").strip()
        meta_bits = []
        if h.get("kind"):
            meta_bits.append(str(h.get("kind")))
        if h.get("state"):
            meta_bits.append(f"state={h['state']}")
        if h.get("assigned_to"):
            meta_bits.append(f"owner={h['assigned_to']}")
        meta = " · ".join(meta_bits)
        header = f"[{i}] {title}"
        if meta:
            header += f"  ({meta})"
        if url:
            header += f"  <{url}>"
        lines.append(header)
        if snippet:
            lines.append(snippet)
        lines.append("")
    return "\n".join(lines).strip()
