from __future__ import annotations

import json
import math
import os
import secrets
import time
from collections import deque
from copy import deepcopy
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from threading import Lock
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

import dcriis_core
import dcriis_graph
import dcriis_graph_view
import dcriis_reviews
import dcriis_sources
import dcriis_source_npm
import dcriis_view


SOURCE_DIR = Path(os.environ.get("CLOUD_IIIF_SOURCE", r"E:\China_Culture_DB\01_Patterns\Cloud"))
NAMING_INDEX_PATH = Path(os.environ.get("DCRIIS_NAMING_INDEX", SOURCE_DIR / "cloud_pattern_crops" / "naming_check.csv"))
REVIEW_DATA_PATH = Path(os.environ.get("DCRIIS_REVIEW_DATA", Path(__file__).resolve().parent / "data" / "dcriis_alignment_reviews.json"))
NPM_SOURCE_ROOT = Path(os.environ.get("DCRIIS_NPM_SOURCE", Path(__file__).resolve().parent / "data" / "sources" / "npm"))
HOST = os.environ.get("CLOUD_IIIF_HOST", "127.0.0.1")
PORT = int(os.environ.get("CLOUD_IIIF_PORT", "8182"))
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
MAX_JSON_BODY = 16 * 1024
MAX_OUTPUT_WIDTH = int(os.environ.get("CLOUD_IIIF_MAX_WIDTH", "4096"))
MAX_OUTPUT_HEIGHT = int(os.environ.get("CLOUD_IIIF_MAX_HEIGHT", "4096"))
MAX_OUTPUT_AREA = int(os.environ.get("CLOUD_IIIF_MAX_AREA", "16777216"))
IIIF_INFO_MEDIA_TYPE = 'application/ld+json; profile="http://iiif.io/api/image/3/context.json"'

REVIEW_TOKEN = os.environ.get("DCRIIS_REVIEW_TOKEN", "")
REVIEW_ALLOWED_ORIGINS = frozenset(
    origin.strip()
    for origin in os.environ.get(
        "DCRIIS_REVIEW_ALLOWED_ORIGINS",
        f"http://{HOST}:{PORT},http://localhost:{PORT}",
    ).split(",")
    if origin.strip()
)
REVIEW_RATE_LIMIT = int(os.environ.get("DCRIIS_REVIEW_RATE_LIMIT", "30"))
REVIEW_RATE_WINDOW = int(os.environ.get("DCRIIS_REVIEW_RATE_WINDOW", "60"))
REVIEW_REQUESTS: dict[str, deque[float]] = {}
REVIEW_RATE_LOCK = Lock()


class ReviewStoreError(RuntimeError):
    pass


@dataclass(frozen=True)
class ImageItem:
    image_id: str
    rel_path: str
    path: Path
    group: str
    label: str


def posix_rel(path: Path, source_dir: Path | None = None) -> str:
    root = SOURCE_DIR if source_dir is None else Path(source_dir)
    return path.relative_to(root).as_posix()


def image_id_for(rel_path: str) -> str:
    return rel_path


def encode_iiif_identifier(image_id: str) -> str:
    return quote(image_id, safe=":")


def public_label(rel_path: str) -> str:
    return PurePosixPath(rel_path).stem.replace("_", " ")


def build_inventory(source_dir: Path | None = None) -> dict[str, ImageItem]:
    root = SOURCE_DIR if source_dir is None else Path(source_dir)
    if not root.exists():
        raise FileNotFoundError(f"Source directory does not exist: {root}")

    inventory: dict[str, ImageItem] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        rel = posix_rel(path, root)
        group = PurePosixPath(rel).parts[0] if PurePosixPath(rel).parts else "Cloud"
        image_id = image_id_for(rel)
        inventory[image_id] = ImageItem(
            image_id=image_id,
            rel_path=rel,
            path=path,
            group=group,
            label=public_label(rel),
        )
    return inventory


INVENTORY: dict[str, ImageItem] = {}
DIMENSIONS: dict[str, tuple[int, int]] = {}

_RUNTIME_CACHE_LOCK = Lock()
_INVENTORY_GENERATION = 0
_GRAPH_BUNDLE_CACHE: tuple[tuple[Any, ...], dict[str, Any]] | None = None
_GRAPH_SERIALIZATION_CACHE: dict[tuple[tuple[Any, ...], str], str] = {}
_SHACL_REPORT_CACHE: tuple[tuple[Any, ...], dict[str, Any]] | None = None


def clear_runtime_caches() -> None:
    global _GRAPH_BUNDLE_CACHE, _SHACL_REPORT_CACHE

    with _RUNTIME_CACHE_LOCK:
        _GRAPH_BUNDLE_CACHE = None
        _GRAPH_SERIALIZATION_CACHE.clear()
        _SHACL_REPORT_CACHE = None


def configure_source(
    source_dir: Path,
    naming_index_path: Path | None = None,
) -> dict[str, ImageItem]:
    global SOURCE_DIR, NAMING_INDEX_PATH, _INVENTORY_GENERATION

    root = Path(source_dir)
    inventory = build_inventory(root)
    SOURCE_DIR = root
    NAMING_INDEX_PATH = (
        Path(naming_index_path)
        if naming_index_path is not None
        else root / "cloud_pattern_crops" / "naming_check.csv"
    )
    INVENTORY.clear()
    INVENTORY.update(inventory)
    DIMENSIONS.clear()
    dcriis_core.DCRIIS_RECORDS = None
    _INVENTORY_GENERATION += 1
    clear_runtime_caches()
    return INVENTORY


def dimensions(item: ImageItem) -> tuple[int, int]:
    if item.image_id not in DIMENSIONS:
        with Image.open(item.path) as im:
            DIMENSIONS[item.image_id] = im.size
    return DIMENSIONS[item.image_id]


def grouped_items() -> dict[str, list[ImageItem]]:
    groups: dict[str, list[ImageItem]] = {}
    for item in INVENTORY.values():
        groups.setdefault(item.group, []).append(item)
    return groups


