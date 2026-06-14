"""GitHub REST API helpers mirroring the Azure DevOps helpers in ``ado_rest``.

Authenticated with a Personal Access Token from settings (``GITHUB_TOKEN``).
The function signatures intentionally match ``ado_rest`` so a provider
dispatcher can route to either backend transparently:

    fetch_repositories(owner)
    fetch_branches(owner, repo)
    fetch_branch_files(owner, repo, branch)
    fetch_changed_files(owner, repo, branch, base)
    fetch_file_content(owner, repo, path, branch)

For GitHub, the "project" argument carries the repository *owner* (user or org).
"""
from __future__ import annotations

import base64
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app.agents.tools.ado_rest import AdoApiError  # shared error type for routers
from app.config import get_settings

log = logging.getLogger(__name__)


def _base_url() -> str:
    return (get_settings().github_api_url or "https://api.github.com").rstrip("/")


def _enc(part: str) -> str:
    return urllib.parse.quote(part, safe="")


def _request(
    method: str,
    path: str,
    *,
    body: Any | None = None,
    retries: int = 4,
    backoff: float = 1.0,
) -> tuple[Any, dict[str, str]]:
    """Call the GitHub REST API and return ``(json, response_headers)``.

    Retries on transient connection drops and HTTP 429/secondary rate limits.
    Deterministic HTTP errors raise :class:`AdoApiError` with the GitHub message.
    """
    token = get_settings().github_token
    if not token:
        raise AdoApiError(
            401,
            "GITHUB_TOKEN is not configured. Add it to .env to use the GitHub provider.",
        )
    url = path if path.startswith("http") else f"{_base_url()}/{path.lstrip('/')}"
    payload = json.dumps(body).encode() if body is not None else None
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "EasyDevOps-DevLab",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=payload, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                data = json.loads(raw) if raw else {}
                return data, dict(resp.headers)
        except urllib.error.HTTPError as exc:  # noqa: PERF203
            if exc.code not in (429, 403):
                raise _raise_github_error(exc)
            # 403 may be a secondary rate limit; retry a couple of times.
            last_exc = exc
            log.warning("GitHub %s %s rate-limited (attempt %d/%d)", method, url, attempt, retries)
            if attempt < retries:
                time.sleep(backoff * attempt)
            else:
                raise _raise_github_error(exc)
        except (urllib.error.URLError, OSError) as exc:
            last_exc = exc
            log.warning("GitHub %s %s failed (attempt %d/%d): %s", method, url, attempt, retries, exc)
            if attempt < retries:
                time.sleep(backoff * attempt)
    raise last_exc if last_exc else RuntimeError(f"GitHub {method} failed: {url}")


def _raise_github_error(exc: urllib.error.HTTPError) -> AdoApiError:
    body = ""
    try:
        body = exc.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        pass
    message = f"HTTP {exc.code}"
    try:
        data = json.loads(body)
        if isinstance(data, dict) and data.get("message"):
            message = data["message"]
    except Exception:  # noqa: BLE001
        if body:
            message = body[:500]
    return AdoApiError(exc.code, message)


def _get(path: str) -> Any:
    data, _ = _request("GET", path)
    return data


# ---------------------------------------------------------------------------
# Repos / branches / files
# ---------------------------------------------------------------------------
def fetch_repositories(owner: str) -> list[dict[str, Any]]:
    """Return repositories for a GitHub user or organisation.

    Combines two sources so private repos are not missed:
      1. Public repos under the owner (``orgs/{owner}/repos`` or ``users/{owner}/repos``).
      2. Repos the authenticated token can access (``/user/repos``), filtered to
         this owner — this surfaces *private* repos where the caller is a
         collaborator or org member but not the owner.
    """
    by_name: dict[str, dict[str, Any]] = {}

    def _add(raw: list[Any]) -> None:
        for r in raw:
            if isinstance(r, dict) and r.get("name"):
                by_name[r["name"]] = {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "defaultBranch": r.get("default_branch"),
                    "webUrl": r.get("html_url"),
                }

    # 1. Public listing under the owner (org first, then user).
    for path in (
        f"orgs/{_enc(owner)}/repos?per_page=100&sort=full_name",
        f"users/{_enc(owner)}/repos?per_page=100&sort=full_name",
    ):
        try:
            data = _get(path)
        except AdoApiError as exc:
            if exc.status == 404:
                continue
            raise
        if isinstance(data, list):
            _add(data)
            break

    # 2. Repos accessible to the authenticated user (includes private ones),
    #    filtered to the requested owner.
    owner_lc = owner.lower()
    try:
        page = 1
        while True:
            data = _get(
                "user/repos?per_page=100&sort=full_name"
                f"&affiliation=owner,collaborator,organization_member&page={page}"
            )
            if not isinstance(data, list) or not data:
                break
            _add(
                [
                    r
                    for r in data
                    if isinstance(r, dict)
                    and (r.get("owner") or {}).get("login", "").lower() == owner_lc
                ]
            )
            if len(data) < 100:
                break
            page += 1
    except AdoApiError as exc:
        log.warning("github /user/repos lookup failed: %s", exc.message)

    return sorted(by_name.values(), key=lambda r: (r.get("name") or "").lower())


