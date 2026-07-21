# DCRIIS National Palace Museum Cross-Source Interoperability Design

Date: 2026-07-14

Status: user-approved design

## 1. Objective

Extend the local DCRIIS demonstration with a second, independent, real cultural-heritage source: the National Palace Museum (NPM), Taipei digital collection. The implementation will demonstrate auditable cross-source motif relationships between the ten local cloud-pattern samples and ten NPM collection records.

The relationship is `dcriis:relatedMotif`. It does not assert that two records describe the same cultural object, and it must never emit `owl:sameAs` or an equivalent identity claim.

## 2. Scope

The phase includes:

- ten curated NPM collection records with public detail pages and IIIF Presentation API v2 manifests;
- immutable local snapshots of source HTML, manifests, normalized records, checksums, and approximately 400-pixel thumbnails;
- a source-specific NPM adapter and a source-neutral aggregation layer;
- deterministic vocabulary and temporal-overlap candidate generation;
- at most two NPM candidates per local DCRIIS resource;
- side-by-side bilingual review evidence;
- evidence-version-aware append-only reviews;
- RDF, SPARQL, SHACL, conformance, and provenance output for the new source and relationships;
- a manual, all-or-nothing refresh command.

The phase excludes image-similarity AI, automatic iconographic interpretation, same-object reconciliation, full-resolution image downloads, authentication, a database, continuous harvesting, and runtime network requests.

## 3. Fixed Source Roster

The first snapshot uses the following official NPM collection IDs. Selection is based on explicit cloud-pattern terminology and useful temporal coverage, not on a requirement to match every local period.

| CID | Chinese title | English title | NPM period |
| --- | --- | --- | --- |
| 2560 | 勾雲紋系璧 | Jade bi disc with interlocking cloud pattern | 戰國晚期至西漢早期 |
| 3319 | 三角雲紋壺 | Hu jar with triangular cloud pattern | 戰國 |
| 55377 | 玉雲紋劍首 | Jade sword pommel with cloud decoration | 戰國晚期至西漢 |
| 6978 | 雲紋壺 | Hu wine vessel with cloud pattern | 漢 |
| 6784 | 盤雲紋硯滴 | Water dropper with cloud pattern | 漢 |
| 25988 | 剔犀雲紋盒 | Black tixi lacquer box with cloud pattern | 南宋至元 |
| 55814 | 仿漢雲紋玉管 | Jade tube with cloud pattern in Han style | 明晚期 |
| 46282 | 雲紋木架 | Wood stand with cloud pattern | 清 |
| 48999 | 玉雲紋筒 | Jade incense holder with cloud pattern | 清 |
| 44988 | 銀銅合金鏤空如意雲飾件 | Silver-copper alloy ornament with openwork ruyi-cloud decoration | 清晚期至民國早期 |

Each record has:

- detail page: `https://digitalarchive.npm.gov.tw/Collection/Detail/{cid}?dep=U`;
- manifest: `https://digitalarchive.npm.gov.tw/Integrate/GetJson?cid={cid}&dept=U`;
- stable local source ID: `npm-U-{cid}`.

## 4. Architecture

### 4.1 Modules

- `dcriis_source_naming.py`: existing naming-index CSV parsing and exact filename alignment.
- `dcriis_source_npm.py`: NPM snapshot loading, field normalization, period mapping, vocabulary matching, and related-motif candidate construction.
- `dcriis_sources.py`: source-neutral aggregation, generic source APIs, alignment collection/query helpers, and compatibility exports for existing callers.
- `scripts/refresh_npm_source.py`: standard-library network fetcher, validator, checksum generator, and snapshot publisher.
- `refresh-npm-source.ps1`: local PowerShell entry point using the project virtual environment.
- `dcriis_reviews.py`: evidence-fingerprint-aware review projection.
- `dcriis_graph.py`: NPM source records, related-motif assertions, evidence, rights, IIIF, provenance, and review events in RDF.
- `dcriis_view.py`: source filters and side-by-side review evidence.