def json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def review_request_error(handler: BaseHTTPRequestHandler) -> tuple[int, str, dict[str, str]] | None:
    if not REVIEW_TOKEN:
        return 503, "Review writes are disabled until DCRIIS_REVIEW_TOKEN is configured", {}

    authorization = handler.headers.get("Authorization") or ""
    if not secrets.compare_digest(authorization, f"Bearer {REVIEW_TOKEN}"):
        return 401, "A valid review bearer token is required", {"WWW-Authenticate": "Bearer"}

    media_type = (handler.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        return 415, "Content-Type must be application/json", {}

    origin = handler.headers.get("Origin")
    if origin and origin not in REVIEW_ALLOWED_ORIGINS:
        return 403, "Origin is not allowed for review writes", {}

    client_address = getattr(handler, "client_address", ("unknown", 0))
    client_key = str(client_address[0])
    now = time.monotonic()
    with REVIEW_RATE_LOCK:
        requests = REVIEW_REQUESTS.setdefault(client_key, deque())
        cutoff = now - REVIEW_RATE_WINDOW
        while requests and requests[0] <= cutoff:
            requests.popleft()
        if len(requests) >= REVIEW_RATE_LIMIT:
            retry_after = max(1, math.ceil(REVIEW_RATE_WINDOW - (now - requests[0])))
            return 429, "Review write rate limit exceeded", {"Retry-After": str(retry_after)}
        requests.append(now)

    return None


def load_dcriis_records() -> list[dict[str, Any]]:
    return dcriis_core.load_dcriis_records(INVENTORY)


def dcriis_record_by_id(resource_id: str) -> dict[str, Any]:
    return dcriis_core.dcriis_record_by_id(resource_id, INVENTORY)


def html_page(title: str, body: str) -> bytes:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #202124;
      --muted: #626a73;
      --line: #d8dde3;
      --paper: #f7f5ef;
      --accent: #126d6b;
      --accent-2: #8a4b2d;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", "Microsoft YaHei", Arial, sans-serif;
      background: var(--paper);
      color: var(--ink);
    }}
    header {{
      padding: 28px min(5vw, 56px) 18px;
      border-bottom: 1px solid var(--line);
      background: #fffdf8;
    }}
    h1 {{ margin: 0 0 8px; font-size: clamp(26px, 4vw, 44px); font-weight: 650; }}
    p {{ margin: 0; color: var(--muted); line-height: 1.6; }}
    main {{ padding: 24px min(5vw, 56px) 48px; }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin: 18px 0 4px;
    }}
    .toolbar.compact {{
      gap: 7px;
      margin-top: 12px;
    }}
    a.button {{
      display: inline-flex;
      align-items: center;
      min-height: 36px;
      padding: 7px 12px;
      border: 1px solid var(--line);
      border-radius: 6px;
      color: var(--accent);
      background: white;
      text-decoration: none;
      font-size: 14px;
    }}
    .toolbar.compact a.button {{
      min-height: 30px;
      padding: 5px 9px;
      font-size: 12px;
    }}
    .filters {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      margin-bottom: 18px;
    }}
    input, select {{
      min-height: 38px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: white;
      color: var(--ink);
      padding: 8px 10px;
      font: inherit;
    }}
    input {{ min-width: min(100%, 320px); }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
      gap: 16px;
      margin-top: 20px;
    }}
    .card {{
      display: block;
      overflow: hidden;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: white;
      color: inherit;
      text-decoration: none;
    }}
    .thumb {{
      width: 100%;
      aspect-ratio: 4 / 3;
      object-fit: contain;
      background: #ede9dd;
      border-bottom: 1px solid var(--line);
    }}
    .meta {{ padding: 11px 12px 13px; }}
    .name {{ font-size: 14px; line-height: 1.35; word-break: break-word; }}
    .sub {{ margin-top: 5px; font-size: 12px; color: var(--muted); }}
    .summary {{
      margin-top: 9px;
      font-size: 13px;
      color: var(--ink);
    }}
    .tags {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 10px;
    }}
    .tags span {{
      border: 1px solid #c7d8d5;
      border-radius: 999px;
      padding: 3px 7px;
      background: #eef7f4;
      color: #145553;
      font-size: 11px;
    }}
    .evidence {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px 16px;
      margin-bottom: 18px;
      background: white;
    }}
    .evidence h2 {{
      margin: 0 0 8px;
      font-size: 18px;
      font-weight: 650;
    }}
    .evidence ul {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 8px 16px;
      margin: 10px 0 0;
      padding-left: 18px;
      color: var(--muted);
      line-height: 1.45;
    }}
    .kv {{
      margin-top: 8px;
      font-size: 12px;
      color: var(--muted);
      word-break: break-word;
    }}
    .lang-toggle {{
      display: inline-flex;
      gap: 4px;
      padding: 4px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: white;
    }}
    .lang-toggle button {{
      min-height: 30px;
      border: 0;
      border-radius: 6px;
      padding: 5px 10px;
      background: transparent;
      color: var(--muted);
      font: inherit;
      cursor: pointer;
    }}
    .lang-toggle button[aria-pressed="true"] {{
      background: var(--accent);
      color: white;
    }}
    .lang-zh {{ display: none; }}
    body[data-lang="zh"] .lang-en {{ display: none; }}
    body[data-lang="zh"] .lang-zh {{ display: inline; }}
    body[data-lang="zh"] p.lang-zh,
    body[data-lang="zh"] div.lang-zh,
    body[data-lang="zh"] section.lang-zh {{ display: block; }}
    body[data-lang="zh"] li.lang-zh {{ display: list-item; }}
    code {{
      padding: 2px 5px;
      border-radius: 4px;
      background: #ece8dc;
      font-size: 0.92em;
    }}
  </style>
</head>
<body>
  {body}
