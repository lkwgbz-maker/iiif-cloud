from __future__ import annotations

import json
import os
import re
import threading
from collections.abc import Iterable, Mapping
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4


VALID_STATUSES = {"approved", "rejected"}
REVIEWER_MAX_LENGTH = 120
NOTE_MAX_LENGTH = 2000
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

_WRITE_LOCK = threading.Lock()


def _app_base(handler: BaseHTTPRequestHandler) -> str:
    return f"http://{handler.headers.get('Host') or '127.0.0.1:8182'}"


def _api_base(handler: BaseHTTPRequestHandler) -> str:
    return f"{_app_base(handler)}/dcriis/api"


def _alignment_reviews_uri(handler: BaseHTTPRequestHandler, alignment_id: str) -> str:
    return f"{_api_base(handler)}/alignments/{quote(alignment_id, safe='')}/reviews"


def load_reviews(path: Path) -> list[Any]:
    path = Path(path)
    if not path.exists():
        return []

    with path.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict) or not isinstance(document.get("reviews"), list):
        raise ValueError("Review document must be an object with a reviews array")
    return document["reviews"]


def validate_review_input(body: Any) -> dict[str, str]:
    if not isinstance(body, Mapping):
        raise ValueError("Review body must be an object")

    status = body.get("status")
    if not isinstance(status, str) or status not in VALID_STATUSES:
        raise ValueError("Review status must be approved or rejected")

    reviewer = body.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Reviewer is required")
    reviewer = reviewer.strip()
    if len(reviewer) > REVIEWER_MAX_LENGTH:
        raise ValueError("Reviewer must be at most 120 characters")

    note = body.get("note", "")
    if not isinstance(note, str):
        raise ValueError("Review note must be text")
    note = note.strip()
    if len(note) > NOTE_MAX_LENGTH:
        raise ValueError("Review note must be at most 2000 characters")

    return {"status": status, "reviewer": reviewer, "note": note}


def append_review(
    path: Path,
    alignment_id: str,
    evidence_fingerprint: str,
    payload: Any,
    *,
    event_id: str | None = None,
    created: str | None = None,
) -> dict[str, str]:
    if (
        not isinstance(evidence_fingerprint, str)
        or not _SHA256_PATTERN.fullmatch(evidence_fingerprint)
    ):
        raise ValueError("Evidence fingerprint must be a lowercase SHA-256")

    path = Path(path)
    validated = validate_review_input(payload)
    event = {
        "id": event_id or f"urn:uuid:{uuid4()}",
        "alignmentId": alignment_id,
        "evidenceFingerprint": evidence_fingerprint,
        **validated,
        "created": created or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }

    with _WRITE_LOCK:
        events = load_reviews(path)
        events.append(event)
        temporary_path = path.with_name(f"{path.name}.tmp")
        with temporary_path.open("w", encoding="utf-8") as handle:
            json.dump({"reviews": events}, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.replace(path)

    return event


def reviews_for_alignment(
    events: Iterable[Mapping[str, Any]], alignment_id: str
) -> list[Mapping[str, Any]]:
    return [event for event in events if event.get("alignmentId") == alignment_id]


def apply_review_state(
    handler: BaseHTTPRequestHandler,
    assertions: Iterable[Mapping[str, Any]],
    events: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    events_by_alignment: dict[Any, list[Mapping[str, Any]]] = {}
    for event in events:
        events_by_alignment.setdefault(event.get("alignmentId"), []).append(event)

    overlaid = []
    for assertion in assertions:
        item = deepcopy(dict(assertion))
        alignment_id = item["localId"]
        fingerprint = item.get("evidenceFingerprint")
        history = events_by_alignment.get(alignment_id, [])
        current = [
            event
            for event in history
            if isinstance(fingerprint, str)
            and event.get("evidenceFingerprint") == fingerprint
        ]
        stale_count = len(history) - len(current)
        latest = current[-1] if current else None
        item["reviewStatus"] = latest["status"] if latest else "proposed"
        item["latestReview"] = deepcopy(latest) if latest else None
        item["currentReviewCount"] = len(current)
        item["staleReviewCount"] = stale_count
        item["reviews"] = _alignment_reviews_uri(handler, alignment_id)
        overlaid.append(item)
    return overlaid


def reviews_json(
    handler: BaseHTTPRequestHandler, events: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    items = list(events)
    return {
        "id": f"{_api_base(handler)}/reviews",
        "type": "DCRIISAlignmentReviewCollection",
        "total": len(items),
        "items": items,
    }


def alignment_reviews_json(
    handler: BaseHTTPRequestHandler,
    events: Iterable[Mapping[str, Any]],
    alignment_id: str,
    evidence_fingerprint: str | None = None,
) -> dict[str, Any]:
    history = reviews_for_alignment(events, alignment_id)
    items = [
        {
            **event,
            "currentEvidence": (
                isinstance(evidence_fingerprint, str)
                and event.get("evidenceFingerprint") == evidence_fingerprint
            ),
        }
        for event in history
    ]
    current_count = sum(item["currentEvidence"] for item in items)
    return {
        "id": _alignment_reviews_uri(handler, alignment_id),
        "type": "DCRIISAlignmentReviewCollection",
        "alignmentId": alignment_id,
        "evidenceFingerprint": evidence_fingerprint,
        "total": len(items),
        "currentReviewCount": current_count,
        "staleReviewCount": len(items) - current_count,
        "items": items,
    }

