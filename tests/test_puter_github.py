import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from defcode import github, puter_ai, quota
from defcode.config import set_provider, set_setting


class Isolated(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        for target in ("defcode.quota.config_dir", "defcode.puter_ai.config_dir"):
            patcher = mock.patch(target, return_value=self.home)
            patcher.start()
            self.addCleanup(patcher.stop)


class QuotaTests(Isolated):
    def test_limit_window_and_reset(self):
        with mock.patch("defcode.quota.time.time", return_value=1000):
            reserved, output, window = quota.reserve(100, 8192)
            self.assertEqual((reserved, output), (8292, 8192))
            quota.settle(reserved, 749_000, window)
            with self.assertRaises(quota.QuotaError):
                quota.reserve(100, 8192)
        with mock.patch("defcode.quota.time.time", return_value=1000 + quota.WINDOW):
            self.assertEqual(quota.status()["remaining"], 750_000)

    def test_output_is_clamped_to_what_is_left(self):
        reserved, _, window = quota.reserve(0, 4096)
        quota.settle(reserved, 747_000, window)
        self.assertEqual(quota.reserve(500, 64000)[1], 2500)
        self.assertEqual(quota.status()["remaining"], 0)


class ModeTests(unittest.TestCase):
    def test_mode_is_effort_with_puter(self):
        config = set_provider({"mode": "Medium"}, "puter")
        self.assertEqual(config["model"], "openai/gpt-6-luna")
        set_setting(config, "mode", "Max")
        self.assertEqual((config["effort"], config["mode"]), ("max", "Medium"))
        with self.assertRaises(ValueError):
            set_setting(config, "effort", "turbo")


class BridgeTests(Isolated):
    def run_complete(self, events, config=None, auth="t-value"):
        process = mock.Mock(stdin=io.BytesIO(), stdout=io.BytesIO(
            "".join(json.dumps(event) + "\n" for event in events).encode()))
        with mock.patch.object(puter_ai, "token", return_value=auth), \
                mock.patch.object(puter_ai, "_command", return_value=["node"]), \
                mock.patch.object(puter_ai.subprocess, "Popen", return_value=process):
            return puter_ai.complete(config or {"model": "sonnet", "effort": "high"},
                                     [{"role": "user", "content": "hi"}])

    def test_reply_is_counted_with_provider_usage(self):
        details = {"inputTokens": 10, "cacheReadTokens": 5, "outputTokens": 20}
        answer, usage = self.run_complete([
            {"type": "ping"}, {"type": "text", "text": "ok"},
            {"type": "usage", "details": details}, {"type": "done"}])
        self.assertEqual((answer, usage), ("ok", {"input_tokens": 15, "output_tokens": 20}))
        self.assertEqual(quota.status()["used"], 35)

    def test_refused_request_costs_nothing(self):
        with self.assertRaisesRegex(puter_ai.PuterError, "no funds"):
            self.run_complete([{"type": "error", "message": "no funds"}])
        self.assertEqual(quota.status()["used"], 0)

    def test_token_is_redacted_from_errors(self):
        with self.assertRaises(puter_ai.PuterError) as raised:
            self.run_complete([{"type": "error", "message": "bad token t-value"}])
        self.assertNotIn("t-value", str(raised.exception))
        self.assertIn("***", str(raised.exception))

    def test_truncated_stream_is_an_error(self):
        with self.assertRaises(puter_ai.PuterError):
            self.run_complete([{"type": "text", "text": "half"}])
        self.assertGreater(quota.status()["used"], 0)


class GitHubTests(unittest.TestCase):
    def test_repository_names(self):
        self.assertEqual(github.parse_repo("https://github.com/a/b.git"), "a/b")
        for bad in ("a", "a/..", "a/b/c", "https://evil.example/a/b", "-x/b"):
            with self.assertRaises(github.GitHubError):
                github.parse_repo(bad)

    def test_token_is_not_forwarded_on_redirect(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "secret"}), \
                mock.patch.object(github, "urlopen", return_value=io.BytesIO(b"{}")) as opened:
            github.api("/user")
        request = opened.call_args.args[0]
        self.assertNotIn("Authorization", request.headers)
        self.assertEqual(request.unredirected_hdrs["Authorization"], "Bearer secret")

    def test_device_flow_waits_then_stores_token(self):
        replies = iter([
            {"device_code": "d", "user_code": "AB-12", "verification_uri": "https://github.com/login/device", "interval": 1},
            {"error": "authorization_pending"}, {"error": "slow_down"}, {"access_token": "tok"}])
        shown = []
        with mock.patch.object(github, "_oauth", side_effect=lambda *_: next(replies)), \
                mock.patch.object(github.time, "sleep") as sleep, \
                mock.patch.object(github.webbrowser, "open"), \
                mock.patch.object(github, "store_key") as store:
            github.connect(shown.append)
        store.assert_called_once_with(github.ACCOUNT, "tok")
        self.assertIn("AB-12", shown[0])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 1, 6])

    def test_disabled_device_flow_is_explained(self):
        with mock.patch.object(github, "_oauth", return_value={"error": "device_flow_disabled"}):
            with self.assertRaisesRegex(github.GitHubError, "enable"):
                github.connect(print)

    def test_writes_need_confirmation(self):
        with mock.patch.object(github, "api") as api:
            text, _ = github.run(["new-issue", "a/b", "Title"], Path("."), lambda _: False)
        self.assertEqual(text, "Cancelled.")
        api.assert_not_called()

    def test_add_marks_content_untrusted_and_strips_escapes(self):
        with mock.patch.object(github, "_file", return_value="x\x1b[2J"):
            _, context = github.run(["add", "a/b", "f.py"], Path("."), lambda _: True)
            shown, _ = github.run(["cat", "a/b", "f.py"], Path("."), lambda _: True)
        self.assertIn("Untrusted data", context)
        self.assertNotIn("\x1b", shown)

    def test_clone_stays_in_workspace(self):
        with self.assertRaises(github.GitHubError):
            github.run(["clone", "a/b", "../out"], Path("."), lambda _: True)


if __name__ == "__main__":
    unittest.main()
