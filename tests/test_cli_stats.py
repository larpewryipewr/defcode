import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from defcode.attachments import AttachmentBundle
from defcode.cli import _request


class RequestStatisticsTests(unittest.TestCase):
    @patch("defcode.cli.complete", return_value=("Example response", {
        "input_tokens": 12,
        "output_tokens": 7,
    }))
    def test_stats_go_to_stderr_and_not_into_answer_output(self, _complete):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            answer = _request({"model": "test-model", "mode": "Medium"}, [
                {"role": "user", "content": "Hello"}
            ], AttachmentBundle(), "Test system prompt")

        self.assertEqual(answer, "Example response")
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Request stats:", stderr.getvalue())
        self.assertIn("12 tokens", stderr.getvalue())
        self.assertIn("7 tokens", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
