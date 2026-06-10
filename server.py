from __future__ import annotations

import json
import os
from html import escape
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, unquote

from PIL import Image
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


SOURCE_DIR = Path(os.environ.get("CLOUD_IIIF_SOURCE", r"E:\China_Culture_DB\01_Patterns\Cloud"))
APP_DIR = Path(__file__).resolve().parent
DCRIIS_DATA_PATH = Path(os.environ.get("DCRIIS_CORE_RECORDS", APP_DIR / "data" / "dcriis_core_records.json"))
HOST = os.environ.get("CLOUD_IIIF_HOST", "127.0.0.1")
PORT = int(os.environ.get("CLOUD_IIIF_PORT", "8182"))
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}


@dataclass(frozen=True)
class ImageItem:
    image_id: str
    rel_path: str
    path: Path
    group: str
    label: str


def posix_rel(path: Path) -> str:
    return path.relative_to(SOURCE_DIR).as_posix()


def image_id_for(rel_path: str) -> str:
    return rel_path


def public_label(rel_path: str) -> str:
    return PurePosixPath(rel_path).stem.replace("_", " ")


def build_inventory() -> dict[str, ImageItem]:
    if not SOURCE_DIR.exists():
        raise SystemExit(f"Source directory does not exist: {SOURCE_DIR}")

    inventory: dict[str, ImageItem] = {}
    for path in sorted(SOURCE_DIR.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        rel = posix_rel(path)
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


INVENTORY = build_inventory()
DIMENSIONS: dict[str, tuple[int, int]] = {}
DCRIIS_RECORDS: list[dict[str, Any]] | None = None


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


def load_dcriis_records() -> list[dict[str, Any]]:
    global DCRIIS_RECORDS
    if DCRIIS_RECORDS is None:
        with DCRIIS_DATA_PATH.open("r", encoding="utf-8") as f:
            records = json.load(f)
        for record in records:
            if record["fullImagePath"] not in INVENTORY:
                raise ValueError(f"Unknown full image path: {record['fullImagePath']}")
            if record["detailImagePath"] not in INVENTORY:
                raise ValueError(f"Unknown detail image path: {record['detailImagePath']}")
        DCRIIS_RECORDS = records
    return DCRIIS_RECORDS


def dcriis_record_by_id(resource_id: str) -> dict[str, Any]:
    for record in load_dcriis_records():
        if record["id"] == resource_id:
            return record
    raise KeyError(resource_id)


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
    host = handler.headers.get("Host") or f"{HOST}:{PORT}"
    base = f"http://{host}/iiif/3"
    return f"{base}/{image_id}" if image_id else base


def app_base(handler: BaseHTTPRequestHandler) -> str:
    host = handler.headers.get("Host") or f"{HOST}:{PORT}"
    return f"http://{host}"


def dcriis_api_base(handler: BaseHTTPRequestHandler) -> str:
    return f"{app_base(handler)}/dcriis/api"


def iiif_service_url(handler: BaseHTTPRequestHandler, image_path: str) -> str:
    return iiif_base(handler, image_path)


def iiif_image_url(handler: BaseHTTPRequestHandler, image_path: str, region: str = "full", size: str = "max") -> str:
    return f"{iiif_service_url(handler, image_path)}/{region}/{size}/0/default.jpg"


def dcriis_record_public(handler: BaseHTTPRequestHandler, record: dict[str, Any]) -> dict[str, Any]:
    public = dict(record)
    public["id"] = f"{dcriis_api_base(handler)}/resources/{record['id']}"
    public["localId"] = record["id"]
    public["iiifFullService"] = iiif_service_url(handler, record["fullImagePath"])
    public["iiifDetailService"] = iiif_service_url(handler, record["detailImagePath"])
    public["iiifFullImage"] = iiif_image_url(handler, record["fullImagePath"])
    public["iiifDetailImage"] = iiif_image_url(handler, record["detailImagePath"])
    public["iiifRegionImage"] = iiif_image_url(handler, record["detailImagePath"], record["region"], "360,")
    public["iiifFullInfo"] = f"{public['iiifFullService']}/info.json"
    public["iiifDetailInfo"] = f"{public['iiifDetailService']}/info.json"
    public["jsonld"] = f"{dcriis_api_base(handler)}/resources/{record['id']}.jsonld"
    public["annotation"] = f"{dcriis_api_base(handler)}/annotations/{record['id']}"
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


def dcriis_resources_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    items = [dcriis_record_public(handler, record) for record in load_dcriis_records()]
    return {
        "@context": "https://example.org/dcriis/core/context.jsonld",
        "id": f"{dcriis_api_base(handler)}/resources",
        "type": "DCRIISResourceCollection",
        "label": "DCRIIS Core MVP cloud-pattern resources",
        "total": len(items),
        "items": items,
    }


def dcriis_resource_json(handler: BaseHTTPRequestHandler, resource_id: str) -> dict[str, Any]:
    return dcriis_record_public(handler, dcriis_record_by_id(resource_id))


def dcriis_resource_jsonld(handler: BaseHTTPRequestHandler, resource_id: str) -> dict[str, Any]:
    record = dcriis_record_public(handler, dcriis_record_by_id(resource_id))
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


def dcriis_annotation_json(handler: BaseHTTPRequestHandler, resource_id: str) -> dict[str, Any]:
    record = dcriis_record_public(handler, dcriis_record_by_id(resource_id))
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


def dcriis_conformance_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    return {
        "@context": "https://example.org/dcriis/core/context.jsonld",
        "id": f"{dcriis_api_base(handler)}/conformance",
        "type": "DCRIISConformanceStatement",
        "profile": "DCRIIS Core MVP",
        "profileVersion": "0.1-mvp",
        "implements": [
            "DCRIIS Core Profile",
            "IIIF Image API reuse pattern",
            "W3C Web Annotation style tagging pattern",
            "JSON-LD resource description pattern",
        ],
        "requiredCapabilities": [
            "persistent local identifiers",
            "core cultural metadata",
            "IIIF image service",
            "IIIF region delivery",
            "W3C Web Annotation style annotation",
            "resource retrieval API",
            "JSON-LD export",
            "rights and provenance statements",
        ],
        "recommendedCapabilities": [
            "semantic tags",
            "IIIF presentation link",
            "CIDOC CRM class candidate",
            "source dataset statement",
            "human-readable profile evidence in the demo page",
        ],
        "outOfScope": [
            "production auth",
            "complete CIDOC CRM mapping",
            "full IIIF compliance",
            "full dataset cataloguing",
            "public rights clearance",
        ],
        "resourceCount": len(load_dcriis_records()),
        "demo": f"{app_base(handler)}/dcriis",
    }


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
        "sizes": [
            {"width": min(width, 200), "height": round(height * min(width, 200) / width)},
            {"width": min(width, 800), "height": round(height * min(width, 800) / width)},
        ],
    }


