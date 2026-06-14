"""Typed settings loaded from environment / .env."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Support both common locations:
# 1) backend/.env (used by this repo's main README)
# 2) repo-root .env (legacy/local preference)
_BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"
_REPO_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_ENV), str(_REPO_ROOT_ENV)),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ----- server -----
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_env: str = "local"
    app_log_level: str = "INFO"
    cors_allow_origins: List[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # ----- Azure auth -----
    azure_tenant_id: str | None = None
    azure_client_id: str | None = None

    # ----- Foundry -----
    foundry_project_endpoint: str = ""
    foundry_model_deployment: str = "gpt-4.1"
    foundry_api_version: str = "2025-04-14"

    # ----- Cosmos -----
    cosmos_endpoint: str = ""
    cosmos_key: str = ""
    cosmos_database: str = "devops-db"
    cosmos_container: str = "EasyDevOps"

    # ----- Azure DevOps -----
    ado_organization: str = ""
    ado_default_project: str = ""
    ado_default_team: str = ""
    # Work items not touched in this many days are flagged as "aging/stuck".
    sprint_aging_days: int = 3
    # Well-known public Azure DevOps resource ID in Microsoft Entra ID
    # (same for every tenant/org worldwide). Overridable via .env if ever needed.
    ado_scope: str = "499b84ac-1321-427f-aa17-267ca6975798/.default"

    # ----- GitHub -----
    github_token: str = ""
    github_api_url: str = "https://api.github.com"
    github_default_owner: str = ""

    # ----- MCP servers -----
    mcp_azure_devops_command: str = "npx"
    mcp_azure_devops_args: List[str] = Field(default_factory=list)
    mcp_microsoft_learn_url: str = ""

    # ----- Azure AI Search (Foundry IQ knowledge index) -----
    azure_search_endpoint: str = ""
    azure_search_key: str = ""
    azure_search_index_name: str = "devops-knowledge"
    # Embeddings deployment on the Foundry/AOAI resource. Reuses Foundry
    # endpoint+credential when set; leave empty to use keyword-only search.
    azure_search_embedding_deployment: str = "text-embedding-3-small"
    azure_search_embedding_dimensions: int = 1536

    @field_validator("cors_allow_origins", "mcp_azure_devops_args", mode="before")
    @classmethod
    def _split_csv(cls, v):
        if isinstance(v, str):
            raw = v.strip()
            # Accept JSON list syntax in .env, e.g. ["-y","@azure-devops/mcp"]
            if raw.startswith("[") and raw.endswith("]"):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except Exception:  # noqa: BLE001
                    pass
            return [item.strip() for item in raw.split(",") if item.strip()]
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
