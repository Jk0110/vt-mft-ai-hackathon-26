"""Base persona agent using the official Microsoft Agent Framework pattern.

Each persona creates an ``Agent`` backed by the shared ``FoundryChatClient``
with ``AzureCliCredential``, mirroring the quickstart in microsoft/agent-framework.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from agent_framework import Agent

from app.core.foundry import make_agent

log = logging.getLogger(__name__)


@dataclass
class AgentContext:
    """Mutable context passed into an agent invocation."""

    persona: str
    user_id: str | None = None
    project: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class PersonaAgent:
    """Base persona built on agent_framework.Agent.

    Subclasses set ``name`` and ``system_prompt``.  The ``chat`` method
    provides a backward-compatible interface used by all services.
    """

    name: str = "base"
    system_prompt: str = "You are a helpful assistant."

    def __init__(self) -> None:
        self._agent: Agent | None = None

    def _get_agent(self, system_override: str | None = None) -> Agent:
        """Return (or lazily create) the underlying Agent instance."""
        instructions = system_override if system_override is not None else self.system_prompt
        # Always create a fresh agent when the instructions differ from default
        if system_override is not None:
            return make_agent(instructions=instructions)
        if self._agent is None:
            self._agent = make_agent(instructions=instructions)
        return self._agent

    async def chat(
        self,
        user_message: str,
        ctx: AgentContext,
        *,
        temperature: float = 0.2,  # noqa: ARG002 – kept for API compat
        response_format: dict[str, Any] | None = None,
        system_override: str | None = None,
    ) -> str:
        """Run a single turn and return the assistant's reply as a string.

        When ``response_format`` contains a JSON schema the schema is injected
        into the prompt so the model returns strictly valid JSON.
        """
        agent = self._get_agent(system_override)

        # Prepend recent conversation history as context
        if ctx.history:
            history_text = "\n".join(
                f"{t['role'].capitalize()}: {t['content']}"
                for t in ctx.history[-10:]
            )
            full_message = f"Conversation so far:\n{history_text}\n\nUser: {user_message}"
        else:
            full_message = user_message

        # Enforce JSON structure via prompt when a schema is supplied
        if response_format and response_format.get("type") == "json_schema":
            schema = response_format["json_schema"]["schema"]
            full_message = (
                f"{full_message}\n\n"
                "CRITICAL: Reply with ONLY valid JSON (no markdown fences, no prose) "
                f"that exactly matches this schema:\n{json.dumps(schema, indent=2)}"
            )

        log.debug("PersonaAgent(%s) running: %.120s", self.name, full_message)
        result = await agent.run(full_message)
        return str(result)