def resize_image(image: Image.Image, size_spec: str) -> Image.Image:
    if size_spec in {"max", "full"}:
        return image.copy()

    width, height = image.size
    if size_spec.startswith("!"):
        max_w, max_h = [int(part) for part in size_spec[1:].split(",", 1)]
        scale = min(max_w / width, max_h / height)
        new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    elif size_spec.endswith(","):
        new_w = int(size_spec[:-1])
        new_size = (new_w, max(1, round(height * new_w / width)))
    elif size_spec.startswith(","):
        new_h = int(size_spec[1:])
        new_size = (max(1, round(width * new_h / height)), new_h)
    elif "," in size_spec:
        new_w, new_h = [int(part) for part in size_spec.split(",", 1)]
        new_size = (new_w, new_h)
    else:
        raise ValueError("Unsupported IIIF size syntax")

    return image.resize(new_size, Image.Resampling.LANCZOS)


def crop_region(image: Image.Image, region_spec: str) -> Image.Image:
    if region_spec in {"full", "max"}:
        return image.copy()

    width, height = image.size
    if region_spec.startswith("pct:"):
        x_pct, y_pct, w_pct, h_pct = [float(part) for part in region_spec[4:].split(",", 3)]
        left = round(width * x_pct / 100)
        top = round(height * y_pct / 100)
        crop_width = round(width * w_pct / 100)
        crop_height = round(height * h_pct / 100)
    else:
        left, top, crop_width, crop_height = [round(float(part)) for part in region_spec.split(",", 3)]

    if crop_width <= 0 or crop_height <= 0:
        raise ValueError("Region width and height must be positive")

    right = min(width, left + crop_width)
    bottom = min(height, top + crop_height)
    left = max(0, left)
    top = max(0, top)
    if left >= right or top >= bottom:
        raise ValueError("Region is outside the image")
    return image.crop((left, top, right, bottom))