Moving naming-index behavior into its own adapter must preserve compatibility functions in `dcriis_sources.py`; existing URLs and tests remain valid.

### 4.2 Runtime Data Flow

1. The service loads the current immutable NPM snapshot from disk.
2. `dcriis_source_npm.py` validates and returns normalized NPM source records.
3. The adapter compares each local record with NPM records using only textual motif evidence and temporal ranges.
4. The two highest-scoring eligible candidates per local record become `DCRIISAlignmentAssertion` objects with predicate `dcriis:relatedMotif`.
5. Existing review projection, APIs, UI, RDF, SPARQL, and SHACL consume both exact naming-index assertions and NPM related-motif assertions.

No runtime request is sent to an NPM host.

## 5. Snapshot Model

The source is stored under:

```text
data/sources/npm/
  catalog.json
  current.json
  snapshots/
    {utc-version}/
      snapshot.json
      normalized_records.json
      records/
        {cid}/detail.html
        {cid}/manifest.json
      thumbnails/
        {cid}.jpg
```

`catalog.json` contains the fixed CID roster, official URLs, source label, department code, rights policy, and attribution template. `current.json` contains only the active version and snapshot-level SHA-256. A version directory is immutable after publication.

`snapshot.json` records, for every response:

- request URL;
- HTTP status and content type;
- UTC retrieval time;
- byte length;
- SHA-256;
- parser version;
- source attribution and rights statement.

Thumbnails are derived from the first IIIF Canvas Image Service using a width of approximately 400 pixels. They are treated conservatively as CC BY 4.0 derivatives and displayed with the attribution: `{title} The National Palace Museum, Taipei, CC BY 4.0 @ www.npm.gov.tw`.

## 6. Normalized NPM Record

Each normalized source record contains:

- `sourceId` (`npm-U-{cid}`);
- `cid` and `department`;
- `sourceIdentifier` (NPM object number from the detail page);
- `preferredLabelZh` and `preferredLabel`;
- `objectType`;
- `temporalCoverage` and `temporalRange`;
- `dimensions`;
- `descriptionZh`;
- `sourceRecord` (official detail URL);
- `iiifManifest`;
- `iiifImageService`;
- `canvasId`, `imageWidth`, and `imageHeight`;
- `thumbnailPath`;
- `rights` and `attribution`;
- `snapshotVersion`, `sourceHtmlSha256`, `manifestSha256`, and `fetchedAt`.

The detail HTML supplies the object number, titles, classification, period, dimensions, and description. The IIIF manifest supplies the manifest URI, Canvas, image dimensions, Image Service, and manifest license URI. Both raw responses remain available in the immutable snapshot.

## 7. Motif Vocabulary and Temporal Mapping

### 7.1 Vocabulary

General cloud terms include:

- Chinese: `雲紋`, `云纹`, `雲飾`, `云饰`;
- English: `cloud pattern`, `cloud decoration`, `cloud band`, `cloud motif`.

Specific subtype groups include:

- interlocking/hooked: `勾雲`, `勾云`, `勾連`, `interlocking`, `interlaced`;
- triangular: `三角雲`, `三角云`, `triangular cloud`;
- ruyi: `如意雲`, `如意云`, `ruyi-cloud`, `ruyi cloud`;
- coiling: `盤雲`, `盘云`, `coiling cloud`.

Vocabulary matching is case-insensitive for English and exact normalized substring matching for Chinese. The rule does not infer a subtype from image pixels.

### 7.2 Local Period Ranges

The controlled local ranges are:

- `ChunqiuZhanguo`: 770 BCE to 221 BCE;
- `Zhanguo`: 475 BCE to 221 BCE;
- `ZhanguoWanqi`: 300 BCE to 221 BCE;
- `Qin`: 221 BCE to 206 BCE;
- `Han`: 206 BCE to 220 CE;
- `Tang`: 618 CE to 907 CE;
- `Beisong`: 960 CE to 1127 CE;
- `Yuan`: 1271 CE to 1368 CE;
- `Ming`: 1368 CE to 1644 CE;
- `Qing`: 1644 CE to 1912 CE.

