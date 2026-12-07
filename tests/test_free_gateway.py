import hashlib
import io
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from wsgiref.simple_server import make_server

from defcode.config import default_config, set_provider
from defcode.free_ai import MODELS, GatewayError, gateway_request
from defcode.free_gateway import DEFAULT_WINDOWS, Gateway, Ledger
from defcode.providers import complete


@contextmanager
def running(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


class ProviderFixture(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"data": [{"id": MODELS[0]}, {"id": MODELS[2]}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Authorization"] == "Bearer upstream-fixture"
        assert body["model"] == MODELS[0]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for row in [
            {"choices": [{"delta": {"content": "first "}}]},
            {"choices": [{"delta": {"content": "second"}}]},
            {"usage": {"prompt_tokens": 9, "completion_tokens": 2, "total_tokens": 11}},
        ]:
            self.wfile.write(b"data: " + json.dumps(row).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")


class GatewayTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "usage.db"

    def test_one_concurrent_reservation_and_week_limit(self):
        windows = (("five_hours", 18000, 20), ("week", 604800, 25))
        ledger = Ledger(self.path, windows, 1000)
        now = 1764580000
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(lambda _: ledger.reserve("a", now, 12)[0], range(8)))
        self.assertEqual(outcomes.count(None), 1)
        self.assertEqual(outcomes.count("five_hours"), 7)
        self.assertEqual(ledger.reserve("a", now + 18000, 15)[0], "week")
        self.assertEqual(ledger.status("a", now)["five_hours"]["remaining"], 8)
        self.assertEqual(Ledger(self.path, windows, 1000).status("a", now)["week"]["used"], 12)

    def test_stream_and_exact_usage_through_http(self):
        from unittest.mock import patch
        self.enterContext(patch.dict("os.environ", {"DEFCODE_FREE_TOKEN": "fixture-invite"}))
        upstream = self.enterContext(running(ThreadingHTTPServer(("127.0.0.1", 0), ProviderFixture)))
        ledger = Ledger(self.path, DEFAULT_WINDOWS, 10000)
        gateway = Gateway(ledger=ledger, upstream_key="upstream-fixture", upstream=upstream,
                          accounts={"a": hashlib.sha256(b"fixture-invite").hexdigest()})
        base_url = self.enterContext(running(make_server("127.0.0.1", 0, gateway)))
        config = default_config()
        set_provider(config, "defcode-free")
        config.update(base_url=base_url)
        deltas = []
        answer, usage = complete(config, [{"role": "user", "content": "Test"}], "Test fixture",
                                 return_metadata=True, on_delta=deltas.append)
        self.assertEqual(answer, "first second")
        self.assertEqual(deltas, ["first ", "second"])
        self.assertEqual(usage, {"input_tokens": 9, "output_tokens": 2})
        with gateway_request(config, "/v1/usage") as response:
            result = json.load(response)
        self.assertEqual(result["five_hours"]["used"], 11)
        self.assertEqual(result["week"]["used"], 11)
        with gateway_request(config, "/v1/models") as response:
            self.assertEqual(json.load(response)["unavailable"], [model for model in MODELS if model not in {MODELS[0], MODELS[2]}])
        with self.assertRaises(GatewayError) as error:
            gateway_request(config, "/v1/chat/completions",
                            {"model": MODELS[1], "messages": [{"role": "user", "content": "Test"}]})
        self.assertEqual(error.exception.status, 422)

    def test_unauthorized_request_spends_nothing(self):
        app = Gateway(ledger=Ledger(self.path, DEFAULT_WINDOWS, 1000), upstream_key="fixture", accounts={})
        captured = []
        app({"wsgi.input": io.BytesIO(), "PATH_INFO": "/v1/chat/completions", "REQUEST_METHOD": "POST"},
            lambda status, headers: captured.append(status))
        self.assertTrue(captured[0].startswith("401"))