def render_image(item: ImageItem, region: str, size: str, rotation: str, quality_format: str) -> tuple[bytes, str]:
    if "." not in quality_format:
        raise ValueError("Missing image format")

    quality, fmt = quality_format.rsplit(".", 1)
    if rotation not in {"0", "0.0"}:
        raise ValueError("Only 0 degree rotation is supported")

    out_format = "JPEG" if fmt.lower() in {"jpg", "jpeg"} else "PNG"
    media_type = "image/jpeg" if out_format == "JPEG" else "image/png"

    with Image.open(item.path) as im:
        im = im.convert("RGB") if out_format == "JPEG" else im.convert("RGBA")
        im = crop_region(im, region)
        if quality in {"gray", "grey"}:
            im = im.convert("L")
        elif quality not in {"default", "color"}:
            raise ValueError("Unsupported IIIF quality")
        resized = resize_image(im, size)
        buffer = BytesIO()
        resized.save(buffer, out_format, quality=90)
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
    def send_body(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload: Any, status: int = 200) -> None:
        self.send_body(status, json_bytes(payload), "application/json; charset=utf-8")

    def send_error_json(self, status: int, message: str) -> None:
        self.send_json({"error": message}, status)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        try:
            if path == "/":
                return self.handle_home()
            if path == "/dcriis":
                return self.handle_dcriis_home()
            if path == "/dcriis/api/resources":
                return self.send_json(dcriis_resources_json(self))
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
        except ValueError as exc:
            self.send_error_json(400, str(exc))

    def handle_home(self) -> None:
        groups = grouped_items()
        cards = []
        for group, items in sorted(groups.items()):
            first = items[0]
            thumb = f"/iiif/3/{first.image_id}/full/400,/0/default.jpg"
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
            thumb = f"/iiif/3/{item.image_id}/full/400,/0/default.jpg"
            info = f"/iiif/3/{item.image_id}/info.json"
            full = f"/iiif/3/{item.image_id}/full/max/0/default.jpg"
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
            return self.send_json(dcriis_resource_jsonld(self, resource_id))
        return self.send_json(dcriis_resource_json(self, resource_path))

    def handle_dcriis_home(self) -> None:
        records = [dcriis_record_public(self, record) for record in load_dcriis_records()]
        periods = sorted({record["period"] for record in records})
        cards = []
        for record in records:
            tags = " ".join(record["semanticTags"])
            card_tags = " ".join(f"<span>{escape(tag)}</span>" for tag in record["semanticTags"])
            cards.append(
                f"""<article class="card dcriis-card" data-period="{escape(record['period'])}" data-search="{escape((record['localId'] + ' ' + record['label'] + ' ' + tags).lower())}">
  <img class="thumb" src="{record['iiifRegionImage']}" alt="">
  <div class="meta">
    <div class="name">{escape(record['label'])}</div>
    <div class="sub">{escape(record['period'])} · {escape(record['resourceType'])}</div>
    <div class="kv"><strong>Identifier:</strong> {escape(record['identifier'])}</div>
    <div class="kv"><strong>CRM candidate:</strong> {escape(record['crmClassCandidate'])}</div>
    <p class="summary">{escape(record['culturalContext'])}</p>
    <div class="tags">{card_tags}</div>
    <div class="kv"><strong>Evidence:</strong> IIIF · Annotation · JSON-LD · rights/provenance</div>
    <div class="toolbar compact">
      <a class="button" href="{record['iiifFullImage']}">Full</a>
      <a class="button" href="{record['iiifDetailImage']}">Detail</a>
      <a class="button" href="{record['iiifRegionImage']}">Region</a>
      <a class="button" href="{record['jsonld']}">JSON-LD</a>
      <a class="button" href="{record['annotation']}">Annotation</a>
    </div>
  </div>
</article>"""
            )
        options = "".join(f'<option value="{escape(period)}">{escape(period)}</option>' for period in periods)
        body = f"""<header>
  <h1>DCRIIS Core MVP</h1>
  <p>Ten curated cloud-pattern resources demonstrating DCRIIS metadata, IIIF image delivery, annotation, retrieval, and JSON-LD export.</p>
  <div class="toolbar">
    <a class="button" href="/">IIIF collection</a>
    <a class="button" href="/dcriis/api/resources">Resources API</a>
    <a class="button" href="/dcriis/api/conformance">Conformance</a>
  </div>
</header>
<main>
  <section class="evidence">
    <h2>DCRIIS Core Profile evidence</h2>
    <p>This MVP demonstrates the minimum interoperability path from cultural metadata to IIIF delivery, Web Annotation style tagging, JSON-LD export, and a machine-readable conformance statement.</p>
    <ul>
      <li>Persistent DCRIIS identifiers for 10 curated cloud-pattern records</li>
      <li>Core metadata with temporal coverage, subject, rights and provenance</li>
      <li>IIIF image services and region delivery for full/detail resources</li>
      <li>W3C Web Annotation style tags targeting IIIF image regions</li>
      <li>JSON-LD resource descriptions with DCRIIS, DCTERMS, OA, IIIF and Schema context terms</li>
      <li>Conformance statement distinguishing required, recommended and out-of-scope capabilities</li>
    </ul>
  </section>
  <section class="filters">
    <input id="q" type="search" placeholder="Search id, label, tag">
    <select id="period"><option value="">All periods</option>{options}</select>
  </section>
  <section class="grid dcriis-grid">{''.join(cards)}</section>
</main>
<script>
const q = document.querySelector('#q');
const period = document.querySelector('#period');
const cards = Array.from(document.querySelectorAll('.dcriis-card'));
function applyFilters() {{
  const query = q.value.trim().toLowerCase();
  const selected = period.value;
  for (const card of cards) {{
    const matchesText = !query || card.dataset.search.includes(query);
    const matchesPeriod = !selected || card.dataset.period === selected;
    card.style.display = matchesText && matchesPeriod ? '' : 'none';
  }}
}}
q.addEventListener('input', applyFilters);
period.addEventListener('change', applyFilters);
</script>"""
        self.send_body(200, html_page("DCRIIS Core MVP", body), "text/html; charset=utf-8")

    def handle_image_api(self, rest: str) -> None:
        if rest.endswith("/info.json"):
            image_id = rest.removesuffix("/info.json")
            return self.send_json(info_json(self, INVENTORY[image_id]))

        parts = rest.split("/")
        if len(parts) < 5:
            raise ValueError("Expected /iiif/3/{identifier}/{region}/{size}/{rotation}/{quality}.{format}")
        image_id = "/".join(parts[:-4])
        region, size, rotation, quality_format = parts[-4:]
        body, media_type = render_image(INVENTORY[image_id], region, size, rotation, quality_format)
        self.send_body(200, body, media_type)

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"{self.address_string()} - {fmt % args}")


def main() -> None:
    print(f"Serving {len(INVENTORY)} images from {SOURCE_DIR}")
    print(f"Open http://{HOST}:{PORT}/")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
