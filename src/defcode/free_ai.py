"""Client and wire format for the Helium Code Free AI gateway."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from defcode.credentials import saved_key

INVITATION_URL = "https://def-code-join.base44.app/"
MODELS = (
    "z-ai/glm-5.3-flash",
    "deepseek/deepseek-v4-flash-0731",
    "qwen/qwen4-35b-a3b",
    "deepseek/deepseek-v4-flash",
    "deepseek/deepseek-v4-flash-latest",
)


class GatewayError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, *, token="", data=None, timeout=60, headers=None):
    address = urlsplit(url)
    local = address.hostname in {"localhost", "127.0.0.1", "::1"}
    if (address.scheme != "https" and not (local and address.scheme == "http")) or address.username or address.password:
        raise GatewayError("Use an HTTPS API endpoint or loopback HTTP.")
    headers = {"Content-Type": "application/json", **(headers or {})}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
    try:
        return build_opener(NoRedirect()).open(Request(url, data=payload, headers=headers), timeout=timeout)
    except HTTPError as exc:
        with exc:
            try:
                message = json.loads(exc.read(65536))["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = "Request rejected"
        raise GatewayError(f"HTTP {exc.code}: {message}", exc.code) from None
    except (URLError, OSError):
        raise GatewayError("Could not reach the API.") from None


def events(response):
    """Read SSE records, accepting multi-line data and ignoring comments."""
    data = []
    size = 0
    while line := response.readline(262145):
        size += len(line)
        if size > 262144:
            raise GatewayError("API sent an oversized event.")
        line = line.rstrip(b"\r\n")
        if not line:
            if data:
                yield b"\n".join(data)
                data.clear()
            size = 0
        elif line.startswith(b"data:"):
            data.append(line[5:].lstrip(b" "))


def gateway_request(config, path, data=None):
    config = dict(config, base_url=config["base_url"] or os.environ.get("DEFCODE_FREE_URL", ""))
    url = config["base_url"].strip().rstrip("/")
    if not url:
        raise GatewayError(f"Request an invitation at {INVITATION_URL} and set the gateway URL with defcode free URL.")
    token = os.environ.get(config["api_key_env"]) or saved_key(config)
    try:
        return request(url + path, token=token, data=data, timeout=config["timeout"])
    except GatewayError as exc:
        if exc.status in {401, 403}:
            raise GatewayError(f"{exc} Apply at {INVITATION_URL} or update your invitation with defcode key.", exc.status) from exc
        raise
