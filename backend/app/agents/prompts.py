"""Backwards-compatible re-export shim.

All agent instructions now live under ``app.instructions``. This module
keeps existing imports (``from app.agents.prompts import ...``) working.

New code should import directly from ``app.instructions``.
"""
from app.instructions import (  # noqa: F401
    ASSISTANT_SYSTEM_PROMPT,
    DEVLAB_CODE_SCAN_PROMPT,
    DEVLAB_SECURITY_PROMPT,
    DEVLAB_SYSTEM_PROMPT,
    DEVLAB_WIKIFY_PROMPT,
    EXECPULSE_SYSTEM_PROMPT,
    SPRINTFORGE_CAPACITY_PROMPT,
    SPRINTFORGE_SYSTEM_PROMPT,
)