NPM period strings in the fixed roster use an explicit controlled mapping. Unknown future strings remain unmapped and may only participate through the specific-subtype rule.

## 8. Candidate Rules

Each candidate uses predicate `https://example.org/dcriis/core#relatedMotif` and method `controlled-motif-and-period-match-v1`.

Scores are deterministic:

- `0.90`: a specific subtype group matches and temporal ranges overlap;
- `0.80`: a general cloud term matches and temporal ranges overlap;
- `0.65`: a specific subtype group matches while the source period is unknown or intentionally broad;
- below `0.65`: no assertion is generated.

For each local resource, eligible assertions are sorted by descending score and then ascending `sourceId`; only the first two are retained. A local resource may have zero candidates. The implementation must not weaken rules to force period coverage.

Evidence contains:

- normalized matched terms and subtype group;
- local and NPM period labels and numeric ranges;
- temporal-overlap result;
- scoring explanation;
- rule version;
- source snapshot version and checksums;
- both record URIs;
- explicit scope note: `Related decorative motif candidate; no object identity or visual identity is asserted.`

## 9. Evidence Fingerprints and Reviews

Every alignment, including existing naming-index alignments, receives `evidenceFingerprint`. It is the SHA-256 of canonical JSON containing:

- subject, predicate, and object;
- method and rule version;
- matched fields or terms;
- temporal evidence;
- source dataset URI;
- source snapshot or source-row checksum.

The server, not the browser, adds the current fingerprint to a new review event. Review request fields remain `status`, `reviewer`, and optional `note`.

A review event projects to current `reviewStatus` only when its `alignmentId` and `evidenceFingerprint` match the current assertion. Events for older fingerprints remain in append-only history and are exposed as stale evidence reviews. Legacy events without a fingerprint remain historical and do not project. The production review file is currently empty, so no approval migration is required.

## 10. HTTP API

Existing APIs remain valid. The generic source routes become:

```text
GET /dcriis/api/sources
GET /dcriis/api/sources/{datasetId}
GET /dcriis/api/sources/{datasetId}/records/{sourceId}
```

The new dataset ID is `national-palace-museum-iiif`. The existing dataset ID remains `cloud-pattern-naming-index`.

`GET /dcriis/api/alignments` continues to return the complete collection and accepts optional `source`, `predicate`, and `status` filters. Resource-specific alignment APIs include both alignment families.

Review routes do not change:

```text
GET  /dcriis/api/reviews
GET  /dcriis/api/alignments/{id}/reviews
POST /dcriis/api/alignments/{id}/reviews
```

Source dataset payloads expose snapshot version, fetched time, record count, matched-resource count, mapping method, rights, attribution, and refresh mode.

## 11. Review Interface

`/dcriis/review` adds source, predicate, and status filters. NPM motif candidates use a three-column evidence row:

1. local DCRIIS resource thumbnail and metadata;
2. relation type, matched terms, temporal overlap, score, rule version, and scope limitation;
3. NPM thumbnail, object number, title, period, category, official record, and Manifest links.

The existing reviewer name, optional note, approve/reject actions, inline result, and bilingual switch remain. The UI displays attribution immediately below each cached NPM thumbnail. It never labels the records as the same object.

## 12. RDF and Conformance

NPM source records are emitted as `dcriis:SourceRecord` with identifiers, bilingual labels, temporal coverage, rights, IIIF Manifest and Image Service links, and `prov:wasDerivedFrom` links to official source URIs.

Related-motif assertions retain the current assertion model and add:

- `dcriis:relatedMotif` from the local resource to the NPM source record;
- assertion predicate `dcriis:relatedMotif`;
- confidence, method, evidence fingerprint, matched terms, temporal overlap, and scope note;
- snapshot provenance and checksums;
- current review event when the evidence fingerprint matches.

