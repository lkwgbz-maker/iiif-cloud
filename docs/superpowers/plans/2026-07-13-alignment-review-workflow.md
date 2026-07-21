# DCRIIS Alignment Review Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a persistent, auditable, bilingual human-review workflow for DCRIIS alignment assertions without authentication, a database, or third-party dependencies.

**Architecture:** A new `dcriis_reviews.py` module owns validation, append-only JSON event persistence, and latest-state overlays. `server.py` exposes GET/POST routes, `dcriis_view.py` renders the review queue, and `dcriis_graph.py` projects the latest review state while preserving immutable matching evidence.

**Tech Stack:** Python 3 standard library, existing `http.server`, JSON, RDFLib, pySHACL, HTML/CSS/JavaScript, `unittest`.

---

## File Map

- Create `dcriis_reviews.py`: validation, atomic JSON persistence, event lookup, public payloads, and alignment-state overlay.
- Create `data/dcriis_alignment_reviews.json`: empty production review event store.
- Modify `server.py`: review path configuration, GET/POST routes, request parsing, and reviewed alignment construction.
- Modify `dcriis_graph.py`: latest review event RDF projection.
- Modify `dcriis_view.py`: bilingual `/dcriis/review` queue.
- Modify `test_server.py`: storage, API, handler, graph, page, and regression tests.
- Modify `Dockerfile` and `docker-compose.yml`: include the new module and persist `/app/data` through the host data directory.
- Modify `README.md`: document workflow, API, storage, and local limitations.

### Task 1: Establish The Storage Contract

**Files:**
- Create: `dcriis_reviews.py`
- Test: `test_server.py`

- [ ] **Step 1: Add failing validation and persistence tests**

Add `DcriisReviewStorageTests` using `tempfile.TemporaryDirectory`. Tests must assert that a missing file loads as `[]`, invalid status and blank reviewer raise `ValueError`, and two appended reviews remain in chronological array order after loading from a new call.

```python
class DcriisReviewStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "reviews.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_missing_review_file_loads_empty_history(self):
        self.assertEqual(dcriis_reviews.load_reviews(self.path), [])

    def test_review_input_requires_supported_status_and_reviewer(self):
        with self.assertRaisesRegex(ValueError, "status"):
            dcriis_reviews.validate_review_input({"status": "pending", "reviewer": "Li"})
        with self.assertRaisesRegex(ValueError, "reviewer"):
            dcriis_reviews.validate_review_input({"status": "approved", "reviewer": " "})

    def test_append_review_persists_complete_history(self):
        first = dcriis_reviews.append_review(
            self.path,
            "cloud-pattern-naming-index--Tang_Cloud_001",
            {"status": "approved", "reviewer": "Li", "note": "Checked"},
            event_id="urn:uuid:00000000-0000-0000-0000-000000000001",
            created="2026-07-13T03:00:00Z",
        )
        second = dcriis_reviews.append_review(
            self.path,
            "cloud-pattern-naming-index--Tang_Cloud_001",
            {"status": "rejected", "reviewer": "Wang", "note": "Recheck"},
            event_id="urn:uuid:00000000-0000-0000-0000-000000000002",
            created="2026-07-13T04:00:00Z",
        )
        self.assertEqual([first, second], dcriis_reviews.load_reviews(self.path))
```

- [ ] **Step 2: Run the new test class and verify RED**

Run:

```powershell
E:\iiif-cloud\.venv\Scripts\python.exe -B -m unittest test_server.DcriisReviewStorageTests
```

Expected: import or attribute failure because `dcriis_reviews` and its storage functions do not exist.

- [ ] **Step 3: Implement the minimal event store**

Create `dcriis_reviews.py` with this storage implementation:

