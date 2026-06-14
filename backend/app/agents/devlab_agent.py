"""DevLab persona agent."""
from __future__ import annotations

import logging

from app.agents.base import AgentContext, PersonaAgent
from app.agents.tools.ado_rest import ADO_REPO_TOOLS
from app.core.foundry import make_agent
from app.instructions.devlab import DEVLAB_SYSTEM_PROMPT

log = logging.getLogger(__name__)

# Extra instructions appended when DevLab is asked to discover repos/branches.
_DISCOVERY_PROMPT = (
    "You can inspect Azure DevOps using the provided tools:\n"
    "- `list_repositories(project)` returns every Git repository in a project.\n"
    "- `list_repository_branches(project, repository)` returns every branch in a repo.\n\n"
    "When the user asks about repositories or branches, call the appropriate tool, "
    "then summarise the results clearly. If asked for branches across the whole "
    "project, first list the repositories, then list branches for each repository. "
    "Never invent repository or branch names — only report what the tools return."
)


class DevLabAgent(PersonaAgent):
    name = "DevLab"
    system_prompt = DEVLAB_SYSTEM_PROMPT

    async def discover(self, user_message: str, ctx: AgentContext) -> str:
        """Answer repository / branch discovery questions using ADO tools.

        Builds a tool-enabled agent so the LLM can call ``list_repositories``
        and ``list_repository_branches`` to enumerate the project's repos and
        branches, then returns a natural-language summary.
        """
        agent = make_agent(
            instructions=f"{self.system_prompt}\n\n{_DISCOVERY_PROMPT}",
            tools=ADO_REPO_TOOLS,
        )

        message = user_message
        if ctx.project:
            message = f"(Azure DevOps project: {ctx.project})\n{user_message}"
        if ctx.history:
            history_text = "\n".join(
                f"{t['role'].capitalize()}: {t['content']}" for t in ctx.history[-10:]
            )
            message = f"Conversation so far:\n{history_text}\n\n{message}"

        log.debug("DevLab.discover running: %.120s", message)
        result = await agent.run(message)
        return str(result)


_singleton: DevLabAgent | None = None


def get_devlab_agent() -> DevLabAgent:
    global _singleton
    if _singleton is None:
        _singleton = DevLabAgent()
    return _singleton
