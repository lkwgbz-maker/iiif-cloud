from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from threading import Lock
from typing import Any, Mapping

from PIL import Image


DATASET_ID = "national-palace-museum-iiif"
EXPECTED_RECORD_COUNT = 10
_VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

_SNAPSHOT_CACHE_LOCK = Lock()
_SNAPSHOT_CACHE: dict[Path, tuple[tuple[str, str], dict[str, Any]]] = {}


def clear_snapshot_cache(root: Path | None = None) -> None:
    with _SNAPSHOT_CACHE_LOCK:
        if root is None:
            _SNAPSHOT_CACHE.clear()
        else:
            _SNAPSHOT_CACHE.pop(Path(root).resolve(), None)


class SourceSnapshotError(RuntimeError):
    def __init__(self, message: str, *, dataset_id: str = DATASET_ID):
        super().__init__(message)
        self.dataset_id = dataset_id


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_json(path: Path, label: str) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SourceSnapshotError(f"Invalid {label}") from exc


def _safe_relative_path(value: Any) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise SourceSnapshotError("Snapshot file path is invalid")
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts:
        raise SourceSnapshotError("Snapshot file path is unsafe")
    return Path(*pure.parts)


def _require_sha256(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _SHA256_PATTERN.fullmatch(value):
        raise SourceSnapshotError(f"{label} must be a lowercase SHA-256")
    return value


def _validate_record(
    record: Any,
    snapshot_dir: Path,
    version: str,
    file_index: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise SourceSnapshotError("Normalized NPM record must be an object")
    required = {
        "sourceId",
        "cid",
        "department",
        "sourceIdentifier",
        "preferredLabelZh",
        "preferredLabel",
        "objectType",
        "temporalCoverage",
        "temporalRange",
        "dimensions",
        "descriptionZh",
        "sourceRecord",
        "iiifManifest",
        "iiifImageService",
        "canvasId",
        "imageWidth",
        "imageHeight",
        "thumbnailPath",
        "rights",
        "attribution",
        "snapshotVersion",
        "sourceHtmlSha256",
        "manifestSha256",
        "fetchedAt",
    }
    missing = sorted(required.difference(record))
    if missing:
        raise SourceSnapshotError(f"NPM record is missing fields: {', '.join(missing)}")

    cid = record["cid"]
    if not isinstance(cid, str) or not cid.isdigit():
        raise SourceSnapshotError("NPM CID must contain digits only")
    if record["sourceId"] != f"npm-U-{cid}" or record["department"] != "U":
        raise SourceSnapshotError(f"NPM record identity is inconsistent for CID {cid}")
    if record["snapshotVersion"] != version:
        raise SourceSnapshotError(f"NPM snapshot version mismatch for CID {cid}")

    for field in ("sourceRecord", "iiifManifest", "iiifImageService", "canvasId", "rights"):
        if not isinstance(record[field], str) or not record[field].startswith("https://"):
            raise SourceSnapshotError(f"NPM {field} must be an HTTPS URI for CID {cid}")

    temporal_range = record["temporalRange"]
    if (
        not isinstance(temporal_range, list)
        or len(temporal_range) != 2
        or not all(isinstance(value, int) for value in temporal_range)
        or temporal_range[0] >= temporal_range[1]
    ):
        raise SourceSnapshotError(f"NPM temporal range is invalid for CID {cid}")

    detail_rel = f"records/{cid}/detail.html"
    manifest_rel = f"records/{cid}/manifest.json"
    thumbnail_rel = record["thumbnailPath"]
    for relative in (detail_rel, manifest_rel, thumbnail_rel):
        if relative not in file_index:
            raise SourceSnapshotError(f"Snapshot manifest omits {relative}")

    if record["sourceHtmlSha256"] != file_index[detail_rel]["sha256"]:
        raise SourceSnapshotError(f"Detail checksum mismatch for CID {cid}")
    if record["manifestSha256"] != file_index[manifest_rel]["sha256"]:
        raise SourceSnapshotError(f"Manifest checksum mismatch for CID {cid}")

    if (
        not isinstance(record["imageWidth"], int)
        or not isinstance(record["imageHeight"], int)
        or record["imageWidth"] < 1
        or record["imageHeight"] < 1
    ):
        raise SourceSnapshotError(f"NPM image dimensions are invalid for CID {cid}")

    thumbnail_path = snapshot_dir / _safe_relative_path(thumbnail_rel)
    try:
        with Image.open(thumbnail_path) as image:
            image.verify()
    except (OSError, ValueError) as exc:
        raise SourceSnapshotError(f"NPM thumbnail is invalid for CID {cid}") from exc

    return dict(record)



class _TextCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tokens: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._ignored_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._ignored_depth:
            self._ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._ignored_depth:
            return
        value = " ".join(data.split())
        if value:
            self.tokens.append(value)


_DETAIL_LABELS = {"文物統一編號", "品名", "分類", "時代", "尺寸", "說明"}


def _value_after(tokens: list[str], label: str, offset: int = 1) -> str:
    for index, token in enumerate(tokens):
        if token == label and index + offset < len(tokens):
            return tokens[index + offset]
        if token.startswith(label):
            value = token[len(label) :].strip(" ：:")
            if value and offset == 1:
                return value
    raise SourceSnapshotError(f"NPM detail page is missing {label}")

def _optional_value_after(tokens: list[str], label: str) -> str:
    try:
        return _value_after(tokens, label)
    except SourceSnapshotError:
        return ""



def parse_detail_html(html: str) -> dict[str, str]:
    if not isinstance(html, str) or not html.strip():
        raise SourceSnapshotError("NPM detail HTML is empty")
    collector = _TextCollector()
    collector.feed(html)
    tokens = collector.tokens
    title_zh = _value_after(tokens, "品名")
    try:
        title_index = tokens.index("品名")
    except ValueError as exc:
        raise SourceSnapshotError("NPM detail page is missing 品名") from exc
    title_en = ""
    if title_index + 2 < len(tokens) and tokens[title_index + 2] not in _DETAIL_LABELS:
        title_en = tokens[title_index + 2]

    temporal_coverage = _optional_value_after(tokens, "時代")
    period_year_text = ""
    try:
        period_index = tokens.index("時代")
        candidate = tokens[period_index + 2]
        if candidate not in _DETAIL_LABELS:
            period_year_text = candidate
    except (ValueError, IndexError):
        pass

    return {
        "sourceIdentifier": _value_after(tokens, "文物統一編號"),
        "preferredLabelZh": title_zh,
        "preferredLabel": title_en,
        "objectType": _optional_value_after(tokens, "分類"),
        "temporalCoverage": temporal_coverage,
        "periodYearText": period_year_text,
        "dimensions": _optional_value_after(tokens, "尺寸"),
        "descriptionZh": _optional_value_after(tokens, "說明"),
    }


def _metadata_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("@value", "value", "en", "zh", "none"):
            candidate = value.get(key)
            if isinstance(candidate, str):
                return candidate.strip()
            if isinstance(candidate, list) and candidate:
                return str(candidate[0]).strip()
    if isinstance(value, list) and value:
        return _metadata_value(value[0])
    return ""


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.isdigit():
        parsed = int(value)
        return parsed if parsed > 0 else None
    return None
def parse_manifest(document: Any) -> dict[str, Any]:
    if not isinstance(document, dict):
        raise SourceSnapshotError("NPM IIIF manifest must be an object")
    manifest_type = document.get("@type") or document.get("type")
    if manifest_type not in {"sc:Manifest", "Manifest"}:
        raise SourceSnapshotError("NPM IIIF response is not a supported Manifest")

    metadata = {}
    for item in document.get("metadata", []):
        if isinstance(item, dict):
            label = _metadata_value(item.get("label"))
            value = _metadata_value(item.get("value"))
            if label and value:
                metadata[label] = value

    try:
        canvas = document["sequences"][0]["canvases"][0]
        resource = canvas["images"][0]["resource"]
        service = resource["service"]
    except (KeyError, IndexError, TypeError) as exc:
        raise SourceSnapshotError("NPM IIIF manifest has no usable Canvas image") from exc
    if isinstance(service, list):
        service = service[0] if service else None
    if not isinstance(service, dict):
        raise SourceSnapshotError("NPM IIIF image service is missing")
    service_id = service.get("@id") or service.get("id")
    canvas_id = canvas.get("@id") or canvas.get("id")
    width = _positive_int(canvas.get("width"))
    height = _positive_int(canvas.get("height"))
    if not isinstance(service_id, str) or not service_id.startswith("https://"):
        raise SourceSnapshotError("NPM IIIF image service must use HTTPS")
    if not isinstance(canvas_id, str) or not canvas_id.startswith("https://"):
        raise SourceSnapshotError("NPM IIIF Canvas must use HTTPS")
    if width is None or height is None:
        raise SourceSnapshotError("NPM IIIF Canvas dimensions are invalid")

    return {
        "id": document.get("@id") or document.get("id"),
        "type": manifest_type,
        "preferredLabelZh": metadata.get("Chinese Title", ""),
        "preferredLabel": metadata.get("English Title", ""),
        "temporalCoverage": metadata.get("Time", ""),
        "canvasId": canvas_id,
        "imageWidth": width,
        "imageHeight": height,
        "iiifImageService": service_id.rstrip("/"),
        "license": _metadata_value(document.get("license")),
    }


def _snapshot_pointer(root: Path) -> tuple[str, str]:
    pointer = _load_json(root / "current.json", "NPM snapshot pointer")
    if not isinstance(pointer, dict):
        raise SourceSnapshotError("NPM snapshot pointer must be an object")

    version = pointer.get("version")
    if not isinstance(version, str) or not _VERSION_PATTERN.fullmatch(version):
        raise SourceSnapshotError("NPM snapshot version is unsafe")
    expected_snapshot_hash = _require_sha256(
        pointer.get("snapshotSha256"),
        "NPM snapshot pointer hash",
    )
    return version, expected_snapshot_hash


def _load_snapshot_uncached(
    root: Path,
    version: str,
    expected_snapshot_hash: str,
) -> dict[str, Any]:
    snapshot_dir = root / "snapshots" / version
    snapshot_path = snapshot_dir / "snapshot.json"
    if _sha256(snapshot_path) != expected_snapshot_hash:
        raise SourceSnapshotError("NPM snapshot pointer checksum mismatch")

    snapshot = _load_json(snapshot_path, "NPM snapshot metadata")
    if not isinstance(snapshot, dict):
        raise SourceSnapshotError("NPM snapshot metadata must be an object")
    if snapshot.get("datasetId") != DATASET_ID or snapshot.get("version") != version:
        raise SourceSnapshotError("NPM snapshot identity is inconsistent")
    if snapshot.get("recordCount") != EXPECTED_RECORD_COUNT:
        raise SourceSnapshotError("NPM snapshot must contain exactly ten records")

    entries = snapshot.get("files")
    if not isinstance(entries, list):
        raise SourceSnapshotError("NPM snapshot files must be an array")
    file_index: dict[str, Mapping[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise SourceSnapshotError("NPM snapshot file entry must be an object")
        relative_value = entry.get("path")
        relative = _safe_relative_path(relative_value)
        relative_key = PurePosixPath(*relative.parts).as_posix()
        if relative_key in file_index:
            raise SourceSnapshotError(f"Duplicate snapshot path: {relative_key}")
        expected_hash = _require_sha256(
            entry.get("sha256"),
            f"Snapshot file hash for {relative_key}",
        )
        path = snapshot_dir / relative
        try:
            actual_size = path.stat().st_size
        except OSError as exc:
            raise SourceSnapshotError(f"Snapshot file is missing: {relative_key}") from exc
        if entry.get("bytes") != actual_size or _sha256(path) != expected_hash:
            raise SourceSnapshotError(f"Snapshot file checksum mismatch: {relative_key}")
        file_index[relative_key] = entry

    if "normalized_records.json" not in file_index:
        raise SourceSnapshotError("Snapshot manifest omits normalized_records.json")
    records_document = _load_json(
        snapshot_dir / "normalized_records.json",
        "normalized NPM records",
    )
    if not isinstance(records_document, list) or len(records_document) != EXPECTED_RECORD_COUNT:
        raise SourceSnapshotError("Normalized NPM records must contain exactly ten items")

    records = [
        _validate_record(record, snapshot_dir, version, file_index)
        for record in records_document
    ]
    cids = [record["cid"] for record in records]
    source_ids = [record["sourceId"] for record in records]
    if len(set(cids)) != EXPECTED_RECORD_COUNT or len(set(source_ids)) != EXPECTED_RECORD_COUNT:
        raise SourceSnapshotError("NPM snapshot contains duplicate record identities")

    return {
        "datasetId": DATASET_ID,
        "version": version,
        "fetchedAt": snapshot.get("fetchedAt"),
        "snapshotSha256": expected_snapshot_hash,
        "records": records,
    }


def load_snapshot(root: Path) -> dict[str, Any]:
    root = Path(root).resolve()
    version, expected_snapshot_hash = _snapshot_pointer(root)
    cache_key = (version, expected_snapshot_hash)

    with _SNAPSHOT_CACHE_LOCK:
        cached = _SNAPSHOT_CACHE.get(root)
        if cached is not None and cached[0] == cache_key:
            return deepcopy(cached[1])

        snapshot = _load_snapshot_uncached(root, version, expected_snapshot_hash)
        _SNAPSHOT_CACHE[root] = (cache_key, snapshot)
        return deepcopy(snapshot)

def load_snapshot_from_directory_for_refresh(
    snapshot_dir: Path,
    snapshot: Mapping[str, Any],
    *,
    expected_version: str,
) -> list[dict[str, Any]]:
    snapshot_dir = Path(snapshot_dir)
    if (
        snapshot.get("datasetId") != DATASET_ID
        or snapshot.get("version") != expected_version
        or snapshot.get("recordCount") != EXPECTED_RECORD_COUNT
    ):
        raise SourceSnapshotError("Unpublished NPM snapshot identity is inconsistent")
    entries = snapshot.get("files")
    if not isinstance(entries, list):
        raise SourceSnapshotError("Unpublished NPM snapshot files must be an array")

    file_index: dict[str, Mapping[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise SourceSnapshotError("Unpublished NPM file entry must be an object")
        relative = _safe_relative_path(entry.get("path"))
        relative_key = PurePosixPath(*relative.parts).as_posix()
        if relative_key in file_index:
            raise SourceSnapshotError(f"Duplicate snapshot path: {relative_key}")
        expected_hash = _require_sha256(
            entry.get("sha256"),
            f"Snapshot file hash for {relative_key}",
        )
        path = snapshot_dir / relative
        try:
            actual_size = path.stat().st_size
        except OSError as exc:
            raise SourceSnapshotError(
                f"Unpublished snapshot file is missing: {relative_key}"
            ) from exc
        if entry.get("bytes") != actual_size or _sha256(path) != expected_hash:
            raise SourceSnapshotError(
                f"Unpublished snapshot checksum mismatch: {relative_key}"
            )
        file_index[relative_key] = entry

    if "normalized_records.json" not in file_index:
        raise SourceSnapshotError(
            "Unpublished snapshot omits normalized_records.json"
        )
    records_document = _load_json(
        snapshot_dir / "normalized_records.json",
        "unpublished normalized NPM records",
    )
    if not isinstance(records_document, list) or len(records_document) != EXPECTED_RECORD_COUNT:
        raise SourceSnapshotError(
            "Unpublished normalized NPM records must contain exactly ten items"
        )
    records = [
        _validate_record(record, snapshot_dir, expected_version, file_index)
        for record in records_document
    ]
    if len({record["cid"] for record in records}) != EXPECTED_RECORD_COUNT:
        raise SourceSnapshotError("Unpublished NPM snapshot contains duplicate CIDs")
    return records


ALIGNMENT_METHOD = "controlled-motif-and-period-match-v1"
RULE_VERSION = "1"
RELATED_MOTIF = "https://example.org/dcriis/core#relatedMotif"
LOCAL_PERIOD_RANGES = {
    "ChunqiuZhanguo": (-770, -221),
    "Zhanguo": (-475, -221),
    "ZhanguoWanqi": (-300, -221),
    "Qin": (-221, -206),
    "Han": (-206, 220),
    "Tang": (618, 907),
    "Beisong": (960, 1127),
    "Yuan": (1271, 1368),
    "Ming": (1368, 1644),
    "Qing": (1644, 1912),
}
GENERAL_MOTIF_TERMS = (
    "雲紋",
    "云纹",
    "雲飾",
    "云饰",
    "cloud pattern",
    "cloud decoration",
    "cloud band",
    "cloud motif",
)
SUBTYPE_MOTIF_TERMS = {
    "interlocking-hooked": ("勾雲", "勾云", "勾連", "interlocking", "interlaced"),
    "triangular": ("三角雲", "三角云", "triangular cloud"),
    "ruyi": ("如意雲", "如意云", "ruyi-cloud", "ruyi cloud"),
    "coiling": ("盤雲", "盘云", "coiling cloud"),
}
_MATCH_FIELDS = (
    "preferredLabelZh",
    "preferredLabel",
    "label",
    "labelZh",
    "subject",
    "subjectZh",
    "semanticTags",
    "semanticTagsZh",
    "visualElements",
    "visualElementsZh",
    "descriptionZh",
)
_SUBTYPE_MATCH_FIELDS = tuple(
    field for field in _MATCH_FIELDS
    if field not in {"visualElements", "visualElementsZh"}
)


def _normalize_term(value: str) -> str:
    return " ".join(value.casefold().replace("-", " ").split())


def _record_text(
    record: Mapping[str, Any],
    fields: tuple[str, ...] = _MATCH_FIELDS,
) -> str:
    explicit = record.get("motifTerms")
    values = explicit if isinstance(explicit, (list, tuple)) else None
    if values is None:
        values = []
        for field in fields:
            value = record.get(field)
            if isinstance(value, str):
                values.append(value)
            elif isinstance(value, (list, tuple)):
                values.extend(item for item in value if isinstance(item, str))
    return _normalize_term(" ".join(item for item in values if isinstance(item, str)))


def _motif_matches(record: Mapping[str, Any]) -> dict[str, Any]:
    text = _record_text(record)
    subtype_text = _record_text(record, _SUBTYPE_MATCH_FIELDS)
    general = sorted(
        term for term in GENERAL_MOTIF_TERMS if _normalize_term(term) in text
    )
    subtypes = {}
    for group, terms in SUBTYPE_MOTIF_TERMS.items():
        matched = sorted(
            term for term in terms if _normalize_term(term) in subtype_text
        )
        if matched:
            subtypes[group] = matched
    return {"general": general, "subtypes": subtypes}


def _temporal_range(record: Mapping[str, Any]) -> tuple[int, int] | None:
    value = record.get("temporalRange")
    if (
        isinstance(value, (list, tuple))
        and len(value) == 2
        and all(isinstance(item, int) and not isinstance(item, bool) for item in value)
        and value[0] < value[1]
    ):
        return value[0], value[1]
    return LOCAL_PERIOD_RANGES.get(record.get("period"))


def ranges_overlap(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return max(left[0], right[0]) < min(left[1], right[1])


def _match_details(
    local_record: Mapping[str, Any],
    source_record: Mapping[str, Any],
) -> dict[str, Any] | None:
    local_matches = _motif_matches(local_record)
    source_matches = _motif_matches(source_record)
    shared_subtypes = sorted(
        set(local_matches["subtypes"]).intersection(source_matches["subtypes"])
    )
    local_range = _temporal_range(local_record)
    source_range = _temporal_range(source_record)
    overlap = bool(
        local_range is not None
        and source_range is not None
        and ranges_overlap(local_range, source_range)
    )

    if shared_subtypes and overlap:
        confidence = 0.90
        explanation = "A controlled motif subtype matches and the half-open temporal ranges overlap."
    elif local_matches["general"] and source_matches["general"] and overlap:
        confidence = 0.80
        explanation = "A general cloud term matches and the half-open temporal ranges overlap."
    elif shared_subtypes and source_range is None:
        confidence = 0.65
        explanation = "A controlled motif subtype matches while the source period is unknown."
    else:
        return None

    matched_terms = sorted(
        set(local_matches["general"])
        | set(source_matches["general"])
        | {
            term
            for group in shared_subtypes
            for term in (
                local_matches["subtypes"][group]
                + source_matches["subtypes"][group]
            )
        }
    )
    return {
        "confidence": confidence,
        "matchedTerms": matched_terms,
        "matchedSubtypeGroups": shared_subtypes,
        "localRange": list(local_range) if local_range is not None else None,
        "sourceRange": list(source_range) if source_range is not None else None,
        "temporalOverlap": overlap,
        "scoringExplanation": explanation,
    }


def score_candidate(
    local_record: Mapping[str, Any],
    source_record: Mapping[str, Any],
) -> float | None:
    details = _match_details(local_record, source_record)
    return None if details is None else details["confidence"]


def build_mapping_facts(
    resources: list[Mapping[str, Any]],
    snapshot: Mapping[str, Any],
) -> list[dict[str, Any]]:
    facts = []
    for resource in resources:
        candidates = []
        for source in snapshot["records"]:
            details = _match_details(resource, source)
            if details is None:
                continue
            candidates.append((details, source))

        candidates.sort(key=lambda item: (-item[0]["confidence"], item[1]["sourceId"]))
        for details, source in candidates[:2]:
            resource_id = resource["id"]
            source_id = source["sourceId"]
            facts.append(
                {
                    "datasetId": DATASET_ID,
                    "alignmentId": f"{DATASET_ID}--{resource_id}--{source_id}",
                    "resourceId": resource_id,
                    "sourceId": source_id,
                    "predicate": RELATED_MOTIF,
                    "method": ALIGNMENT_METHOD,
                    "confidence": details["confidence"],
                    "creatorName": "DCRIIS NPM controlled motif adapter",
                    "created": snapshot.get("fetchedAt"),
                    "canonicalSubject": f"dcriis-resource:{resource_id}",
                    "canonicalObject": source["sourceRecord"],
                    "evidence": {
                        "ruleVersion": RULE_VERSION,
                        "sourceRow": int(source["cid"]),
                        "matchedFields": ["controlledMotifTerm", "temporalRange"],
                        "sourceValues": {
                            "id": source_id,
                            "preferredLabel": source.get("preferredLabel"),
                            "preferredLabelZh": source.get("preferredLabelZh"),
                            "sourceIdentifier": source.get("sourceIdentifier"),
                            "objectType": source.get("objectType"),
                            "temporalCoverage": source.get("temporalCoverage"),
                            "sourceRecord": source.get("sourceRecord"),
                            "iiifManifest": source.get("iiifManifest"),
                            "attribution": source.get("attribution"),
                            "thumbnailPath": source.get("thumbnailPath"),
                            "snapshotVersion": snapshot.get("version"),
                            "fullImage": "",
                            "detailImage": "",
                        },
                        "localValues": {
                            "id": resource_id,
                            "preferredLabel": resource.get("preferredLabel") or resource.get("label"),
                            "preferredLabelZh": resource.get("preferredLabelZh"),
                            "temporalCoverage": resource.get("temporalCoverage") or resource.get("period"),
                            "temporalCoverageZh": resource.get("temporalCoverageZh"),
                            "detailImagePath": resource.get("detailImagePath"),
                            "region": resource.get("region", "full"),
                        },
                        "matchedTerms": details["matchedTerms"],
                        "matchedSubtypeGroups": details["matchedSubtypeGroups"],
                        "temporalEvidence": {
                            "localLabel": resource.get("temporalCoverage") or resource.get("period"),
                            "localRange": details["localRange"],
                            "sourceLabel": source.get("temporalCoverage"),
                            "sourceRange": details["sourceRange"],
                            "overlap": details["temporalOverlap"],
                        },
                        "scoringExplanation": details["scoringExplanation"],
                        "sourceSnapshotVersion": snapshot.get("version"),
                        "sourceSnapshotChecksum": snapshot.get("snapshotSha256"),
                        "sourceSnapshot": snapshot.get("version"),
                        "sourceChecksum": snapshot.get("snapshotSha256"),
                        "sourceHtmlChecksum": source.get("sourceHtmlSha256"),
                        "sourceManifestChecksum": source.get("manifestSha256"),
                        "sourceRecord": source["sourceRecord"],
                        "iiifManifest": source["iiifManifest"],
                        "iiifImageService": source["iiifImageService"],
                        "thumbnailPath": source["thumbnailPath"],
                        "rights": source["rights"],
                        "attribution": source["attribution"],
                        "localIdentifier": resource.get("identifier", resource_id),
                        "sourceIdentifier": source["sourceIdentifier"],
                        "scopeNote": (
                            "Related decorative motif candidate; no object identity "
                            "or visual identity is asserted."
                        ),
                    },
                }
            )
    return sorted(
        facts,
        key=lambda item: (item["resourceId"], -item["confidence"], item["sourceId"]),
    )
