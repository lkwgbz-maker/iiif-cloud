# iiif-cloud — 云纹 IIIF 图像服务

This local reference implementation is deployed at `E:\iiif-cloud`. It reads cloud-pattern images from:
基于 Python 内置 HTTP 服务器的轻量级 IIIF Image API / Presentation API 本地服务，同时集成 DCRIIS Core MVP 文化数字资源互操作演示。

> 一句话简介：依赖 Pillow、RDFLib 和 pySHACL 的轻量级原型，支持云纹图库浏览、IIIF 标准裁剪，以及 DCRIIS 文化元数据、知识图谱与语义标注导出。

The original image directory is read-only to Docker and is never modified by the service.
---

## 🎯 项目背景与用途

本项目为“云纹”主题的中国传统装饰纹样图像提供 IIIF（International Image Interoperability Framework）图像服务能力：

Open `http://127.0.0.1:8182/dcriis` for the bilingual resource demo or `http://127.0.0.1:8182/dcriis/review` for the alignment review queue.

Run the offline test suite with the existing virtual environment:

```powershell
cd E:\iiif-cloud
& .\.venv\Scripts\python.exe -m unittest discover -v
```
- **图像服务**：将本地图库中的云纹图片发布为 IIIF Image API 3.0 Level 1 图像服务，支持规范区域裁剪、受限缩放、0 度旋转以及 JPEG/PNG 输出。
- **展陈浏览**：自动生成 IIIF Collection 与 Manifest，可直接在兼容的 IIIF 阅览器（如 Mirador、Universal Viewer）中打开。
- **文化数字资源互操作（DCRIIS Core MVP）**：以 10 条精选云纹资源为例，展示从核心文化元数据、IIIF 图像复用、W3C Web Annotation 语义标注到 JSON-LD 导出的最小互操作路径。

源图像目录默认读取自 `E:\China_Culture_DB\01_Patterns\Cloud`（可通过环境变量配置），**不会修改原始图像文件**。

---

```text
http://127.0.0.1:8182/iiif/3/collection.json
http://127.0.0.1:8182/iiif/3/manifests/ChunqiuZhanguo.json
http://127.0.0.1:8182/iiif/3/ChunqiuZhanguo%2FChunqiuZhanguo_Cloud_001_detail.png/pct:10,10,40,40/300,/0/default.jpg
```

The image service implements IIIF Image API 3.0 Level 1, including centered `square`, base-URI redirects, the JSON-LD media type for `info.json`, encoded identifiers, strict output formats, and enforced output limits. Percentage regions, PNG, `color`, and `gray` are advertised extensions. Arbitrary rotation is not supported. Level 2 and independently validated Presentation API compliance remain out of scope.

Rendered output defaults to 4096 pixels in each dimension and 16,777,216 pixels in area. Configure `CLOUD_IIIF_MAX_WIDTH`, `CLOUD_IIIF_MAX_HEIGHT`, and `CLOUD_IIIF_MAX_AREA` together to change these advertised and enforced limits.

## DCRIIS Core MVP

The MVP exposes 10 curated cloud-pattern resources with:

- core cultural metadata and bilingual labels;
- actionable HTTP identifiers and content negotiation;
- IIIF image services and region delivery;
- W3C Web Annotation style annotations;
- JSON and JSON-LD retrieval;
- rights and provenance statements;
- RDF, SHACL, read-only SPARQL, and conformance evidence.
## ✨ 功能特性

- **IIIF Image API 3.0（Level 1）**
  - 支持 `info.json` 图像信息描述
  - 支持 `full`、像素、百分比与居中 `square` 区域裁剪（`region`）
  - 支持多种尺寸语法：`max`、`w,`、`,h`、`!w,h`、`w,h`
  - 旋转参数仅支持 `0` / `0.0`
  - 支持 `default` / `color` / `gray` 质量输出
  - 输出格式：`jpg`、`png`
- **IIIF Presentation API 3.0（MVP 输出，尚未单独验证合规性）**
  - 自动生成 `/iiif/3/collection.json` Collection
  - 按文件夹自动生成 `/iiif/3/manifests/{group}.json` Manifest
- **Web 展陈界面**
  - 首页按分组展示缩略图
  - 分组详情页展示该组下全部图片及尺寸信息
- **DCRIIS Core MVP**
  - 10 条精选云纹资源的元数据管理
  - 资源列表、单条资源、JSON-LD、语义标注（Annotation）API
  - 合规性声明（Conformance Statement）API
  - 可交互的演示页面，支持按时期筛选与关键词搜索
- **跨域策略**：IIIF 与只读 API 支持通配符 CORS；审核写响应不返回通配符 CORS。
- **Docker 支持**：提供 Dockerfile 与 docker-compose.yml，一键容器化运行

---

## 🛠️ 技术栈

