"""Authorization policy for canonical UNG-TDL ingress.

All grants are explicit JANUS permission strings; role names confer no implicit access.
"""
from __future__ import annotations

from typing import Any

from tdl_contract import TdlEvent


def authorize_tdl_event(principal: dict[str, Any], event: TdlEvent) -> str:
    subject = principal.get("id")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("stable JANUS principal id is required")
    claimed = event.ung.producer_id
    if claimed != subject:
        raise ValueError("event producer_id does not match authenticated JANUS principal")

    permissions = set(principal.get("permissions") or [])
    if "nexus.events.audience:*" not in permissions:
        missing = [
            audience for audience in event.ung.audience
            if f"nexus.events.audience:{audience}" not in permissions
        ]
        if missing:
            raise ValueError("JANUS principal is not authorized for every event audience")

    classification_permission = f"nexus.events.classification:{event.ung.classification}"
    if classification_permission not in permissions and "nexus.events.classification:*" not in permissions:
        raise ValueError("JANUS principal lacks explicit event classification permission")

    purpose_permission = f"nexus.events.purpose:{event.ung.purpose}"
    if purpose_permission not in permissions and "nexus.events.purpose:*" not in permissions:
        raise ValueError("JANUS principal lacks explicit event purpose permission")
    return subject