The conformance statement reports two source adapters, cross-institutional provenance, deterministic motif-candidate generation, and evidence-version-aware review. It continues to state that full CIDOC CRM mapping, production authorization, and automated iconographic interpretation are out of scope.

SHACL additions validate required NPM source identifiers, rights, source URI, Manifest URI, Image Service URI, snapshot checksum, assertion predicate, evidence fingerprint, confidence range, and review fingerprint.

## 13. Refresh and Failure Behavior

`refresh-npm-source.ps1` runs the Python refresh script with the project virtual environment. The fetcher uses the Python standard library, identifies itself with a descriptive User-Agent, performs sequential requests, waits at least one second between requests, and retries transient failures up to three times.

The script writes a new version directory and validates all ten records before atomically replacing `current.json`. It never edits an existing version directory. A failed refresh leaves the current pointer unchanged and exits non-zero with the failing CID and validation reason.

Validation requires:

- HTTP 200 responses and expected content types;
- `sc:Manifest` or a supported IIIF Presentation type;
- required detail fields and NPM object number;
- at least one Canvas and HTTPS Image Service;
- valid thumbnail image bytes and positive dimensions;
- a rights URI or the configured conservative NPM attribution policy;
- matching checksums in snapshot metadata.

At runtime, a missing or invalid NPM snapshot does not affect the existing local IIIF Image API, Presentation collection, or Core resource APIs. NPM source, cross-source alignment, review queue, graph, SPARQL, and SHACL requests return a structured `500` source-snapshot error rather than silently omitting the second source.

## 14. Test and Acceptance Plan

Automated tests use the real committed snapshot and do not access the network.

Required tests cover:

- exactly ten NPM records, ten detail snapshots, ten manifests, and ten valid thumbnails;
- parser extraction and normalized required fields;
- all snapshot checksums;
- period mapping and boundary overlap;
- general and subtype vocabulary matches;
- each score level, deterministic ordering, top-two limit, and no-candidate behavior;
- absence of `sameAs` and identity language;
- source collection total of two and generic dataset/record routes;
- filtered alignment collection and resource-specific alignments;
- evidence fingerprints and stale-review behavior;
- side-by-side bilingual HTML, attribution, official record, Manifest, and actions;
- NPM source and related-motif RDF triples;
- SPARQL selection of approved related-motif assertions;
- zero SHACL violations;
- existing IIIF crop, collection, Core resource, exact alignment, and review regressions.

A separate refresh smoke test is allowed to use the network and must target a temporary output root. It verifies all-or-nothing publication without modifying the deployed snapshot.

Deployment verification uses a temporary review file for POST tests. The production review file remains empty until a person makes a real review decision through the deployed UI.

## 15. Acceptance Criteria

The phase is accepted when:

- the deployed source collection reports both local naming-index and NPM datasets;
- ten real NPM records and cached attributed thumbnails are browsable locally;
- deterministic rules produce only eligible `relatedMotif` candidates, at most two per local resource;
- every candidate exposes complete textual and temporal evidence and a fingerprint;
- the bilingual review page shows both sources side by side and records append-only decisions;
- changed evidence does not inherit an old review as current;
- RDF, SPARQL, SHACL, conformance, and provenance reflect both datasets;
- the full regression suite passes;
- existing URLs remain compatible;
- original cloud-pattern images are unchanged;
- Docker includes the new adapters and snapshot data, with runtime data still persisted under the existing writable data volume.

## 16. Source Basis

- NPM collection detail example: https://digitalarchive.npm.gov.tw/Collection/Detail/2560?dep=U
- NPM IIIF Manifest example: https://digitalarchive.npm.gov.tw/Integrate/GetJson?cid=2560&dept=U
- NPM IIIF service explanation: https://digitalarchive.npm.gov.tw/opendata/Json/NPMIIIF.pdf
- IIIF Presentation API 2.1: https://iiif.io/api/presentation/2.1/
- IIIF Image API 2.1: https://iiif.io/api/image/2.1/
- W3C PROV-O: https://www.w3.org/TR/prov-o/
