import os
import unittest
from pathlib import Path

from PIL import Image

import dcriis_source_npm
import server


REAL_CLOUD_SOURCE = os.environ.get("CLOUD_IIIF_INTEGRATION_SOURCE")
REAL_NPM_SOURCE = os.environ.get("DCRIIS_NPM_INTEGRATION_SOURCE")
REPOSITORY_NPM_SOURCE = Path(__file__).resolve().parent / "data" / "sources" / "npm"


class RepositoryNpmSnapshotTests(unittest.TestCase):
    def test_committed_snapshot_passes_integrity_validation(self):
        snapshot = dcriis_source_npm.load_snapshot(REPOSITORY_NPM_SOURCE)
        self.assertEqual(snapshot["datasetId"], "national-palace-museum-iiif")
        self.assertEqual(len(snapshot["records"]), 10)


@unittest.skipUnless(
    REAL_CLOUD_SOURCE,
    "Set CLOUD_IIIF_INTEGRATION_SOURCE to test a real image collection",
)
class RealCloudSourceIntegrationTests(unittest.TestCase):
    def test_real_gallery_contains_readable_images(self):
        inventory = server.build_inventory(Path(REAL_CLOUD_SOURCE))
        self.assertGreater(len(inventory), 0)
        first = next(iter(inventory.values()))
        with Image.open(first.path) as image:
            self.assertGreater(image.width, 0)
            self.assertGreater(image.height, 0)


@unittest.skipUnless(
    REAL_NPM_SOURCE,
    "Set DCRIIS_NPM_INTEGRATION_SOURCE to validate a real NPM snapshot",
)
class RealNpmSourceIntegrationTests(unittest.TestCase):
    def test_real_snapshot_passes_integrity_validation(self):
        snapshot = dcriis_source_npm.load_snapshot(Path(REAL_NPM_SOURCE))
        self.assertEqual(snapshot["datasetId"], "national-palace-museum-iiif")
        self.assertEqual(len(snapshot["records"]), 10)


if __name__ == "__main__":
    unittest.main()