```python
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

VALID_STATUSES = {"approved", "rejected"}
MAX_REVIEWER_LENGTH = 120
MAX_NOTE_LENGTH = 2000
_WRITE_LOCK = threading.Lock()

def load_reviews(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict) or not isinstance(document.get("reviews"), list):
        raise ValueError("Review file must contain a reviews array")
    return document["reviews"]

def validate_review_input(payload: Mapping[str, Any]) -> dict[str, str]:
    if not isinstance(payload, Mapping):
        raise ValueError("Review body must be a JSON object")
    status = payload.get("status")
    reviewer = payload.get("reviewer")
    note = payload.get("note", "")
    if status not in VALID_STATUSES:
        raise ValueError("Review status must be approved or rejected")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Review reviewer is required")
    if not isinstance(note, str):
        raise ValueError("Review note must be text")
    reviewer = reviewer.strip()
    note = note.strip()
    if len(reviewer) > MAX_REVIEWER_LENGTH:
        raise ValueError("Review reviewer is too long")
    if len(note) > MAX_NOTE_LENGTH:
        raise ValueError("Review note is too long")
    return {"status": status, "reviewer": reviewer, "note": note}

def append_review(
    path: Path,
    alignment_id: str,
    payload: Mapping[str, Any],
    *,
    event_id: str | None = None,
    created: str | None = None,
) -> dict[str, Any]:
    values = validate_review_input(payload)
    event = {
        "id": event_id or f"urn:uuid:{uuid.uuid4()}",
        "alignmentId": alignment_id,
        "status": values["status"],
        "reviewer": values["reviewer"],
        "created": created or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "note": values["note"],
    }
    with _WRITE_LOCK:
        events = load_reviews(path)
        events.append(event)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as handle:
            json.dump({"reviews": events}, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        temp_path.replace(path)
    return event
```

Validation trims strings, accepts only `approved` and `rejected`, enforces the documented lengths, and rejects non-object payloads. `append_review` uses `uuid.uuid4()` and `datetime.now(timezone.utc)` when deterministic values are not supplied. It writes `{"reviews": events}` to `path.with_suffix(path.suffix + ".tmp")`, flushes and calls `os.fsync`, then calls `temp_path.replace(path)` while holding `_WRITE_LOCK`.

- [ ] **Step 4: Run the storage tests and verify GREEN**

Run the Task 1 command. Expected: all `DcriisReviewStorageTests` pass and no production data file is created.

### Task 2: Overlay Review State Without Mutating Evidence

**Files:**
- Modify: `dcriis_reviews.py`
- Test: `test_server.py`

- [ ] **Step 1: Add failing overlay and history tests**

Use one base assertion and two review events. Assert that the returned assertion has `reviewStatus == "rejected"`, contains the second event as `latestReview`, exposes a `/reviews` URL, and leaves the input assertion equal to a deep copy made before the call.

```python
reviewed = dcriis_reviews.apply_review_state(DummyHandler(), [assertion], [first, second])
self.assertEqual(reviewed[0]["reviewStatus"], "rejected")
self.assertEqual(reviewed[0]["latestReview"]["id"], "urn:uuid:00000000-0000-0000-0000-000000000002")
self.assertTrue(reviewed[0]["reviews"].endswith("/reviews"))
self.assertEqual(assertion, original)
```

Also test `reviews_json` and `alignment_reviews_json` totals and ordering.

- [ ] **Step 2: Run the overlay tests and verify RED**

Expected: failures for missing `apply_review_state`, `reviews_json`, and `alignment_reviews_json`.

- [ ] **Step 3: Implement latest-state and collection payloads**

Add these functions to `dcriis_reviews.py`:

```python
from urllib.parse import quote

def _api_base(handler) -> str:
    host = handler.headers.get("Host") or "127.0.0.1:8182"
    return f"http://{host}/dcriis/api"

def reviews_for_alignment(events, alignment_id: str) -> list[dict[str, Any]]:
    return [dict(event) for event in events if event["alignmentId"] == alignment_id]

def apply_review_state(handler, assertions, events) -> list[dict[str, Any]]:
    latest = {}
    for event in events:
        latest[event["alignmentId"]] = event
    reviewed = []
    for assertion in assertions:
        item = dict(assertion)
        event = latest.get(assertion["localId"])
        item["reviewStatus"] = event["status"] if event else "proposed"
        item["latestReview"] = dict(event) if event else None
        item["reviews"] = (
            f"{_api_base(handler)}/alignments/"
            f"{quote(assertion['localId'], safe='')}/reviews"
        )
        reviewed.append(item)
    return reviewed

def reviews_json(handler, events) -> dict[str, Any]:
    items = [dict(event) for event in events]
    return {
        "id": f"{_api_base(handler)}/reviews",
        "type": "DCRIISAlignmentReviewCollection",
        "total": len(items),
        "items": items,
    }

def alignment_reviews_json(handler, events, alignment_id: str) -> dict[str, Any]:
    items = reviews_for_alignment(events, alignment_id)
    return {
        "id": f"{_api_base(handler)}/alignments/{quote(alignment_id, safe='')}/reviews",
        "type": "DCRIISAlignmentReviewCollection",
        "alignment": alignment_id,
        "total": len(items),
        "items": items,
    }
```

