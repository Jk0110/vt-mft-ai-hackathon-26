"""SprintForge persona agent."""
from __future__ import annotations

from app.agents.base import PersonaAgent
from app.instructions.sprintforge import SPRINTFORGE_SYSTEM_PROMPT


class SprintForgeAgent(PersonaAgent):
    name = "SprintForge"
    system_prompt = SPRINTFORGE_SYSTEM_PROMPT


_singleton: SprintForgeAgent | None = None


def get_sprintforge_agent() -> SprintForgeAgent:
    global _singleton
    if _singleton is None:
        _singleton = SprintForgeAgent()
    return _singleton