</body>
</html>""".encode("utf-8")


def iiif_base(handler: BaseHTTPRequestHandler, image_id: str | None = None) -> str:
    return dcriis_core.iiif_base(handler, image_id)


def app_base(handler: BaseHTTPRequestHandler) -> str:
    return dcriis_core.app_base(handler)


def dcriis_api_base(handler: BaseHTTPRequestHandler) -> str:
    return dcriis_core.dcriis_api_base(handler)


def iiif_service_url(handler: BaseHTTPRequestHandler, image_path: str) -> str:
    return dcriis_core.iiif_service_url(handler, image_path)


def iiif_image_url(handler: BaseHTTPRequestHandler, image_path: str, region: str = "full", size: str = "max") -> str:
    return dcriis_core.iiif_image_url(handler, image_path, region, size)


def dcriis_record_public(handler: BaseHTTPRequestHandler, record: dict[str, Any]) -> dict[str, Any]:
    return dcriis_core.dcriis_record_public(handler, record)


def dcriis_resources_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    return dcriis_core.dcriis_resources_json(handler, INVENTORY)


def dcriis_resource_json(handler: BaseHTTPRequestHandler, resource_id: str) -> dict[str, Any]:
    return dcriis_core.dcriis_resource_json(handler, resource_id, INVENTORY)


def dcriis_resource_jsonld(handler: BaseHTTPRequestHandler, resource_id: str) -> dict[str, Any]:
    return dcriis_core.dcriis_resource_jsonld(handler, resource_id, INVENTORY)


def dcriis_resource_html(handler: BaseHTTPRequestHandler, resource_id: str) -> bytes:
    record = dcriis_resource_json(handler, resource_id)
    return dcriis_view.dcriis_resource_html(record, html_page)


def dcriis_annotation_json(handler: BaseHTTPRequestHandler, resource_id: str) -> dict[str, Any]:
    return dcriis_core.dcriis_annotation_json(handler, resource_id, INVENTORY)


def dcriis_npm_thumbnail_bytes(asset_path: str) -> bytes:
    if not asset_path or "\\" in asset_path:
        raise KeyError(asset_path)
    pure = PurePosixPath(asset_path)
    if pure.is_absolute() or ".." in pure.parts or len(pure.parts) < 2:
        raise KeyError(asset_path)

    version = pure.parts[0]
    relative = PurePosixPath(*pure.parts[1:]).as_posix()
    snapshot = dcriis_npm_snapshot()
    allowed = {record["thumbnailPath"] for record in snapshot["records"]}
    if version != snapshot["version"] or relative not in allowed:
        raise KeyError(asset_path)

    path = NPM_SOURCE_ROOT / "snapshots" / version / Path(*pure.parts[1:])
    return path.read_bytes()


def dcriis_conformance_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    bundles = dcriis_source_bundles(handler)
    adapters = [bundle["dataset"]["sourceId"] for bundle in bundles]
    return dcriis_core.dcriis_conformance_json(
        handler,
        INVENTORY,
        {
            "sourceAdapterCount": len(adapters),
            "sourceAdapters": adapters,
        },
    )


def dcriis_review_events() -> list[Any]:
    try:
        return dcriis_reviews.load_reviews(REVIEW_DATA_PATH)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ReviewStoreError("Review store is unavailable") from exc


def dcriis_source_records() -> list[dict[str, Any]]:
    return dcriis_sources.load_naming_index(NAMING_INDEX_PATH)


def dcriis_npm_snapshot() -> dict[str, Any]:
    return dcriis_source_npm.load_snapshot(NPM_SOURCE_ROOT)


def dcriis_source_bundles(
    handler: BaseHTTPRequestHandler,
) -> list[dict[str, Any]]:
    return dcriis_sources.build_source_bundles(
        handler,
        dcriis_core.load_dcriis_records(INVENTORY),
        dcriis_source_records(),
        dcriis_npm_snapshot(),
    )


def dcriis_generated_alignment_assertions(handler: BaseHTTPRequestHandler) -> list[dict[str, Any]]:
    return [
        dict(assertion)
        for bundle in dcriis_source_bundles(handler)
        for assertion in bundle["alignments"]
    ]


def dcriis_alignment_assertions(handler: BaseHTTPRequestHandler) -> list[dict[str, Any]]:
    assertions = dcriis_generated_alignment_assertions(handler)
    return dcriis_reviews.apply_review_state(handler, assertions, dcriis_review_events())


def dcriis_sources_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    return dcriis_sources.sources_json(handler, dcriis_source_bundles(handler))


def dcriis_source_dataset_json(
    handler: BaseHTTPRequestHandler,
    dataset_id: str = dcriis_sources.DATASET_ID,
) -> dict[str, Any]:
    return dcriis_sources.source_dataset_json(
        handler,
        dcriis_source_bundles(handler),
        dataset_id,
    )


def dcriis_source_record_json(
    handler: BaseHTTPRequestHandler,
    dataset_id: str,
    source_id: str | None = None,
) -> dict[str, Any]:
    if source_id is None:
        source_id = dataset_id
        dataset_id = dcriis_sources.DATASET_ID
    bundle = dcriis_sources.source_bundle_by_id(
        dcriis_source_bundles(handler),
        dataset_id,
    )
    return dcriis_sources.source_record_by_id(
        handler,
        bundle["records"],
        source_id,
        dataset_id,
    )


def dcriis_alignments_json(
    handler: BaseHTTPRequestHandler,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return dcriis_sources.alignments_json(
        handler,
        dcriis_alignment_assertions(handler),
        filters,
    )


def dcriis_alignment_json(handler: BaseHTTPRequestHandler, alignment_id: str) -> dict[str, Any]:
    return dcriis_sources.alignment_by_id(dcriis_alignment_assertions(handler), alignment_id)


def dcriis_reviews_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    return dcriis_reviews.reviews_json(handler, dcriis_review_events())


def dcriis_alignment_reviews_json(handler: BaseHTTPRequestHandler, alignment_id: str) -> dict[str, Any]:
    assertion = dcriis_sources.alignment_by_id(
        dcriis_generated_alignment_assertions(handler),
        alignment_id,
    )
    return dcriis_reviews.alignment_reviews_json(
        handler,
        dcriis_review_events(),
        alignment_id,
        assertion["evidenceFingerprint"],
    )


def dcriis_create_review(
    handler: BaseHTTPRequestHandler,
    alignment_id: str,
    payload: Any,
) -> dict[str, str]:
    assertions = dcriis_generated_alignment_assertions(handler)
    assertion = dcriis_sources.alignment_by_id(assertions, alignment_id)
    dcriis_review_events()
    try:
        review = dcriis_reviews.append_review(
            REVIEW_DATA_PATH,
            alignment_id,
            assertion["evidenceFingerprint"],
            payload,
        )
        clear_runtime_caches()
        return review
    except (OSError, json.JSONDecodeError) as exc:
        raise ReviewStoreError("Review store is unavailable") from exc


def dcriis_resource_alignments_json(handler: BaseHTTPRequestHandler, resource_id: str) -> dict[str, Any]:
    dcriis_core.dcriis_record_by_id(resource_id, INVENTORY)
    return dcriis_sources.resource_alignments_json(handler, dcriis_alignment_assertions(handler), resource_id)


def dcriis_graph_source_records(handler: BaseHTTPRequestHandler) -> list[dict[str, Any]]:
    records = []
    for bundle in dcriis_source_bundles(handler):
        dataset = bundle["dataset"]
        dataset_id = dataset["sourceId"]
        for source_record in bundle["records"]:
            public_record = dcriis_sources.source_record_public(
                handler,
                source_record,
                dataset_id,
            )
            if dataset.get("snapshotChecksum"):
                public_record["snapshotChecksum"] = dataset["snapshotChecksum"]
            records.append(public_record)
    return records


def _path_signature(path: Path) -> tuple[str, int | None, int | None]:
    resolved = Path(path).resolve()
    try:
        stat = resolved.stat()
    except OSError:
        return str(resolved), None, None
    return str(resolved), stat.st_mtime_ns, stat.st_size


def _graph_state_key(
    handler: BaseHTTPRequestHandler,
    snapshot: dict[str, Any],
) -> tuple[Any, ...]:
    return (
        app_base(handler),
        _INVENTORY_GENERATION,
        str(Path(NPM_SOURCE_ROOT).resolve()),
        snapshot["version"],
        snapshot["snapshotSha256"],
        _path_signature(NAMING_INDEX_PATH),
        _path_signature(REVIEW_DATA_PATH),
    )


def _dcriis_graph_bundle(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    global _GRAPH_BUNDLE_CACHE, _SHACL_REPORT_CACHE

    snapshot = dcriis_npm_snapshot()
    cache_key = _graph_state_key(handler, snapshot)
    with _RUNTIME_CACHE_LOCK:
        if _GRAPH_BUNDLE_CACHE is not None and _GRAPH_BUNDLE_CACHE[0] == cache_key:
            return _GRAPH_BUNDLE_CACHE[1]

        records = dcriis_core.dcriis_public_records(handler, INVENTORY)
        source_records = dcriis_graph_source_records(handler)
        alignments = dcriis_alignment_assertions(handler)
        graph = dcriis_graph.build_graph(records, alignments, source_records)
        bundle = {
            "cacheKey": cache_key,
            "graph": graph,
            "resourceCount": len(records),
            "sourceRecordCount": len(source_records),
            "alignmentCount": len(alignments),
        }
        _GRAPH_BUNDLE_CACHE = (cache_key, bundle)
        _GRAPH_SERIALIZATION_CACHE.clear()
        _SHACL_REPORT_CACHE = None
        return bundle


def dcriis_rdf_graph(handler: BaseHTTPRequestHandler) -> Any:
    return _dcriis_graph_bundle(handler)["graph"]


def dcriis_graph_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    bundle = _dcriis_graph_bundle(handler)
    graph = bundle["graph"]
    api_base = dcriis_api_base(handler)
    return {
        "@context": f"{api_base}/profile/context.jsonld",
        "id": f"{api_base}/graph",
        "type": "DCRIISGraphService",
        "visualization": f"{app_base(handler)}/dcriis/graph",
        "resourceCount": bundle["resourceCount"],
        "sourceRecordCount": bundle["sourceRecordCount"],
        "alignmentCount": bundle["alignmentCount"],
        "tripleCount": len(graph),
        "store": "RDFLib in-memory graph",
        "readOnly": True,
        "formats": {
            "turtle": f"{api_base}/graph.ttl",
            "jsonld": f"{api_base}/graph.jsonld",
        },
        "sparql": f"{api_base}/sparql",
        "shaclReport": f"{api_base}/shacl-report",
        "profile": f"{api_base}/profile",
    }


def _serialized_graph(handler: BaseHTTPRequestHandler, media_format: str) -> str:
    bundle = _dcriis_graph_bundle(handler)
    cache_key = (bundle["cacheKey"], media_format)
    with _RUNTIME_CACHE_LOCK:
        cached = _GRAPH_SERIALIZATION_CACHE.get(cache_key)
        if cached is not None:
            return cached
        serialized = dcriis_graph.serialize_graph(bundle["graph"], media_format)
        _GRAPH_SERIALIZATION_CACHE[cache_key] = serialized
        return serialized


def dcriis_graph_turtle(handler: BaseHTTPRequestHandler) -> str:
    return _serialized_graph(handler, "turtle")


def dcriis_graph_jsonld(handler: BaseHTTPRequestHandler) -> str:
    return _serialized_graph(handler, "json-ld")


def dcriis_shacl_report_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    global _SHACL_REPORT_CACHE

    bundle = _dcriis_graph_bundle(handler)
    cache_key = (
        bundle["cacheKey"],
        _path_signature(dcriis_core.DCRIIS_PROFILE_SHAPES_PATH),
    )
    with _RUNTIME_CACHE_LOCK:
        if _SHACL_REPORT_CACHE is not None and _SHACL_REPORT_CACHE[0] == cache_key:
            return deepcopy(_SHACL_REPORT_CACHE[1])
        report = dcriis_graph.validate_graph(
            bundle["graph"],
            dcriis_core.load_dcriis_profile_shapes(),
        )
        _SHACL_REPORT_CACHE = (cache_key, report)
        return deepcopy(report)


def dcriis_sparql_json(handler: BaseHTTPRequestHandler, query: str) -> dict[str, Any]:
    return dcriis_graph.execute_readonly_sparql(dcriis_rdf_graph(handler), query)

def dcriis_profile_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    return dcriis_core.dcriis_profile_json(handler)


def dcriis_validation_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    return dcriis_core.dcriis_validation_json(handler, INVENTORY)


def dcriis_profile_context_json() -> dict[str, Any]:
    return dcriis_core.load_dcriis_profile_context()


def dcriis_profile_schema_json() -> dict[str, Any]:
    return dcriis_core.load_dcriis_profile_schema()


def dcriis_profile_shapes() -> str:
    return dcriis_core.load_dcriis_profile_shapes()


def dcriis_home_html(handler: BaseHTTPRequestHandler) -> bytes:
    records = dcriis_core.dcriis_public_records(handler, INVENTORY)
    return dcriis_view.dcriis_home_html(records, html_page)

def dcriis_review_html(handler: BaseHTTPRequestHandler) -> bytes:
    return dcriis_view.dcriis_review_html(dcriis_alignment_assertions(handler), html_page)


def dcriis_graph_html(handler: BaseHTTPRequestHandler) -> bytes:
    return dcriis_graph_view.dcriis_graph_html(html_page)



def info_json(handler: BaseHTTPRequestHandler, item: ImageItem) -> dict[str, Any]:
    width, height = dimensions(item)
    return {
        "@context": "http://iiif.io/api/image/3/context.json",
        "id": iiif_base(handler, item.image_id),
        "type": "ImageService3",
        "protocol": "http://iiif.io/api/image",
        "profile": "level1",
        "width": width,
        "height": height,
        "maxWidth": MAX_OUTPUT_WIDTH,
        "maxHeight": MAX_OUTPUT_HEIGHT,
        "maxArea": MAX_OUTPUT_AREA,
        "extraFormats": ["png"],
        "extraQualities": ["color", "gray"],
        "extraFeatures": ["regionByPct", "sizeByConfinedWh", "sizeByWh"],
    }


def constrained_size(width: int, height: int) -> tuple[int, int]:
    scale = min(
        1.0,
        MAX_OUTPUT_WIDTH / width,
        MAX_OUTPUT_HEIGHT / height,
        math.sqrt(MAX_OUTPUT_AREA / (width * height)),
    )
    return max(1, math.floor(width * scale)), max(1, math.floor(height * scale))


def ensure_output_limits(width: int, height: int) -> None:
    if (
        width > MAX_OUTPUT_WIDTH
        or height > MAX_OUTPUT_HEIGHT
        or width * height > MAX_OUTPUT_AREA
    ):
        raise ValueError("Requested image size exceeds configured limits")


def positive_integer(value: str, parameter: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{parameter} must be a positive integer") from exc
    if parsed < 1:
        raise ValueError(f"{parameter} must be a positive integer")
    return parsed


def resize_image(image: Image.Image, size_spec: str) -> Image.Image:
    width, height = image.size
    if size_spec in {"max", "full"}:
        new_size = constrained_size(width, height)
    elif size_spec.startswith("!"):
        parts = size_spec[1:].split(",", 1)
        if len(parts) != 2:
            raise ValueError("Unsupported IIIF size syntax")
        max_w = positive_integer(parts[0], "Size width")
        max_h = positive_integer(parts[1], "Size height")
        scale = min(max_w / width, max_h / height, 1.0)
        new_size = (
            max(1, round(width * scale)),
            max(1, round(height * scale)),
        )
    elif size_spec.endswith(","):
        new_w = positive_integer(size_spec[:-1], "Size width")
        scale = min(new_w / width, 1.0)
        new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    elif size_spec.startswith(","):
        new_h = positive_integer(size_spec[1:], "Size height")
        scale = min(new_h / height, 1.0)
        new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    elif "," in size_spec:
        width_text, height_text = size_spec.split(",", 1)
        new_size = (
            min(positive_integer(width_text, "Size width"), width),
            min(positive_integer(height_text, "Size height"), height),
        )
    else:
        raise ValueError("Unsupported IIIF size syntax")

    ensure_output_limits(*new_size)
    if new_size == image.size:
        return image.copy()
    return image.resize(new_size, Image.Resampling.LANCZOS)


def crop_region(image: Image.Image, region_spec: str) -> Image.Image:
    if region_spec in {"full", "max"}:
        return image.copy()

    width, height = image.size
    if region_spec == "square":
        side = min(width, height)
        left = (width - side) // 2
        top = (height - side) // 2
        return image.crop((left, top, left + side, top + side))

    if region_spec.startswith("pct:"):
        parts = region_spec[4:].split(",")
        if len(parts) != 4:
            raise ValueError("Percentage region must contain x,y,w,h")
        try:
            x_pct, y_pct, w_pct, h_pct = [float(part) for part in parts]
        except ValueError as exc:
            raise ValueError("Percentage region values must be numbers") from exc
        if not all(math.isfinite(value) for value in (x_pct, y_pct, w_pct, h_pct)):
            raise ValueError("Percentage region values must be finite")
        if x_pct < 0 or y_pct < 0 or x_pct >= 100 or y_pct >= 100:
            raise ValueError("Percentage region origin is outside the image")
        if w_pct <= 0 or h_pct <= 0:
            raise ValueError("Region width and height must be positive")
        left = round(width * x_pct / 100)
        top = round(height * y_pct / 100)
        crop_width = round(width * w_pct / 100)
        crop_height = round(height * h_pct / 100)
    else:
        parts = region_spec.split(",")
        if len(parts) != 4:
            raise ValueError("Pixel region must contain x,y,w,h")
        try:
            left, top, crop_width, crop_height = [int(part) for part in parts]
        except ValueError as exc:
            raise ValueError("Pixel region values must be integers") from exc
        if left < 0 or top < 0:
            raise ValueError("Region origin must be non-negative")

    if crop_width <= 0 or crop_height <= 0:
        raise ValueError("Region width and height must be positive")

    right = min(width, left + crop_width)
    bottom = min(height, top + crop_height)
    if left >= right or top >= bottom:
        raise ValueError("Region is outside the image")
    return image.crop((left, top, right, bottom))


def render_image(item: ImageItem, region: str, size: str, rotation: str, quality_format: str) -> tuple[bytes, str]:
    if "." not in quality_format:
        raise ValueError("Missing image format")

    quality, fmt = quality_format.rsplit(".", 1)
    if rotation not in {"0", "0.0"}:
        raise ValueError("Only 0 degree rotation is supported")

    formats = {
        "jpg": ("JPEG", "image/jpeg"),
        "png": ("PNG", "image/png"),
    }
    if fmt.lower() not in formats:
        raise ValueError("Unsupported IIIF format")
    out_format, media_type = formats[fmt.lower()]

    with Image.open(item.path) as source:
        image = crop_region(source, region)
        image = resize_image(image, size)
        if quality in {"gray", "grey"}:
            image = image.convert("L")
        elif quality in {"default", "color"}:
            image = image.convert("RGB" if out_format == "JPEG" else "RGBA")
        else:
            raise ValueError("Unsupported IIIF quality")
        buffer = BytesIO()
        save_options = {"quality": 90} if out_format == "JPEG" else {}
        image.save(buffer, out_format, **save_options)
        return buffer.getvalue(), media_type


def collection_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    groups = grouped_items()
    return {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": f"{iiif_base(handler)}/collection.json",
        "type": "Collection",
        "label": {"zh-Hans": ["云纹图像 Collection"]},
        "summary": {"zh-Hans": [f"本地云纹图片，共 {len(INVENTORY)} 张。"]},
        "items": [
            {
                "id": f"{iiif_base(handler)}/manifests/{quote(group, safe='')}.json",
                "type": "Manifest",
                "label": {"none": [group]},
                "summary": {"zh-Hans": [f"{len(items)} 张图片"]},
            }
            for group, items in sorted(groups.items())
        ],
    }


def manifest_json(handler: BaseHTTPRequestHandler, group: str) -> dict[str, Any]:
    groups = grouped_items()
    items = groups.get(group)
    if not items:
        raise KeyError(group)

    canvases = []
    for item in items:
        width, height = dimensions(item)
        service_id = iiif_base(handler, item.image_id)
        image_url = f"{service_id}/full/max/0/default.jpg"
        canvas_id = f"{iiif_base(handler)}/canvas/{item.image_id}"
        canvases.append(
            {
                "id": canvas_id,
                "type": "Canvas",
                "label": {"none": [item.label]},
                "width": width,
                "height": height,
                "items": [
                    {
                        "id": f"{canvas_id}/annotation-page",
                        "type": "AnnotationPage",
                        "items": [
                            {
                                "id": f"{canvas_id}/annotation",
                                "type": "Annotation",
                                "motivation": "painting",
                                "target": canvas_id,
                                "body": {
                                    "id": image_url,
                                    "type": "Image",
                                    "format": "image/jpeg",
                                    "width": width,
                                    "height": height,
                                    "service": [info_json(handler, item)],
                                },
                            }
                        ],
                    }
                ],
            }
        )

    return {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": f"{iiif_base(handler)}/manifests/{quote(group, safe='')}.json",
        "type": "Manifest",
        "label": {"none": [f"Cloud / {group}"]},
        "summary": {"zh-Hans": [f"{group} 目录下的云纹图片，共 {len(items)} 张。"]},
        "items": canvases,
    }


class Handler(BaseHTTPRequestHandler):
    def send_body(
        self,
        status: int,
        body: bytes,
        content_type: str,
        headers: dict[str, str] | None = None,
        allow_cors: bool = True,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if allow_cors:
            self.send_header("Access-Control-Allow-Origin", "*")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(
        self,
        payload: Any,
        status: int = 200,
        headers: dict[str, str] | None = None,
        allow_cors: bool = True,
    ) -> None:
        self.send_body(
            status,
            json_bytes(payload),
            "application/json; charset=utf-8",
            headers,
            allow_cors,
        )

    def send_error_json(
        self,
        status: int,
        message: str,
        headers: dict[str, str] | None = None,
        allow_cors: bool = True,
    ) -> None:
        self.send_json({"error": message}, status, headers, allow_cors)

    def send_redirect(self, location: str, status: int = 303) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def read_json_body(self) -> dict[str, Any]:
        content_length = self.headers.get("Content-Length")
        if content_length is None:
            raise ValueError("Content-Length is required")
        try:
            length = int(content_length)
        except ValueError as exc:
            raise ValueError("Content-Length must be an integer") from exc
        if length < 1 or length > MAX_JSON_BODY:
            raise ValueError(f"JSON body must be between 1 and {MAX_JSON_BODY} bytes")

        try:
            body = self.rfile.read(length).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("JSON body must be valid UTF-8") from exc
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise ValueError("Malformed JSON body") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object")
        return payload

    def do_GET(self) -> None:
        request_url = urlsplit(self.path)
        path = request_url.path
        query_params = parse_qs(request_url.query, keep_blank_values=True)
        try:
            if path == "/":
                return self.handle_home()
            if path == "/dcriis":
                return self.handle_dcriis_home()
            if path == "/dcriis/review":
                return self.send_body(200, dcriis_review_html(self), "text/html; charset=utf-8")
            if path == "/dcriis/graph":
                return self.send_body(200, dcriis_graph_html(self), "text/html; charset=utf-8")
            npm_asset_prefix = "/dcriis/source-assets/npm/"
            if path.startswith(npm_asset_prefix):
                asset_path = unquote(path.removeprefix(npm_asset_prefix))
                return self.send_body(
                    200,
                    dcriis_npm_thumbnail_bytes(asset_path),
                    "image/jpeg",
                )
            if path == "/dcriis/api/profile":
                return self.send_json(dcriis_profile_json(self))
            if path == "/dcriis/api/profile/context.jsonld":
                return self.send_json(dcriis_profile_context_json())
            if path == "/dcriis/api/profile/schema.json":
                return self.send_json(dcriis_profile_schema_json())
            if path.startswith("/id/"):
                return self.handle_dcriis_identifier(unquote(path.removeprefix("/id/")))
            if path == "/dcriis/api/profile/shapes.ttl":
                return self.send_body(200, dcriis_profile_shapes().encode("utf-8"), "text/turtle; charset=utf-8")
            if path == "/dcriis/api/validation":
                return self.send_json(dcriis_validation_json(self))
            if path == "/dcriis/api/graph":
                return self.send_json(dcriis_graph_json(self))
            if path == "/dcriis/api/graph.ttl":
                return self.send_body(200, dcriis_graph_turtle(self).encode("utf-8"), "text/turtle; charset=utf-8")
            if path == "/dcriis/api/graph.jsonld":
                return self.send_body(200, dcriis_graph_jsonld(self).encode("utf-8"), "application/ld+json; charset=utf-8")
            if path == "/dcriis/api/shacl-report":
                return self.send_json(dcriis_shacl_report_json(self))
            if path == "/dcriis/api/sparql":
                query = (query_params.get("query") or [""])[0]
                return self.send_body(
                    200,
                    json_bytes(dcriis_sparql_json(self, query)),
                    "application/sparql-results+json; charset=utf-8",
                )
            if path == "/dcriis/api/sources":
                return self.send_json(dcriis_sources_json(self))
            source_prefix = "/dcriis/api/sources/"
            if path.startswith(source_prefix):
                source_parts = path.removeprefix(source_prefix).split("/")
                dataset_id = unquote(source_parts[0])
                if len(source_parts) == 1:
                    return self.send_json(dcriis_source_dataset_json(self, dataset_id))
                if len(source_parts) == 3 and source_parts[1] == "records":
                    return self.send_json(
                        dcriis_source_record_json(
                            self, dataset_id, unquote(source_parts[2])
                        )
                    )
                raise KeyError(path)
            if path == "/dcriis/api/alignments":
                return self.send_json(dcriis_alignments_json(self, query_params))
            if path == "/dcriis/api/reviews":
                return self.send_json(dcriis_reviews_json(self))
            if path.startswith("/dcriis/api/alignments/"):
                if path.endswith("/reviews"):
                    alignment_id = unquote(
                        path.removeprefix("/dcriis/api/alignments/").removesuffix("/reviews")
                    )
                    return self.send_json(dcriis_alignment_reviews_json(self, alignment_id))
                alignment_id = unquote(path.removeprefix("/dcriis/api/alignments/"))
                return self.send_json(dcriis_alignment_json(self, alignment_id))
            if path == "/dcriis/api/resources":
                return self.send_json(dcriis_resources_json(self))
            if path.startswith("/dcriis/api/resources/") and path.endswith("/alignments"):
                resource_id = unquote(
                    path.removeprefix("/dcriis/api/resources/").removesuffix("/alignments").rstrip("/")
                )
                return self.send_json(dcriis_resource_alignments_json(self, resource_id))
            if path.startswith("/dcriis/api/resources/"):
                return self.handle_dcriis_resource(path.removeprefix("/dcriis/api/resources/"))
            if path.startswith("/dcriis/api/annotations/"):
                resource_id = path.removeprefix("/dcriis/api/annotations/")
                return self.send_json(dcriis_annotation_json(self, resource_id))
            if path == "/dcriis/api/conformance":
                return self.send_json(dcriis_conformance_json(self))
            if path.startswith("/view/"):
                return self.handle_view(unquote(path.removeprefix("/view/")))
            if path == "/iiif/3/collection.json":
                return self.send_json(collection_json(self))
            if path.startswith("/iiif/3/manifests/") and path.endswith(".json"):
                group = unquote(path.removeprefix("/iiif/3/manifests/").removesuffix(".json"))
                return self.send_json(manifest_json(self, group))
            if path.startswith("/iiif/3/"):
                return self.handle_image_api(path.removeprefix("/iiif/3/"))
            self.send_error_json(404, "Not found")
        except KeyError:
            self.send_error_json(404, "Unknown image or manifest")
        except ReviewStoreError as exc:
            self.log_error("Review store failure: %s", exc.__cause__ or exc)
            self.send_error_json(500, "Review store is unavailable")
        except ValueError as exc:
            self.send_error_json(400, str(exc))
        except dcriis_source_npm.SourceSnapshotError as exc:
            self.log_error("Source snapshot failure: %s", exc)
            self.send_json(
                {
                    "error": "Source snapshot is unavailable",
                    "code": "source_snapshot_error",
                    "source": exc.dataset_id,
                },
                500,
            )

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        alignment_prefix = "/dcriis/api/alignments/"
        if not path.startswith(alignment_prefix) or not path.endswith("/reviews"):
            return self.send_error_json(404, "Not found")

        request_error = review_request_error(self)
        if request_error:
            status, message, headers = request_error
            return self.send_error_json(
                status,
                message,
                headers=headers,
                allow_cors=False,
            )

        alignment_id = unquote(
            path.removeprefix(alignment_prefix).removesuffix("/reviews")
        )
        try:
            payload = self.read_json_body()
            review = dcriis_create_review(self, alignment_id, payload)
            self.send_json(review, 201, allow_cors=False)
            self.log_message(
                "Review recorded: alignment=%s status=%s event=%s",
                alignment_id,
                review["status"],
                review["id"],
            )
        except KeyError:
            self.send_error_json(404, "Unknown alignment", allow_cors=False)
        except ReviewStoreError as exc:
            self.log_error("Review store failure: %s", exc.__cause__ or exc)
            self.send_error_json(500, "Review store is unavailable", allow_cors=False)
        except ValueError as exc:
            self.send_error_json(400, str(exc), allow_cors=False)
        except dcriis_source_npm.SourceSnapshotError as exc:
            self.log_error("Source snapshot failure: %s", exc)
            self.send_json(
                {
                    "error": "Source snapshot is unavailable",
                    "code": "source_snapshot_error",
                    "source": exc.dataset_id,
                },
                500,
                allow_cors=False,
            )

    def handle_home(self) -> None:
        groups = grouped_items()
        cards = []
        for group, items in sorted(groups.items()):
            first = items[0]
            identifier = encode_iiif_identifier(first.image_id)
            thumb = f"/iiif/3/{identifier}/full/400,/0/default.jpg"
            cards.append(
                f"""<a class="card" href="/view/{quote(group, safe='')}">
  <img class="thumb" src="{thumb}" alt="">
  <div class="meta"><div class="name">{group}</div><div class="sub">{len(items)} images</div></div>