| 层级 | 技术 |
|------|------|
| 语言 | Python 3.13 |
| 图像与语义处理 | Pillow 12.0.0、RDFLib 7.6.0、pySHACL 0.40.0 |
| HTTP 服务器 | Python 内置 `http.server`（`ThreadingHTTPServer`） |
| 容器化 | Docker / Docker Compose |
| 数据格式 | JSON、JSON-LD、IIIF 3.0、W3C Web Annotation |

---

## 📁 项目结构

```text
iiif-cloud/
├── server.py                  # 主服务入口（IIIF + DCRIIS）
├── requirements.txt           # Python 依赖（Pillow、RDFLib、pySHACL）
├── Dockerfile                 # Docker 构建文件
├── docker-compose.yml         # Docker Compose 配置
├── start.ps1                  # Windows PowerShell 启动脚本
├── fetch-tiny-iiif.ps1        # 克隆 tiny.iiif 工具脚本
├── test_server.py             # 单元测试
├── data/
│   └── dcriis_core_records.json   # DCRIIS 精选 10 条资源数据
└── README.md / DEPLOY.md      # 项目文档
```

---

## 🚀 快速开始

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

Snapshot checksums cover exact bytes. Keep the data/sources/npm/snapshots/** -text rule in .gitattributes so Git never rewrites payload line endings during checkout.

## Source and alignment APIs
### 环境要求

- Python 3.10+
- Pillow、RDFLib、pySHACL（`pip install -r requirements.txt`）
- 本地图库目录（默认 `E:\China_Culture_DB\01_Patterns\Cloud`）

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 启动服务

**方式 A：直接运行**

```bash
# Linux / macOS
CLOUD_IIIF_SOURCE="/path/to/cloud/images" \
CLOUD_IIIF_HOST=127.0.0.1 \
CLOUD_IIIF_PORT=8182 \
python server.py
```

公开部署在 HTTPS 反向代理后时，请显式设置公开基址：

```bash
PUBLIC_BASE_URL="https://iiif.example.org" python server.py
```

`PUBLIC_BASE_URL` 可包含部署子路径，末尾 `/` 会被移除。设置后，IIIF、Manifest、DCRIIS API、JSON-LD、审核与 RDF 标识符都以该地址生成，并忽略请求的 `Host`。本机部署可以不设置，继续使用当前请求地址。

**方式 B：Windows PowerShell**

```powershell
.\start.ps1
```

### 3. 访问服务

打开浏览器访问：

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

Review writes are disabled unless `DCRIIS_REVIEW_TOKEN` is set before startup. Enter the same token in the password field on `/dcriis/review`, or send `Authorization: Bearer <token>` with `Content-Type: application/json`. Browser origins are checked against `DCRIIS_REVIEW_ALLOWED_ORIGINS`; the default rate limit is 30 requests per client address per 60 seconds.

Events are append-only and stored in:

```text
E:\iiif-cloud\data\dcriis_alignment_reviews.json
```

The bearer token is a local administrator gate, not a multi-user identity or authorization system. Production identity management, role-based authorization, durable distributed rate limiting, and concurrent editorial workflow remain out of scope.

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
$env:DCRIIS_REVIEW_TOKEN = '<long-random-admin-token>'
# 公网部署时设置：$env:PUBLIC_BASE_URL = 'https://iiif.example.org'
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

### 4. 常用端点速查

| 端点 | 说明 |
|------|------|
| `http://127.0.0.1:8182/` | 云纹图库首页 |
| `http://127.0.0.1:8182/iiif/3/collection.json` | IIIF Collection |
| `http://127.0.0.1:8182/iiif/3/manifests/ChunqiuZhanguo.json` | 分组 Manifest |
| `http://127.0.0.1:8182/dcriis` | DCRIIS Core MVP 演示页 |
| `http://127.0.0.1:8182/dcriis/api/resources` | 资源列表 API |
| `http://127.0.0.1:8182/dcriis/api/conformance` | 合规性声明 |

### 5. IIIF 图像裁剪示例

```text
http://127.0.0.1:8182/iiif/3/ChunqiuZhanguo%2FChunqiuZhanguo_Cloud_001_detail.png/pct:10,10,40,40/300,/0/default.jpg
```

含义：对指定图片取左上角 10%、宽高各 40% 的区域，缩放到宽度 300 像素，输出 JPEG。

### 6. 运行测试

```bash
python -m unittest discover -v
```

The default suite creates temporary cloud images, naming data, and an integrity-checked NPM snapshot. It does not require the external E: drive collection or network access.

Optional real-data integration checks are enabled explicitly:

```powershell
$env:CLOUD_IIIF_INTEGRATION_SOURCE = 'E:\China_Culture_DB\01_Patterns\Cloud'
$env:DCRIIS_NPM_INTEGRATION_SOURCE = 'E:\path\to\validated\npm'
python -m unittest -v test_integration.py
```

---

## 📄 License

本项目采用 [MIT License](LICENSE) 开源。
