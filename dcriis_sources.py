from __future__ import annotations

import hashlib
import json
from http.server import BaseHTTPRequestHandler
from typing import Any, Iterable, Mapping
from urllib.parse import quote

import dcriis_source_naming
import dcriis_source_npm


DATASET_ID = dcriis_source_naming.DATASET_ID
ALIGNMENT_METHOD = dcriis_source_naming.ALIGNMENT_METHOD
load_naming_index = dcriis_source_naming.load_naming_index


def _app_base(handler: BaseHTTPRequestHandler) -> str:
    return f"http://{handler.headers.get('Host') or '127.0.0.1:8182'}"


def _api_base(handler: BaseHTTPRequestHandler) -> str:
    return f"{_app_base(handler)}/dcriis/api"


def source_dataset_uri(
    handler: BaseHTTPRequestHandler,
    dataset_id: str = DATASET_ID,
) -> str:
    return f"{_api_base(handler)}/sources/{quote(dataset_id, safe='')}"


def source_record_uri(
    handler: BaseHTTPRequestHandler,
    source_id: str,
    dataset_id: str = DATASET_ID,
) -> str:
    return f"{source_dataset_uri(handler, dataset_id)}/records/{quote(source_id, safe='')}"


def alignment_uri(handler: BaseHTTPRequestHandler, alignment_id: str) -> str:
    return f"{_api_base(handler)}/alignments/{quote(alignment_id, safe='')}"


