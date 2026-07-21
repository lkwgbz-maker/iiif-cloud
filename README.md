# Cloud Pattern IIIF and DCRIIS Core MVP

This local reference implementation is deployed at `E:\iiif-cloud`. It reads cloud-pattern images from:

```text
E:\China_Culture_DB\01_Patterns\Cloud
```

The original image directory is read-only to Docker and is never modified by the service.

## Run locally

```powershell
cd E:\iiif-cloud
.\start.ps1
```

Open `http://127.0.0.1:8182/dcriis` for the bilingual resource demo or `http://127.0.0.1:8182/dcriis/review` for the alignment review queue.

Run the offline test suite with the existing virtual environment:

```powershell
cd E:\iiif-cloud
& .\.venv\Scripts\python.exe -m unittest -v test_server.py
```

## IIIF endpoints

```text
http://127.0.0.1:8182/iiif/3/collection.json
http://127.0.0.1:8182/iiif/3/manifests/ChunqiuZhanguo.json
http://127.0.0.1:8182/iiif/3/ChunqiuZhanguo/ChunqiuZhanguo_Cloud_001_detail.png/pct:10,10,40,40/300,/0/default.jpg
```

The local Python implementation supports the Image API operations used by this MVP. The conformance statement deliberately does not claim complete IIIF compliance.

## DCRIIS Core MVP

The MVP exposes 10 curated cloud-pattern resources with:

- core cultural metadata and bilingual labels;
- actionable HTTP identifiers and content negotiation;
- IIIF image services and region delivery;
- W3C Web Annotation style annotations;
- JSON and JSON-LD retrieval;
- rights and provenance statements;
- RDF, SHACL, read-only SPARQL, and conformance evidence.

```text
http://127.0.0.1:8182/dcriis/api/resources
http://127.0.0.1:8182/dcriis/api/resources/Tang_Cloud_001
http://127.0.0.1:8182/dcriis/api/resources/Tang_Cloud_001.jsonld
http://127.0.0.1:8182/dcriis/api/annotations/Tang_Cloud_001
http://127.0.0.1:8182/dcriis/api/conformance
```

The canonical resource URI supports HTML, JSON, and JSON-LD representations:

```text
http://127.0.0.1:8182/id/Tang_Cloud_001
```

```powershell
Invoke-WebRequest http://127.0.0.1:8182/id/Tang_Cloud_001 -Headers @{Accept='application/ld+json'}
```

## Two source adapters

The generic source API aggregates two adapters.

### Local naming index

`dcriis_source_naming.py` reads the existing 20-row `naming_check.csv` and produces 10 exact identifier/filename alignments for the curated records. This source demonstrates heterogeneous tabular mapping and does not claim cross-institutional provenance.

```text
E:\China_Culture_DB\01_Patterns\Cloud\cloud_pattern_crops\naming_check.csv
```

### National Palace Museum IIIF snapshot

`dcriis_source_npm.py` reads a checksum-verified, immutable local snapshot containing 10 selected National Palace Museum records, manifests, source HTML files, and cached thumbnails. Runtime requests never contact the museum website.

Cached thumbnails retain per-record attribution from the National Palace Museum, Taipei and the source-provided CC BY 4.0 rights URI. The snapshot pointer is:

```text
E:\iiif-cloud\data\sources\npm\current.json
```

The adapter generates 14 deterministic `dcriis:relatedMotif` candidates from controlled motif terms and overlapping temporal ranges. `relatedMotif` means only that two records are candidates for scholarly comparison. It does not assert object identity, visual identity, provenance identity, or `owl:sameAs`.

Refresh is manual and is the only operation that needs network access:

```powershell
cd E:\iiif-cloud
.\refresh-npm-source.ps1
```

Refresh publishes a new immutable snapshot only after all 10 records, manifests, thumbnails, and checksums validate. The runtime container never runs refresh automatically.

## Source and alignment APIs

```text
http://127.0.0.1:8182/dcriis/api/sources
http://127.0.0.1:8182/dcriis/api/sources/cloud-pattern-naming-index
http://127.0.0.1:8182/dcriis/api/sources/national-palace-museum-iiif
http://127.0.0.1:8182/dcriis/api/sources/national-palace-museum-iiif/records/npm-U-2560
http://127.0.0.1:8182/dcriis/api/alignments
http://127.0.0.1:8182/dcriis/api/alignments?source=national-palace-museum-iiif&predicate=relatedMotif&status=proposed
http://127.0.0.1:8182/dcriis/api/resources/Tang_Cloud_001/alignments
```

Each assertion contains its method, confidence, rule version, source snapshot/checksums, matched fields or terms, temporal evidence, scope note, and a stable SHA-256 evidence fingerprint.

If the NPM snapshot is missing or fails checksum validation, source, alignment, review queue, graph, SPARQL, and SHACL requests return HTTP 500 with a structured error:

```json
{
  "error": "Source snapshot is unavailable",
  "code": "source_snapshot_error",
  "source": "national-palace-museum-iiif"
}
```

