"""
Azure DevOps Agent — Developer check script.

Spins up a MAF Agent backed by FoundryChatClient + AzureCliCredential and
wires in the Azure DevOps MCP server via MCPStdioTool. Drop into an
interactive REPL so you can ask questions about your Azure DevOps project
and verify the agent + MCP integration works end-to-end.

Prerequisites
-------------
1.  Run ``az login`` so AzureCliCredential can obtain a token.
2.  Ensure the Azure DevOps MCP server is reachable (npx or the binary
    configured in MCP_ADO_COMMAND / MCP_ADO_ARGS below).
3.  Set required env vars (or copy from .env at the repo root):

    FOUNDRY_PROJECT_ENDPOINT   – your Foundry project endpoint
    FOUNDRY_MODEL_DEPLOYMENT   – model deployment name (default: gpt-4.1)
    ADO_ORGANIZATION           – your Azure DevOps org URL or name
    ADO_DEFAULT_PROJECT        – default project to query

Usage
-----
    python check_agent.py
    python check_agent.py --project "MyProject"
    python check_agent.py --list-tools       # print MCP tools then exit
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Load .env from repo root before importing app settings
# ---------------------------------------------------------------------------
_repo_root = Path(__file__).resolve().parent
_env_file = _repo_root / ".env"
if _env_file.exists():
    from dotenv import load_dotenv
    load_dotenv(_env_file)

# ---------------------------------------------------------------------------
# Agent Framework imports
# ---------------------------------------------------------------------------
from agent_framework import Agent, MCPStdioTool, tool    # noqa: E402
from agent_framework.foundry import FoundryChatClient    # noqa: E402
from azure.identity import AzureCliCredential            # noqa: E402

# ---------------------------------------------------------------------------
# Resolve settings via the backend pydantic Settings model (same CSV parsing
# used by the FastAPI app, so .env values are always interpreted the same way)
# ---------------------------------------------------------------------------
import sys as _sys  # noqa: E402
_sys.path.insert(0, str(_repo_root / "backend"))
from app.config import get_settings as _get_settings     # noqa: E402

_s = _get_settings()

FOUNDRY_ENDPOINT = _s.foundry_project_endpoint or os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "")
FOUNDRY_MODEL    = _s.foundry_model_deployment
ADO_ORG          = _s.ado_organization
ADO_PROJECT      = _s.ado_default_project
AZURE_TENANT_ID  = _s.azure_tenant_id or ""

# Azure DevOps MCP server — resolved from settings (already CSV-parsed list)
MCP_ADO_COMMAND  = _s.mcp_azure_devops_command
_base_args: list[str] = list(_s.mcp_azure_devops_args)

# Always force Azure CLI auth so the server never opens a browser.
# @azure-devops/mcp supports: interactive | azcli | env | envvar | pat
if "-a" not in _base_args and "--authentication" not in _base_args:
    _base_args += ["-a", "azcli"]

# Inject tenant so azcli auth targets the right tenant.
if AZURE_TENANT_ID and "--tenant" not in _base_args and "-t" not in _base_args:
    _base_args += ["--tenant", AZURE_TENANT_ID]

MCP_ADO_ARGS: list[str] = _base_args

SYSTEM_PROMPT = """\
You are an Azure DevOps expert assistant.

You have access to the Azure DevOps MCP server which lets you query:
  - Work items, sprints, iterations, teams
  - Repositories, branches, pull requests, diffs
  - Build pipelines and release pipelines
  - Project members and team capacity

Your default organisation is: {ado_org}
Your default project is:      {ado_project}

When the user asks about Azure DevOps, use the available MCP tools to fetch
real data and give accurate, specific answers. Always state where the data
came from (tool name + key parameters). If a tool call fails, explain why
and suggest how to fix it.
""".format(
    ado_org=ADO_ORG or "(not set — set ADO_ORGANIZATION in .env)",
    ado_project=ADO_PROJECT or "(not set — set ADO_DEFAULT_PROJECT in .env)",
)

# ---------------------------------------------------------------------------
# Azure DevOps REST API tools
# These call the ADO REST API directly with AzureCliCredential, which is
# more reliable than MCP for identity/membership queries.
# ADO REST API scope: 499b84ac-1321-427f-aa17-267ca6975798 = Azure DevOps
# ---------------------------------------------------------------------------
_ADO_SCOPE = "499b84ac-1321-427f-aa17-267ca6975798/.default"


def _ado_base_url() -> str:
    """Normalise ADO_ORG to a full https://dev.azure.com/OrgName URL."""
    org = ADO_ORG or ""
    if org.startswith("http"):
        return org.rstrip("/")
    return f"https://dev.azure.com/{org}"


