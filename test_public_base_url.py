import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import dcriis_core
import dcriis_graph
import dcriis_reviews
import dcriis_sources
import server
from test_support import create_cloud_fixture


class DummyHandler:
    headers = {"Host": "attacker.example"}


class PublicBaseUrlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_source_dir = server.SOURCE_DIR
        cls.original_naming_index_path = server.NAMING_INDEX_PATH
        cls.directory = TemporaryDirectory()
        create_cloud_fixture(Path(cls.directory.name))
        server.configure_source(Path(cls.directory.name))

    @classmethod
    def tearDownClass(cls):
        server.INVENTORY.clear()
        server.DIMENSIONS.clear()
        server.SOURCE_DIR = cls.original_source_dir
        server.NAMING_INDEX_PATH = cls.original_naming_index_path
        dcriis_core.DCRIIS_RECORDS = None
        cls.directory.cleanup()

    def test_public_base_url_is_normalized_and_ignores_host_header(self):
        with patch.object(
            dcriis_core,
            "PUBLIC_BASE_URL",
            "https://iiif.example.org/archive/",
        ):
            self.assertEqual(
                dcriis_core.app_base(DummyHandler()),
                "https://iiif.example.org/archive",
            )
            self.assertEqual(
                dcriis_core.dcriis_resource_uri(
                    DummyHandler(),
                    "Tang_Cloud_001",
                ),
                "https://iiif.example.org/archive/id/Tang_Cloud_001",
            )

    def test_public_base_url_applies_to_all_generated_identifiers(self):
        handler = DummyHandler()
        item = server.ImageItem(
            image_id="folder/name.png",
            rel_path="folder/name.png",
            path=Path("unused.png"),
            group="group",
            label="name",
        )
        expected_base = "https://iiif.example.org/archive"

        with (
            patch.object(dcriis_core, "PUBLIC_BASE_URL", f"{expected_base}/"),
            patch.object(server, "grouped_items", return_value={"group": [item]}),
            patch.object(server, "dimensions", return_value=(12, 8)),
        ):
            info = server.info_json(handler, item)
            collection = server.collection_json(handler)
            manifest = server.manifest_json(handler, "group")
            jsonld = server.dcriis_resource_jsonld(handler, "Tang_Cloud_001")
            source_uri = dcriis_sources.source_dataset_uri(handler)
            reviews = dcriis_reviews.alignment_reviews_json(
                handler,
                [],
                "alignment/1",
            )
            record = server.dcriis_resource_json(handler, "Tang_Cloud_001")
            turtle = dcriis_graph.serialize_graph(
                dcriis_graph.build_graph([record]),
                "turtle",
            )

        self.assertEqual(
            info["id"],
            f"{expected_base}/iiif/3/folder%2Fname.png",
        )
        self.assertEqual(
            collection["id"],
            f"{expected_base}/iiif/3/collection.json",
        )
        self.assertEqual(
            manifest["id"],
            f"{expected_base}/iiif/3/manifests/group.json",
        )
        self.assertEqual(jsonld["@id"], f"{expected_base}/id/Tang_Cloud_001")
        self.assertEqual(
            source_uri,
            f"{expected_base}/dcriis/api/sources/cloud-pattern-naming-index",
        )
        self.assertEqual(
            reviews["id"],
            f"{expected_base}/dcriis/api/alignments/alignment%2F1/reviews",
        )
        self.assertIn(f"<{expected_base}/id/Tang_Cloud_001>", turtle)
        self.assertNotIn("attacker.example", turtle)

    def test_invalid_public_base_url_is_rejected(self):
        invalid_values = (
            "iiif.example.org",
            "ftp://iiif.example.org",
            "https://user:secret@iiif.example.org",
            "https://iiif.example.org?tenant=one",
            "https://iiif.example.org#graph",
        )

        for value in invalid_values:
            with self.subTest(value=value):
                with patch.object(dcriis_core, "PUBLIC_BASE_URL", value):
                    with self.assertRaisesRegex(ValueError, "PUBLIC_BASE_URL"):
                        dcriis_core.app_base(DummyHandler())


if __name__ == "__main__":
    unittest.main()
