"""Singleton registry that builds MCP clients from settings.

The @azure-devops/mcp server reads two env vars to set default project/team,
so tools can skip project-selection prompts:
  ado_mcp_project  - default Azure DevOps project name
  ado_mcp_team     - default team name within that project

See: https://github.com/microsoft/azure-devops-mcp#project-and-team-defaults-local
"""
from __future__ import annotations

from functools import lru_cache

from app.config import Settings, get_settings
from app.mcp.client import MCPClient, SseMCP, StdioMCP


def resolved_ado_args(s: Settings | None = None) -> list[str]:
    """Return MCP args with organization, Azure CLI auth + tenant flags injected.

    @azure-devops/mcp REQUIRES the organization as first positional argument:
      mcp-server-azuredevops <organization> -a azcli --tenant <id>
    """
    s = s or get_settings()
    args = list(s.mcp_azure_devops_args)
    
    # Extract org name from ADO_ORGANIZATION if not already in args
    org = s.ado_organization
    if org and not any(
        arg.replace("https://dev.azure.com/", "").rstrip("/") == org
        for arg in args
    ):
        if org.startswith("https://dev.azure.com/"):
            org = org.replace("https://dev.azure.com/", "").rstrip("/")
        # Org should be first positional arg after package name
        try:
            idx = args.index("@azure-devops/mcp")
            if idx + 1 < len(args) and not args[idx + 1].startswith("-"):
                # Org already there
                pass
            else:
                args.insert(idx + 1, org)
        except ValueError:
            # No @azure-devops/mcp in args, just append org
            args.append(org)
    
    # Add authentication flags
    if "-a" not in args and "--authentication" not in args:
        args += ["-a", "azcli"]
    if s.azure_tenant_id and "--tenant" not in args and "-t" not in args:
        args += ["--tenant", s.azure_tenant_id]
    
    return args


@lru_cache(maxsize=1)
def azure_devops_mcp() -> MCPClient:
    s = get_settings()
    env: dict[str, str] = {}
    # Set org from ADO_ORGANIZATION if configured
    if s.ado_organization:
        # Extract org name if it's a full URL like https://dev.azure.com/OrgName
        org = s.ado_organization
        if org.startswith("https://dev.azure.com/"):
            org = org.replace("https://dev.azure.com/", "").rstrip("/")
        env["ADO_ORG"] = org
    # Set project for MCP default
    if s.ado_default_project:
        env["ado_mcp_project"] = s.ado_default_project
    
    return MCPClient(
        StdioMCP(
            command=s.mcp_azure_devops_command,
            args=resolved_ado_args(s),
            env=env if env else None,
        )
    )


@lru_cache(maxsize=1)
def microsoft_learn_mcp() -> MCPClient:
    s = get_settings()
    return MCPClient(SseMCP(url=s.mcp_microsoft_learn_url))
