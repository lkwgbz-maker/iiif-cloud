import json
import hashlib
import unittest
import ssl
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import quote

from PIL import Image
from rdflib import Literal, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, XSD

import dcriis_core
import dcriis_graph
import dcriis_reviews
import dcriis_sources
import dcriis_source_naming
import dcriis_source_npm
import dcriis_view
import scripts.refresh_npm_source as refresh_npm_source
import server
from test_support import create_cloud_fixture, create_npm_snapshot_fixture


_TEST_CLOUD_DIRECTORY = None
_TEST_NPM_DIRECTORY = None
_ORIGINAL_SOURCE_DIR = server.SOURCE_DIR
_ORIGINAL_NAMING_INDEX_PATH = server.NAMING_INDEX_PATH
_ORIGINAL_NPM_SOURCE_ROOT = server.NPM_SOURCE_ROOT


def setUpModule():
    global _TEST_CLOUD_DIRECTORY, _TEST_NPM_DIRECTORY

    _TEST_CLOUD_DIRECTORY = TemporaryDirectory()
    cloud_root = Path(_TEST_CLOUD_DIRECTORY.name)
    create_cloud_fixture(cloud_root)
    server.configure_source(cloud_root)

    _TEST_NPM_DIRECTORY = TemporaryDirectory()
    npm_root = Path(_TEST_NPM_DIRECTORY.name)
    server.NPM_SOURCE_ROOT = create_npm_snapshot_fixture(npm_root)


def tearDownModule():
    server.INVENTORY.clear()
    server.DIMENSIONS.clear()
    server.SOURCE_DIR = _ORIGINAL_SOURCE_DIR
    server.NAMING_INDEX_PATH = _ORIGINAL_NAMING_INDEX_PATH
    server.NPM_SOURCE_ROOT = _ORIGINAL_NPM_SOURCE_ROOT
    dcriis_core.DCRIIS_RECORDS = None
    if _TEST_NPM_DIRECTORY is not None:
        _TEST_NPM_DIRECTORY.cleanup()
    if _TEST_CLOUD_DIRECTORY is not None:
        _TEST_CLOUD_DIRECTORY.cleanup()


class ImageRegionTests(unittest.TestCase):
    def test_render_image_crops_pixel_region(self):
        item = server.INVENTORY["ChunqiuZhanguo/ChunqiuZhanguo_Cloud_001_detail.png"]

        body, media_type = server.render_image(item, "10,20,100,80", "max", "0", "default.jpg")

        self.assertEqual(media_type, "image/jpeg")
        with Image.open(BytesIO(body)) as im:
            self.assertEqual(im.size, (100, 80))


class DummyHandler:
    headers = {"Host": "127.0.0.1:8182"}


class DummyResponse:
    def __init__(self):
        self.events = []
        self.wfile = BytesIO()

    def send_response(self, status):
        self.events.append(("status", status))

    def send_header(self, name, value):
        self.events.append(("header", name, value))

    def end_headers(self):
        self.events.append(("end_headers",))


class DummyRequest(DummyResponse):
    def __init__(self, path, body=b"", content_length=True, headers=None):
        super().__init__()
        self.path = path
        self.headers = {"Host": "127.0.0.1:8182"}
        self.headers.update(headers or {})
        self.client_address = ("127.0.0.1", 54321)
        if content_length is True:
            self.headers["Content-Length"] = str(len(body))
        elif content_length is not None:
            self.headers["Content-Length"] = str(content_length)
        self.rfile = BytesIO(body)

    send_body = server.Handler.send_body
    send_json = server.Handler.send_json
    send_error_json = server.Handler.send_error_json
    send_redirect = server.Handler.send_redirect
    handle_image_api = server.Handler.handle_image_api

    def read_json_body(self):
        return server.Handler.read_json_body(self)

    def log_error(self, fmt, *args):
        self.events.append(("log_error", fmt % args))

    def log_message(self, fmt, *args):
        self.events.append(("log_message", fmt % args))


class IiifLevelOneTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        path = Path(self.directory.name) / "name.png"
        Image.new("RGB", (12, 8), "white").save(path)
        self.item = server.ImageItem(
            image_id="folder/name.png",
            rel_path="folder/name.png",
            path=path,
            group="folder",
            label="name",
        )

    def tearDown(self):
        server.DIMENSIONS.pop(self.item.image_id, None)
        self.directory.cleanup()

    def test_square_region_returns_centered_square(self):
        body, _ = server.render_image(
            self.item, "square", "max", "0", "default.jpg"
        )

        with Image.open(BytesIO(body)) as image:
            self.assertEqual(image.size, (8, 8))

    def test_unknown_output_format_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported IIIF format"):
            server.render_image(
                self.item, "full", "max", "0", "default.bmp"
            )

    def test_explicit_output_over_limit_is_rejected(self):
        with (
            patch.object(server, "MAX_OUTPUT_WIDTH", 6),
            patch.object(server, "MAX_OUTPUT_HEIGHT", 6),
            patch.object(server, "MAX_OUTPUT_AREA", 36),
        ):
            with self.assertRaisesRegex(ValueError, "exceeds configured limits"):
                server.render_image(
                    self.item, "full", "7,", "0", "default.jpg"
                )

    def test_max_output_is_constrained_to_advertised_limits(self):
        with (
            patch.object(server, "MAX_OUTPUT_WIDTH", 6),
            patch.object(server, "MAX_OUTPUT_HEIGHT", 6),
            patch.object(server, "MAX_OUTPUT_AREA", 36),
        ):
            body, _ = server.render_image(
                self.item, "full", "max", "0", "default.jpg"
            )

        with Image.open(BytesIO(body)) as image:
            self.assertEqual(image.size, (6, 4))

    def test_unknown_output_format_returns_http_400(self):
        encoded = quote(self.item.image_id, safe=":")
        request = DummyRequest(
            f"/iiif/3/{encoded}/full/max/0/default.bmp"
        )
        with patch.dict(server.INVENTORY, {self.item.image_id: self.item}, clear=True):
            server.Handler.do_GET(request)

        self.assertIn(("status", 400), request.events)

    def test_info_json_advertises_level_one_and_encoded_identifier(self):
        with (
            patch.object(server, "MAX_OUTPUT_WIDTH", 4096),
            patch.object(server, "MAX_OUTPUT_HEIGHT", 4096),
            patch.object(server, "MAX_OUTPUT_AREA", 16_777_216),
        ):
            payload = server.info_json(DummyHandler(), self.item)

        self.assertEqual(payload["profile"], "level1")
        self.assertEqual(payload["maxWidth"], 4096)
        self.assertEqual(payload["maxHeight"], 4096)
        self.assertEqual(payload["maxArea"], 16_777_216)
        self.assertTrue(payload["id"].endswith("/folder%2Fname.png"))

    def test_image_base_uri_redirects_to_info_json(self):
        request = DummyRequest("/iiif/3/folder%2Fname.png")
        request.send_redirect = server.Handler.send_redirect.__get__(request)
        with patch.dict(server.INVENTORY, {self.item.image_id: self.item}, clear=True):
            server.Handler.handle_image_api(request, "folder%2Fname.png")

        self.assertIn(("status", 303), request.events)
        self.assertIn(
            (
                "header",
                "Location",
                "http://127.0.0.1:8182/iiif/3/folder%2Fname.png/info.json",
            ),
            request.events,
        )

    def test_info_json_uses_jsonld_media_type(self):
        request = DummyRequest("/iiif/3/folder%2Fname.png/info.json")
        with patch.dict(server.INVENTORY, {self.item.image_id: self.item}, clear=True):
            server.Handler.handle_image_api(
                request, "folder%2Fname.png/info.json"
            )

        content_types = [
            event[2]
            for event in request.events
            if event[:2] == ("header", "Content-Type")
        ]
        self.assertEqual(
            content_types,
            [
                'application/ld+json; profile="http://iiif.io/api/image/3/context.json"'
            ],
        )


class DcriisPackagingTests(unittest.TestCase):
    def test_docker_packaging_includes_cross_source_runtime_assets(self):
        root = Path(__file__).resolve().parent
        dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
        compose = (root / "docker-compose.yml").read_text(encoding="utf-8")

        for asset in (
            "dcriis_source_naming.py",
            "dcriis_source_npm.py",
            "dcriis_sources.py",
            "dcriis_graph_view.py",
            "scripts",
            "data",
            "profiles",
        ):
            self.assertIn(asset, dockerfile)
        self.assertIn("./data:/app/data", compose)
        self.assertIn("E:/China_Culture_DB/01_Patterns/Cloud:/data/cloud:ro", compose)
        self.assertIn("DCRIIS_REVIEW_TOKEN", compose)
        self.assertIn("DCRIIS_REVIEW_ALLOWED_ORIGINS", compose)
        self.assertIn("DCRIIS_REVIEW_RATE_LIMIT", compose)
        self.assertIn("CLOUD_IIIF_MAX_AREA", compose)


class HandlerResponseTests(unittest.TestCase):
    def test_send_body_writes_custom_headers_before_ending_headers(self):
        response = DummyResponse()

        server.Handler.send_body(response, 200, b"ok", "text/plain", {"Vary": "Accept"})

        vary_index = response.events.index(("header", "Vary", "Accept"))
        end_index = response.events.index(("end_headers",))
        self.assertLess(vary_index, end_index)


