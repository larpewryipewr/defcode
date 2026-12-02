import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from defcode.config import (
    PROVIDER_PRESETS,
    default_config,
    normalize_provider,
    set_provider,
    set_setting,
)
from defcode.cli import _banner, _interactive
from defcode.providers import complete


class ProviderPresetTests(unittest.TestCase):
    def test_requested_provider_presets_exist(self):
        for name in ("openai", "anthropic", "glm", "openrouter", "kimi", "ollama", "custom-openai", "custom-anthropic"):
            self.assertIn(name, PROVIDER_PRESETS)

    def test_provider_aliases(self):
        self.assertEqual(normalize_provider("ChatGPT"), "openai")
        self.assertEqual(normalize_provider("Claude Platform"), "anthropic")
        self.assertEqual(normalize_provider("zai"), "glm")
        self.assertEqual(normalize_provider("Moonshot"), "kimi")

    def test_github_models_retired_is_not_offered_as_ai_provider(self):
        with self.assertRaisesRegex(ValueError, "retired"):
            normalize_provider("GitHub")

    def test_switching_preset_sets_protocol_url_and_env_name(self):
        config = default_config()
        set_provider(config, "glm")
        self.assertEqual(config["protocol"], "openai")
        self.assertEqual(config["base_url"], "https://api.z.ai/api/paas/v4")
        self.assertEqual(config["api_key_env"], "ZAI_API_KEY")
        set_provider(config, "anthropic")
        self.assertEqual(config["protocol"], "anthropic")
        self.assertEqual(config["api_key_env"], "ANTHROPIC_API_KEY")

    def test_custom_values_validate(self):
        config = default_config()
        set_provider(config, "custom-openai")
        set_setting(config, "base_url", "https://api.example.test/v1")
        set_setting(config, "api_key_env", "MY_PROVIDER_KEY")
        set_setting(config, "protocol", "openai")
        self.assertEqual(config["base_url"], "https://api.example.test/v1")
        with self.assertRaises(ValueError):
            set_setting(config, "api_key_env", "NOT VALID")

    def test_legacy_config_migrates_provider(self):
        from defcode.config import _migrate_legacy_config
        config = default_config()
        migrated = _migrate_legacy_config(config, {
            "provider": "openai",
            "model": "gpt-test",
            "openai_base_url": "https://api.openai.com/v1",
        })
        self.assertEqual(migrated["protocol"], "openai")
        self.assertEqual(migrated["api_key_env"], "OPENAI_API_KEY")

    def test_banner_uses_correct_brand(self):
        output = io.StringIO()
        with patch("sys.stdout", output):
            _banner()
        self.assertIn("DefCode", output.getvalue())
        self.assertNotIn("DEECODE", output.getvalue())

    def test_openai_compatible_provider_sends_selected_model_and_key(self):
        config = default_config()
        set_provider(config, "glm")
        config["model"] = "glm-test-model"
        with patch.dict(os.environ, {"ZAI_API_KEY": "test-key"}, clear=False):
            with patch("defcode.providers._post_json", return_value={
                "choices": [{"message": {"content": "hello"}}]
            }) as post:
                answer = complete(config, [{"role": "user", "content": "hi"}], "system")
        self.assertEqual(answer, "hello")
        args, _ = post.call_args
        self.assertEqual(args[0], "https://api.z.ai/api/paas/v4/chat/completions")
        self.assertEqual(args[1]["model"], "glm-test-model")
        self.assertEqual(args[2]["Authorization"], "Bearer test-key")

    def test_cli_prefix_aliases_change_model_mode_provider_and_open_plugin_menu(self):
        config = default_config()
        dummy_manager = SimpleNamespace(
            load_enabled=lambda: SimpleNamespace(system_additions=[], commands={})
        )
        with tempfile.TemporaryDirectory() as temp:
            with patch("defcode.cli.load_config", return_value=config), \
                 patch("defcode.cli.config_dir", return_value=Path(temp)), \
                 patch("defcode.cli.save_config"), \
                 patch("defcode.cli.PluginManager", return_value=dummy_manager), \
                 patch("defcode.cli._plugins_menu") as plugin_menu, \
                 patch("builtins.input", side_effect=[
                     "!model gpt-test",
                     "/mode Max",
                     ":provider glm",
                     "!pluginmenu",
                     ":quit",
                 ]):
                result = _interactive()
        self.assertEqual(result, 0)
        self.assertEqual(config["model"], "gpt-test")
        self.assertEqual(config["mode"], "Max")
        self.assertEqual(config["provider"], "glm")
        plugin_menu.assert_called_once()


if __name__ == "__main__":
    unittest.main()
