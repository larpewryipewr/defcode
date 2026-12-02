import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from defcode.cli import build_parser, main, _interactive
from defcode.update import UpdateError, _extract_source, update_defcode


def make_source_archive() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("defcode-main/pyproject.toml", "[project]\nname='defcode-terminal'\n")
        archive.writestr("defcode-main/src/defcode/cli.py", "def main(): pass\n")
    return output.getvalue()


class DefCodeUpdateTests(unittest.TestCase):
    def test_extracts_valid_source_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _extract_source(make_source_archive(), Path(temp))
            self.assertTrue((root / "pyproject.toml").is_file())
            self.assertTrue((root / "src" / "defcode" / "cli.py").is_file())

    def test_rejects_archive_path_traversal(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("defcode-main/pyproject.toml", "ok")
            archive.writestr("defcode-main/../../outside.txt", "bad")
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(UpdateError):
                _extract_source(output.getvalue(), Path(temp))

    def test_rejects_archive_without_project(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("unexpected/README.md", "not a project")
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(UpdateError):
                _extract_source(output.getvalue(), Path(temp))

    def test_update_installs_into_current_python_environment(self):
        with patch("defcode.update._download_archive", return_value=make_source_archive()), \
             patch("defcode.update.subprocess.run") as run:
            update_defcode()
        command = run.call_args.args[0]
        self.assertEqual(command[0], __import__("sys").executable)
        self.assertEqual(command[1:5], ["-m", "pip", "install", "--upgrade"])
        self.assertIn("--force-reinstall", command)
        run.assert_called_once()

    def test_update_subcommand_is_registered(self):
        args = build_parser().parse_args(["update"])
        self.assertEqual(args.action, "update")

    def test_update_subcommand_invokes_updater(self):
        with patch("defcode.cli._run_update", return_value=0) as updater:
            self.assertEqual(main(["update"]), 0)
        updater.assert_called_once()

    def test_slash_update_works_in_interactive_mode(self):
        manager = type("Manager", (), {
            "load_enabled": lambda self: type("Context", (), {"system_additions": [], "commands": {}})()
        })()
        with patch("defcode.cli.load_config", return_value={}), \
             patch("defcode.cli.config_dir", return_value=Path(tempfile.gettempdir())), \
             patch("defcode.cli.PluginManager", return_value=manager), \
             patch("builtins.input", side_effect=["/update", ":quit"]), \
             patch("defcode.cli._run_update", return_value=0) as updater:
            self.assertEqual(_interactive(), 0)
        updater.assert_called_once()


if __name__ == "__main__":
    unittest.main()
