"""Role-based access control via the ``X-User-Role`` header.

The frontend persists the selected persona and sends it as ``X-User-Role`` on
every request. These dependencies re-check it on the server (defense in depth)
so a hand-crafted request can't reach an action the role isn't allowed to run.

Roles:
    developer  — DevLab code tools (review, scan, docs, PR review)
    manager    — everything (sprint planning + publish, DevLab, executive views)
    executive  — read-only executive dashboards & chat
"""
from __future__ import annotations

import logging
from typing import Callable, Optional

from fastapi import Header, HTTPException

log = logging.getLogger(__name__)

VALID_ROLES = {"developer", "manager", "executive"}


def require_role(*allowed: str) -> Callable[[Optional[str]], str]:
    """Build a FastAPI dependency that allows only the given roles.

    Usage::

        @router.post("/publish", dependencies=[Depends(require_role("manager"))])
    """
    allowed_set = {r.lower() for r in allowed}

    async def _dependency(
        x_user_role: Optional[str] = Header(default=None, alias="X-User-Role"),
    ) -> str:
        role = (x_user_role or "").strip().lower()

        if not role:
            log.warning(
                "Access denied: missing X-User-Role header (allowed=%s)",
                sorted(allowed_set),
            )
            raise HTTPException(
                status_code=401,
                detail="Missing X-User-Role header. Select a role to continue.",
            )

        if role not in VALID_ROLES:
            log.warning("Access denied: unknown role %r (allowed=%s)", role, sorted(allowed_set))
            raise HTTPException(status_code=403, detail=f"Unknown role '{role}'.")

        if role not in allowed_set:
            log.warning(
                "Access denied: role %r not permitted (allowed=%s)",
                role,
                sorted(allowed_set),
            )
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Role '{role}' is not permitted to perform this action. "
                    f"Allowed roles: {', '.join(sorted(allowed_set))}."
                ),
            )

        log.info("Access granted: role %r (allowed=%s)", role, sorted(allowed_set))
        return role

    return _dependency
