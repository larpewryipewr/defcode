import os
import tomllib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from defcode import __version__
from defcode.command_guard import assess_command
from defcode.config import PROVIDER_PRESETS, default_config, normalize_provider, set_provider, set_setting
from defcode.generation import GenerationError
from defcode.workbench import WorkspaceError, format_workspace_context, resolve_workspace, scan_workspace, write_workspace_project


class Release015Tests(unittest.TestCase):
    def test_version_matches_package(self):
        manifest = Path(__file__).resolve().parents[1] / "pyproject.toml"
        self.assertEqual(__version__, tomllib.loads(manifest.read_text(encoding="utf-8"))["project"]["version"])

    def test_provider_presets(self):
        for name in ("ollama", "openai", "anthropic", "glm", "openrouter", "kimi", "openai-compatible", "custom-openai"):
            self.assertIn(name, PROVIDER_PRESETS)

    def test_provider_aliases(self):
        self.assertEqual(normalize_provider("ChatGPT"), "openai")
        self.assertEqual(normalize_provider("Claude Platform"), "anthropic")
        self.assertEqual(normalize_provider("zai"), "glm")
        self.assertEqual(normalize_provider("Moonshot"), "kimi")

    def test_github_models_is_not_advertised_as_an_active_llm_provider(self):
        with self.assertRaisesRegex(ValueError, "retired"):
            normalize_provider("GitHub")

    def test_custom_provider_is_openai_compatible(self):
        config = default_config()
        set_provider(config, "custom")
        set_setting(config, "base_url", "https://api.example.test/v1")
        set_setting(config, "api_key_env", "MY_API_KEY")
        self.assertEqual(config["provider"], "custom-openai")
        self.assertEqual(config["protocol"], "openai")
        self.assertEqual(config["base_url"], "https://api.example.test/v1")

    def test_workspace_rejects_filesystem_root(self):
        with self.assertRaises(WorkspaceError):
            resolve_workspace(Path("/"), create=False)
    @unittest.skipUnless(os.name == "nt", "Windows-only path guard")
    def test_workspace_rejects_windows_system_directories(self):
        windows_dir = Path(os.environ.get("WINDIR", "C:/Windows"))
        with self.assertRaises(WorkspaceError):
            resolve_workspace(windows_dir, create=False)


    def test_workspace_scan_skips_secret_and_dependency_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "main.py").write_text("print('hello')", encoding="utf-8")
            (root / ".env").write_text("SECRET=do-not-read", encoding="utf-8")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "ignore.js").write_text("ignore()", encoding="utf-8")
            files, _ = scan_workspace(root)
            paths = [item["path"] for item in files]
            self.assertEqual(paths, ["main.py"])
            self.assertNotIn("SECRET", repr(files))

    def test_workspace_context_contains_sdk_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("defcode.workbench.discover_sdks", return_value=[
                {"name": "Rust", "command": "cargo", "path": "/usr/bin/cargo"}
            ]):
                context, _ = format_workspace_context(temp)
        self.assertIn("Rust", context)
        self.assertIn("Selected workspace", context)

    def test_workspace_project_writes_only_under_selected_workspace(self):
        payload = {
            "name": "sample",
            "summary": "Safe generated app",
            "files": [{"path": "src/main.rs", "content": "fn main() {}"}],
        }
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "my-project"
            workspace.mkdir()
            root, files = write_workspace_project(payload, workspace)
            self.assertTrue(root.is_relative_to(workspace.resolve()))
            self.assertTrue((root / "src" / "main.rs").is_file())
            self.assertIn("README.md", files)

    def test_path_traversal_is_rejected_by_generation_writer(self):
        payload = {"name": "bad", "files": [{"path": "../outside.txt", "content": "no"}]}
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(GenerationError):
                write_workspace_project(payload, temp)
            self.assertFalse((Path(temp).parent / "outside.txt").exists())

    def test_dangerous_commands_are_blocked(self):
        for command in ("sudo rm -rf /", "rm -rf *", "del /s", "format C:", "shutdown /s"):
            decision = assess_command(command)
            self.assertFalse(decision.allowed, command)
            self.assertFalse(decision.requires_confirmation, command)

    def test_shell_chaining_is_blocked(self):
        decision = assess_command("cargo build && rm -rf build")
        self.assertFalse(decision.allowed)
        self.assertFalse(decision.requires_confirmation)

    def test_build_commands_are_classified_but_need_confirmation(self):
        decision = assess_command("cargo build")
        self.assertTrue(decision.allowed)
        self.assertTrue(decision.requires_confirmation)

    def test_unknown_commands_are_not_executable(self):
        decision = assess_command("python -c print(1)")
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.requires_confirmation)


if __name__ == "__main__":
    unittest.main()
