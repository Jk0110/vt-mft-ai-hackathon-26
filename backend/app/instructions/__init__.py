"""Agent instruction prompts.

Each persona has its own module here so prompt-engineering changes stay
isolated from agent wiring code. Import the constants directly:

    from app.instructions.assistant import ASSISTANT_SYSTEM_PROMPT
    from app.instructions.sprintforge import SPRINTFORGE_SYSTEM_PROMPT
"""
from app.instructions.assistant import ASSISTANT_SYSTEM_PROMPT
from app.instructions.devlab import (
    DEVLAB_CODE_SCAN_PROMPT,
    DEVLAB_SECURITY_PROMPT,
    DEVLAB_SYSTEM_PROMPT,
    DEVLAB_WIKIFY_PROMPT,
)
from app.instructions.execpulse import EXECPULSE_SYSTEM_PROMPT
from app.instructions.sprintforge import (
    SPRINTFORGE_CAPACITY_PROMPT,
    SPRINTFORGE_SYSTEM_PROMPT,
)

__all__ = [
    "ASSISTANT_SYSTEM_PROMPT",
    "DEVLAB_SYSTEM_PROMPT",
    "DEVLAB_SECURITY_PROMPT",
    "DEVLAB_CODE_SCAN_PROMPT",
    "DEVLAB_WIKIFY_PROMPT",
    "EXECPULSE_SYSTEM_PROMPT",
    "SPRINTFORGE_SYSTEM_PROMPT",
    "SPRINTFORGE_CAPACITY_PROMPT",
]
