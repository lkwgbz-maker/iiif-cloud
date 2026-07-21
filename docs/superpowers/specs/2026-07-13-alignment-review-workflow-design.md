# DCRIIS Alignment Review Workflow Design

## Goal

Add a small, auditable human-review workflow for the ten generated alignment assertions. The workflow remains local and single-user, requires the reviewer to enter a name, and does not introduce authentication, a database, or third-party dependencies.

## Scope

The phase supports reviewing an existing alignment as `approved` or `rejected`, retaining every review event, exposing current and historical review state through HTTP APIs, projecting the current state into RDF, and operating the workflow through a bilingual browser page.

The phase does not support user accounts, authorization, concurrent multi-user editing, deleting review history, batch approval, changing alignment evidence, or importing an external institution dataset.

## Persistence Model

Review events are stored in `data/dcriis_alignment_reviews.json` as a JSON object containing a `reviews` array. Each event contains:

- `id`: server-generated UUID URI;
- `alignmentId`: local alignment assertion identifier;
- `status`: `approved` or `rejected`;
- `reviewer`: required human-entered name;
- `created`: server-generated ISO 8601 timestamp;
- `note`: optional plain-text note.

Events are append-only through the public API. The most recent event for an alignment determines its current `reviewStatus`. An alignment with no events remains `proposed`.

Writes use a temporary file in the same directory followed by `Path.replace`, so readers see either the old complete document or the new complete document. A process-local lock serializes writes. This is sufficient for the local single-process MVP and is not presented as a distributed concurrency solution.

## Components

`dcriis_reviews.py` owns event validation, loading, atomic persistence, latest-state calculation, and review collection payloads.

`dcriis_sources.py` continues to generate immutable alignment evidence. A small overlay function applies the latest review event without modifying the source assertion.

`server.py` adds POST body parsing, review routes, and calls into the review module. Existing IIIF, resource, alignment, graph, and SPARQL routes remain unchanged.

`dcriis_view.py` adds a compact bilingual review queue at `/dcriis/review`. The page lists alignment evidence and current state, supports status filtering, and provides reviewer, note, approve, and reject controls.

`dcriis_graph.py` receives the overlaid assertions and therefore publishes the latest `dcriis:reviewStatus`. It also links the assertion to the latest review event and records reviewer, creation time, and note when present.

## HTTP Interface

`GET /dcriis/api/reviews` returns all review events.

`GET /dcriis/api/alignments/{alignment-id}/reviews` returns the history for one alignment.

`POST /dcriis/api/alignments/{alignment-id}/reviews` accepts:

```json
{
  "status": "approved",
  "reviewer": "Reviewer name",
  "note": "Optional evidence note"
}
```

Successful creation returns HTTP 201 and the stored event. Missing or malformed JSON, blank reviewer names, unsupported statuses, and oversized fields return HTTP 400. Unknown alignment identifiers return HTTP 404. Request bodies are limited to 16 KiB; reviewer names are limited to 120 characters and notes to 2000 characters.

Existing alignment responses gain `reviewStatus`, an embedded `latestReview` event or `null`, and a `reviews` URL for the complete history. The original `method`, `confidence`, and `evidence` fields remain unchanged.

## Browser Workflow

The review page follows the existing bilingual UI conventions. A reviewer selects an alignment, inspects the source row and matched fields, enters a name and optional note, then chooses approve or reject. The page submits JSON with `fetch`, reports validation errors inline, and refreshes the affected item after success.

Buttons use clear approve/reject icons with accessible labels. The layout remains an operational review queue rather than a new marketing-style page.

## Error And Data Boundaries

The server never edits `naming_check.csv`, curated Core records, or original images. Review storage is the only writable application data in this phase.

Loading a missing review file yields an empty history. Invalid existing review JSON fails explicitly rather than silently discarding audit history. API output escapes stored text through JSON serialization and HTML rendering escapes values before display.

## Verification

Tests are written first and cover validation, append-only history, latest-state overlay, atomic persistence across reloads, unknown alignments, POST response codes, RDF projection, and bilingual review-page content.

Regression verification requires all existing 30 tests to pass, plus HTTP checks for review creation and retrieval, SHACL conformance with zero violations, SPARQL visibility of the approved status, and the existing IIIF crop URL.

Tests use a temporary review file. Verification must not create a real approval in the production review file; the live file starts with an empty `reviews` array.
