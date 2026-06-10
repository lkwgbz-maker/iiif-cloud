# Cloud Pattern IIIF and DCRIIS Core MVP

This local service is deployed at `E:\iiif-cloud` and reads source images from:

```text
E:\China_Culture_DB\01_Patterns\Cloud
```

Original image files are not modified.

## Run locally

```powershell
cd E:\iiif-cloud
.\start.ps1
```

Open:

```text
http://127.0.0.1:8182/
```

## IIIF endpoints

```text
http://127.0.0.1:8182/iiif/3/collection.json
http://127.0.0.1:8182/iiif/3/manifests/ChunqiuZhanguo.json
```

Example IIIF crop:

```text
http://127.0.0.1:8182/iiif/3/ChunqiuZhanguo/ChunqiuZhanguo_Cloud_001_detail.png/pct:10,10,40,40/300,/0/default.jpg
```

## DCRIIS Core MVP

The DCRIIS Core MVP uses 10 curated cloud-pattern resources to demonstrate:

- core cultural metadata;
- IIIF image service reuse;
- IIIF region delivery;
- W3C Web Annotation style tagging;
- retrieval API;
- JSON-LD export;
- rights and provenance statements;
- conformance reporting.

Open the demo:

```text
http://127.0.0.1:8182/dcriis
```

API examples:

```text
http://127.0.0.1:8182/dcriis/api/resources
http://127.0.0.1:8182/dcriis/api/resources/Tang_Cloud_001
http://127.0.0.1:8182/dcriis/api/resources/Tang_Cloud_001.jsonld
http://127.0.0.1:8182/dcriis/api/annotations/Tang_Cloud_001
http://127.0.0.1:8182/dcriis/api/conformance
```

Curated data file:

```text
E:\iiif-cloud\data\dcriis_core_records.json
```

## Docker

After Docker Desktop is installed and running:

```powershell
cd E:\iiif-cloud
docker compose up --build
```

Then open:

```text
http://127.0.0.1:8182/
```

## tiny.iiif path

If GitHub access is available later:

```powershell
cd E:\iiif-cloud
.\fetch-tiny-iiif.ps1
```

Then configure tiny.iiif according to its official documentation.
