from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote, urlsplit

from http.server import BaseHTTPRequestHandler


APP_DIR = Path(__file__).resolve().parent
DCRIIS_DATA_PATH = Path(os.environ.get("DCRIIS_CORE_RECORDS", APP_DIR / "data" / "dcriis_core_records.json"))
DCRIIS_PROFILE_DIR = Path(os.environ.get("DCRIIS_PROFILE_DIR", APP_DIR / "profiles" / "dcriis-core-0.2"))
DCRIIS_PROFILE_PATH = DCRIIS_PROFILE_DIR / "profile.json"
DCRIIS_PROFILE_CONTEXT_PATH = DCRIIS_PROFILE_DIR / "context.jsonld"
DCRIIS_PROFILE_SCHEMA_PATH = DCRIIS_PROFILE_DIR / "schema.json"
DCRIIS_PROFILE_SHAPES_PATH = DCRIIS_PROFILE_DIR / "shapes.ttl"

HOST = os.environ.get("CLOUD_IIIF_HOST", "127.0.0.1")
PORT = int(os.environ.get("CLOUD_IIIF_PORT", "8182"))
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip()

DCRIIS_RECORDS: list[dict[str, Any]] | None = None


def load_dcriis_records(inventory: Mapping[str, Any]) -> list[dict[str, Any]]:
    global DCRIIS_RECORDS
    if DCRIIS_RECORDS is None:
        with DCRIIS_DATA_PATH.open("r", encoding="utf-8") as f:
            records = json.load(f)
        for record in records:
            if record["fullImagePath"] not in inventory:
                raise ValueError(f"Unknown full image path: {record['fullImagePath']}")
            if record["detailImagePath"] not in inventory:
                raise ValueError(f"Unknown detail image path: {record['detailImagePath']}")
            validation = validate_dcriis_record(record, inventory)
            if not validation["valid"]:
                details = "; ".join(validation["errors"])
                raise ValueError(f"Invalid DCRIIS record {record.get('id', '<unknown>')}: {details}")
        DCRIIS_RECORDS = records
    return DCRIIS_RECORDS


def dcriis_record_by_id(resource_id: str, inventory: Mapping[str, Any]) -> dict[str, Any]:
    for record in load_dcriis_records(inventory):
        if record["id"] == resource_id:
            return record
    raise KeyError(resource_id)


def configured_public_base_url() -> str | None:
    raw = PUBLIC_BASE_URL.strip()
    if not raw:
        return None

    parsed = urlsplit(raw)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "PUBLIC_BASE_URL must be an absolute HTTP(S) URL without "
            "credentials, query, or fragment"
        )
    return raw.rstrip("/")


def app_base(handler: BaseHTTPRequestHandler) -> str:
    configured = configured_public_base_url()
    if configured:
        return configured
    host = handler.headers.get("Host") or f"{HOST}:{PORT}"
    return f"http://{host}"


def dcriis_api_base(handler: BaseHTTPRequestHandler) -> str:
    return f"{app_base(handler)}/dcriis/api"


def dcriis_resource_uri(handler: BaseHTTPRequestHandler, resource_id: str) -> str:
    return f"{app_base(handler)}/id/{quote(resource_id, safe='')}"


def negotiate_resource_media_type(accept: str | None) -> str | None:
    if not accept:
        return "text/html"

    for item in accept.split(","):
        media_type = item.split(";", 1)[0].strip().lower()
        if media_type in {"text/html", "application/json", "application/ld+json"}:
            return media_type
        if media_type == "text/*":
            return "text/html"
        if media_type == "application/*":
            return "application/json"
        if media_type == "*/*":
            return "text/html"
    return None


def encode_iiif_identifier(image_id: str) -> str:
    return quote(image_id, safe=":")


def iiif_base(handler: BaseHTTPRequestHandler, image_id: str | None = None) -> str:
    base = f"{app_base(handler)}/iiif/3"
    return f"{base}/{encode_iiif_identifier(image_id)}" if image_id else base


def iiif_service_url(handler: BaseHTTPRequestHandler, image_path: str) -> str:
    return iiif_base(handler, image_path)


def iiif_image_url(handler: BaseHTTPRequestHandler, image_path: str, region: str = "full", size: str = "max") -> str:
    return f"{iiif_service_url(handler, image_path)}/{region}/{size}/0/default.jpg"


