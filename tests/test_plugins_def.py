import json
import tempfile
import unittest
from pathlib import Path

from defcode.plugins import PluginManager
from defcode.providers import _finish


class PortablePluginTests(unittest.TestCase):
    def test_def_plugin_install_enable_and_load(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "assistant.def"
            source.write_text(json.dumps({
                "format": "DEF",
                "api_version": 1,
                "name": "assistant",
                "version": "1.0.0",
                "description": "Portable test plugin",
                "system_prompt": "Prefer concise explanations."
            }), encoding="utf-8")
            manager = PluginManager(root / "config")
            self.assertEqual(manager.install(source), "assistant.def")
            manager.set_enabled("assistant.def", True)
            context = manager.load_enabled()
            self.assertTrue(any("Prefer concise explanations." in item for item in context.system_additions))
            self.assertEqual(manager.list_plugins()[0]["type"], "DEF")
            manager.uninstall("assistant.def")
            self.assertEqual(manager.list_plugins(), [])

    def test_provider_usage_metadata(self):
        answer, usage = _finish("hello", {"usage": {"prompt_tokens": 12, "completion_tokens": 7}}, True, "openai")
        self.assertEqual(answer, "hello")
        self.assertEqual(usage, {"input_tokens": 12, "output_tokens": 7})


if __name__ == "__main__":
    unittest.main()