class DcriisCoreTests(unittest.TestCase):
    def test_curated_records_load_exactly_ten_resources(self):
        records = dcriis_core.load_dcriis_records(server.INVENTORY)

        self.assertEqual(len(records), 10)
        self.assertEqual(records[0]["id"], "Tang_Cloud_001")
        self.assertTrue(all(record["resourceType"] == "cloud-pattern" for record in records))

    def test_curated_records_include_profile_fields(self):
        required = {
            "identifier",
            "preferredLabel",
            "preferredLabelZh",
            "temporalCoverage",
            "temporalCoverageZh",
            "subject",
            "subjectZh",
            "culturalContextZh",
            "semanticTagsZh",
            "sourceDataset",
            "crmClassCandidate",
        }

        for record in dcriis_core.load_dcriis_records(server.INVENTORY):
            self.assertTrue(required.issubset(record))
            self.assertTrue(record["identifier"].startswith("dcriis:cloud-pattern:"))
            self.assertEqual(record["crmClassCandidate"], "E36 Visual Item")
            self.assertTrue(record["preferredLabelZh"])
            self.assertIn("云纹", record["semanticTagsZh"])

    def test_curated_record_image_paths_exist_in_inventory(self):
        for record in dcriis_core.load_dcriis_records(server.INVENTORY):
            self.assertIn(record["fullImagePath"], server.INVENTORY)
            self.assertIn(record["detailImagePath"], server.INVENTORY)

    def test_dcriis_resources_json_returns_ten_api_records(self):
        payload = server.dcriis_resources_json(DummyHandler())

        self.assertEqual(payload["type"], "DCRIISResourceCollection")
        self.assertEqual(payload["total"], 10)
        self.assertEqual(len(payload["items"]), 10)
        self.assertEqual(payload["items"][0]["id"], "http://127.0.0.1:8182/id/Tang_Cloud_001")
        self.assertEqual(payload["items"][0]["api"], "http://127.0.0.1:8182/dcriis/api/resources/Tang_Cloud_001")

    def test_dcriis_jsonld_includes_required_interoperability_fields(self):
        payload = server.dcriis_resource_jsonld(DummyHandler(), "Tang_Cloud_001")

        self.assertIn("@context", payload)
        self.assertIn("dcterms", payload["@context"])
        self.assertIn("oa", payload["@context"])
        self.assertEqual(payload["@id"], "http://127.0.0.1:8182/id/Tang_Cloud_001")
        self.assertEqual(payload["type"], "cloud-pattern")
        self.assertEqual(payload["dcterms:identifier"], "dcriis:cloud-pattern:Tang_Cloud_001")
        self.assertIn("iiifDetailService", payload)
        self.assertIn("annotation", payload)
        self.assertIn("provenance", payload)
        self.assertIn("rights", payload)

    def test_resource_media_type_negotiation(self):
        self.assertEqual(dcriis_core.negotiate_resource_media_type(None), "text/html")
        self.assertEqual(dcriis_core.negotiate_resource_media_type("*/*"), "text/html")
        self.assertEqual(dcriis_core.negotiate_resource_media_type("text/html"), "text/html")
        self.assertEqual(dcriis_core.negotiate_resource_media_type("application/json"), "application/json")
        self.assertEqual(dcriis_core.negotiate_resource_media_type("application/ld+json"), "application/ld+json")
        self.assertIsNone(dcriis_core.negotiate_resource_media_type("application/xml"))

    def test_resource_html_representation_uses_canonical_uri(self):
        html = server.dcriis_resource_html(DummyHandler(), "Tang_Cloud_001").decode("utf-8")

        self.assertIn("http://127.0.0.1:8182/id/Tang_Cloud_001", html)
        self.assertIn("Tang cloud pattern 001", html)
        self.assertIn("\u5510\u4ee3\u4e91\u7eb9 001", html)

    def test_dcriis_annotation_targets_iiif_region(self):
        payload = server.dcriis_annotation_json(DummyHandler(), "Tang_Cloud_001")

        self.assertEqual(payload["@context"], "http://www.w3.org/ns/anno.jsonld")
        self.assertEqual(payload["type"], "Annotation")
        self.assertEqual(payload["motivation"], "tagging")
        self.assertIn("#xywh=", payload["target"])
        self.assertIn("cloud motif", payload["body"]["value"])
        self.assertIn("creator", payload)
        self.assertIn("created", payload)
        self.assertIn("dcterms:source", payload)

    def test_dcriis_conformance_lists_supported_capabilities(self):
        payload = server.dcriis_conformance_json(DummyHandler())

        self.assertEqual(payload["type"], "DCRIISConformanceStatement")
        self.assertEqual(payload["profileVersion"], "0.2-draft")
        self.assertIn("DCRIIS Core Profile", payload["implements"])
        self.assertIn("IIIF Image API 3.0 Level 1", payload["implements"])
        self.assertIn("IIIF image service", payload["requiredCapabilities"])
        self.assertIn("IIIF Image API 3.0 Level 1", payload["requiredCapabilities"])
        self.assertIn("review write bearer-token gate", payload["requiredCapabilities"])
        self.assertIn("JSON-LD export", payload["requiredCapabilities"])
        self.assertIn("actionable HTTP resource identifiers", payload["requiredCapabilities"])
        self.assertIn("content negotiation", payload["requiredCapabilities"])
        self.assertIn("RDF graph export", payload["requiredCapabilities"])
        self.assertIn("SHACL validation", payload["requiredCapabilities"])
        self.assertIn("read-only SPARQL query endpoint", payload["requiredCapabilities"])
        self.assertIn("complete CIDOC CRM mapping", payload["outOfScope"])
        self.assertIn("profile", payload)
        self.assertIn("validation", payload)

    def test_dcriis_home_html_contains_language_toggle_and_chinese_content(self):
        html = server.dcriis_home_html(DummyHandler()).decode("utf-8")

        self.assertIn('data-lang-target="zh"', html)
        self.assertIn('data-lang-target="en"', html)
        self.assertIn('href="/dcriis/review"', html)
        self.assertIn('href="/dcriis/graph"', html)
        self.assertIn("DCRIIS Core Profile evidence", html)
        self.assertIn("DCRIIS 核心画像证据", html)
        self.assertIn("唐代云纹 001", html)

    def test_graph_page_is_bilingual_and_interactive(self):
        graph_html = getattr(server, "dcriis_graph_html", None)

        self.assertIsNotNone(graph_html)
        html = graph_html(DummyHandler()).decode("utf-8")
        self.assertIn("DCRIIS knowledge graph", html)
        self.assertIn("DCRIIS 知识图谱", html)
        self.assertIn('id="graph-canvas"', html)
        self.assertIn('id="graph-search"', html)
        self.assertIn('id="graph-details"', html)
        self.assertIn("/dcriis/api/resources", html)
        self.assertIn("/dcriis/api/alignments", html)
        self.assertNotIn("https://cdn", html)

    def test_dcriis_home_handler_uses_view_layer(self):
        original = dcriis_view.dcriis_home_html
        calls = []

        def fake_view(records, html_page):
            calls.append((records, html_page))
            return b"delegated"

        try:
            dcriis_view.dcriis_home_html = fake_view

            self.assertEqual(server.dcriis_home_html(DummyHandler()), b"delegated")
        finally:
            dcriis_view.dcriis_home_html = original

        self.assertEqual(len(calls), 1)
        self.assertEqual(len(calls[0][0]), 10)
        self.assertIs(calls[0][1], server.html_page)


class DcriisProfileTests(unittest.TestCase):
    def test_core_profile_assets_are_machine_readable(self):
        profile = dcriis_core.load_dcriis_profile()
        context = dcriis_core.load_dcriis_profile_context()
        schema = dcriis_core.load_dcriis_profile_schema()
        shapes = dcriis_core.load_dcriis_profile_shapes()

        self.assertEqual(profile["version"], "0.2-draft")
        self.assertEqual(profile["status"], "implementation-draft")
        self.assertIn("actionable HTTP resource identifiers", profile["capabilities"])
        self.assertIn("content negotiation", profile["capabilities"])
        self.assertIn("RDF graph export", profile["capabilities"])
        self.assertIn("SHACL validation", profile["capabilities"])
        self.assertIn("read-only SPARQL query endpoint", profile["capabilities"])
        self.assertIn("rights", profile["requiredFields"])
        self.assertIn("creator", profile["recommendedFields"])
        self.assertIn("@context", context)
        self.assertIn("https://json-schema.org/draft/2020-12/schema", schema.values())
        self.assertIn("sh:NodeShape", shapes)

    def test_profile_validator_reports_missing_required_field(self):
        record = dict(dcriis_core.load_dcriis_records(server.INVENTORY)[0])
        record.pop("rights")

        result = dcriis_core.validate_dcriis_record(record, server.INVENTORY)

        self.assertFalse(result["valid"])
        self.assertIn("Missing required field: rights", result["errors"])

    def test_validation_report_confirms_all_curated_records(self):
        report = server.dcriis_validation_json(DummyHandler())

        self.assertEqual(report["type"], "DCRIISValidationReport")
        self.assertEqual(report["profileVersion"], "0.2-draft")
        self.assertTrue(report["valid"])
        self.assertEqual(report["recordCount"], 10)
        self.assertEqual(report["validCount"], 10)
        self.assertEqual(report["invalidCount"], 0)
        self.assertEqual(len(report["results"]), 10)

    def test_profile_payload_links_machine_readable_artifacts(self):
        payload = server.dcriis_profile_json(DummyHandler())

        self.assertEqual(payload["type"], "DCRIISCoreProfile")
        self.assertEqual(payload["version"], "0.2-draft")
        self.assertTrue(payload["artifacts"]["context"].endswith("/profile/context.jsonld"))
        self.assertTrue(payload["artifacts"]["schema"].endswith("/profile/schema.json"))
        self.assertTrue(payload["artifacts"]["shapes"].endswith("/profile/shapes.ttl"))



class DcriisSourceAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.source_path = server.NAMING_INDEX_PATH


    def test_naming_adapter_compatibility_exports_remain_available(self):
        records = dcriis_sources.load_naming_index(self.source_path)
        assertions = dcriis_sources.build_alignments(
            DummyHandler(),
            dcriis_core.load_dcriis_records(server.INVENTORY),
            records,
        )

        self.assertIs(dcriis_sources.load_naming_index, dcriis_source_naming.load_naming_index)
        self.assertEqual(dcriis_sources.DATASET_ID, "cloud-pattern-naming-index")
        self.assertEqual(len(records), 20)
        self.assertEqual(len(assertions), 10)

    def test_alignment_fingerprint_is_stable_and_present(self):
        records = dcriis_sources.load_naming_index(self.source_path)
        assertion = dcriis_sources.build_alignments(
            DummyHandler(),
            dcriis_core.load_dcriis_records(server.INVENTORY),
            records,
        )[0]
        reordered = dict(reversed(list(assertion.items())))

        self.assertRegex(records[0]["sourceRowSha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(assertion["evidenceFingerprint"], r"^[0-9a-f]{64}$")
        self.assertEqual(dcriis_sources.evidence_fingerprint(assertion), dcriis_sources.evidence_fingerprint(reordered))
    def test_tabular_source_adapter_loads_twenty_source_records(self):
        records = dcriis_sources.load_naming_index(self.source_path)

        self.assertEqual(len(records), 20)
        self.assertEqual(records[0]["sourceId"], "Tang_Cloud_001")
        self.assertEqual(records[0]["sourceRow"], 2)
        self.assertEqual(records[0]["fullImage"], "Tang_Cloud_001_full.jpg")

    def test_exact_alignment_matches_ten_curated_resources(self):
        resources = dcriis_core.load_dcriis_records(server.INVENTORY)
        source_records = dcriis_sources.load_naming_index(self.source_path)

        assertions = dcriis_sources.build_alignments(DummyHandler(), resources, source_records)

        self.assertEqual(len(assertions), 10)
        self.assertTrue(all(item["method"] == "exact-identifier-and-filename-match" for item in assertions))
        self.assertTrue(all(item["confidence"] == 1.0 for item in assertions))
        self.assertTrue(all(item["reviewStatus"] == "proposed" for item in assertions))

    def test_alignment_assertion_preserves_auditable_evidence(self):
        payload = server.dcriis_alignment_json(DummyHandler(), "cloud-pattern-naming-index--Tang_Cloud_001")

        self.assertEqual(payload["type"], "DCRIISAlignmentAssertion")
        self.assertEqual(payload["subject"], "http://127.0.0.1:8182/id/Tang_Cloud_001")
        self.assertTrue(payload["object"].endswith("/records/Tang_Cloud_001"))
        self.assertEqual(payload["evidence"]["sourceRow"], 2)
        self.assertEqual(payload["evidence"]["matchedFields"], ["id", "fullImage", "detailImage"])

    def test_resource_alignment_query_returns_one_assertion(self):
        payload = server.dcriis_resource_alignments_json(DummyHandler(), "Tang_Cloud_001")

        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["items"][0]["confidence"], 1.0)

    def test_source_and_alignment_collections_report_mapping_counts(self):
        sources = server.dcriis_sources_json(DummyHandler())
        alignments = server.dcriis_alignments_json(DummyHandler())

        self.assertEqual(sources["total"], 2)
        by_id = {item["sourceId"]: item for item in sources["items"]}
        self.assertEqual(set(by_id), {
            "cloud-pattern-naming-index",
            "national-palace-museum-iiif",
        })
        self.assertEqual(by_id["cloud-pattern-naming-index"]["recordCount"], 20)
        self.assertEqual(
            by_id["cloud-pattern-naming-index"]["matchedResourceCount"],
            10,
        )
        self.assertEqual(by_id["national-palace-museum-iiif"]["recordCount"], 10)
        self.assertEqual(
            by_id["national-palace-museum-iiif"]["matchedResourceCount"],
            14,
        )
        self.assertEqual(alignments["total"], 24)

    def test_alignment_collection_filters_by_source_predicate_and_status(self):
        with TemporaryDirectory() as directory, patch.object(
            server,
            "REVIEW_DATA_PATH",
            Path(directory) / "reviews.json",
        ):
            payload = server.dcriis_alignments_json(
                DummyHandler(),
                {
                    "source": "national-palace-museum-iiif",
                    "predicate": "relatedMotif",
                    "status": "proposed",
                },
            )

        self.assertEqual(payload["total"], 14)
        self.assertTrue(
            all(item["sourceId"] == "national-palace-museum-iiif" for item in payload["items"])
        )

    def test_generic_npm_dataset_and_record_routes(self):
        dataset = server.dcriis_source_dataset_json(
            DummyHandler(),
            "national-palace-museum-iiif",
        )
        record = server.dcriis_source_record_json(
            DummyHandler(),
            "national-palace-museum-iiif",
            "npm-U-2560",
        )

        self.assertEqual(dataset["recordCount"], 10)
        self.assertEqual(len(dataset["records"]), 10)
        self.assertEqual(record["sourceId"], "npm-U-2560")
        self.assertTrue(record["sourceDataset"].endswith("/national-palace-museum-iiif"))

        request = DummyRequest(
            "/dcriis/api/sources/national-palace-museum-iiif/records/npm-U-2560"
        )
        server.Handler.do_GET(request)
        self.assertIn(("status", 200), request.events)
        self.assertEqual(json.loads(request.wfile.getvalue())["sourceId"], "npm-U-2560")

    def test_missing_npm_snapshot_isolated_from_core_and_reported_structurally(self):
        with TemporaryDirectory() as directory:
            missing_root = Path(directory) / "missing"
            with patch.object(server, "NPM_SOURCE_ROOT", missing_root):
                self.assertEqual(
                    server.dcriis_resources_json(DummyHandler())["total"],
                    10,
                )
                with self.assertRaises(dcriis_source_npm.SourceSnapshotError):
                    server.dcriis_sources_json(DummyHandler())

                request = DummyRequest("/dcriis/api/sources")
                server.Handler.do_GET(request)
                self.assertIn(("status", 500), request.events)
                self.assertEqual(
                    json.loads(request.wfile.getvalue()),
                    {
                        "error": "Source snapshot is unavailable",
                        "code": "source_snapshot_error",
                        "source": "national-palace-museum-iiif",
                    },
                )

    def test_conformance_declares_multi_source_alignment_capabilities(self):
        payload = server.dcriis_conformance_json(DummyHandler())

        self.assertIn("source adapter", payload["requiredCapabilities"])
        self.assertIn("auditable entity alignment assertions", payload["requiredCapabilities"])
        self.assertEqual(payload["sourceAdapterCount"], 2)
        self.assertEqual(
            payload["sourceAdapters"],
            ["cloud-pattern-naming-index", "national-palace-museum-iiif"],
        )
        self.assertIn("cross-institutional provenance", payload["requiredCapabilities"])
        self.assertIn("deterministic candidate generation", payload["requiredCapabilities"])
        self.assertIn("evidence-version-aware review", payload["requiredCapabilities"])

class DcriisReviewStorageTests(unittest.TestCase):
    def test_load_reviews_returns_empty_list_for_missing_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reviews.json"

            self.assertEqual(dcriis_reviews.load_reviews(path), [])

    def test_load_reviews_rejects_malformed_documents(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reviews.json"
            malformed_documents = ([], {}, {"reviews": {}})

            for document in malformed_documents:
                with self.subTest(document=document):
                    path.write_text(json.dumps(document), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        dcriis_reviews.load_reviews(path)

    def test_review_body_must_be_mapping(self):
        with self.assertRaises(ValueError):
            dcriis_reviews.validate_review_input([])

    def test_review_status_must_be_approved_or_rejected(self):
        with self.assertRaises(ValueError):
            dcriis_reviews.validate_review_input({"status": "proposed", "reviewer": "Ada"})

    def test_reviewer_must_be_non_blank_text(self):
        for reviewer in (None, 42, "   "):
            with self.subTest(reviewer=reviewer):
                with self.assertRaises(ValueError):
                    dcriis_reviews.validate_review_input(
                        {"status": "approved", "reviewer": reviewer}
                    )

    def test_note_must_be_text(self):
        with self.assertRaises(ValueError):
            dcriis_reviews.validate_review_input(
                {"status": "approved", "reviewer": "Ada", "note": 42}
            )

    def test_review_input_trims_text_and_enforces_length_bounds(self):
        validated = dcriis_reviews.validate_review_input(
            {"status": "approved", "reviewer": f" {'r' * 120} ", "note": f" {'n' * 2000} "}
        )

        self.assertEqual(validated["reviewer"], "r" * 120)
        self.assertEqual(validated["note"], "n" * 2000)
        for payload in (
            {"status": "approved", "reviewer": "r" * 121},
            {"status": "approved", "reviewer": "Ada", "note": "n" * 2001},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    dcriis_reviews.validate_review_input(payload)

    def test_append_two_reviews_and_reload_in_order(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reviews.json"
            first = dcriis_reviews.append_review(
                path,
                "alignment-1",
                "a" * 64,
                {"status": "approved", "reviewer": " Ada ", "note": " First note "},
                event_id="urn:uuid:first",
                created="2026-07-13T01:00:00Z",
            )
            second = dcriis_reviews.append_review(
                path,
                "alignment-1",
                "a" * 64,
                {"status": "rejected", "reviewer": "Lin", "note": "Second note"},
                event_id="urn:uuid:second",
                created="2026-07-13T02:00:00Z",
            )

            self.assertEqual(
                dcriis_reviews.load_reviews(path),
                [
                    {
                        "id": "urn:uuid:first",
                        "alignmentId": "alignment-1",
                        "evidenceFingerprint": "a" * 64,
                        "status": "approved",
                        "reviewer": "Ada",
                        "created": "2026-07-13T01:00:00Z",
                        "note": "First note",
                    },
                    {
                        "id": "urn:uuid:second",
                        "alignmentId": "alignment-1",
                        "evidenceFingerprint": "a" * 64,
                        "status": "rejected",
                        "reviewer": "Lin",
                        "created": "2026-07-13T02:00:00Z",
                        "note": "Second note",
                    },
                ],
            )
            self.assertEqual(first["id"], "urn:uuid:first")
            self.assertEqual(second["id"], "urn:uuid:second")
            self.assertFalse(path.with_name(f"{path.name}.tmp").exists())


class DcriisReviewPayloadTests(unittest.TestCase):
    def test_overlay_uses_latest_review_without_mutating_inputs(self):
        assertions = [
            {
                "localId": "alignment/1",
                "evidenceFingerprint": "a" * 64,
                "method": "exact-match",
                "confidence": 1.0,
                "reviewStatus": "proposed",
                "evidence": {"sourceValues": {"id": "source-1"}},
            },
            {
                "localId": "alignment-2",
                "evidenceFingerprint": "b" * 64,
                "method": "exact-match",
                "confidence": 0.9,
                "reviewStatus": "proposed",
                "evidence": {"sourceValues": {"id": "source-2"}},
            },
        ]
        events = [
            {
                "id": "urn:uuid:first",
                "alignmentId": "alignment/1",
                "evidenceFingerprint": "a" * 64,
                "status": "approved",
                "reviewer": "Ada",
                "created": "2026-07-13T01:00:00Z",
                "note": "First",
            },
            {
                "id": "urn:uuid:second",
                "alignmentId": "alignment/1",
                "evidenceFingerprint": "a" * 64,
                "status": "rejected",
                "reviewer": "Lin",
                "created": "2026-07-13T02:00:00Z",
                "note": "Latest",
            },
        ]
        original_assertions = deepcopy(assertions)
        original_events = deepcopy(events)

        overlaid = dcriis_reviews.apply_review_state(DummyHandler(), assertions, events)

        self.assertEqual(overlaid[0]["reviewStatus"], "rejected")
        self.assertEqual(overlaid[0]["latestReview"], events[1])
        self.assertEqual(
            overlaid[0]["reviews"],
            "http://127.0.0.1:8182/dcriis/api/alignments/alignment%2F1/reviews",
        )
        self.assertEqual(overlaid[0]["method"], "exact-match")
        self.assertEqual(overlaid[0]["confidence"], 1.0)
        self.assertEqual(overlaid[1]["reviewStatus"], "proposed")
        self.assertIsNone(overlaid[1]["latestReview"])
        self.assertEqual(assertions, original_assertions)
        self.assertEqual(events, original_events)
        overlaid[0]["evidence"]["sourceValues"]["id"] = "changed"
        overlaid[0]["latestReview"]["note"] = "changed"
        self.assertEqual(assertions, original_assertions)
        self.assertEqual(events, original_events)

    def test_collection_and_alignment_history_report_totals(self):
        current = "a" * 64
        events = [
            {
                "id": "urn:uuid:first",
                "alignmentId": "alignment/1",
                "evidenceFingerprint": current,
            },
            {
                "id": "urn:uuid:second",
                "alignmentId": "alignment-2",
                "evidenceFingerprint": current,
            },
            {
                "id": "urn:uuid:third",
                "alignmentId": "alignment/1",
                "evidenceFingerprint": "o" * 64,
            },
        ]

        collection = dcriis_reviews.reviews_json(DummyHandler(), events)
        history = dcriis_reviews.alignment_reviews_json(
            DummyHandler(), events, "alignment/1", current
        )

        self.assertEqual(collection["total"], 3)
        self.assertEqual(collection["items"], events)
        self.assertEqual(history["total"], 2)
        self.assertEqual(history["currentReviewCount"], 1)
        self.assertEqual(history["staleReviewCount"], 1)
        self.assertEqual(
            history["items"],
            [
                {**events[0], "currentEvidence": True},
                {**events[2], "currentEvidence": False},
            ],
        )
        self.assertEqual(
            history["id"],
            "http://127.0.0.1:8182/dcriis/api/alignments/alignment%2F1/reviews",
        )


    def test_review_projects_only_for_current_fingerprint(self):
        assertion = {
            "localId": "alignment-1",
            "evidenceFingerprint": "c" * 64,
            "reviewStatus": "proposed",
        }
        events = [
            {
                "alignmentId": "alignment-1",
                "evidenceFingerprint": "o" * 64,
                "status": "approved",
            },
            {
                "alignmentId": "alignment-1",
                "evidenceFingerprint": "c" * 64,
                "status": "rejected",
            },
        ]

        projected = dcriis_reviews.apply_review_state(
            DummyHandler(), [assertion], events
        )[0]

        self.assertEqual(projected["reviewStatus"], "rejected")
        self.assertEqual(projected["currentReviewCount"], 1)
        self.assertEqual(projected["staleReviewCount"], 1)

    def test_legacy_review_without_fingerprint_is_historical_only(self):
        assertion = {
            "localId": "alignment-1",
            "evidenceFingerprint": "c" * 64,
            "reviewStatus": "proposed",
        }

        projected = dcriis_reviews.apply_review_state(
            DummyHandler(),
            [assertion],
            [{"alignmentId": "alignment-1", "status": "approved"}],
        )[0]

        self.assertEqual(projected["reviewStatus"], "proposed")
        self.assertEqual(projected["currentReviewCount"], 0)
        self.assertEqual(projected["staleReviewCount"], 1)

    def test_alignment_history_marks_current_and_stale_evidence(self):
        current = "c" * 64
        events = [
            {"alignmentId": "alignment-1", "evidenceFingerprint": "o" * 64},
            {"alignmentId": "alignment-1", "evidenceFingerprint": current},
            {"alignmentId": "alignment-2", "evidenceFingerprint": current},
        ]

        history = dcriis_reviews.alignment_reviews_json(
            DummyHandler(), events, "alignment-1", current
        )

        self.assertEqual(history["currentReviewCount"], 1)
        self.assertEqual(history["staleReviewCount"], 1)
        self.assertEqual(
            [item["currentEvidence"] for item in history["items"]],
            [False, True],
        )


class DcriisReviewIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.original_review_data_path = getattr(server, "REVIEW_DATA_PATH", None)
        self.original_review_token = getattr(server, "REVIEW_TOKEN", None)
        self.original_review_origins = getattr(server, "REVIEW_ALLOWED_ORIGINS", None)
        self.original_review_rate_limit = getattr(server, "REVIEW_RATE_LIMIT", None)
        server.REVIEW_DATA_PATH = Path(self.directory.name) / "reviews.json"
        server.REVIEW_TOKEN = "test-token"
        server.REVIEW_ALLOWED_ORIGINS = frozenset({"http://127.0.0.1:8182"})
        server.REVIEW_RATE_LIMIT = 100
        server.REVIEW_REQUESTS.clear()

    def tearDown(self):
        if self.original_review_data_path is None:
            del server.REVIEW_DATA_PATH
        else:
            server.REVIEW_DATA_PATH = self.original_review_data_path
        server.REVIEW_TOKEN = self.original_review_token
        server.REVIEW_ALLOWED_ORIGINS = self.original_review_origins
        server.REVIEW_RATE_LIMIT = self.original_review_rate_limit
        server.REVIEW_REQUESTS.clear()
        self.directory.cleanup()

    @staticmethod
    def review_headers(**overrides):
        headers = {
            "Authorization": "Bearer test-token",
            "Content-Type": "application/json",
            "Origin": "http://127.0.0.1:8182",
        }
        headers.update(overrides)
        return headers

    def test_reviews_collection_is_initially_empty(self):
        payload = server.dcriis_reviews_json(DummyHandler())

        self.assertEqual(payload["total"], 0)
        self.assertEqual(payload["items"], [])

    def test_review_page_is_bilingual_and_actionable(self):
        html = server.dcriis_review_html(DummyHandler()).decode("utf-8")

        self.assertIn("Alignment review queue", html)
        self.assertIn("对齐审核队列", html)
        self.assertIn('data-lang-target="en"', html)
        self.assertIn('data-lang-target="zh"', html)
        self.assertIn('href="/dcriis/graph"', html)
        self.assertIn('name="reviewer"', html)
        self.assertIn('id="review-token"', html)
        self.assertIn("'Authorization': 'Bearer ' + reviewToken", html)
        self.assertIn('data-action="approved"', html)
        self.assertIn('data-action="rejected"', html)
        self.assertIn("/dcriis/api/alignments/", html)
        self.assertIn("Source row", html)
        self.assertIn("Matched fields", html)
        self.assertIn("Confidence", html)
        self.assertEqual(html.count('class="review-row"'), 24)

    def test_review_page_shows_cross_source_evidence_side_by_side(self):
        html = server.dcriis_review_html(DummyHandler()).decode("utf-8")

        self.assertIn('id="review-source"', html)
        self.assertIn('id="review-predicate"', html)
        self.assertIn('id="review-status"', html)
        self.assertIn("Related motif candidate", html)
        self.assertIn("相关纹样候选", html)
        self.assertIn("The National Palace Museum, Taipei", html)
        self.assertIn("IIIF Manifest", html)
        self.assertIn('data-source="national-palace-museum-iiif"', html)
        self.assertIn('data-predicate="relatedMotif"', html)
        self.assertIn("/dcriis/source-assets/npm/", html)
        self.assertEqual(html.count('class="review-row"'), 24)

    def test_cached_npm_thumbnail_route_returns_image(self):
        snapshot = server.dcriis_npm_snapshot()
        record = snapshot["records"][0]
        request = DummyRequest(
            f"/dcriis/source-assets/npm/{snapshot['version']}/{record['thumbnailPath']}"
        )

        server.Handler.do_GET(request)

        self.assertIn(("status", 200), request.events)
        self.assertIn(("header", "Content-Type", "image/jpeg"), request.events)
        with Image.open(BytesIO(request.wfile.getvalue())) as image:
            self.assertGreater(image.width, 0)
            self.assertGreater(image.height, 0)


    def test_get_review_page_route_returns_html(self):
        request = DummyRequest("/dcriis/review")

        server.Handler.do_GET(request)

        self.assertIn(("status", 200), request.events)
        self.assertIn(("header", "Content-Type", "text/html; charset=utf-8"), request.events)
        html = request.wfile.getvalue().decode("utf-8")
        self.assertIn("Alignment review queue", html)
        self.assertIn("对齐审核队列", html)

    def test_get_graph_page_route_returns_html(self):
        request = DummyRequest("/dcriis/graph")

        server.Handler.do_GET(request)

        self.assertIn(("status", 200), request.events)
        self.assertIn(("header", "Content-Type", "text/html; charset=utf-8"), request.events)
        html = request.wfile.getvalue().decode("utf-8")
        self.assertIn("DCRIIS knowledge graph", html)
        self.assertIn("DCRIIS 知识图谱", html)

    def test_create_review_persists_and_approves_alignment(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"

        review = server.dcriis_create_review(
            DummyHandler(),
            alignment_id,
            {"status": "approved", "reviewer": "Ada", "note": "Verified"},
        )
        alignment = server.dcriis_alignment_json(DummyHandler(), alignment_id)

        self.assertEqual(dcriis_reviews.load_reviews(server.REVIEW_DATA_PATH), [review])
        self.assertRegex(review["evidenceFingerprint"], r"^[0-9a-f]{64}$")
        self.assertEqual(
            review["evidenceFingerprint"],
            alignment["evidenceFingerprint"],
        )
        self.assertEqual(alignment["reviewStatus"], "approved")
        self.assertEqual(alignment["latestReview"], review)

    def test_unknown_alignment_does_not_create_review_file(self):
        with self.assertRaises(KeyError):
            server.dcriis_create_review(
                DummyHandler(),
                "unknown-alignment",
                {"status": "approved", "reviewer": "Ada"},
            )

        self.assertFalse(server.REVIEW_DATA_PATH.exists())

    def test_alignment_history_preserves_review_order(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        first = server.dcriis_create_review(
            DummyHandler(), alignment_id, {"status": "approved", "reviewer": "Ada"}
        )
        second = server.dcriis_create_review(
            DummyHandler(), alignment_id, {"status": "rejected", "reviewer": "Lin"}
        )

        history = server.dcriis_alignment_reviews_json(DummyHandler(), alignment_id)

        self.assertEqual(history["total"], 2)
        self.assertEqual(history["currentReviewCount"], 2)
        self.assertEqual(history["staleReviewCount"], 0)
        self.assertEqual(
            history["items"],
            [
                {**first, "currentEvidence": True},
                {**second, "currentEvidence": True},
            ],
        )

    def test_read_json_body_returns_decoded_object(self):
        request = DummyRequest(
            "/dcriis/api/alignments/alignment-1/reviews",
            json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(),
        )

        self.assertEqual(
            server.Handler.read_json_body(request),
            {"status": "approved", "reviewer": "Ada"},
        )

    def test_read_json_body_rejects_malformed_json(self):
        request = DummyRequest("/dcriis/api/alignments/alignment-1/reviews", b"{")

        with self.assertRaises(ValueError):
            server.Handler.read_json_body(request)

    def test_read_json_body_rejects_oversize_body_before_reading(self):
        request = DummyRequest(
            "/dcriis/api/alignments/alignment-1/reviews",
            b"x" * (server.MAX_JSON_BODY + 1),
        )

        with self.assertRaises(ValueError):
            server.Handler.read_json_body(request)

        self.assertEqual(request.rfile.tell(), 0)

    def test_read_json_body_rejects_missing_invalid_and_empty_lengths(self):
        for content_length in (None, "invalid", 0):
            with self.subTest(content_length=content_length):
                request = DummyRequest(
                    "/dcriis/api/alignments/alignment-1/reviews",
                    b"{}",
                    content_length,
                )
                with self.assertRaises(ValueError):
                    server.Handler.read_json_body(request)

    def test_post_review_returns_201_and_persists_event(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            json.dumps(
                {"status": "approved", "reviewer": "Ada", "note": "Verified"}
            ).encode("utf-8"),
            headers=self.review_headers(),
        )

        server.Handler.do_POST(request)

        self.assertIn(("status", 201), request.events)
        self.assertFalse(
            any(event[:2] == ("header", "Access-Control-Allow-Origin") for event in request.events)
        )
        payload = json.loads(request.wfile.getvalue().decode("utf-8"))
        self.assertEqual(payload["alignmentId"], alignment_id)
        self.assertEqual(dcriis_reviews.load_reviews(server.REVIEW_DATA_PATH), [payload])
        self.assertTrue(any(event[0] == "log_message" for event in request.events))

    def test_post_review_validation_error_returns_400(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            json.dumps({"status": "proposed", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(),
        )

        server.Handler.do_POST(request)

        self.assertIn(("status", 400), request.events)
        self.assertFalse(server.REVIEW_DATA_PATH.exists())

    def test_post_unknown_alignment_returns_404_without_write(self):
        request = DummyRequest(
            "/dcriis/api/alignments/unknown-alignment/reviews",
            json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(),
        )

        server.Handler.do_POST(request)

        self.assertIn(("status", 404), request.events)
        self.assertFalse(server.REVIEW_DATA_PATH.exists())

    def test_post_unknown_route_returns_404_without_reading_body(self):
        request = DummyRequest("/dcriis/api/unknown", content_length=None)

        server.Handler.do_POST(request)

        self.assertIn(("status", 404), request.events)

    def test_get_reviews_collection_route_returns_empty_collection(self):
        request = DummyRequest("/dcriis/api/reviews")

        server.Handler.do_GET(request)

        self.assertIn(("status", 200), request.events)
        payload = json.loads(request.wfile.getvalue().decode("utf-8"))
        self.assertEqual(payload["total"], 0)

    def test_get_alignment_history_route_precedes_generic_alignment_route(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        server.dcriis_create_review(
            DummyHandler(), alignment_id, {"status": "approved", "reviewer": "Ada"}
        )
        request = DummyRequest(f"/dcriis/api/alignments/{alignment_id}/reviews")

        server.Handler.do_GET(request)

        self.assertIn(("status", 200), request.events)
        payload = json.loads(request.wfile.getvalue().decode("utf-8"))
        self.assertEqual(payload["type"], "DCRIISAlignmentReviewCollection")
        self.assertEqual(payload["alignmentId"], alignment_id)
        self.assertEqual(payload["total"], 1)

    def test_get_malformed_review_store_returns_500(self):
        server.REVIEW_DATA_PATH.write_text("{", encoding="utf-8")
        request = DummyRequest("/dcriis/api/reviews")

        server.Handler.do_GET(request)

        self.assertIn(("status", 500), request.events)
        self.assertEqual(
            json.loads(request.wfile.getvalue().decode("utf-8")),
            {"error": "Review store is unavailable"},
        )

    def test_post_structurally_malformed_review_store_returns_500(self):
        malformed = json.dumps({"reviews": {}})
        server.REVIEW_DATA_PATH.write_text(malformed, encoding="utf-8")
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(),
        )

        server.Handler.do_POST(request)

        self.assertIn(("status", 500), request.events)
        self.assertEqual(
            json.loads(request.wfile.getvalue().decode("utf-8")),
            {"error": "Review store is unavailable"},
        )
        self.assertEqual(server.REVIEW_DATA_PATH.read_text(encoding="utf-8"), malformed)

    def test_post_append_oserror_returns_500_and_logs_cause(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(),
        )
        original = dcriis_reviews.append_review

        def fail_append(*args, **kwargs):
            raise OSError("disk full")

        try:
            dcriis_reviews.append_review = fail_append
            server.Handler.do_POST(request)
        finally:
            dcriis_reviews.append_review = original

        self.assertIn(("status", 500), request.events)
        self.assertEqual(
            json.loads(request.wfile.getvalue().decode("utf-8")),
            {"error": "Review store is unavailable"},
        )
        self.assertTrue(
            any(event[0] == "log_error" and "disk full" in event[1] for event in request.events)
        )
        self.assertIs(dcriis_reviews.append_review, original)

    def test_post_review_requires_configured_token(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        body = json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8")
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            body,
            headers={
                "Content-Type": "application/json",
                "Origin": "http://127.0.0.1:8182",
            },
        )

        server.Handler.do_POST(request)

        self.assertIn(("status", 401), request.events)
        self.assertFalse(server.REVIEW_DATA_PATH.exists())
        self.assertFalse(
            any(event[:2] == ("header", "Access-Control-Allow-Origin") for event in request.events)
        )

    def test_post_review_is_disabled_when_server_token_is_unset(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(),
        )

        with patch.object(server, "REVIEW_TOKEN", ""):
            server.Handler.do_POST(request)

        self.assertIn(("status", 503), request.events)
        self.assertFalse(server.REVIEW_DATA_PATH.exists())

    def test_post_review_requires_json_content_type(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(**{"Content-Type": "text/plain"}),
        )

        server.Handler.do_POST(request)

        self.assertIn(("status", 415), request.events)
        self.assertFalse(server.REVIEW_DATA_PATH.exists())

    def test_post_review_rejects_untrusted_origin(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        request = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8"),
            headers=self.review_headers(Origin="https://attacker.example"),
        )

        server.Handler.do_POST(request)

        self.assertIn(("status", 403), request.events)
        self.assertFalse(server.REVIEW_DATA_PATH.exists())

    def test_post_review_rate_limit_returns_429(self):
        alignment_id = "cloud-pattern-naming-index--Tang_Cloud_001"
        body = json.dumps({"status": "approved", "reviewer": "Ada"}).encode("utf-8")
        server.REVIEW_RATE_LIMIT = 1
        first = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            body,
            headers=self.review_headers(),
        )
        second = DummyRequest(
            f"/dcriis/api/alignments/{alignment_id}/reviews",
            body,
            headers=self.review_headers(),
        )

        server.Handler.do_POST(first)
        server.Handler.do_POST(second)

        self.assertIn(("status", 201), first.events)
        self.assertIn(("status", 429), second.events)
        self.assertTrue(any(event[:2] == ("header", "Retry-After") for event in second.events))

class DcriisGraphTests(unittest.TestCase):
    def setUp(self):
        server.clear_runtime_caches()

    def tearDown(self):
        server.clear_runtime_caches()

    def build_graph(self):
        records = dcriis_core.dcriis_public_records(DummyHandler(), server.INVENTORY)
        alignments = server.dcriis_alignment_assertions(DummyHandler())
        return dcriis_graph.build_graph(records, alignments)

    def build_reviewed_graph(self):
        records = dcriis_core.dcriis_public_records(DummyHandler(), server.INVENTORY)
        alignment = deepcopy(server.dcriis_alignment_assertions(DummyHandler())[0])
        alignment["reviewStatus"] = "approved"
        alignment["latestReview"] = {
            "id": "urn:uuid:11111111-1111-4111-8111-111111111111",
            "alignmentId": alignment["id"],
            "evidenceFingerprint": alignment["evidenceFingerprint"],
            "status": "approved",
            "reviewer": "Test Reviewer",
            "created": "2026-07-13T08:30:00Z",
            "note": "Source row verified.",
        }
        return dcriis_graph.build_graph(records, [alignment]), alignment

    def test_graph_contains_dcriis_and_cidoc_crm_resource_types(self):
        graph = self.build_graph()
        resource = URIRef("http://127.0.0.1:8182/id/Tang_Cloud_001")

        self.assertIn((resource, RDF.type, dcriis_graph.DCRIIS.DigitalCulturalResource), graph)
        self.assertIn((resource, RDF.type, dcriis_graph.CRM.E36_Visual_Item), graph)
        self.assertIn(
            (resource, DCTERMS.identifier, Literal("dcriis:cloud-pattern:Tang_Cloud_001")),
            graph,
        )
        self.assertGreater(len(graph), 150)

    def test_graph_serializes_turtle_and_jsonld(self):
        graph = self.build_graph()

        turtle = dcriis_graph.serialize_graph(graph, "turtle")
        jsonld = dcriis_graph.serialize_graph(graph, "json-ld")

        self.assertIn("@prefix dcriis:", turtle)
        self.assertIn("http://127.0.0.1:8182/id/Tang_Cloud_001", turtle)
        self.assertIn("http://127.0.0.1:8182/id/Tang_Cloud_001", jsonld)

    def test_runtime_graph_cache_reuses_graph_until_review_state_changes(self):
        with TemporaryDirectory() as directory:
            review_path = Path(directory) / "reviews.json"
            with (
                patch.object(server, "REVIEW_DATA_PATH", review_path),
                patch.object(dcriis_graph, "build_graph", wraps=dcriis_graph.build_graph) as build,
            ):
                first = server.dcriis_rdf_graph(DummyHandler())
                second = server.dcriis_rdf_graph(DummyHandler())
                review_path.write_text(
                    json.dumps({"reviews": []}) + "\n",
                    encoding="utf-8",
                )
                third = server.dcriis_rdf_graph(DummyHandler())

        self.assertIs(first, second)
        self.assertIsNot(second, third)
        self.assertEqual(build.call_count, 2)

    def test_runtime_graph_cache_reuses_serialization_and_shacl_report(self):
        with (
            patch.object(
                dcriis_graph,
                "serialize_graph",
                wraps=dcriis_graph.serialize_graph,
            ) as serialize,
            patch.object(
                dcriis_graph,
                "validate_graph",
                wraps=dcriis_graph.validate_graph,
            ) as validate,
        ):
            first_turtle = server.dcriis_graph_turtle(DummyHandler())
            second_turtle = server.dcriis_graph_turtle(DummyHandler())
            first_report = server.dcriis_shacl_report_json(DummyHandler())
            first_report["conforms"] = False
            second_report = server.dcriis_shacl_report_json(DummyHandler())

        self.assertEqual(first_turtle, second_turtle)
        self.assertEqual(serialize.call_count, 1)
        self.assertEqual(validate.call_count, 1)
        self.assertTrue(second_report["conforms"])

    def test_graph_contains_alignment_assertion_and_source_record(self):
        graph = self.build_graph()
        resource = URIRef("http://127.0.0.1:8182/id/Tang_Cloud_001")
        source_record = URIRef(
            "http://127.0.0.1:8182/dcriis/api/sources/cloud-pattern-naming-index/records/Tang_Cloud_001"
        )

        self.assertIn((resource, dcriis_graph.DCRIIS.alignedWith, source_record), graph)
        self.assertTrue(any(graph.subjects(RDF.type, dcriis_graph.DCRIIS.AlignmentAssertion)))

    def test_graph_contains_npm_source_and_related_motif_assertion(self):
        graph = server.dcriis_rdf_graph(DummyHandler())
        resource = URIRef("http://127.0.0.1:8182/id/Qing_Cloud_016")

        self.assertIn((resource, dcriis_graph.DCRIIS.relatedMotif, None), graph)
        self.assertFalse(any(predicate == OWL.sameAs for _, predicate, _ in graph))

    def test_graph_contains_npm_source_provenance_and_iiif_metadata(self):
        graph = server.dcriis_rdf_graph(DummyHandler())
        snapshot = server.dcriis_npm_snapshot()
        npm_record = snapshot["records"][0]
        source = URIRef(
            "http://127.0.0.1:8182/dcriis/api/sources/"
            f"national-palace-museum-iiif/records/{npm_record['sourceId']}"
        )

        self.assertIn((source, RDF.type, dcriis_graph.DCRIIS.SourceRecord), graph)
        self.assertIn((source, RDF.type, dcriis_graph.DCRIIS.IIIFSourceRecord), graph)
        self.assertIn(
            (source, DCTERMS.identifier, Literal(npm_record["sourceIdentifier"])),
            graph,
        )
        self.assertIn(
            (source, dcriis_graph.DCRIIS.iiifManifest, URIRef(npm_record["iiifManifest"])),
            graph,
        )
        self.assertIn(
            (
                source,
                dcriis_graph.DCRIIS.iiifImageService,
                URIRef(npm_record["iiifImageService"]),
            ),
            graph,
        )
        self.assertIn(
            (source, dcriis_graph.PROV.wasDerivedFrom, URIRef(npm_record["sourceRecord"])),
            graph,
        )
        self.assertIn(
            (
                source,
                dcriis_graph.DCRIIS.snapshotChecksum,
                Literal(snapshot["snapshotSha256"]),
            ),
            graph,
        )

    def test_graph_contains_latest_alignment_review_event(self):
        graph, alignment = self.build_reviewed_graph()
        assertion = URIRef(alignment["id"])
        review = URIRef(alignment["latestReview"]["id"])

        self.assertIn((assertion, dcriis_graph.DCRIIS.reviewStatus, Literal("approved")), graph)
        self.assertIn((assertion, dcriis_graph.DCRIIS.hasLatestReview, review), graph)
        self.assertIn((review, RDF.type, dcriis_graph.DCRIIS.AlignmentReview), graph)
        self.assertIn((review, dcriis_graph.DCRIIS.reviewStatus, Literal("approved")), graph)
        self.assertIn((review, DCTERMS.creator, Literal("Test Reviewer")), graph)
        self.assertIn(
            (review, DCTERMS.created, Literal("2026-07-13T08:30:00Z", datatype=XSD.dateTime)),
            graph,
        )
        self.assertIn((review, RDFS.comment, Literal("Source row verified.")), graph)
        self.assertIn(
            (assertion, dcriis_graph.DCRIIS.alignmentMethod, Literal(alignment["method"])),
            graph,
        )
        self.assertIn(
            (
                assertion,
                dcriis_graph.PROV.wasDerivedFrom,
                URIRef(alignment["evidence"]["sourceDataset"]),
            ),
            graph,
        )

    def test_unreviewed_alignment_has_no_review_event(self):
        records = dcriis_core.dcriis_public_records(DummyHandler(), server.INVENTORY)
        alignment = deepcopy(server.dcriis_generated_alignment_assertions(DummyHandler())[0])
        graph = dcriis_graph.build_graph(records, [alignment])
        assertion = URIRef(alignment["id"])

        self.assertEqual(list(graph.objects(assertion, dcriis_graph.DCRIIS.hasLatestReview)), [])
        self.assertIn(
            (assertion, dcriis_graph.DCRIIS.reviewStatus, Literal(alignment["reviewStatus"])),
            graph,
        )
        self.assertIn(
            (assertion, dcriis_graph.DCRIIS.alignmentMethod, Literal(alignment["method"])),
            graph,
        )
        self.assertIn(
            (assertion, dcriis_graph.PROV.wasDerivedFrom, URIRef(alignment["evidence"]["sourceDataset"])),
            graph,
        )

    def test_sparql_selects_approved_alignment_assertion(self):
        graph, alignment = self.build_reviewed_graph()
        query = """
PREFIX dcriis: <https://example.org/dcriis/core#>
SELECT ?assertion WHERE {
  ?assertion a dcriis:AlignmentAssertion ;
             dcriis:reviewStatus "approved" .
}
"""
        result = dcriis_graph.execute_readonly_sparql(graph, query)
        self.assertEqual(
            result["results"]["bindings"],
            [{"assertion": {"type": "uri", "value": alignment["id"]}}],
        )

    def test_sparql_selects_only_current_approved_related_motif_assertion(self):
        alignments = [
            deepcopy(item)
            for item in server.dcriis_generated_alignment_assertions(DummyHandler())
            if item["predicate"] == str(dcriis_graph.DCRIIS.relatedMotif)
        ][:2]
        current = alignments[0]
        events = [
            {
                "id": "urn:uuid:22222222-2222-4222-8222-222222222222",
                "alignmentId": current["localId"],
                "evidenceFingerprint": current["evidenceFingerprint"],
                "status": "approved",
                "reviewer": "Test Reviewer",
                "created": "2026-07-16T02:00:00Z",
            },
            {
                "id": "urn:uuid:33333333-3333-4333-8333-333333333333",
                "alignmentId": alignments[1]["localId"],
                "evidenceFingerprint": "0" * 64,
                "status": "approved",
                "reviewer": "Stale Reviewer",
                "created": "2026-07-16T02:01:00Z",
            },
        ]
        projected = dcriis_reviews.apply_review_state(DummyHandler(), alignments, events)
        graph = dcriis_graph.build_graph(
            dcriis_core.dcriis_public_records(DummyHandler(), server.INVENTORY),
            projected,
        )
        query = """
PREFIX dcriis: <https://example.org/dcriis/core#>
SELECT ?resource ?source WHERE {
  ?assertion a dcriis:AlignmentAssertion ;
             dcriis:subject ?resource ;
             dcriis:predicate dcriis:relatedMotif ;
             dcriis:object ?source ;
             dcriis:reviewStatus "approved" .
}
"""

        result = dcriis_graph.execute_readonly_sparql(graph, query)

        self.assertEqual(
            result["results"]["bindings"],
            [
                {
                    "resource": {"type": "uri", "value": current["subject"]},
                    "source": {"type": "uri", "value": current["object"]},
                }
            ],
        )

    def test_graph_emits_alignment_and_current_review_evidence_fingerprints(self):
        alignment = deepcopy(
            next(
                item
                for item in server.dcriis_generated_alignment_assertions(DummyHandler())
                if item["predicate"] == str(dcriis_graph.DCRIIS.relatedMotif)
            )
        )
        event = {
            "id": "urn:uuid:44444444-4444-4444-8444-444444444444",
            "alignmentId": alignment["localId"],
            "evidenceFingerprint": alignment["evidenceFingerprint"],
            "status": "approved",
            "reviewer": "Test Reviewer",
            "created": "2026-07-16T02:02:00Z",
        }
        projected = dcriis_reviews.apply_review_state(DummyHandler(), [alignment], [event])[0]
        graph = dcriis_graph.build_graph(
            dcriis_core.dcriis_public_records(DummyHandler(), server.INVENTORY),
            [projected],
        )
        assertion = URIRef(alignment["id"])
        review = URIRef(event["id"])
        fingerprint = Literal(alignment["evidenceFingerprint"])

        self.assertIn((assertion, dcriis_graph.DCRIIS.evidenceFingerprint, fingerprint), graph)
        self.assertIn((review, dcriis_graph.DCRIIS.evidenceFingerprint, fingerprint), graph)
        self.assertIn(
            (assertion, dcriis_graph.DCRIIS.scopeNote, Literal(alignment["evidence"]["scopeNote"])),
            graph,
        )

    def test_profile_declares_cross_source_graph_terms_and_shapes(self):
        context = dcriis_core.load_dcriis_profile_context()["@context"]
        profile = dcriis_core.load_dcriis_profile()
        shapes = dcriis_core.load_dcriis_profile_shapes()

        for term in (
            "SourceRecord",
            "IIIFSourceRecord",
            "AlignmentAssertion",
            "relatedMotif",
            "evidenceFingerprint",
            "iiifManifest",
            "iiifImageService",
            "snapshotChecksum",
            "scopeNote",
        ):
            self.assertIn(term, context)
        self.assertIn("cross-institutional provenance", profile["capabilities"])
        self.assertIn("dcriis:IIIFSourceRecordShape", shapes)
        self.assertIn("dcriis:AlignmentAssertionShape", shapes)
        self.assertIn("dcriis:AlignmentReviewShape", shapes)

    def test_graph_conforms_to_shacl_with_recommended_warnings(self):
        report = dcriis_graph.validate_graph(
            self.build_graph(),
            dcriis_core.load_dcriis_profile_shapes(),
        )

        self.assertTrue(report["conforms"])
        self.assertEqual(report["severityCounts"]["Violation"], 0)
        self.assertGreaterEqual(report["severityCounts"]["Warning"], 20)

    def test_readonly_sparql_returns_ten_resources(self):
        query = """
PREFIX dcriis: <https://example.org/dcriis/core#>
SELECT ?resource WHERE {
  ?resource a dcriis:DigitalCulturalResource .
}
ORDER BY ?resource
"""
        result = dcriis_graph.execute_readonly_sparql(self.build_graph(), query)

        self.assertEqual(result["head"]["vars"], ["resource"])
        self.assertEqual(len(result["results"]["bindings"]), 10)
        self.assertTrue(all(row["resource"]["type"] == "uri" for row in result["results"]["bindings"]))

    def test_readonly_sparql_rejects_updates(self):
        with self.assertRaises(ValueError):
            dcriis_graph.execute_readonly_sparql(
                self.build_graph(),
                "INSERT DATA { <https://example.org/a> <https://example.org/b> <https://example.org/c> }",
            )

    def test_graph_service_payloads_expose_query_and_validation(self):
        metadata = server.dcriis_graph_json(DummyHandler())
        shacl = server.dcriis_shacl_report_json(DummyHandler())

        self.assertEqual(metadata["type"], "DCRIISGraphService")
        self.assertEqual(metadata["resourceCount"], 10)
        self.assertGreater(metadata["tripleCount"], 150)
        self.assertTrue(metadata["formats"]["turtle"].endswith("/graph.ttl"))
        self.assertTrue(metadata["sparql"].endswith("/sparql"))
        self.assertIn("visualization", metadata)
        self.assertEqual(
            metadata["visualization"],
            "http://127.0.0.1:8182/dcriis/graph",
        )
        self.assertTrue(shacl["conforms"])


class DcriisNpmSnapshotTests(unittest.TestCase):
    CIDS = ["2560", "3319", "55377", "6978", "6784", "25988", "55814", "46282", "48999", "44988"]

    def setUp(self):
        dcriis_source_npm.clear_snapshot_cache()
        self.directory = TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.version = "fixture"
        self.snapshot_dir = self.root / "snapshots" / self.version
        self._write_valid_snapshot()

    def tearDown(self):
        dcriis_source_npm.clear_snapshot_cache()
        self.directory.cleanup()

    @staticmethod
    def _sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _write_valid_snapshot(self):
        records = []
        files = []
        fetched_at = "2026-07-15T00:00:00Z"
        for cid in self.CIDS:
            record_dir = self.snapshot_dir / "records" / cid
            record_dir.mkdir(parents=True, exist_ok=True)
            detail_path = record_dir / "detail.html"
            manifest_path = record_dir / "manifest.json"
            detail_path.write_text(
                f"<dl><dt>文物統一編號</dt><dd>npm-{cid}</dd></dl>",
                encoding="utf-8",
            )
            manifest_path.write_text(
                json.dumps({"@type": "sc:Manifest", "@id": f"https://example.org/{cid}/manifest"}),
                encoding="utf-8",
            )

            thumbnail_path = self.snapshot_dir / "thumbnails" / f"{cid}.jpg"
            thumbnail_path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (4, 3), "white").save(thumbnail_path, "JPEG")

            detail_rel = detail_path.relative_to(self.snapshot_dir).as_posix()
            manifest_rel = manifest_path.relative_to(self.snapshot_dir).as_posix()
            thumbnail_rel = thumbnail_path.relative_to(self.snapshot_dir).as_posix()
            files.extend([detail_rel, manifest_rel, thumbnail_rel])
            records.append(
                {
                    "sourceId": f"npm-U-{cid}",
                    "cid": cid,
                    "department": "U",
                    "sourceIdentifier": f"npm-{cid}",
                    "preferredLabelZh": f"雲紋文物 {cid}",
                    "preferredLabel": f"Cloud-pattern object {cid}",
                    "objectType": "cultural object",
                    "temporalCoverage": "Warring States period",
                    "temporalRange": [-475, -221],
                    "dimensions": "fixture",
                    "descriptionZh": "測試資料",
                    "sourceRecord": f"https://digitalarchive.npm.gov.tw/Collection/Detail/{cid}?dep=U",
                    "iiifManifest": f"https://digitalarchive.npm.gov.tw/Integrate/GetJson?cid={cid}&dept=U",
                    "iiifImageService": f"https://iiifod.npm.gov.tw/iiif/2/{cid}",
                    "canvasId": f"https://example.org/{cid}/canvas",
                    "imageWidth": 4,
                    "imageHeight": 3,
                    "thumbnailPath": thumbnail_rel,
                    "rights": "https://creativecommons.org/licenses/by/4.0/",
                    "attribution": "The National Palace Museum, Taipei, CC BY 4.0 @ www.npm.gov.tw",
                    "snapshotVersion": self.version,
                    "sourceHtmlSha256": self._sha(detail_path),
                    "manifestSha256": self._sha(manifest_path),
                    "fetchedAt": fetched_at,
                }
            )

        normalized_path = self.snapshot_dir / "normalized_records.json"
        normalized_path.write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        files.append("normalized_records.json")
        file_entries = [
            {
                "path": relative,
                "sha256": self._sha(self.snapshot_dir / Path(relative)),
                "bytes": (self.snapshot_dir / Path(relative)).stat().st_size,
            }
            for relative in sorted(files)
        ]
        snapshot_path = self.snapshot_dir / "snapshot.json"
        snapshot_path.write_text(
            json.dumps(
                {
                    "datasetId": "national-palace-museum-iiif",
                    "version": self.version,
                    "fetchedAt": fetched_at,
                    "recordCount": 10,
                    "files": file_entries,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (self.root / "current.json").write_text(
            json.dumps({"version": self.version, "snapshotSha256": self._sha(snapshot_path)}) + "\n",
            encoding="utf-8",
        )

    def test_npm_snapshot_loader_returns_ten_auditable_records(self):
        snapshot = dcriis_source_npm.load_snapshot(self.root)

        self.assertEqual(snapshot["datasetId"], "national-palace-museum-iiif")
        self.assertEqual(snapshot["version"], "fixture")
        self.assertEqual(len(snapshot["records"]), 10)
        self.assertTrue(all(item["sourceId"].startswith("npm-U-") for item in snapshot["records"]))
        self.assertTrue(all(len(item["manifestSha256"]) == 64 for item in snapshot["records"]))

    def test_npm_snapshot_cache_reuses_validation_without_sharing_mutations(self):
        with patch.object(
            dcriis_source_npm,
            "_sha256",
            wraps=dcriis_source_npm._sha256,
        ) as digest:
            first = dcriis_source_npm.load_snapshot(self.root)
            validation_hashes = digest.call_count
            first["records"].clear()
            second = dcriis_source_npm.load_snapshot(self.root)

        self.assertGreater(validation_hashes, 1)
        self.assertEqual(digest.call_count, validation_hashes)
        self.assertEqual(len(second["records"]), 10)

    def test_npm_snapshot_cache_invalidates_when_pointer_changes(self):
        dcriis_source_npm.load_snapshot(self.root)
        (self.root / "current.json").write_text(
            json.dumps({"version": self.version, "snapshotSha256": "0" * 64}),
            encoding="utf-8",
        )

        with self.assertRaises(dcriis_source_npm.SourceSnapshotError):
            dcriis_source_npm.load_snapshot(self.root)

    def test_npm_snapshot_loader_rejects_pointer_checksum_mismatch(self):
        (self.root / "current.json").write_text(
            json.dumps({"version": self.version, "snapshotSha256": "0" * 64}),
            encoding="utf-8",
        )

        with self.assertRaises(dcriis_source_npm.SourceSnapshotError):
            dcriis_source_npm.load_snapshot(self.root)

    def test_npm_snapshot_loader_rejects_unsafe_version(self):
        (self.root / "current.json").write_text(
            json.dumps({"version": "../fixture", "snapshotSha256": "0" * 64}),
            encoding="utf-8",
        )

        with self.assertRaises(dcriis_source_npm.SourceSnapshotError):
            dcriis_source_npm.load_snapshot(self.root)

    def test_npm_parsers_extract_required_detail_and_iiif_fields(self):
        detail = dcriis_source_npm.parse_detail_html(
            """
            <dl>
              <dt>文物統一編號</dt><dd>故玉000906N000000000</dd>
              <dt>品名</dt><dd>勾雲紋系璧</dd><dd>Jade bi disc with interlocking cloud pattern</dd>
              <dt>分類</dt><dd>玉器</dd>
              <dt>時代</dt><dd>戰國晚期至西漢早期</dd>
              <dt>尺寸</dt><dd>徑5.02公分</dd>
              <dt>說明</dt><dd>兩面飾雲紋。</dd>
            </dl>
            """
        )
        manifest = dcriis_source_npm.parse_manifest(
            {
                "@id": "https://example.org/manifest",
                "@type": "sc:Manifest",
                "metadata": [
                    {"label": "Chinese Title", "value": "勾雲紋系璧"},
                    {"label": "English Title", "value": "Jade bi disc"},
                    {"label": "Time", "value": "戰國晚期至西漢早期"},
                ],
                "sequences": [
                    {
                        "canvases": [
                            {
                                "@id": "https://example.org/canvas",
                                "width": "1200",
                                "height": "800",
                                "images": [
                                    {
                                        "resource": {
                                            "service": {
                                                "@id": "https://iiifod.npm.gov.tw/iiif/2/K1C"
                                            }
                                        }
                                    }
                                ],
                            }
                        ]
                    }
                ],
            }
        )

        self.assertEqual(detail["sourceIdentifier"], "故玉000906N000000000")
        self.assertEqual(detail["objectType"], "玉器")
        self.assertEqual(manifest["type"], "sc:Manifest")
        self.assertEqual(manifest["imageWidth"], 1200)
        self.assertTrue(manifest["iiifImageService"].startswith("https://iiifod.npm.gov.tw/iiif/2/"))

    def test_refresh_failure_preserves_current_pointer(self):
        original = (self.root / "current.json").read_bytes()

        class FailingFetcher:
            def fetch(self, url):
                raise OSError("fixture failure")

        with self.assertRaises(dcriis_source_npm.SourceSnapshotError):
            refresh_npm_source.refresh(
                self.root,
                Path(__file__).resolve().parent / "data" / "sources" / "npm" / "catalog.json",
                fetcher=FailingFetcher(),
            )
        self.assertEqual((self.root / "current.json").read_bytes(), original)

    def test_refresh_publishes_complete_snapshot_from_fixture_fetcher(self):
        target_root = self.root / "published"
        image_buffer = BytesIO()
        Image.new("RGB", (8, 6), "white").save(image_buffer, "JPEG")
        image_bytes = image_buffer.getvalue()

        class FixtureFetcher:
            def fetch(self, url):
                if "/Collection/Detail/" in url:
                    cid = url.split("/Collection/Detail/", 1)[1].split("?", 1)[0]
                    body = f"""
                    <dl>
                      <dt>文物統一編號</dt><dd>npm-{cid}</dd>
                      <dt>品名</dt><dd>雲紋文物 {cid}</dd><dd>Cloud object {cid}</dd>
                      <dt>分類</dt><dd>玉器</dd>
                      <dt>時代</dt><dd>戰國</dd>
                      <dt>尺寸</dt><dd>8 x 6</dd>
                      <dt>說明</dt><dd>雲紋測試資料。</dd>
                    </dl>
                    """.encode("utf-8")
                    return refresh_npm_source.FetchResponse(
                        url, body, 200, "text/html", "2026-07-15T00:00:00Z"
                    )
                if "/Integrate/GetJson" in url:
                    cid = url.split("cid=", 1)[1].split("&", 1)[0]
                    body = json.dumps(
                        {
                            "@id": f"https://example.org/{cid}/manifest",
                            "@type": "sc:Manifest",
                            "metadata": [
                                {"label": "Chinese Title", "value": f"雲紋文物 {cid}"},
                                {"label": "English Title", "value": f"Cloud object {cid}"},
                                {"label": "Time", "value": "戰國"},
                            ],
                            "sequences": [
                                {
                                    "canvases": [
                                        {
                                            "@id": f"https://example.org/{cid}/canvas",
                                            "width": 800,
                                            "height": 600,
                                            "images": [
                                                {
                                                    "resource": {
                                                        "service": {
                                                            "@id": f"https://iiifod.npm.gov.tw/iiif/2/{cid}"
                                                        }
                                                    }
                                                }
                                            ],
                                        }
                                    ]
                                }
                            ],
                        }
                    ).encode("utf-8")
                    return refresh_npm_source.FetchResponse(
                        url, body, 200, "application/json", "2026-07-15T00:00:01Z"
                    )
                return refresh_npm_source.FetchResponse(
                    url, image_bytes, 200, "image/jpeg", "2026-07-15T00:00:02Z"
                )

        result = refresh_npm_source.refresh(
            target_root,
            Path(__file__).resolve().parent / "data" / "sources" / "npm" / "catalog.json",
            fetcher=FixtureFetcher(),
        )
        loaded = dcriis_source_npm.load_snapshot(target_root)

        self.assertEqual(result["recordCount"], 10)
        self.assertEqual(loaded["version"], result["version"])
        self.assertEqual(len(loaded["records"]), 10)

    def test_npm_ssl_context_keeps_verification_without_strict_extension_mode(self):
        context = refresh_npm_source.npm_ssl_context()

        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        if hasattr(ssl, "VERIFY_X509_STRICT"):
            self.assertFalse(context.verify_flags & ssl.VERIFY_X509_STRICT)

    def test_detail_parser_keeps_optional_source_fields_empty_when_absent(self):
        detail = dcriis_source_npm.parse_detail_html(
            """
            <dl>
              <dt>文物統一編號</dt><dd>中木000313N000000001</dd>
              <dt>品名</dt><dd>雲紋木架</dd><dd>Wood stand with cloud pattern</dd>
            </dl>
            """
        )

        self.assertEqual(detail["sourceIdentifier"], "中木000313N000000001")
        self.assertEqual(detail["objectType"], "")
        self.assertEqual(detail["temporalCoverage"], "")
        self.assertEqual(detail["dimensions"], "")
        self.assertEqual(detail["descriptionZh"], "")

class DcriisNpmMatchingTests(unittest.TestCase):
    @staticmethod
    def local(term, temporal_range):
        return {
            "id": "Local_Cloud_001",
            "motifTerms": [term],
            "temporalRange": list(temporal_range),
        }

    @staticmethod
    def npm(term, temporal_range):
        return {
            "sourceId": "npm-U-fixture",
            "motifTerms": [term],
            "temporalRange": None if temporal_range is None else list(temporal_range),
        }

    def test_npm_candidate_scores_cover_all_rules(self):
        score = dcriis_source_npm.score_candidate

        self.assertEqual(
            score(self.local("ruyi cloud", (1644, 1912)), self.npm("ruyi-cloud", (1700, 1800))),
            0.90,
        )
        self.assertEqual(
            score(self.local("cloud motif", (1644, 1912)), self.npm("cloud pattern", (1700, 1800))),
            0.80,
        )
        self.assertEqual(
            score(self.local("ruyi cloud", (1644, 1912)), self.npm("ruyi-cloud", None)),
            0.65,
        )
        self.assertIsNone(
            score(self.local("cloud motif", (618, 907)), self.npm("cloud pattern", (1644, 1912)))
        )

    def test_fixture_snapshot_generates_fourteen_conservative_candidates(self):
        root = server.NPM_SOURCE_ROOT
        snapshot = dcriis_source_npm.load_snapshot(root)
        resources = dcriis_core.load_dcriis_records(server.INVENTORY)

        facts = dcriis_source_npm.build_mapping_facts(resources, snapshot)
        counts = {}
        for fact in facts:
            counts[fact["resourceId"]] = counts.get(fact["resourceId"], 0) + 1

        self.assertEqual(len(facts), 14)
        self.assertTrue(all(fact["confidence"] == 0.80 for fact in facts))
        self.assertTrue(all(fact["predicate"].endswith("#relatedMotif") for fact in facts))
        self.assertTrue(all(count <= 2 for count in counts.values()))
        self.assertNotIn("Tang_Cloud_001", counts)
        self.assertNotIn("Beisong_Cloud_015", counts)
        self.assertNotIn("sameAs", json.dumps(facts, ensure_ascii=False))
        self.assertEqual(
            facts,
            sorted(facts, key=lambda item: (item["resourceId"], -item["confidence"], item["sourceId"])),
        )


if __name__ == "__main__":
    unittest.main()