def _ado_get(path: str) -> Any:
    """Make an authenticated GET request to the ADO REST API.

    The ``path`` argument must already have path segments URL-encoded.
    Use ``_ado_encode`` to safely encode individual path components.
    """
    token = AzureCliCredential().get_token(_ADO_SCOPE)
    url = f"{_ado_base_url()}/{path.lstrip('/')}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token.token}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def _enc(s: str) -> str:
    """URL-encode a single path segment (encodes spaces and special chars)."""
    return urllib.parse.quote(s, safe="")


@tool
def list_ado_teams(project: str) -> str:
    """List all teams in an Azure DevOps project.

    Args:
        project: The Azure DevOps project name.

    Returns:
        JSON array of team objects with id, name, description.
    """
    try:
        data = _ado_get(f"_apis/projects/{_enc(project)}/teams?api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def get_ado_team_members(project: str, team: str) -> str:
    """Get all members of a specific team in an Azure DevOps project.

    Args:
        project: The Azure DevOps project name.
        team:    The team name or team GUID.

    Returns:
        JSON array of identity objects with id, displayName, uniqueName (email).
    """
    try:
        data = _ado_get(f"_apis/projects/{_enc(project)}/teams/{_enc(team)}/members?api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def get_ado_project_info(project: str) -> str:
    """Get metadata about an Azure DevOps project (id, name, state, etc.).

    Args:
        project: The Azure DevOps project name or GUID.

    Returns:
        JSON object with project details.
    """
    try:
        data = _ado_get(f"_apis/projects/{_enc(project)}?api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


BANNER = """\
╔══════════════════════════════════════════════════════════════╗
║          Azure DevOps Agent — Developer Check                ║
║  Type a question, or:                                        ║
║    /tools     — list all available MCP tools                 ║
║    /project X — switch active project to X                   ║
║    /clear     — clear conversation history                   ║
║    /exit      — quit                                         ║
╚══════════════════════════════════════════════════════════════╝
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _check_config() -> list[str]:
    """Return a list of config warnings (not fatal)."""
    warnings: list[str] = []
    if not FOUNDRY_ENDPOINT:
        warnings.append("FOUNDRY_PROJECT_ENDPOINT is not set — agent will fail on first run")
    if not ADO_ORG:
        warnings.append("ADO_ORGANIZATION is not set — MCP tools may not know which org to query")
    if not ADO_PROJECT:
        warnings.append("ADO_DEFAULT_PROJECT is not set — you may need to specify the project in each question")
    return warnings


def _fmt_tool(t: dict) -> str:
    name = t.get("name", "?")
    desc = (t.get("description") or "").split("\n")[0][:80]
    return f"  • {name:<45} {desc}"


# ---------------------------------------------------------------------------
# Async core
# ---------------------------------------------------------------------------

async def list_mcp_tools() -> None:
    """Print all tools exposed by the Azure DevOps MCP server and exit."""
    from app.mcp.registry import azure_devops_mcp  # lazy import from backend
    print("Fetching tools from Azure DevOps MCP server …\n")
    try:
        sys.path.insert(0, str(_repo_root / "backend"))
        tools = await azure_devops_mcp().list_tools()
        print(f"Found {len(tools)} tools:\n")
        for t in sorted(tools, key=lambda x: x.get("name", "")):
            print(_fmt_tool(t))
    except Exception as exc:
        print(f"[ERROR] Could not fetch tools: {exc}")
        print("Make sure the MCP server command is correct:")
        print(f"  Command : {MCP_ADO_COMMAND}")
        print(f"  Args    : {MCP_ADO_ARGS}")


async def run_repl(project: str) -> None:
    """Interactive REPL: create the agent once, loop over user input."""
    if not FOUNDRY_ENDPOINT:
        print("[ERROR] FOUNDRY_PROJECT_ENDPOINT is not configured.")
        print("  Set it in .env or export FOUNDRY_PROJECT_ENDPOINT=<your-endpoint>")
        sys.exit(1)

    active_project = project or ADO_PROJECT

    print(BANNER)

    for w in _check_config():
        print(f"  ⚠  {w}")
    if _check_config():
        print()

    print(f"  Foundry endpoint : {FOUNDRY_ENDPOINT}")
    print(f"  Model            : {FOUNDRY_MODEL}")
    print(f"  ADO org          : {ADO_ORG or '(not set)'}")
    print(f"  Active project   : {active_project or '(not set)'}")
    print(f"  MCP command      : {MCP_ADO_COMMAND} {' '.join(MCP_ADO_ARGS)}")
    print(f"  Auth             : azcli (az login)")
    print()
    print("Starting agent …")

    client = FoundryChatClient(
        credential=AzureCliCredential(),
        project_endpoint=FOUNDRY_ENDPOINT,
        model=FOUNDRY_MODEL,
    )

    history: list[str] = []   # for /clear

    async with MCPStdioTool(
        name="azure_devops",
        description="Azure DevOps MCP server — work items, repos, pipelines, sprints",
        command=MCP_ADO_COMMAND,
        args=MCP_ADO_ARGS,
    ) as ado_tool:
        agent = Agent(
            client=client,
            name="ADOCheckAgent",
            instructions=SYSTEM_PROMPT,
        )

        # Combine MCP tool with direct REST API tools
        all_tools = [ado_tool, list_ado_teams, get_ado_team_members, get_ado_project_info]

        print("✓  Agent ready. Ask your Azure DevOps questions!\n")

        while True:
            try:
                user_input = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye!")
                break

            if not user_input:
                continue

            # --- Built-in commands ---
            if user_input.lower() in ("/exit", "/quit", "exit", "quit"):
                print("Goodbye!")
                break

            if user_input.lower() == "/tools":
                print("\nListing tools exposed by the Azure DevOps MCP server …")
                try:
                    raw_tools = await ado_tool.list_tools() if hasattr(ado_tool, "list_tools") else []
                    if raw_tools:
                        print(f"\n{len(raw_tools)} tools available:\n")
                        for t in sorted(raw_tools, key=lambda x: x.get("name", "")):
                            print(_fmt_tool(t))
                    else:
                        print("(list_tools not available on this tool type — try asking the agent to describe its tools)")
                except Exception as exc:
                    print(f"[ERROR] {exc}")
                print()
                continue

            if user_input.lower().startswith("/project "):
                active_project = user_input[9:].strip()
                print(f"  Switched active project to: {active_project}\n")
                continue

            if user_input.lower() == "/clear":
                history.clear()
                print("  Conversation history cleared.\n")
                continue

            # --- Agent call ---
            # Inject project context into the question if a project is set
            full_question = user_input
            if active_project and "project" not in user_input.lower():
                full_question = f"[Project: {active_project}] {user_input}"

            print("Agent: ", end="", flush=True)
            try:
                async for chunk in agent.run(full_question, tools=all_tools, stream=True):
                    if chunk.text:
                        print(chunk.text, end="", flush=True)
                print("\n")
            except Exception as exc:
                print(f"\n[ERROR] Agent call failed: {exc}\n")
                print("Possible causes:")
                print("  • Run `az login` to refresh your Azure CLI token")
                print("  • Verify FOUNDRY_PROJECT_ENDPOINT is correct")
                print("  • Ensure the Azure DevOps MCP server is reachable")
                print()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Azure DevOps Agent — developer check tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--project", "-p",
        default="",
        help="Azure DevOps project to use (overrides ADO_DEFAULT_PROJECT)",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="List available MCP tools from the Azure DevOps server and exit",
    )
    args = parser.parse_args()

    if args.list_tools:
        asyncio.run(list_mcp_tools())
        return

    asyncio.run(run_repl(args.project))


if __name__ == "__main__":
    main()
