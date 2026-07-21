from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping


DATASET_ID = "cloud-pattern-naming-index"
ALIGNMENT_METHOD = "exact-identifier-and-filename-match"
RULE_VERSION = "1"


def _row_sha256(values: Mapping[str, str]) -> str:
    encoded = json.dumps(
        values,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_naming_index(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        expected = {"ID", "Full image", "Detail image"}
        if not reader.fieldnames or not expected.issubset(reader.fieldnames):
            raise ValueError("Naming index must contain ID, Full image, and Detail image columns")

        records = []
        for row_number, row in enumerate(reader, start=2):
            values = {
                "id": row["ID"].strip(),
                "fullImage": row["Full image"].strip(),
                "detailImage": row["Detail image"].strip(),
            }
            if not values["id"]:
                continue
            records.append(
                {
                    "sourceId": values["id"],
                    "fullImage": values["fullImage"],
                    "detailImage": values["detailImage"],
                    "sourceRow": row_number,
                    "sourceRowSha256": _row_sha256(values),
                }
            )
        return records


def build_mapping_facts(
    resources: Iterable[Mapping[str, Any]],
    source_records: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    source_by_id = {record["sourceId"]: record for record in source_records}
    facts = []
    for resource in resources:
        local_id = resource["id"]
        source = source_by_id.get(local_id)
        if source is None:
            continue
        if Path(resource["fullImagePath"]).name != source["fullImage"]:
            continue
        if Path(resource["detailImagePath"]).name != source["detailImage"]:
            continue

        facts.append(
            {
                "datasetId": DATASET_ID,
                "resourceId": local_id,
                "sourceId": source["sourceId"],
                "predicate": "https://example.org/dcriis/core#alignedWith",
                "method": ALIGNMENT_METHOD,
                "confidence": 1.0,
                "creatorName": "DCRIIS exact naming-index adapter",
                "created": "2026-07-13T00:00:00+08:00",
                "evidence": {
                    "sourceRow": source["sourceRow"],
                    "sourceChecksum": source["sourceRowSha256"],
                    "ruleVersion": RULE_VERSION,
                    "matchedFields": ["id", "fullImage", "detailImage"],
                    "sourceValues": {
                        "id": source["sourceId"],
                        "fullImage": source["fullImage"],
                        "detailImage": source["detailImage"],
                    },
                    "scopeNote": (
                        "Local tabular source demonstration; "
                        "no cross-institutional provenance is claimed."
                    ),
                },
            }
        )
    return facts
