import unittest
from io import BytesIO

from PIL import Image

import server


class ImageRegionTests(unittest.TestCase):
    def test_render_image_crops_pixel_region(self):
        item = server.INVENTORY["ChunqiuZhanguo/ChunqiuZhanguo_Cloud_001_detail.png"]

        body, media_type = server.render_image(item, "10,20,100,80", "max", "0", "default.jpg")

        self.assertEqual(media_type, "image/jpeg")
        with Image.open(BytesIO(body)) as im:
            self.assertEqual(im.size, (100, 80))


class DummyHandler:
    headers = {"Host": "127.0.0.1:8182"}


class DcriisCoreTests(unittest.TestCase):
    def test_curated_records_load_exactly_ten_resources(self):
        records = server.load_dcriis_records()

        self.assertEqual(len(records), 10)
        self.assertEqual(records[0]["id"], "Tang_Cloud_001")
        self.assertTrue(all(record["resourceType"] == "cloud-pattern" for record in records))

    def test_curated_records_include_profile_fields(self):
        required = {
            "identifier",
            "preferredLabel",
            "temporalCoverage",
            "subject",
            "sourceDataset",
            "crmClassCandidate",
        }

        for record in server.load_dcriis_records():
            self.assertTrue(required.issubset(record))
            self.assertTrue(record["identifier"].startswith("dcriis:cloud-pattern:"))
            self.assertEqual(record["crmClassCandidate"], "E36 Visual Item")

    def test_curated_record_image_paths_exist_in_inventory(self):
        for record in server.load_dcriis_records():
            self.assertIn(record["fullImagePath"], server.INVENTORY)
            self.assertIn(record["detailImagePath"], server.INVENTORY)

    def test_dcriis_resources_json_returns_ten_api_records(self):
        payload = server.dcriis_resources_json(DummyHandler())

        self.assertEqual(payload["type"], "DCRIISResourceCollection")
        self.assertEqual(payload["total"], 10)
        self.assertEqual(len(payload["items"]), 10)
        self.assertIn("/dcriis/api/resources/Tang_Cloud_001", payload["items"][0]["id"])

    def test_dcriis_jsonld_includes_required_interoperability_fields(self):
        payload = server.dcriis_resource_jsonld(DummyHandler(), "Tang_Cloud_001")

        self.assertIn("@context", payload)
        self.assertIn("dcterms", payload["@context"])
        self.assertIn("oa", payload["@context"])
        self.assertEqual(payload["@id"], "http://127.0.0.1:8182/dcriis/api/resources/Tang_Cloud_001")
        self.assertEqual(payload["type"], "cloud-pattern")
        self.assertEqual(payload["dcterms:identifier"], "dcriis:cloud-pattern:Tang_Cloud_001")
        self.assertIn("iiifDetailService", payload)
        self.assertIn("annotation", payload)
        self.assertIn("provenance", payload)
        self.assertIn("rights", payload)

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
        self.assertEqual(payload["profileVersion"], "0.1-mvp")
        self.assertIn("DCRIIS Core Profile", payload["implements"])
        self.assertIn("IIIF image service", payload["requiredCapabilities"])
        self.assertIn("JSON-LD export", payload["requiredCapabilities"])
        self.assertIn("complete CIDOC CRM mapping", payload["outOfScope"])


if __name__ == "__main__":
    unittest.main()
