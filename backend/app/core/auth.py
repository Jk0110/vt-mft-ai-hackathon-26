"""Azure credential factory.

Uses ``AzureCliCredential`` per the official microsoft/agent-framework pattern.
Run ``az login`` before starting the application. When AZURE_TENANT_ID is set
in settings we pass it explicitly to avoid picking the wrong tenant on
multi-tenant accounts.
"""
from __future__ import annotations

from functools import lru_cache

from azure.identity import AzureCliCredential

from app.config import get_settings


@lru_cache(maxsize=1)
def get_credential() -> AzureCliCredential:
    """Return AzureCliCredential. Run ``az login`` to authenticate."""
    tenant_id = get_settings().azure_tenant_id
    if tenant_id:
        return AzureCliCredential(tenant_id=tenant_id)
    return AzureCliCredential()
