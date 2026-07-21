from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from PIL import Image


APP_DIR = Path(__file__).resolve().parent
CORE_RECORDS_PATH = APP_DIR / "data" / "dcriis_core_records.json"
NPM_CIDS_AND_RANGES = (
    ("2560", (-300, -250)),
    ("3319", (-290, -240)),
    ("55377", (-220, -207)),
    ("6978", (-219, -208)),
    ("6784", (-205, 100)),
    ("25988", (-150, 150)),
    ("55814", (1300, 1350)),
    ("46282", (1400, 1500)),
    ("48999", (1700, 1800)),
    ("44988", (1800, 1900)),
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def create_cloud_fixture(root: Path) -> list[dict]:
    root = Path(root)
    records = json.loads(CORE_RECORDS_PATH.read_text(encoding="utf-8"))
    image_paths = {
        record[field]
        for record in records
        for field in ("fullImagePath", "detailImagePath")
    }
    image_paths.add(
        "ChunqiuZhanguo/ChunqiuZhanguo_Cloud_001_detail.png"
    )

    for index, relative in enumerate(sorted(image_paths)):
        path = root / Path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        color = ((index * 37) % 255, (index * 67) % 255, (index * 97) % 255)
        Image.new("RGB", (320, 240), color).save(path)

    naming_path = root / "cloud_pattern_crops" / "naming_check.csv"
    naming_path.parent.mkdir(parents=True, exist_ok=True)
    with naming_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["ID", "Full image", "Detail image"],
        )
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    "ID": record["id"],
                    "Full image": Path(record["fullImagePath"]).name,
                    "Detail image": Path(record["detailImagePath"]).name,
                }
            )
        for index in range(10):
            writer.writerow(
                {
                    "ID": f"Unmatched_Cloud_{index + 1:03d}",
                    "Full image": f"unmatched_{index + 1:03d}_full.jpg",
                    "Detail image": f"unmatched_{index + 1:03d}_detail.jpg",
                }
            )

    return records


def create_npm_snapshot_fixture(root: Path) -> Path:
    root = Path(root)
    version = "fixture-v1"
    snapshot_dir = root / "snapshots" / version
    fetched_at = "2026-07-15T00:00:00Z"
    records = []
    files = []

    for cid, temporal_range in NPM_CIDS_AND_RANGES:
        record_dir = snapshot_dir / "records" / cid
        record_dir.mkdir(parents=True, exist_ok=True)
        detail_path = record_dir / "detail.html"
        manifest_path = record_dir / "manifest.json"
        detail_path.write_text(
            f"<dl><dt>identifier</dt><dd>npm-{cid}</dd></dl>\n",
            encoding="utf-8",
        )
        manifest_path.write_text(
            json.dumps(
                {
                    "@type": "sc:Manifest",
                    "@id": f"https://example.org/{cid}/manifest",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        thumbnail_path = snapshot_dir / "thumbnails" / f"{cid}.jpg"
        thumbnail_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 6), "white").save(thumbnail_path, "JPEG")

        detail_rel = detail_path.relative_to(snapshot_dir).as_posix()
        manifest_rel = manifest_path.relative_to(snapshot_dir).as_posix()
        thumbnail_rel = thumbnail_path.relative_to(snapshot_dir).as_posix()
        files.extend((detail_rel, manifest_rel, thumbnail_rel))
        records.append(
            {
                "sourceId": f"npm-U-{cid}",
                "cid": cid,
                "department": "U",
                "sourceIdentifier": f"npm-{cid}",
                "preferredLabelZh": f"Cloud pattern object {cid}",
                "preferredLabel": f"Cloud pattern object {cid}",
                "objectType": "cultural object",
                "temporalCoverage": f"{temporal_range[0]} to {temporal_range[1]}",
                "temporalRange": list(temporal_range),
                "motifTerms": ["cloud pattern"],
                "dimensions": "8 x 6 fixture pixels",
                "descriptionZh": "Test fixture record",
                "sourceRecord": (
                    "https://digitalarchive.npm.gov.tw/Collection/Detail/"
                    f"{cid}?dep=U"
                ),
                "iiifManifest": (
                    "https://digitalarchive.npm.gov.tw/Integrate/GetJson"
                    f"?cid={cid}&dept=U"
                ),
                "iiifImageService": f"https://iiifod.npm.gov.tw/iiif/2/{cid}",
                "canvasId": f"https://example.org/{cid}/canvas",
                "imageWidth": 8,
                "imageHeight": 6,
                "thumbnailPath": thumbnail_rel,
                "thumbnailWidth": 8,
                "thumbnailHeight": 6,
                "rights": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "The National Palace Museum, Taipei, "
                    "CC BY 4.0 @ www.npm.gov.tw"
                ),
                "snapshotVersion": version,
                "sourceHtmlSha256": sha256(detail_path),
                "manifestSha256": sha256(manifest_path),
                "fetchedAt": fetched_at,
            }
        )

    normalized_path = snapshot_dir / "normalized_records.json"
    normalized_path.write_text(
        json.dumps(records, ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )
    files.append("normalized_records.json")

    file_entries = [
        {
            "path": relative,
            "sha256": sha256(snapshot_dir / Path(relative)),
            "bytes": (snapshot_dir / Path(relative)).stat().st_size,
        }
        for relative in sorted(files)
    ]
    snapshot_path = snapshot_dir / "snapshot.json"
    snapshot_path.write_text(
        json.dumps(
            {
                "datasetId": "national-palace-museum-iiif",
                "version": version,
                "fetchedAt": fetched_at,
                "recordCount": len(records),
                "files": file_entries,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (root / "current.json").write_text(
        json.dumps(
            {
                "version": version,
                "snapshotSha256": sha256(snapshot_path),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return root