`apply_review_state` copies every assertion, defaults to `proposed` and `latestReview = None`, and overlays only the last matching event. It never changes `method`, `confidence`, or `evidence`.

- [ ] **Step 4: Run Task 2 tests and the existing source-alignment tests**

Run:

```powershell
E:\iiif-cloud\.venv\Scripts\python.exe -B -m unittest test_server.DcriisReviewOverlayTests test_server.DcriisSourceAlignmentTests
```

Expected: both classes pass.

### Task 3: Add Review GET And POST APIs

**Files:**
- Modify: `server.py`
- Modify: `test_server.py`
- Create: `data/dcriis_alignment_reviews.json`

- [ ] **Step 1: Add failing server and handler tests**

Patch `server.REVIEW_DATA_PATH` to a temporary path during each test and restore it in cleanup. Assert:

- `server.dcriis_reviews_json` returns zero events initially;
- `server.dcriis_create_review` rejects an unknown alignment before writing;
- a valid creation returns an event and changes the corresponding alignment to `approved`;
- `Handler.read_json_body` rejects more than 16 KiB and malformed JSON;
- `Handler.do_POST` sends HTTP 201 for the exact review route.

Use a dummy request object with `headers`, `rfile`, `wfile`, `path`, `send_response`, `send_header`, and `end_headers`; do not start a network server in unit tests.

- [ ] **Step 2: Run the API tests and verify RED**

Expected: failures for missing review wrappers, body parser, and `do_POST`.

- [ ] **Step 3: Add the production empty event file**

Create exactly:

```json
{
  "reviews": []
}
```

- [ ] **Step 4: Implement server integration**

Add:

```python
REVIEW_DATA_PATH = Path(
    os.environ.get(
        "DCRIIS_REVIEW_DATA",
        Path(__file__).resolve().parent / "data" / "dcriis_alignment_reviews.json",
    )
)
MAX_JSON_BODY = 16 * 1024
```

`dcriis_alignment_assertions` must build immutable assertions first and then call `dcriis_reviews.apply_review_state`. Add wrappers for all reviews, one alignment history, and event creation. Validate the alignment ID with the immutable assertion list before appending.

Add GET routes for `/dcriis/api/reviews` and `/dcriis/api/alignments/{id}/reviews`. Add `Handler.read_json_body` and `Handler.do_POST`; only the documented review path is accepted. Successful creation calls `send_json(event, 201)`. JSON errors and validation errors return 400, unknown alignments return 404, and other POST paths return 404.

- [ ] **Step 5: Run API tests and all prior tests**

Run:

```powershell
E:\iiif-cloud\.venv\Scripts\python.exe -B -m unittest test_server.py
```

Expected: all previous 30 tests plus the new review tests pass.

### Task 4: Project Latest Review Into RDF

**Files:**
- Modify: `dcriis_graph.py`
- Modify: `test_server.py`

- [ ] **Step 1: Add a failing RDF review test**

Build a graph from an alignment overlaid with an approved review. Assert the graph contains:

```python
(assertion_uri, dcriis_graph.DCRIIS.reviewStatus, Literal("approved"))
(assertion_uri, dcriis_graph.DCRIIS.hasLatestReview, review_uri)
(review_uri, RDF.type, dcriis_graph.DCRIIS.AlignmentReview)
(review_uri, DCTERMS.creator, Literal("Li"))
```

