from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import ssl
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import dcriis_source_npm


USER_AGENT = "DCRIIS-Core-MVP/0.2 (+local research interoperability demo)"
MAX_ATTEMPTS = 3
REQUEST_DELAY_SECONDS = 1.0
TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
PARSER_VERSION = "npm-html-iiif-v1"

PERIOD_RANGES = {
    "戰國晚期至西漢早期": [-275, -140],
    "戰國": [-475, -221],
    "戰國晚期至西漢": [-300, 9],
    "漢": [-206, 220],
    "南宋至元": [1127, 1368],
    "明晚期": [1500, 1644],
    "清": [1644, 1912],
    "清晚期至民國早期": [1850, 1930],
}


@dataclass(frozen=True)
class FetchResponse:
    url: str
    body: bytes
    status: int
    content_type: str
    retrieved_at: str


def npm_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if hasattr(ssl, "VERIFY_X509_STRICT"):
        context.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return context


class SequentialFetcher:
    def __init__(
        self,
        delay_seconds: float = REQUEST_DELAY_SECONDS,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self.delay_seconds = delay_seconds
        self.ssl_context = ssl_context or npm_ssl_context()
        self._last_request_at: float | None = None

    def _wait(self) -> None:
        if self._last_request_at is not None:
            remaining = self.delay_seconds - (time.monotonic() - self._last_request_at)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_at = time.monotonic()

    def fetch(self, url: str) -> FetchResponse:
        last_error: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._wait()
            request = Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/json,image/jpeg,image/png;q=0.9,*/*;q=0.1",
                },
            )
            try:
                with urlopen(request, timeout=45, context=self.ssl_context) as response:
                    return FetchResponse(
                        url=url,
                        body=response.read(),
                        status=int(response.status),
                        content_type=response.headers.get_content_type(),
                        retrieved_at=_utc_now(),
                    )
            except HTTPError as exc:
                last_error = exc
                if exc.code not in TRANSIENT_STATUS_CODES or attempt == MAX_ATTEMPTS:
                    break
            except (URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt == MAX_ATTEMPTS:
                    break
        raise dcriis_source_npm.SourceSnapshotError(
            f"NPM request failed after {MAX_ATTEMPTS} attempts: {url}"
        ) from last_error


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _version_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _write_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value)


def _write_json(path: Path, value: Any) -> None:
    _write_bytes(
        path,
        (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    )


def _thumbnail_url(service_id: str) -> str:
    return f"{service_id.rstrip('/')}/full/400,/0/default.jpg"


def _require_content_type(response: FetchResponse, prefix: str, label: str) -> None:
    if response.status != 200 or not response.content_type.startswith(prefix):
        raise dcriis_source_npm.SourceSnapshotError(
            f"Unexpected {label} response: HTTP {response.status} {response.content_type}"
        )


def _file_entry(
    snapshot_dir: Path,
    relative: str,
    response: FetchResponse | None = None,
) -> dict[str, Any]:
    path = snapshot_dir / Path(relative)
    entry: dict[str, Any] = {
        "path": relative,
        "sha256": _sha256_bytes(path.read_bytes()),
        "bytes": path.stat().st_size,
    }
    if response is not None:
        entry.update(
            {
                "requestUrl": response.url,
                "httpStatus": response.status,
                "contentType": response.content_type,
                "retrievedAt": response.retrieved_at,
                "parserVersion": PARSER_VERSION,
            }
        )
    return entry


def _period_range(label: str) -> list[int]:
    try:
        return PERIOD_RANGES[label]
    except KeyError as exc:
        raise dcriis_source_npm.SourceSnapshotError(
            f"Unmapped NPM period: {label}"
        ) from exc


def _load_catalog(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise dcriis_source_npm.SourceSnapshotError("Invalid NPM source catalog") from exc
    if (
        not isinstance(document, dict)
        or document.get("sourceId") != dcriis_source_npm.DATASET_ID
        or not isinstance(document.get("items"), list)
        or len(document["items"]) != dcriis_source_npm.EXPECTED_RECORD_COUNT
    ):
        raise dcriis_source_npm.SourceSnapshotError(
            "NPM catalog must contain the fixed ten-record roster"
        )
    cids = [item.get("cid") for item in document["items"] if isinstance(item, dict)]
    if len(set(cids)) != dcriis_source_npm.EXPECTED_RECORD_COUNT:
        raise dcriis_source_npm.SourceSnapshotError("NPM catalog CIDs must be unique")
    return document


def refresh(
    root: Path,
    catalog_path: Path,
    *,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    root = Path(root)
    catalog = _load_catalog(Path(catalog_path))
    fetcher = fetcher or SequentialFetcher()
    version = _version_now()
    snapshots_dir = root / "snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = snapshots_dir / f".staging-{version}-{uuid4().hex}"
    final_dir = snapshots_dir / version
    staging_dir.mkdir()
    published = False

    try:
        records = []
        file_entries = []
        for item in catalog["items"]:
            cid = item["cid"]
            try:
                detail_response = fetcher.fetch(item["detailUrl"])
                manifest_response = fetcher.fetch(item["manifestUrl"])
            except Exception as exc:
                if isinstance(exc, dcriis_source_npm.SourceSnapshotError):
                    raise
                raise dcriis_source_npm.SourceSnapshotError(
                    f"NPM refresh failed for CID {cid}: {exc}"
                ) from exc

            _require_content_type(detail_response, "text/html", f"detail page for CID {cid}")
            _require_content_type(manifest_response, "application/json", f"manifest for CID {cid}")
            try:
                detail_html = detail_response.body.decode("utf-8")
                manifest_document = json.loads(manifest_response.body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise dcriis_source_npm.SourceSnapshotError(
                    f"NPM source encoding is invalid for CID {cid}"
                ) from exc
            detail = dcriis_source_npm.parse_detail_html(detail_html)
            manifest = dcriis_source_npm.parse_manifest(manifest_document)

            try:
                thumbnail_response = fetcher.fetch(
                    _thumbnail_url(manifest["iiifImageService"])
                )
            except Exception as exc:
                if isinstance(exc, dcriis_source_npm.SourceSnapshotError):
                    raise
                raise dcriis_source_npm.SourceSnapshotError(
                    f"NPM thumbnail fetch failed for CID {cid}: {exc}"
                ) from exc
            _require_content_type(thumbnail_response, "image/", f"thumbnail for CID {cid}")
            try:
                with Image.open(BytesIO(thumbnail_response.body)) as image:
                    image.load()
                    thumbnail_width, thumbnail_height = image.size
            except OSError as exc:
                raise dcriis_source_npm.SourceSnapshotError(
                    f"NPM thumbnail bytes are invalid for CID {cid}"
                ) from exc

            detail_rel = f"records/{cid}/detail.html"
            manifest_rel = f"records/{cid}/manifest.json"
            thumbnail_rel = f"thumbnails/{cid}.jpg"
            _write_bytes(staging_dir / detail_rel, detail_response.body)
            _write_bytes(staging_dir / manifest_rel, manifest_response.body)
            _write_bytes(staging_dir / thumbnail_rel, thumbnail_response.body)
            file_entries.extend(
                [
                    _file_entry(staging_dir, detail_rel, detail_response),
                    _file_entry(staging_dir, manifest_rel, manifest_response),
                    _file_entry(staging_dir, thumbnail_rel, thumbnail_response),
                ]
            )

            label_zh = detail["preferredLabelZh"] or manifest["preferredLabelZh"] or item["preferredLabelZh"]
            label_en = detail["preferredLabel"] or manifest["preferredLabel"] or item["preferredLabel"]
            object_type = detail["objectType"] or item.get("objectTypeFallback", "")
            period = (
                detail["temporalCoverage"]
                or manifest["temporalCoverage"]
                or item.get("temporalCoverageFallback", "")
            )
            if not object_type or not period:
                raise dcriis_source_npm.SourceSnapshotError(
                    f"NPM required normalized fields are unavailable for CID {cid}"
                )
            dimensions = detail["dimensions"] or "來源未提供尺寸"
            description_zh = detail["descriptionZh"] or "來源未提供說明。"
            records.append(
                {
                    "sourceId": f"npm-U-{cid}",
                    "cid": cid,
                    "department": catalog["department"],
                    "sourceIdentifier": detail["sourceIdentifier"],
                    "preferredLabelZh": label_zh,
                    "preferredLabel": label_en,
                    "objectType": object_type,
                    "temporalCoverage": period,
                    "temporalRange": _period_range(period),
                    "periodYearText": detail["periodYearText"],
                    "dimensions": dimensions,
                    "descriptionZh": description_zh,
                    "sourceRecord": item["detailUrl"],
                    "iiifManifest": item["manifestUrl"],
                    "iiifImageService": manifest["iiifImageService"],
                    "canvasId": manifest["canvasId"],
                    "imageWidth": manifest["imageWidth"],
                    "imageHeight": manifest["imageHeight"],
                    "thumbnailPath": thumbnail_rel,
                    "thumbnailWidth": thumbnail_width,
                    "thumbnailHeight": thumbnail_height,
                    "rights": catalog["rights"],
                    "attribution": catalog["attributionTemplate"].format(title=label_en),
                    "snapshotVersion": version,
                    "sourceHtmlSha256": _sha256_bytes(detail_response.body),
                    "manifestSha256": _sha256_bytes(manifest_response.body),
                    "fetchedAt": max(detail_response.retrieved_at, manifest_response.retrieved_at),
                    "fieldProvenance": {
                        "sourceIdentifier": "detailHtml",
                        "preferredLabelZh": (
                            "detailHtml" if detail["preferredLabelZh"] else "iiifManifestOrCatalog"
                        ),
                        "preferredLabel": (
                            "detailHtml" if detail["preferredLabel"] else "iiifManifestOrCatalog"
                        ),
                        "objectType": "detailHtml" if detail["objectType"] else "catalogFallback",
                        "temporalCoverage": (
                            "detailHtml" if detail["temporalCoverage"] else "iiifManifestOrCatalog"
                        ),
                        "dimensions": "detailHtml" if detail["dimensions"] else "sourceNotProvided",
                        "descriptionZh": "detailHtml" if detail["descriptionZh"] else "sourceNotProvided",
                    },
                }
            )

        normalized_rel = "normalized_records.json"
        _write_json(staging_dir / normalized_rel, records)
        file_entries.append(_file_entry(staging_dir, normalized_rel))
        snapshot = {
            "datasetId": dcriis_source_npm.DATASET_ID,
            "version": version,
            "fetchedAt": _utc_now(),
            "recordCount": len(records),
            "rights": catalog["rights"],
            "attributionTemplate": catalog["attributionTemplate"],
            "parserVersion": PARSER_VERSION,
            "files": sorted(file_entries, key=lambda entry: entry["path"]),
        }
        _write_json(staging_dir / "snapshot.json", snapshot)

        dcriis_source_npm.load_snapshot_from_directory_for_refresh(
            staging_dir,
            snapshot,
            expected_version=version,
        )
        staging_dir.replace(final_dir)
        pointer = {
            "version": version,
            "snapshotSha256": _sha256_bytes((final_dir / "snapshot.json").read_bytes()),
        }
        pointer_temp = root / f".current-{uuid4().hex}.json"
        _write_json(pointer_temp, pointer)
        os.replace(pointer_temp, root / "current.json")
        published = True
        return {
            "datasetId": dcriis_source_npm.DATASET_ID,
            "version": version,
            "recordCount": len(records),
            "snapshotSha256": pointer["snapshotSha256"],
            "path": str(final_dir),
        }
    except Exception as exc:
        if isinstance(exc, dcriis_source_npm.SourceSnapshotError):
            error = exc
        else:
            error = dcriis_source_npm.SourceSnapshotError(
                f"NPM refresh failed: {exc}"
            )
        raise error from exc
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        if final_dir.exists() and not published:
            shutil.rmtree(final_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh the immutable NPM source snapshot")
    parser.add_argument(
        "--root",
        type=Path,
        default=PROJECT_ROOT / "data" / "sources" / "npm",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=PROJECT_ROOT / "data" / "sources" / "npm" / "catalog.json",
    )
    args = parser.parse_args()
    try:
        result = refresh(args.root, args.catalog)
    except dcriis_source_npm.SourceSnapshotError as exc:
        print(json.dumps({"error": str(exc), "source": exc.dataset_id}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