</a>"""
            )
        body = f"""<header>
  <h1>云纹 IIIF 本地展陈</h1>
  <p>源目录：<code>{SOURCE_DIR}</code>。Collection：<code>/iiif/3/collection.json</code></p>
  <div class="toolbar"><a class="button" href="/iiif/3/collection.json">IIIF Collection JSON</a></div>
</header>
<main><section class="grid">{''.join(cards)}</section></main>"""
        self.send_body(200, html_page("云纹 IIIF 本地展陈", body), "text/html; charset=utf-8")

    def handle_view(self, group: str) -> None:
        items = grouped_items().get(group)
        if not items:
            raise KeyError(group)
        manifest_url = f"/iiif/3/manifests/{quote(group, safe='')}.json"
        cards = []
        for item in items:
            identifier = encode_iiif_identifier(item.image_id)
            thumb = f"/iiif/3/{identifier}/full/400,/0/default.jpg"
            info = f"/iiif/3/{identifier}/info.json"
            full = f"/iiif/3/{identifier}/full/max/0/default.jpg"
            width, height = dimensions(item)
            cards.append(
                f"""<a class="card" href="{full}">
  <img class="thumb" src="{thumb}" alt="">
  <div class="meta"><div class="name">{item.label}</div><div class="sub">{width} x {height} · <span>{item.rel_path}</span></div><div class="sub">info.json: {info}</div></div>