def dcriis_record_public(handler: BaseHTTPRequestHandler, record: dict[str, Any]) -> dict[str, Any]:
    public = dict(record)
    public["id"] = dcriis_resource_uri(handler, record["id"])
    public["localId"] = record["id"]
    public["api"] = f"{dcriis_api_base(handler)}/resources/{record['id']}"
    public["iiifFullService"] = iiif_service_url(handler, record["fullImagePath"])
    public["iiifDetailService"] = iiif_service_url(handler, record["detailImagePath"])
    public["iiifFullImage"] = iiif_image_url(handler, record["fullImagePath"])
    public["iiifDetailImage"] = iiif_image_url(handler, record["detailImagePath"])
    public["iiifRegionImage"] = iiif_image_url(handler, record["detailImagePath"], record["region"], "360,")
    public["iiifFullInfo"] = f"{public['iiifFullService']}/info.json"
    public["iiifDetailInfo"] = f"{public['iiifDetailService']}/info.json"
    public["jsonld"] = f"{dcriis_api_base(handler)}/resources/{record['id']}.jsonld"
    public["annotation"] = f"{dcriis_api_base(handler)}/annotations/{record['id']}"
    public["representations"] = {
        "html": public["id"],
        "json": public["api"],
        "jsonld": public["jsonld"],
    }
    public["profileEvidence"] = [
        "persistent identifier",
        "core metadata",
        "IIIF image service",
        "IIIF region delivery",
        "Web Annotation style annotation",
        "JSON-LD export",
        "rights and provenance",
    ]
    return public


