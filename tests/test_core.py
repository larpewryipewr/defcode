import tempfile
import unittest

from defcode.config import MODE_LIMITS, default_config, set_setting
from defcode.generation import GenerationError, parse_generation_response, safe_relative_path, write_generation


class DefCodeCoreTests(unittest.TestCase):
    def test_modes_cover_mini_to_max(self):
        self.assertEqual(list(MODE_LIMITS), ["Mini", "Small", "Medium", "Large", "Max", "Normal", "Pro"])
        self.assertGreater(MODE_LIMITS["Max"], MODE_LIMITS["Mini"])

    def test_config_validation(self):
        config = default_config()
        set_setting(config, "provider", "anthropic")
        set_setting(config, "mode", "max")
        self.assertEqual(config["provider"], "anthropic")
        self.assertEqual(config["mode"], "Max")
        with self.assertRaises(ValueError):
            set_setting(config, "provider", "unknown")

    def test_safe_paths(self):
        self.assertEqual(safe_relative_path("src/main.py").as_posix(), "src/main.py")
        for value in ("../escape.txt", "/absolute.txt", "C:/file.txt", "CON.txt", "."):
            with self.assertRaises(GenerationError):
                safe_relative_path(value)

    def test_parse_json_from_fence(self):
        raw = '~~~json\n{"name":"demo","files":[{"path":"main.py","content":"print(1)"}]}\n~~~'
        payload = parse_generation_response(raw)
        self.assertEqual(payload["name"], "demo")

    def test_write_project(self):
        payload = {
            "name": "sample app",
            "summary": "Sample project",
            "files": [{"path": "main.py", "content": "print('hello')"}],
        }
        with tempfile.TemporaryDirectory() as temp:
            root, written = write_generation(payload, temp)
            self.assertTrue((root / "main.py").exists())
            self.assertIn("README.md", written)
            self.assertEqual((root / "main.py").read_text(encoding="utf-8"), "print('hello')")


if __name__ == "__main__":
    unittest.main()
