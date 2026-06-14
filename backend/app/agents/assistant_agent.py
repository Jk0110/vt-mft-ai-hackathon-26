"""Project Assistant agent.

Combines the FoundryChatClient + Azure DevOps MCP + direct ADO REST tools
into a single conversational agent the project manager can chat with.

Unlike the other PersonaAgent subclasses (which use the lightweight
``chat()`` API), the Project Assistant uses tools and a per-session
``AgentSession`` so multi-turn conversations and tool calls just work.

The assistant has **full read+write access** to Azure DevOps: it can
create / update / assign work items, edit capacity, comment on PRs, etc.
The system prompt enforces a confirm-before-destructive workflow.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any

from agent_framework import Agent, MCPStdioTool

from app.config import get_settings
from app.core.foundry import get_foundry_client
from app.instructions.assistant import ASSISTANT_SYSTEM_PROMPT
from app.mcp.registry import resolved_ado_args
from app.agents.tools.ado_rest import ADO_REST_TOOLS
from app.agents.tools.sprint_tools import SPRINT_TOOLS
from app.agents.tools.work_item_tools import create_ado_work_item
from app.agents.knowledge_provider import get_knowledge_provider

log = logging.getLogger(__name__)


def _build_system_prompt() -> str:
    s = get_settings()
    project = s.ado_default_project or ""
    allowed_types = "(unknown)"
    if project:
        try:
            from app.mcp.azure_devops import list_work_item_types

            types = list_work_item_types(project)
            if types:
                allowed_types = ", ".join(types)
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not load work item types for prompt: %s", exc)
    return ASSISTANT_SYSTEM_PROMPT.format(
        ado_org=s.ado_organization or "(not configured)",
        ado_project=s.ado_default_project or "(not configured)",
        ado_team=s.ado_default_team or "(not configured)",
        today=date.today().isoformat(),
        allowed_work_item_types=allowed_types,
    )


class ProjectAssistantRuntime:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._agent = self._build_agent()
        self._sessions: dict[str, Any] = {}

    def _mcp_tool(self) -> MCPStdioTool:
        s = self._settings
        args = resolved_ado_args(s)
        return MCPStdioTool(
            name="azure_devops",
            description="Azure DevOps - full read/write access to projects, teams, work items, repos, pipelines, wikis",
            command=s.mcp_azure_devops_command,
            args=args,
        )

    def _build_agent(self) -> Agent:
        kwargs: dict[str, Any] = {
            "client": get_foundry_client(),
            "name": "ProjectAssistant",
            "instructions": _build_system_prompt(),
        }
        provider = get_knowledge_provider()
        if provider is not None:
            kwargs["context_providers"] = [provider]
        return Agent(**kwargs)

    def get_or_create_session(self, conversation_id: str):
        if conversation_id not in self._sessions:
            self._sessions[conversation_id] = self._agent.create_session()
        return self._sessions[conversation_id]

    async def run(self, conversation_id: str, user_message: str) -> str:
        session = self.get_or_create_session(conversation_id)

        # Foundry IQ context provider (Azure AI Search) is wired via the
        # framework's ContextProvider hooks — it injects grounded context
        # before the agent reasons. MCP + REST tools handle live actions.
        async with self._mcp_tool() as mcp:
            response = await self._agent.run(
                user_message,
                session=session,
                tools=[mcp, *ADO_REST_TOOLS, *SPRINT_TOOLS, create_ado_work_item],
            )
            return str(response)

    async def stream(self, conversation_id: str, user_message: str):
        session = self.get_or_create_session(conversation_id)

        async with self._mcp_tool() as mcp:
            async for chunk in self._agent.run(
                user_message,
                session=session,
                tools=[mcp, *ADO_REST_TOOLS, *SPRINT_TOOLS, create_ado_work_item],
                stream=True,
            ):
                text = getattr(chunk, "text", None)
                if text:
                    yield text

    def reset(self, conversation_id: str) -> None:
        self._sessions.pop(conversation_id, None)


_runtime = ProjectAssistantRuntime()


def get_project_assistant_runtime() -> ProjectAssistantRuntime:
    return _runtime