Core resource and local IIIF image routes remain available during that failure.

## Evidence-version-aware reviews

The bilingual review queue presents 10 exact naming-index alignments and 14 NPM related-motif candidates:

```text
http://127.0.0.1:8182/dcriis/review
```

Review APIs:

```text
GET  /dcriis/api/reviews
GET  /dcriis/api/alignments/{id}/reviews
POST /dcriis/api/alignments/{id}/reviews
```

A POST body contains `status` (`approved` or `rejected`), `reviewer`, and an optional `note`. The server records the assertion's current evidence fingerprint. A decision is projected only when its fingerprint still matches the current evidence. Older and fingerprint-less legacy decisions remain visible as historical/stale events but cannot approve changed evidence.

Events are append-only and stored in:

```text
E:\iiif-cloud\data\dcriis_alignment_reviews.json
```

This is a local single-user demonstration. Production authentication, authorization, and concurrent editorial workflow remain out of scope.

## DCRIIS Core Profile 0.2-draft

The implementation-draft profile makes the current Recommendation requirements testable without claiming final ITU-T conformance. It includes a JSON-LD context, JSON Schema, SHACL shapes, and record-level validation.

```text
http://127.0.0.1:8182/dcriis/api/profile
http://127.0.0.1:8182/dcriis/api/profile/context.jsonld
http://127.0.0.1:8182/dcriis/api/profile/schema.json
http://127.0.0.1:8182/dcriis/api/profile/shapes.ttl
http://127.0.0.1:8182/dcriis/api/validation
```

The SHACL graph validates digital resources, NPM IIIF source records, alignment assertions, confidence ranges, snapshot checksums, and review evidence fingerprints. The local CSV source is not incorrectly required to expose IIIF fields.

## RDF graph, SHACL, and SPARQL

```text
http://127.0.0.1:8182/dcriis/api/graph
http://127.0.0.1:8182/dcriis/api/graph.ttl
http://127.0.0.1:8182/dcriis/api/graph.jsonld
http://127.0.0.1:8182/dcriis/api/shacl-report
http://127.0.0.1:8182/dcriis/api/sparql
```

The in-memory graph includes 10 DCRIIS resources, 30 normalized source records, and 24 assertions. NPM source nodes carry official source provenance, rights, IIIF Manifest/Image Service links, and snapshot checksums. Only the latest decision matching the current evidence fingerprint appears as the active RDF review.

Example read-only query:

```powershell
$query = 'PREFIX dcriis: <https://example.org/dcriis/core#> SELECT ?resource ?source WHERE { ?assertion a dcriis:AlignmentAssertion ; dcriis:subject ?resource ; dcriis:predicate dcriis:relatedMotif ; dcriis:object ?source ; dcriis:reviewStatus "approved" . }'
$uri = 'http://127.0.0.1:8182/dcriis/api/sparql?query=' + [uri]::EscapeDataString($query)
Invoke-RestMethod $uri
```

SPARQL Update, remote `SERVICE`/`FROM`, and a persistent external graph store are out of scope.

## Module responsibilities

- `server.py`: HTTP and local IIIF routing, image rendering, and server startup.
- `dcriis_core.py`: Core record validation, resource representations, annotations, and conformance payloads.
- `dcriis_graph.py`: RDF construction, serialization, SHACL validation, and read-only SPARQL.
- `dcriis_view.py`: bilingual resource and side-by-side review interfaces.
- `dcriis_source_naming.py`: local tabular naming-index adapter.
- `dcriis_source_npm.py`: immutable NPM IIIF snapshot adapter and related-motif matching.
- `dcriis_sources.py`: generic source aggregation and alignment API payloads.
- `dcriis_reviews.py`: append-only, evidence-version-aware review storage and projection.
- `scripts/refresh_npm_source.py`: manual networked snapshot refresh implementation.

## Docker

After Docker Desktop is installed and running:

```powershell
cd E:\iiif-cloud
docker compose config
docker compose build
docker compose up
```

`docker-compose.yml` mounts `./data:/app/data` writable so reviews and manually refreshed snapshots persist. The original cloud image directory is mounted at `/data/cloud:ro`.

Manual browser checks after startup:

1. Open `/dcriis/review` at desktop and mobile widths.
2. Switch between English and Chinese.
3. Combine source, relationship, and status filters.
4. Check local/NPM images, attribution, official record, and Manifest links.
5. Confirm no wording claims identity or `sameAs`.

## DCRIIS knowledge graph visualization

Open `http://127.0.0.1:8182/dcriis/graph` for a bilingual, interactive view of the
existing RDF alignment evidence. The stable three-layer layout shows local DCRIIS
resources, auditable relationship assertions, and source records. Search and filter
by source, relationship, or review status; select a node to inspect its evidence;
use the zoom, fit, and pan controls to navigate the graph.

The page reads `/dcriis/api/resources` and `/dcriis/api/alignments`. It does not
create a second graph store. Raw RDF remains available at `/dcriis/api/graph.ttl`
and `/dcriis/api/graph.jsonld`.