def fetch_branches(owner: str, repository: str) -> list[str]:
    """Return branch names in a repository."""
    data = _get(f"repos/{_enc(owner)}/{_enc(repository)}/branches?per_page=100")
    if isinstance(data, list):
        return [b.get("name", "") for b in data if b.get("name")]
    return []


def _default_branch(owner: str, repository: str) -> str:
    info = _get(f"repos/{_enc(owner)}/{_enc(repository)}")
    return info.get("default_branch", "main") if isinstance(info, dict) else "main"


def fetch_branch_files(owner: str, repository: str, branch: str) -> list[str]:
    """Return all file (blob) paths on a branch via the Git Trees API."""
    data = _get(
        f"repos/{_enc(owner)}/{_enc(repository)}/git/trees/{_enc(branch)}?recursive=1"
    )
    if not isinstance(data, dict):
        return []
    return [
        f"/{node.get('path')}"
        for node in data.get("tree", [])
        if node.get("type") == "blob" and node.get("path")
    ]


def fetch_changed_files(
    owner: str, repository: str, branch: str, base: str = "main"
) -> list[str]:
    """Return file paths changed on ``branch`` relative to ``base``.

    Uses the compare API. Falls back to listing every file on the branch when
    the branch equals base or the diff is empty.
    """
    if branch and base and branch != base:
        try:
            data = _get(
                f"repos/{_enc(owner)}/{_enc(repository)}/compare/"
                f"{_enc(base)}...{_enc(branch)}"
            )
            files = data.get("files", []) if isinstance(data, dict) else []
            paths = [f"/{f.get('filename')}" for f in files if f.get("filename")]
            if paths:
                return paths
        except Exception as exc:  # noqa: BLE001
            log.warning("compare %s...%s failed, full listing: %s", base, branch, exc)
    return fetch_branch_files(owner, repository, branch)


def fetch_file_content(owner: str, repository: str, path: str, branch: str) -> str:
    """Return the text content of a file on a branch via the Contents API."""
    clean = path.lstrip("/")
    data = _get(
        f"repos/{_enc(owner)}/{_enc(repository)}/contents/{clean}?ref={_enc(branch)}"
    )
    if isinstance(data, dict) and data.get("content"):
        try:
            return base64.b64decode(data["content"]).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            return ""
    return ""


# ---------------------------------------------------------------------------
# Pull request helpers.
# ---------------------------------------------------------------------------
def fetch_pull_requests(owner: str, repository: str) -> list[dict[str, Any]]:
    """Return open pull requests for a repository."""
    data = _get(
        f"repos/{_enc(owner)}/{_enc(repository)}/pulls?state=open&per_page=100"
    )
    prs: list[dict[str, Any]] = []
    for pr in data if isinstance(data, list) else []:
        prs.append(
            {
                "id": pr.get("number"),
                "title": pr.get("title") or "",
                "source_branch": (pr.get("head") or {}).get("ref") or "",
                "target_branch": (pr.get("base") or {}).get("ref") or "",
                "author": (pr.get("user") or {}).get("login") or "",
                "status": pr.get("state") or "open",
                "url": pr.get("html_url") or "",
            }
        )
    return prs


def add_pull_request_comment(
    owner: str, repository: str, pr_id: int, content: str
) -> dict[str, Any]:
    """Add a general comment to a pull request. Returns ``{url}``."""
    data, _ = _request(
        "POST",
        f"repos/{_enc(owner)}/{_enc(repository)}/issues/{pr_id}/comments",
        body={"body": content},
    )
    return {"url": data.get("html_url", "") if isinstance(data, dict) else ""}



