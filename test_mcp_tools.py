"""List MCP tools directly."""
import asyncio
import sys
from pathlib import Path

_repo_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_repo_root / "backend"))

from app.mcp.registry import azure_devops_mcp


async def main():
    print("Listing Azure DevOps MCP tools …\n")
    try:
        mcp_client = azure_devops_mcp()
        tools = await mcp_client.list_tools()
        print(f"Found {len(tools)} tools:\n")
        for tool in sorted(tools, key=lambda t: t["name"]):
            print(f"  {tool['name']:<50} {tool.get('description', '')[:80]}")
    except Exception as exc:
        print(f"ERROR: {exc}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
