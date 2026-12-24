"""Manage trusted MCP connections and discover tools with the official SDK."""

import asyncio
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from defcode.config import config_dir


def _validate(servers):
    if not isinstance(servers, dict):
        raise ValueError("MCP configuration must be a JSON object keyed by server name.")
    for name, spec in servers.items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", name) or not isinstance(spec, dict):
            raise ValueError("Invalid MCP server entry.")
        keys = set(spec)
        transport = spec.get("transport")
        if type(spec.get("enabled", False)) is not bool:
            raise ValueError("MCP enabled must be boolean.")
        if transport == "stdio":
            if keys - {"transport", "enabled", "command", "args"}:
                raise ValueError("Unsupported stdio configuration field.")
            if not isinstance(spec.get("command"), str) or not spec["command"]:
                raise ValueError("A stdio command is required.")
            if not isinstance(spec.get("args", []), list) or not all(isinstance(s, str) for s in spec.get("args", [])):
                raise ValueError("stdio args must be an array of strings.")
        elif transport == "http":
            if keys - {"transport", "enabled", "url", "token_env"}:
                raise ValueError("Unsupported HTTP configuration field.")
            raw_url = spec.get("url")
            token_variable = spec.get("token_env", "")
            if not isinstance(raw_url, str) or not isinstance(token_variable, str):
                raise ValueError("Invalid MCP URL or token variable.")
            url = urlsplit(raw_url)
            if not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError("Use an MCP URL without embedded credentials or query parameters.")
            loopback = url.hostname in {"127.0.0.1", "::1", "localhost"}
            if url.scheme != "https" and not (loopback and url.scheme == "http"):
                raise ValueError("MCP HTTP must use HTTPS outside loopback.")
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*|", token_variable):
                raise ValueError("Use the name of an environment variable for the bearer token.")
        else:
            raise ValueError("MCP transport must be stdio or http.")
    return servers


def _read(path):
    with path.open(encoding="utf-8") as stream:
        return _validate(json.loads(stream.read(262144)))


def _write(path, servers, *, overwrite=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(servers, indent=2, ensure_ascii=False) + "\n"
    if not overwrite:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(data)
        return
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        stream.write(data)
        staged = Path(stream.name)
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


async def _discover(server):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.client.streamable_http import streamablehttp_client

    async def tools(read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = []
            cursor = None
            while len(result) < 500:
                page = await session.list_tools(cursor=cursor)
                result.extend(tool.model_dump(mode="json") for tool in page.tools)
                cursor = page.nextCursor
                if cursor is None:
                    return result[:500]
            return result[:500]

    async with asyncio.timeout(30):
        if server["transport"] == "stdio":
            executable = shutil.which(server["command"])
            if not executable:
                raise ValueError("MCP executable not found.")
            with tempfile.TemporaryDirectory(prefix="defcode-mcp-") as directory, open(os.devnull, "w") as log:
                # The SDK inherits a small set of OS essentials. Helium Code does not forward API-key variables.
                params = StdioServerParameters(command=executable, args=server.get("args", []), cwd=directory)
                async with stdio_client(params, errlog=log) as (read, write):
                    return await tools(read, write)
        else:
            token = os.environ.get(server.get("token_env", ""), "")
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            async with streamablehttp_client(server["url"], headers=headers) as (read, write, _):
                return await tools(read, write)


def manage(args):
    path = config_dir() / "mcp.json"
    operation, *values = args or ["list"]
    servers = _read(path) if path.exists() else {}
    if operation == "list" and not values:
        print(json.dumps(servers, indent=2, ensure_ascii=False))
    elif operation == "import" and len(values) == 1:
        new = _read(Path(values[0]).expanduser())
        servers.update({name: dict(spec, enabled=False) for name, spec in new.items()})
        _write(path, servers)
    elif operation == "export" and len(values) == 1:
        _write(Path(values[0]).expanduser(), servers, overwrite=False)
    elif operation in {"enable", "disable", "remove", "tools"} and len(values) == 1:
        name = values[0]
        if name not in servers:
            raise ValueError("MCP server was not found.")
        if operation == "tools":
            if not servers[name].get("enabled"):
                raise ValueError("Enable this server first.")
            if servers[name]["transport"] == "stdio" and input("Launch this trusted local server? Type START: ").strip() != "START":
                return 1
            try:
                result = asyncio.run(_discover(servers[name]))
            except ImportError:
                raise ValueError("Install the Helium Code MCP extra: pip install 'defcode-lite[mcp]'.") from None
            except Exception:
                raise ValueError("MCP negotiation timed out or the server returned an invalid response.") from None
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            if operation == "remove":
                del servers[name]
            else:
                servers[name]["enabled"] = operation == "enable"
            _write(path, servers)
    else:
        raise ValueError("Use mcp list|import FILE|export FILE|enable NAME|disable NAME|remove NAME|tools NAME.")
    return 0
