"""
Quick diagnostic script to test SprintForge publish flow.

Run this to verify MCP server, authentication, and basic work item creation.

Usage:
    python test_sprintforge_publish.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Load .env from backend/
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from app.config import get_settings
from app.mcp import azure_devops as ado

s = get_settings()

async def main():
    print("=" * 70)
    print("SprintForge Publish Diagnostics")
    print("=" * 70)
    print()

    print("Configuration:")
    print(f"  ADO Organization    : {s.ado_organization or '(not set)'}")
    print(f"  ADO Default Project : {s.ado_default_project or '(not set)'}")
    print(f"  Foundry Endpoint    : {s.foundry_project_endpoint or '(not set)'}")
    print(f"  MCP Command         : {s.mcp_azure_devops_command}")
    print(f"  MCP Args            : {s.mcp_azure_devops_args}")
    print()

    if not s.ado_organization or not s.ado_default_project:
        print("❌ ERROR: ADO_ORGANIZATION and ADO_DEFAULT_PROJECT must be configured in .env")
        return

    project = s.ado_default_project
    print(f"Testing with project: {project}")
    print()

    # Test 1: List projects
    print("Test 1: Listing projects...")
    try:
        projects = await ado.list_projects()
        print(f"  ✓ Found {len(projects.get('value', [])) if isinstance(projects, dict) else len(projects) if isinstance(projects, list) else 0} projects")
    except Exception as e:
        print(f"  ✗ FAILED: {type(e).__name__}: {e}")
        import traceback
        print("  Traceback:")
        traceback.print_exc()
        print()
        print("  Troubleshoot:")
        print(f"    1. Make sure you've run: az login")
        print(f"    2. Check tenant: az account show")
        print(f"    3. Verify org access: npx -y @azure-devops/mcp (should start without errors)")
        return

    # Test 2: List repos
    print()
    print(f"Test 2: Listing repos in {project}...")
    try:
        repos = await ado.list_repos(project)
        repo_names = []
        if isinstance(repos, dict):
            repo_names = [r.get("name") for r in repos.get("value", []) if isinstance(r, dict)]
        elif isinstance(repos, list):
            repo_names = [r.get("name") for r in repos if isinstance(r, dict)]
        print(f"  ✓ Found {len(repo_names)} repositories")
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        print(f"  Check that project '{project}' exists and is accessible.")
        return

    # Test 3: Create a test work item
    print()
    print("Test 3: Creating a test work item...")
    try:
        result = await ado.create_work_item(
            project=project,
            work_item_type="Task",
            title="[TEST] SprintForge Publish Diagnostic",
            description="Auto-generated test from diagnostic script. Safe to delete.",
        )
        if isinstance(result, dict) and result.get("id"):
            wid = result.get("id")
            url = (result.get("_links", {}) or {}).get("html", {}).get("href", "N/A")
            print(f"  ✓ Created work item #{wid}")
            print(f"  URL: {url}")
        else:
            print(f"  ✗ MCP returned unexpected response: {result}")
            print("  This may indicate a process template issue or invalid work item type.")
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        print(f"  Possible issues:")
        print(f"    - Work item type 'Task' not supported in this project's process")
        print(f"    - Missing permissions to create work items")
        print(f"    - MCP server authentication failed")
        return

    print()
    print("=" * 70)
    print("✓ All tests passed! SprintForge publish should work.")
    print("=" * 70)

if __name__ == "__main__":
    asyncio.run(main())