def dcriis_public_records(handler: BaseHTTPRequestHandler, inventory: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [dcriis_record_public(handler, record) for record in load_dcriis_records(inventory)]


def dcriis_resources_json(handler: BaseHTTPRequestHandler, inventory: Mapping[str, Any]) -> dict[str, Any]:
    items = dcriis_public_records(handler, inventory)
    return {
        "@context": "https://example.org/dcriis/core/context.jsonld",
        "id": f"{dcriis_api_base(handler)}/resources",
        "type": "DCRIISResourceCollection",
        "label": "DCRIIS Core MVP cloud-pattern resources",
        "total": len(items),
        "items": items,
    }


def dcriis_resource_json(handler: BaseHTTPRequestHandler, resource_id: str, inventory: Mapping[str, Any]) -> dict[str, Any]:
    return dcriis_record_public(handler, dcriis_record_by_id(resource_id, inventory))


def dcriis_resource_jsonld(handler: BaseHTTPRequestHandler, resource_id: str, inventory: Mapping[str, Any]) -> dict[str, Any]:
    record = dcriis_resource_json(handler, resource_id, inventory)
    return {
        "@context": {
            "dcriis": "https://example.org/dcriis/core#",
            "iiif": "http://iiif.io/api/image/3#",
            "dcterms": "http://purl.org/dc/terms/",
            "oa": "http://www.w3.org/ns/oa#",
            "schema": "https://schema.org/",
            "id": "@id",
            "type": "@type",
            "label": "schema:name",
            "period": "dcriis:period",
            "resourceType": "dcriis:resourceType",
            "semanticTags": "dcriis:semanticTag",
            "visualElements": "dcriis:visualElement",
            "rights": "schema:usageInfo",
            "provenance": "dcriis:provenance",
            "sourceDataset": "dcterms:source",
            "temporalCoverage": "dcterms:temporal",
            "subject": "dcterms:subject",
            "annotation": "oa:hasTarget",
            "iiifFullService": "dcriis:iiifFullService",
            "iiifDetailService": "dcriis:iiifDetailService",
        },
        "@id": record["id"],
        "type": record["resourceType"],
        "dcterms:identifier": record["identifier"],
        "label": record["label"],
        "preferredLabel": record["preferredLabel"],
        "period": record["period"],
        "temporalCoverage": record["temporalCoverage"],
        "subject": record["subject"],
        "culturalContext": record["culturalContext"],
        "visualElements": record["visualElements"],
        "semanticTags": record["semanticTags"],
        "crmClassCandidate": record["crmClassCandidate"],
        "iiifFullService": record["iiifFullService"],
        "iiifDetailService": record["iiifDetailService"],
        "iiifRegionImage": record["iiifRegionImage"],
        "annotation": record["annotation"],
        "rights": record["rights"],
        "provenance": record["provenance"],
        "sourceDataset": record["sourceDataset"],
        "relatedStandards": record["relatedStandards"],
    }


def dcriis_annotation_json(handler: BaseHTTPRequestHandler, resource_id: str, inventory: Mapping[str, Any]) -> dict[str, Any]:
    record = dcriis_resource_json(handler, resource_id, inventory)
    canvas = f"{iiif_base(handler)}/canvas/{record['detailImagePath']}"
    return {
        "@context": "http://www.w3.org/ns/anno.jsonld",
        "id": f"{dcriis_api_base(handler)}/annotations/{resource_id}",
        "type": "Annotation",
        "motivation": "tagging",
        "target": f"{canvas}#xywh={record['region']}",
        "body": {
            "type": "TextualBody",
            "purpose": "tagging",
            "value": ", ".join(record["semanticTags"]),
            "format": "text/plain",
        },
        "creator": {
            "type": "Software",
            "name": "DCRIIS Core MVP local service",
        },
        "created": "2026-05-22T00:00:00Z",
        "dcterms:source": record["sourceDataset"],
        "dcriisResource": record["id"],
        "iiifRegionImage": record["iiifRegionImage"],
    }


def dcriis_conformance_json(
    handler: BaseHTTPRequestHandler,
    inventory: Mapping[str, Any],
    source_summary: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "@context": f"{dcriis_api_base(handler)}/profile/context.jsonld",
        "id": f"{dcriis_api_base(handler)}/conformance",
        "type": "DCRIISConformanceStatement",
        "profile": f"{dcriis_api_base(handler)}/profile",
        "profileLabel": "DCRIIS Core Profile 0.2-draft",
        "profileVersion": "0.2-draft",
        "validation": f"{dcriis_api_base(handler)}/validation",
        "implements": [
            "DCRIIS Core Profile",
            "IIIF Image API 3.0 Level 1",
            "W3C Web Annotation style tagging pattern",
            "JSON-LD resource description pattern",
        ],
        "requiredCapabilities": [
            "actionable HTTP resource identifiers",
            "content negotiation",
            "RDF graph export",
            "SHACL validation",
            "read-only SPARQL query endpoint",
            "source adapter",
            "auditable entity alignment assertions",
            "core cultural metadata",
            "IIIF image service",
            "IIIF Image API 3.0 Level 1",
            "review write bearer-token gate",
            "IIIF region delivery",
            "W3C Web Annotation style annotation",
            "resource retrieval API",
            "JSON-LD export",
            "rights and provenance statements",
        ],
        "recommendedCapabilities": [
            "semantic tags",
            "IIIF presentation link",
            "percentage-region and PNG image extensions",
            "CIDOC CRM class candidate",
            "source dataset statement",
            "human-readable profile evidence in the demo page",
        ],
        "outOfScope": [
            "production auth",
            "complete CIDOC CRM mapping",
            "IIIF Image API Level 2 and independently validated Presentation API compliance",
            "full dataset cataloguing",
            "public rights clearance",
            "persistent external graph store",
            "SPARQL Update",
        ],
        "resourceCount": len(load_dcriis_records(inventory)),
        "demo": f"{app_base(handler)}/dcriis",
    }

    if source_summary:
        adapters = list(source_summary.get("sourceAdapters", []))
        payload["sourceAdapterCount"] = source_summary.get(
            "sourceAdapterCount",
            len(adapters),
        )
        payload["sourceAdapters"] = adapters
        for capability in (
            "cross-institutional provenance",
            "deterministic candidate generation",
            "evidence-version-aware review",
        ):
            if capability not in payload["requiredCapabilities"]:
                payload["requiredCapabilities"].append(capability)
        if "automatic iconographic interpretation" not in payload["outOfScope"]:
            payload["outOfScope"].append("automatic iconographic interpretation")

    return payload

def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_dcriis_profile() -> dict[str, Any]:
    return _load_json(DCRIIS_PROFILE_PATH)


def load_dcriis_profile_context() -> dict[str, Any]:
    return _load_json(DCRIIS_PROFILE_CONTEXT_PATH)


def load_dcriis_profile_schema() -> dict[str, Any]:
    return _load_json(DCRIIS_PROFILE_SCHEMA_PATH)


def load_dcriis_profile_shapes() -> str:
    return DCRIIS_PROFILE_SHAPES_PATH.read_text(encoding="utf-8")


def _is_missing(value: Any) -> bool:
    return value is None or value == "" or value == []


def validate_dcriis_record(record: Mapping[str, Any], inventory: Mapping[str, Any]) -> dict[str, Any]:
    profile = load_dcriis_profile()
    errors: list[str] = []
    warnings: list[str] = []

    for field in profile["requiredFields"]:
        if field not in record or _is_missing(record[field]):
            errors.append(f"Missing required field: {field}")

    for field in profile["requiredListFields"]:
        value = record.get(field)
        if value is not None and (not isinstance(value, list) or not value):
            errors.append(f"Required list field must be a non-empty array: {field}")

    for field in ("fullImagePath", "detailImagePath"):
        image_path = record.get(field)
        if image_path and image_path not in inventory:
            errors.append(f"Unknown image path in {field}: {image_path}")

    for field in profile["recommendedFields"]:
        if field not in record or _is_missing(record[field]):
            warnings.append(f"Missing recommended field: {field}")

    return {
        "id": record.get("id"),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }


def dcriis_profile_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    profile = dict(load_dcriis_profile())
    endpoint = f"{dcriis_api_base(handler)}/profile"
    profile["canonicalId"] = profile["id"]
    profile["id"] = endpoint
    profile["artifacts"] = {
        "context": f"{endpoint}/context.jsonld",
        "schema": f"{endpoint}/schema.json",
        "shapes": f"{endpoint}/shapes.ttl",
    }
    return profile


def dcriis_validation_json(handler: BaseHTTPRequestHandler, inventory: Mapping[str, Any]) -> dict[str, Any]:
    profile = load_dcriis_profile()
    results = [validate_dcriis_record(record, inventory) for record in load_dcriis_records(inventory)]
    valid_count = sum(1 for result in results if result["valid"])
    return {
        "@context": f"{dcriis_api_base(handler)}/profile/context.jsonld",
        "id": f"{dcriis_api_base(handler)}/validation",
        "type": "DCRIISValidationReport",
        "profile": f"{dcriis_api_base(handler)}/profile",
        "profileVersion": profile["version"],
        "valid": valid_count == len(results),
        "recordCount": len(results),
        "validCount": valid_count,
        "invalidCount": len(results) - valid_count,
        "results": results,
    }