Also assert the original `alignedWith`, method, confidence, and provenance triples remain.

- [ ] **Step 2: Run the RDF review test and verify RED**

Expected: missing latest-review triples.

- [ ] **Step 3: Implement RDF projection**

Continue publishing `dcriis:reviewStatus` for every assertion. When `latestReview` is non-null, use its stored `urn:uuid:` identifier as the review URI, type it as `dcriis:AlignmentReview`, link it with `dcriis:hasLatestReview`, and add status, `dcterms:creator`, `dcterms:created`, and optional `rdfs:comment`.

- [ ] **Step 4: Run graph, SHACL, and SPARQL tests**

Run:

```powershell
E:\iiif-cloud\.venv\Scripts\python.exe -B -m unittest test_server.DcriisGraphTests
```

Expected: graph tests pass; SHACL reports zero violations.

### Task 5: Build The Bilingual Review Queue

**Files:**
- Modify: `dcriis_view.py`
- Modify: `server.py`
- Modify: `test_server.py`

- [ ] **Step 1: Add a failing page test**

Assert `server.dcriis_review_html(DummyHandler())` contains:

```python
self.assertIn("Alignment review queue", html)
self.assertIn("对齐审核队列", html)
self.assertIn('name="reviewer"', html)
self.assertIn('data-action="approved"', html)
self.assertIn('data-action="rejected"', html)
self.assertIn("/dcriis/api/alignments/", html)
```

- [ ] **Step 2: Run the page test and verify RED**

Expected: missing `dcriis_review_html`.

- [ ] **Step 3: Implement the review view**

Add `dcriis_review_html(alignments, html_page)`. Escape all server-rendered values with `html.escape`. Render a stable list with status filters, source row, matched fields, confidence, reviewer input, note textarea, approve/reject buttons, and inline result text. JavaScript submits the documented JSON body with `fetch`, displays server errors, and updates the card status after HTTP 201.

Add `GET /dcriis/review` and a link from the existing `/dcriis` evidence toolbar. Preserve the existing English/Chinese language toggle behavior.

- [ ] **Step 4: Run view and complete unit tests**

Run the page test, then `python -B -m unittest test_server.py`. Expected: all tests pass.

### Task 6: Deployment, Documentation, And Live Verification

**Files:**
- Modify: `Dockerfile`
- Modify: `docker-compose.yml`
- Modify: `README.md`

- [ ] **Step 1: Update deployment files**

Add `dcriis_reviews.py` to the Dockerfile module copy line. Add a writable host data bind mount:

```yaml
- "./data:/app/data"
```

Keep the cloud image directory read-only. Do not claim a Docker build passed when Docker Desktop is unavailable.

- [ ] **Step 2: Document workflow and limitations**

README must list `/dcriis/review`, all review APIs, event file location, append-only behavior, no-auth local scope, and Docker data persistence.

- [ ] **Step 3: Run final local tests before synchronization**

Run the complete suite in the writable staging directory using the project virtual environment. Expected: zero failures and no writes to the live event file.

- [ ] **Step 4: Synchronize only reviewed files to `E:\iiif-cloud` and restart**

Copy the changed files without modifying source images or `naming_check.csv`. Stop only the process listening on port 8182, then start with `E:\iiif-cloud\start.ps1`.

- [ ] **Step 5: Perform live HTTP verification with a disposable review store**

Before live POST testing, point a temporary server instance on another port at a temporary `DCRIIS_REVIEW_DATA` file. Verify:

1. `GET /dcriis/review` returns bilingual HTML.
2. Valid POST returns 201.
3. Alignment GET reports `approved` and history total 1.
4. SPARQL returns the approved review state.
5. SHACL reports zero violations.
6. Existing resource collection remains 10.
7. Existing IIIF crop returns non-empty image bytes.

The production `data/dcriis_alignment_reviews.json` must remain `{"reviews": []}` after verification.

- [ ] **Step 6: Inspect final status and report limitations**

Report test count, live endpoint results, review storage status, and the unverified Docker build limitation. Do not revert or include unrelated pre-existing changes.
