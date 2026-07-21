import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image


class ServerBootstrapTests(unittest.TestCase):
    def test_import_does_not_scan_missing_source_directory(self):
        with TemporaryDirectory() as directory:
            missing = Path(directory) / "missing"
            env = os.environ.copy()
            env["CLOUD_IIIF_SOURCE"] = str(missing)
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import server; print(len(server.INVENTORY))",
                ],
                cwd=Path(__file__).resolve().parent,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "0")

    def test_configure_source_loads_only_the_supplied_directory(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            image_path = root / "period" / "sample.png"
            image_path.parent.mkdir(parents=True)
            Image.new("RGB", (4, 3), "white").save(image_path)
            env = os.environ.copy()
            env["CLOUD_IIIF_SOURCE"] = str(root / "not-loaded-at-import")
            script = (
                "from pathlib import Path; import server; "
                f"items = server.configure_source(Path({str(root)!r})); "
                "print(','.join(items))"
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=Path(__file__).resolve().parent,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "period/sample.png")


if __name__ == "__main__":
    unittest.main()