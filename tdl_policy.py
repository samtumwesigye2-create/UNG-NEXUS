"""Explicit JANUS permission checks for canonical UNG-TDL ingress."""
from __future__ import annotations
from typing import Any
from tdl_contract import TdlEvent
def authorize_tdl_event(principal: dict[str, Any], event: TdlEvent) -> str:
    subject = principal.get("id")
    if not isinstance(subject, str) or not subject.strip(): raise ValueError("stable JANUS principal id is required")
    if event.ung.producer_id != subject: raise ValueError("event producer_id does not match authenticated JANUS principal")
    permissions = set(principal.get("permissions") or [])
    if "nexus.events.audience:*" not in permissions:
        missing = [a for a in event.ung.audience if f"nexus.events.audience:{a}" not in permissions]
        if missing: raise ValueError("JANUS principal is not authorized for every event audience")
    if f"nexus.events.classification:{event.ung.classification}" not in permissions and "nexus.events.classification:*" not in permissions:
        raise ValueError("JANUS principal lacks explicit event classification permission")
    if f"nexus.events.purpose:{event.ung.purpose}" not in permissions and "nexus.events.purpose:*" not in permissions:
        raise ValueError("JANUS principal lacks explicit event purpose permission")
    return subject
