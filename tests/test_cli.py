import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from defcode.cli import build_parser, main
from defcode.plugins import PluginManager
from defcode.providers import _anthropic_messages, _openai_messages


class CliAndPluginTests(unittest.TestCase):
    def test_cli_parser_subcommands(self):
        args = build_parser().parse_args(["create", "ready", "make a timer", "--mode", "Max"])
        self.assertEqual(args.action, "create")
        self.assertEqual(args.kind, "ready")
        self.assertEqual(args.mode, "Max")

    def test_version_command(self):
        self.assertEqual(main(["version"]), 0)

    def test_image_encoding_for_providers(self):
        image = SimpleNamespace(mime_type="image/png", data=b"image-bytes")
        openai = _openai_messages([{"role": "user", "content": "describe"}], [image])
        self.assertIn("data:image/png;base64,", openai[0]["content"][1]["image_url"]["url"])
        anthropic = _anthropic_messages([{"role": "user", "content": "describe"}], [image])
        self.assertEqual(anthropic[0]["content"][1]["source"]["type"], "base64")

    def test_plugin_install_enable_and_load(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / "config"
            source = Path(temp) / "hello-plugin"
            source.mkdir()
            (source / "plugin.json").write_text(json.dumps({
                "name": "hello", "version": "1.0", "description": "test", "api_version": 1,
                "entrypoint": "plugin.py"
            }), encoding="utf-8")
            (source / "plugin.py").write_text(
                "def register(api):\n"
                "    api.register_command('hello', lambda args: None, description='test')\n",
                encoding="utf-8",
            )
            manager = PluginManager(base)
            self.assertEqual(manager.install(source), "hello")
            manager.set_enabled("hello", True)
            context = manager.load_enabled()
            self.assertIn("hello", context.commands)


if __name__ == "__main__":
    unittest.main()
