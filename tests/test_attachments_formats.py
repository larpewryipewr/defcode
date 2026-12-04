import tempfile
import unittest
import zipfile
from pathlib import Path

from defcode.attachments import load_attachments


class OpenDocumentAttachmentTests(unittest.TestCase):
    def test_odt_odp_ods_extract_content_xml(self):
        sample = """<?xml version="1.0" encoding="UTF-8"?>
        <document xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">
          <text:p>DefCode OpenDocument extraction works</text:p>
        </document>"""
        with tempfile.TemporaryDirectory() as temp_dir:
            for suffix in (".odt", ".odp", ".ods"):
                path = Path(temp_dir) / f"sample{suffix}"
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("content.xml", sample)
                bundle = load_attachments([str(path)])
                self.assertIn("DefCode OpenDocument extraction works", bundle.text)
                self.assertFalse(bundle.warnings, bundle.warnings)


if __name__ == "__main__":
    unittest.main()
