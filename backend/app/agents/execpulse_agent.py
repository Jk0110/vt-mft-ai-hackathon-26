"""ExecPulse persona agent."""
from __future__ import annotations

from app.agents.base import PersonaAgent
from app.instructions.execpulse import EXECPULSE_SYSTEM_PROMPT


class ExecPulseAgent(PersonaAgent):
    name = "ExecPulse"
    system_prompt = EXECPULSE_SYSTEM_PROMPT


_singleton: ExecPulseAgent | None = None


def get_execpulse_agent() -> ExecPulseAgent:
    global _singleton
    if _singleton is None:
        _singleton = ExecPulseAgent()
    return _singleton