def canonical_sha256(value: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def evidence_fingerprint(assertion: Mapping[str, Any]) -> str:
    evidence = assertion["evidence"]
    return canonical_sha256(
        {
            "subject": evidence["canonicalSubject"],
            "predicate": assertion["predicate"],
            "object": evidence["canonicalObject"],
            "method": assertion["method"],
            "ruleVersion": evidence["ruleVersion"],
            "matchedFields": evidence.get("matchedFields", []),
            "matchedTerms": evidence.get("matchedTerms", []),
            "temporalEvidence": evidence.get("temporalEvidence"),
            "sourceDataset": evidence["sourceDatasetId"],
            "sourceSnapshot": evidence.get("sourceSnapshot"),
            "sourceChecksum": evidence.get("sourceChecksum"),
        }
    )


def build_public_alignments(
    handler: BaseHTTPRequestHandler,
    facts: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    assertions = []
    for fact in facts:
        dataset_id = fact["datasetId"]
        resource_id = fact["resourceId"]
        source_id = fact["sourceId"]
        assertion_id = fact.get("alignmentId") or f"{dataset_id}--{resource_id}"
        evidence = {
            **fact["evidence"],
            "sourceDataset": source_dataset_uri(handler, dataset_id),
            "sourceDatasetId": dataset_id,
            "canonicalSubject": fact.get("canonicalSubject", f"dcriis-resource:{resource_id}"),
            "canonicalObject": fact.get(
                "canonicalObject",
                f"dcriis-source:{dataset_id}:{source_id}",
            ),
        }
        assertion = {
            "id": alignment_uri(handler, assertion_id),
            "localId": assertion_id,
            "type": "DCRIISAlignmentAssertion",
            "sourceId": dataset_id,
            "subject": f"{_app_base(handler)}/id/{quote(resource_id, safe='')}",
            "predicate": fact["predicate"],
            "object": source_record_uri(handler, source_id, dataset_id),
            "method": fact["method"],
            "confidence": fact["confidence"],
            "reviewStatus": "proposed",
            "creator": {
                "type": "Software",
                "name": fact["creatorName"],
            },
            "created": fact["created"],
            "evidence": evidence,
        }
        assertion["evidenceFingerprint"] = evidence_fingerprint(assertion)
        assertions.append(assertion)
    return assertions


def build_alignments(
    handler: BaseHTTPRequestHandler,
    resources: Iterable[Mapping[str, Any]],
    source_records: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    facts = dcriis_source_naming.build_mapping_facts(resources, source_records)
    return build_public_alignments(handler, facts)


def source_record_public(
    handler: BaseHTTPRequestHandler,
    record: Mapping[str, Any],
    dataset_id: str = DATASET_ID,
) -> dict[str, Any]:
    return {
        "id": source_record_uri(handler, record["sourceId"], dataset_id),
        "type": "DCRIISSourceRecord",
        **record,
        "sourceDataset": source_dataset_uri(handler, dataset_id),
    }


def source_record_by_id(
    handler: BaseHTTPRequestHandler,
    source_records: Iterable[Mapping[str, Any]],
    source_id: str,
    dataset_id: str = DATASET_ID,
) -> dict[str, Any]:
    for record in source_records:
        if record["sourceId"] == source_id:
            return source_record_public(handler, record, dataset_id)
    raise KeyError(source_id)


def build_source_bundles(
    handler: BaseHTTPRequestHandler,
    resources: Iterable[Mapping[str, Any]],
    naming_records: Iterable[Mapping[str, Any]],
    npm_snapshot: Mapping[str, Any],
) -> list[dict[str, Any]]:
    resource_items = list(resources)
    naming_items = list(naming_records)
    npm_items = list(npm_snapshot["records"])
    naming_alignments = build_alignments(handler, resource_items, naming_items)
    npm_alignments = build_public_alignments(
        handler,
        dcriis_source_npm.build_mapping_facts(resource_items, npm_snapshot),
    )
    return [
        {
            "dataset": {
                "sourceId": DATASET_ID,
                "label": "Cloud pattern full/detail naming index",
                "format": "text/csv",
                "schema": ["ID", "Full image", "Detail image"],
                "mappingMethod": ALIGNMENT_METHOD,
                "rights": "Local research and demonstration use.",
                "attribution": "China_Culture_DB local cloud-pattern naming index",
                "refreshMode": "local file",
                "snapshotVersion": None,
                "fetchedAt": None,
                "scopeNote": (
                    "Local tabular source demonstration; "
                    "no cross-institutional provenance is claimed."
                ),
            },
            "records": naming_items,
            "alignments": naming_alignments,
        },
        {
            "dataset": {
                "sourceId": dcriis_source_npm.DATASET_ID,
                "label": "National Palace Museum IIIF cloud-pattern selection",
                "format": "IIIF Presentation 2.1 and normalized JSON",
                "mappingMethod": dcriis_source_npm.ALIGNMENT_METHOD,
                "rights": npm_items[0]["rights"] if npm_items else "",
                "attribution": (
                    "Per-record attribution supplied by the National Palace Museum, Taipei."
                ),
                "refreshMode": "manual immutable snapshot",
                "snapshotVersion": npm_snapshot.get("version"),
                "snapshotChecksum": npm_snapshot.get("snapshotSha256"),
                "fetchedAt": npm_snapshot.get("fetchedAt"),
                "scopeNote": (
                    "Cross-institutional related-motif candidates; "
                    "object or visual identity is not asserted."
                ),
            },
            "records": npm_items,
            "alignments": npm_alignments,
        },
    ]


def source_bundle_by_id(
    bundles: Iterable[Mapping[str, Any]],
    dataset_id: str,
) -> Mapping[str, Any]:
    for bundle in bundles:
        if bundle["dataset"]["sourceId"] == dataset_id:
            return bundle
    raise KeyError(dataset_id)


def _dataset_public(
    handler: BaseHTTPRequestHandler,
    bundle: Mapping[str, Any],
) -> dict[str, Any]:
    dataset = bundle["dataset"]
    return {
        "id": source_dataset_uri(handler, dataset["sourceId"]),
        "type": "DCRIISSourceDataset",
        **dataset,
        "recordCount": len(bundle["records"]),
        "matchedResourceCount": len(bundle["alignments"]),
    }


def sources_json(
    handler: BaseHTTPRequestHandler,
    bundles: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    items = [_dataset_public(handler, bundle) for bundle in bundles]
    return {
        "id": f"{_api_base(handler)}/sources",
        "type": "DCRIISSourceCollection",
        "total": len(items),
        "items": items,
    }


def source_dataset_json(
    handler: BaseHTTPRequestHandler,
    bundles: Iterable[Mapping[str, Any]],
    dataset_id: str,
) -> dict[str, Any]:
    bundle = source_bundle_by_id(bundles, dataset_id)
    dataset = _dataset_public(handler, bundle)
    dataset["records"] = [
        source_record_public(handler, record, dataset_id)
        for record in bundle["records"]
    ]
    return dataset


def _filter_value(filters: Mapping[str, Any] | None, name: str) -> str | None:
    if not filters or name not in filters:
        return None
    value = filters[name]
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    return value if isinstance(value, str) and value else None


def alignments_json(
    handler: BaseHTTPRequestHandler,
    assertions: Iterable[Mapping[str, Any]],
    filters: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    source_filter = _filter_value(filters, "source")
    predicate_filter = _filter_value(filters, "predicate")
    status_filter = _filter_value(filters, "status")

    items = []
    for assertion in assertions:
        predicate = assertion["predicate"]
        predicate_local = predicate.rsplit("#", 1)[-1].rsplit("/", 1)[-1]
        if source_filter and assertion["sourceId"] != source_filter:
            continue
        if predicate_filter and predicate_filter not in {predicate, predicate_local}:
            continue
        if status_filter and assertion["reviewStatus"] != status_filter:
            continue
        items.append(dict(assertion))
    return {
        "id": f"{_api_base(handler)}/alignments",
        "type": "DCRIISAlignmentCollection",
        "total": len(items),
        "items": items,
    }


def alignment_by_id(
    assertions: Iterable[Mapping[str, Any]],
    alignment_id: str,
) -> dict[str, Any]:
    for assertion in assertions:
        if assertion["localId"] == alignment_id:
            return dict(assertion)
    raise KeyError(alignment_id)


def resource_alignments_json(
    handler: BaseHTTPRequestHandler,
    assertions: Iterable[Mapping[str, Any]],
    resource_id: str,
) -> dict[str, Any]:
    resource_uri = f"{_app_base(handler)}/id/{quote(resource_id, safe='')}"
    items = [
        dict(assertion)
        for assertion in assertions
        if assertion["subject"] == resource_uri
    ]
    return {
        "id": (
            f"{_api_base(handler)}/resources/"
            f"{quote(resource_id, safe='')}/alignments"
        ),
        "type": "DCRIISAlignmentCollection",
        "resource": resource_uri,
        "total": len(items),
        "items": items,
    }
