
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from defcode import terminal, cli, config, memory


class HeliumTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        wallet = patch("defcode.config.config_dir", return_value=self.root / "cfg")
        wallet.start()
        self.addCleanup(wallet.stop)
        self.settings = dict(config.default_config(), workspace=str(self.root), language="ru")

    def read(self, keys, **options):
        state = dict(plan=False, count=0)
        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            pipe.send_text(keys)
            result = terminal.screen(self.settings, state, **options)
        return result, state["plan"]

    def test_slash_arrows_tab(self):
        self.assertEqual(self.read("\t/\x1b[B\r", home=True), ("/plan", True))
        self.assertEqual(self.read("/con\r"), ("/connect", False))

    def test_provider_search(self):
        self.assertEqual(self.read("cla\r", title="Search", rows=[("g","Gemini"),("c","Claude")])[0], "c")

    def test_select_models(self):
        self.assertEqual(self.read(" \x1b[Bd\r", title="Model", multiple=True,
                                   rows=[("one",""),("two","")])[0], ("two",["two","one"]))

    def test_manual_setup_and_secret(self):
        with patch("defcode.terminal.screen", side_effect=["next", "custom-openai","API",
                "https://example.test/v1","testsecret","manual",("+",["+"]),"model-a",("model-a",["model-a"])]), \
             patch("defcode.credentials.store_key") as store:
            self.assertTrue(terminal.setup(self.settings))
            store.assert_called_once()
            self.assertEqual(config.load_config()["model"], "model-a")
            self.assertNotIn("testsecret", config.config_path().read_text())

    def test_cancel_keeps_config(self):
        original = self.settings.copy()
        with patch("defcode.terminal.screen", side_effect=["language=en", None]):
            self.assertFalse(terminal.setup(self.settings))
        self.assertEqual(self.settings,original)

    def simulate(self, answers):
        with patch("defcode.cli.load_config", return_value=self.settings), \
             patch("defcode.cli.config_dir", return_value=self.root/"cfg"), \
             patch("defcode.terminal.rich", return_value=False), \
             patch("builtins.input",side_effect=answers), patch("builtins.print"):
            self.assertEqual(cli._interactive(),0)

    def test_init_plan_and_undo(self):
        (self.root/"app.py").write_text("print(1)")
        path = self.root/"HELIUM.md"
        self.simulate(["/plan","/init","/quit"])
        self.assertFalse(path.exists())
        self.simulate(["/init","y","/undo","y","/quit"])
        self.assertFalse(path.exists())
        self.simulate(["/init","y","/quit"])
        self.assertIn("app.py",path.read_text())

    def test_legacy_context(self):
        (self.root/"DEFCODE.md").write_text("old")
        self.assertEqual(memory.context(self.settings),"old")
        (self.root/"HELIUM.md").write_text("new")
        self.assertEqual(memory.context(self.settings),"new")

    def test_plan_and_file(self):
        file = self.root/"two words.py"
        file.write_text("answer = 42")
        with patch("defcode.cli._request",return_value="result") as send:
            self.simulate([f"@{file}","/plan","explain","/new","/sessions 1","/quit"])
            self.assertIn("answer = 42",send.call_args.args[1][-1]["content"])
            self.assertIn(cli.INTERACTION["plan"],send.call_args.args[3])
