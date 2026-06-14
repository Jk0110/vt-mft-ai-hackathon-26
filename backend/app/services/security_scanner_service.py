"""DevLab — security scanner (GitHub Advanced Security-style).

Two scanners, combined into one response:

1. **Secret scanning** — a fast deterministic regex pass over the diff, then an
   LLM verification step that drops false positives and refines remediation.
2. **Code scanning (SAST)** — an LLM static-analysis pass (CodeQL-equivalent)
   that flags exploitable vulnerabilities (injection, unsafe eval, weak crypto,
   path traversal, SSRF, XSS, ...) with CWE identifiers.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Iterable

from fastapi.concurrency import run_in_threadpool

from app.agents.base import AgentContext
from app.agents.devlab_agent import get_devlab_agent
from app.agents.prompts import DEVLAB_CODE_SCAN_PROMPT, DEVLAB_SECURITY_PROMPT
from app.agents.tools import repo_provider
from app.models.developer import (
    SecurityFinding,
    SecurityScanRequest,
    SecurityScanResponse,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Pattern:
    name: str
    regex: re.Pattern[str]
    severity: str


_PATTERNS: tuple[_Pattern, ...] = (
    _Pattern("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}"), "critical"),
    _Pattern(
        "azure_storage_key",
        re.compile(r"AccountKey=[A-Za-z0-9+/=]{50,}"),
        "critical",
    ),
    _Pattern(
        "connection_string",
        re.compile(r"(?i)(server|host|data source)=[^;\s]+;.*?(password|pwd)=[^;\s]+"),
        "high",
    ),
    _Pattern(
        "generic_secret",
        re.compile(
            r"(?i)(api[_-]?key|secret|token|password|passwd|pwd)\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
        ),
        "high",
    ),
    _Pattern(
        "private_key",
        re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
        "critical",
    ),
    _Pattern(
        "jwt",
        re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
        "high",
    ),
    _Pattern("github_pat", re.compile(r"ghp_[A-Za-z0-9]{36}"), "critical"),
    _Pattern("github_fine_grained_pat", re.compile(r"github_pat_[A-Za-z0-9_]{60,}"), "critical"),
    _Pattern("google_api_key", re.compile(r"AIza[0-9A-Za-z\-_]{35}"), "high"),
    _Pattern("slack_token", re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}"), "high"),
    _Pattern("stripe_key", re.compile(r"sk_(live|test)_[0-9A-Za-z]{24,}"), "critical"),
    _Pattern("openai_key", re.compile(r"sk-[A-Za-z0-9]{20,}T3BlbkFJ[A-Za-z0-9]{20,}"), "critical"),
    _Pattern("npm_token", re.compile(r"npm_[A-Za-z0-9]{36}"), "high"),
)

# File types worth running the SAST code-scan over.
_CODE_EXTENSIONS = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".cs", ".java", ".go", ".rb",
    ".php", ".cpp", ".c", ".rs", ".kt", ".swift", ".scala", ".sql", ".sh", ".ps1",
)

_MAX_FILES = 50
_MAX_FILE_CHARS = 100_000


def _mask(value: str) -> str:
    if len(value) <= 4:
        return "****"
    return value[:4] + "*" * max(4, len(value) - 4)


def _scan_text(path: str, text: str) -> Iterable[SecurityFinding]:
    for pattern in _PATTERNS:
        for match in pattern.regex.finditer(text):
            line_no = text.count("\n", 0, match.start()) + 1
            yield SecurityFinding(
                file=path,
                line=line_no,
                category=pattern.name,
                severity=pattern.severity,  # type: ignore[arg-type]
                masked_value=_mask(match.group(0)),
                scan_type="secret",
                remediation=(
                    "Move this value to Azure Key Vault and reference it via "
                    "managed identity or an environment variable injected at deploy time."
                ),
            )


_CODE_SCAN_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "code_scan",
        "schema": {
            "type": "object",
            "properties": {
                "findings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["file", "line", "category", "severity", "description", "remediation"],
                        "properties": {
                            "file": {"type": "string"},
                            "line": {"type": "integer"},
                            "category": {"type": "string"},
                            "severity": {"enum": ["low", "medium", "high", "critical"]},
                            "cwe": {"type": ["string", "null"]},
                            "description": {"type": "string"},
                            "remediation": {"type": "string"},
                            "snippet": {"type": ["string", "null"]},
                        },
                    },
                }
            },
            "required": ["findings"],
        },
    },
}


async def _gather_files(req: SecurityScanRequest) -> dict[str, str]:
    """Return {path: content} for changed files on the branch."""
    paths = await run_in_threadpool(
        repo_provider.list_changed_files,
        req.provider,
        req.project,
        req.repository,
        req.branch,
        req.base_branch,
    )
    paths = paths[:_MAX_FILES]
    contents: dict[str, str] = {}
    for path in paths:
        try:
            content = await run_in_threadpool(
                repo_provider.get_file_content,
                req.provider,
                req.project,
                req.repository,
                path,
                req.branch,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("could not fetch %s: %s", path, exc)
            continue
        if content:
            contents[path] = content[:_MAX_FILE_CHARS]
    return contents


async def _secret_scan(
    req: SecurityScanRequest, file_contents: dict[str, str]
) -> list[SecurityFinding]:
    """Regex pass + LLM verification for hard-coded secrets."""
    raw_findings: list[SecurityFinding] = []
    for path, text in file_contents.items():
        raw_findings.extend(_scan_text(path, text))
    if not raw_findings:
        return []

    agent = get_devlab_agent()
    schema = {
        "type": "json_schema",
        "json_schema": {
            "name": "verified_findings",
            "schema": {
                "type": "object",
                "properties": {
                    "findings": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["file", "line", "category", "severity", "masked_value", "remediation"],
                            "properties": {
                                "file": {"type": "string"},
                                "line": {"type": "integer"},
                                "category": {"type": "string"},
                                "severity": {"enum": ["low", "medium", "high", "critical"]},
                                "masked_value": {"type": "string"},
                                "remediation": {"type": "string"},
                            },
                        },
                    }
                },
                "required": ["findings"],
            },
        },
    }
    payload = {
        "raw_findings": [f.model_dump() for f in raw_findings],
        "file_excerpts": file_contents,
    }
    ctx = AgentContext(persona="DevLab", project=req.project)
    raw = await agent.chat(
        "Verify and dedupe the following secret-scan findings. "
        "Drop any that are obvious false positives (sample/test data, env-var names, "
        "placeholder strings). Return strict JSON only.\n\n" + json.dumps(payload)[:80000],
        ctx,
        response_format=schema,
        temperature=0.0,
        system_override=DEVLAB_SECURITY_PROMPT,
    )
    try:
        data = json.loads(raw) if raw else {"findings": []}
        return [
            SecurityFinding(scan_type="secret", **f) for f in data.get("findings", [])
        ]
    except Exception:  # noqa: BLE001 - fall back to raw regex findings
        return raw_findings


async def _code_scan(
    req: SecurityScanRequest, file_contents: dict[str, str]
) -> list[SecurityFinding]:
    """LLM static-analysis (SAST) pass for exploitable code vulnerabilities."""
    code_files = {
        p: c for p, c in file_contents.items() if p.lower().endswith(_CODE_EXTENSIONS)
    }
    if not code_files:
        return []

    agent = get_devlab_agent()
    ctx = AgentContext(persona="DevLab", project=req.project)
    payload = [{"path": p, "content": c} for p, c in code_files.items()]
    raw = await agent.chat(
        "Perform static application security testing (SAST) on the following "
        "files. Identify exploitable vulnerabilities with CWE identifiers. "
        "Return strict JSON only.\n\nFILES = " + json.dumps(payload)[:80000],
        ctx,
        response_format=_CODE_SCAN_SCHEMA,
        temperature=0.0,
        system_override=DEVLAB_CODE_SCAN_PROMPT,
    )
    findings: list[SecurityFinding] = []
    try:
        data = json.loads(raw) if raw else {"findings": []}
    except Exception:  # noqa: BLE001
        return []
    for item in data.get("findings", []):
        try:
            snippet = item.get("snippet") or item.get("description", "")
            findings.append(
                SecurityFinding(
                    file=item["file"],
                    line=int(item.get("line") or 0),
                    category=item["category"],
                    severity=item["severity"],
                    masked_value=str(snippet)[:80],
                    remediation=item["remediation"],
                    scan_type="code",
                    cwe=item.get("cwe"),
                    description=item.get("description"),
                )
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("skipping malformed code-scan finding: %s", exc)
    return findings


_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


async def scan_branch(req: SecurityScanRequest) -> SecurityScanResponse:
    file_contents = await _gather_files(req)
    if not file_contents:
        return SecurityScanResponse(branch=req.branch, findings=[])

    secret_findings = await _secret_scan(req, file_contents)
    code_findings = await _code_scan(req, file_contents)

    findings = secret_findings + code_findings
    findings.sort(
        key=lambda f: (_SEVERITY_ORDER.get(str(f.severity), 9), f.file, f.line)
    )
    return SecurityScanResponse(branch=req.branch, findings=findings)