# ---------------------------------------------------------------------------
# "Wiki" publish — committed as a Markdown file in the repo (Contents API).
# GitHub wikis are a separate git repo with no REST write endpoint, so the
# pragmatic, fully-supported equivalent is to commit a docs Markdown file.
# ---------------------------------------------------------------------------
def publish_doc(
    owner: str, repository: str, page_path: str, content: str, branch: str | None = None
) -> dict[str, Any]:
    """Create or update a Markdown doc file in the repository.

    Returns a dict with ``action`` ("created" | "updated"), ``url`` (html_url),
    and ``page_path`` (the committed file path).
    """
    target_branch = branch or _default_branch(owner, repository)
    file_path = page_path.lstrip("/")
    if not file_path.lower().endswith(".md"):
        file_path = f"{file_path}.md"
    api_path = f"repos/{_enc(owner)}/{_enc(repository)}/contents/{file_path}"

    sha: str | None = None
    try:
        existing = _get(f"{api_path}?ref={_enc(target_branch)}")
        if isinstance(existing, dict):
            sha = existing.get("sha")
    except AdoApiError as exc:
        if exc.status != 404:
            raise  # 404 simply means the file does not exist yet

    body: dict[str, Any] = {
        "message": f"docs: {'update' if sha else 'add'} {file_path} (DevLab Wikify)",
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": target_branch,
    }
    if sha:
        body["sha"] = sha

    data, _ = _request("PUT", api_path, body=body)
    content_info = data.get("content", {}) if isinstance(data, dict) else {}
    return {
        "action": "updated" if sha else "created",
        "url": content_info.get("html_url"),
        "page_path": f"/{file_path}",
    }


# ---------------------------------------------------------------------------
# Wiki publish — the *real* GitHub Wiki tab.
# GitHub wikis are a separate git repo (``{repo}.wiki.git``) with no REST write
# endpoint, so we clone/commit/push it over HTTPS using the PAT.
# ---------------------------------------------------------------------------
def _git_host() -> str:
    """Return the git web host (github.com or a GHE hostname) from the API URL."""
    netloc = urllib.parse.urlparse(_base_url()).netloc
    return "github.com" if netloc == "api.github.com" else netloc


def _wiki_page_slug(page_path: str) -> str:
    """Turn a page path/name into a GitHub wiki page slug (filename without .md)."""
    name = page_path.strip("/").split("/")[-1].strip()
    if name.lower().endswith(".md"):
        name = name[:-3]
    name = name or "Home"
    # GitHub stores wiki pages with spaces replaced by hyphens.
    return name.replace(" ", "-")


def _redact(text: str, token: str) -> str:
    return text.replace(token, "***") if token else text


def publish_wiki(
    owner: str, repository: str, page_path: str, content: str
) -> dict[str, Any]:
    """Create or update a page in the repository's GitHub **Wiki** tab.

    Clones ``{repo}.wiki.git``, writes ``<Page>.md``, commits and pushes.
    Requires git on PATH and that the wiki has been initialised (at least one
    page created once via the GitHub UI) — GitHub does not create the wiki repo
    until then.
    """
    import os
    import shutil
    import subprocess
    import tempfile

    token = get_settings().github_token
    if not token:
        raise AdoApiError(
            401,
            "GITHUB_TOKEN is not configured. Add it to .env to use the GitHub provider.",
        )

    host = _git_host()
    auth_url = f"https://x-access-token:{token}@{host}/{_enc(owner)}/{_enc(repository)}.wiki.git"
    slug = _wiki_page_slug(page_path)
    filename = f"{slug}.md"

    def _run(args: list[str], cwd: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, timeout=120
        )

    tmp = tempfile.mkdtemp(prefix="devlab-wiki-")
    try:
        clone = _run(["git", "clone", "--depth", "1", auth_url, tmp])
        if clone.returncode != 0:
            err = _redact((clone.stderr or clone.stdout).strip(), token)
            raise AdoApiError(
                404,
                "The GitHub wiki for this repository is not initialised. Open the "
                "repo's Wiki tab on GitHub and create the first page once, then "
                f"publishing will work. Git said: {err[:300]}",
            )

        target = os.path.join(tmp, filename)
        action = "updated" if os.path.exists(target) else "created"
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)

        _run(["git", "config", "user.email", "devlab@easydevops.local"], cwd=tmp)
        _run(["git", "config", "user.name", "EasyDevOps DevLab"], cwd=tmp)
        _run(["git", "add", filename], cwd=tmp)

        commit = _run(
            ["git", "commit", "-m", f"docs: {action} {slug} (DevLab Wikify)"], cwd=tmp
        )
        # An identical page yields "nothing to commit" — treat as a no-op success.
        nothing_to_commit = commit.returncode != 0 and "nothing to commit" in (
            commit.stdout + commit.stderr
        ).lower()
        if commit.returncode != 0 and not nothing_to_commit:
            err = _redact((commit.stderr or commit.stdout).strip(), token)
            raise AdoApiError(500, f"Failed to commit wiki page: {err[:300]}")

        if not nothing_to_commit:
            push = _run(["git", "push", "origin", "HEAD"], cwd=tmp)
            if push.returncode != 0:
                err = _redact((push.stderr or push.stdout).strip(), token)
                raise AdoApiError(403, f"Failed to push wiki page: {err[:300]}")

        return {
            "action": action,
            "url": f"https://{host}/{owner}/{repository}/wiki/{slug}",
            "page_path": slug,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