</a>"""
            )
        body = f"""<header>
  <h1>Cloud / {group}</h1>
  <p>{len(items)} 张图片。Manifest：<code>{manifest_url}</code></p>
  <div class="toolbar"><a class="button" href="/">返回目录</a><a class="button" href="{manifest_url}">IIIF Manifest JSON</a></div>
</header>
<main><section class="grid">{''.join(cards)}</section></main>"""
        self.send_body(200, html_page(f"Cloud / {group}", body), "text/html; charset=utf-8")

    def handle_dcriis_resource(self, resource_path: str) -> None:
        if resource_path.endswith(".jsonld"):
            resource_id = resource_path.removesuffix(".jsonld")
            return self.send_body(200, json_bytes(dcriis_resource_jsonld(self, resource_id)), "application/ld+json; charset=utf-8")
        return self.send_json(dcriis_resource_json(self, resource_path))

    def handle_dcriis_home(self) -> None:
        self.send_body(200, dcriis_home_html(self), "text/html; charset=utf-8")

    def handle_dcriis_identifier(self, resource_id: str) -> None:
        media_type = dcriis_core.negotiate_resource_media_type(self.headers.get("Accept"))
        headers = {
            "Vary": "Accept",
            "Link": f'<{dcriis_api_base(self)}/profile>; rel="profile"',
        }
        if media_type is None:
            return self.send_body(
                406,
                json_bytes({"error": "No acceptable representation is available"}),
                "application/json; charset=utf-8",
                headers,
            )
        if media_type == "application/ld+json":
            return self.send_body(
                200,
                json_bytes(dcriis_resource_jsonld(self, resource_id)),
                "application/ld+json; charset=utf-8",
                headers,
            )
        if media_type == "application/json":
            return self.send_body(
                200,
                json_bytes(dcriis_resource_json(self, resource_id)),
                "application/json; charset=utf-8",
                headers,
            )
        return self.send_body(
            200,
            dcriis_resource_html(self, resource_id),
            "text/html; charset=utf-8",
            headers,
        )

    def handle_image_api(self, rest: str) -> None:
        service_id = unquote(rest.rstrip("/"))
        if service_id in INVENTORY:
            return self.send_redirect(f"{iiif_base(self, service_id)}/info.json")

        if rest.endswith("/info.json"):
            image_id = unquote(rest.removesuffix("/info.json"))
            return self.send_body(
                200,
                json_bytes(info_json(self, INVENTORY[image_id])),
                IIIF_INFO_MEDIA_TYPE,
            )

        parts = rest.split("/")
        if len(parts) < 5:
            raise ValueError("Expected /iiif/3/{identifier}/{region}/{size}/{rotation}/{quality}.{format}")
        image_id = unquote("/".join(parts[:-4]))
        region, size, rotation, quality_format = parts[-4:]
        body, media_type = render_image(
            INVENTORY[image_id], region, size, rotation, quality_format
        )
        self.send_body(200, body, media_type)

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"{self.address_string()} - {fmt % args}")


def main() -> None:
    try:
        configure_source(SOURCE_DIR, NAMING_INDEX_PATH)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc)) from exc

    print(f"Serving {len(INVENTORY)} images from {SOURCE_DIR}")
    print(f"Open http://{HOST}:{PORT}/")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
