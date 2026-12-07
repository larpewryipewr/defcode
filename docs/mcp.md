# Model Context Protocol

Install the MCP extra for source installations.

```sh
python -m pip install '.[mcp]'
defcode mcp import servers.json
defcode mcp enable example
defcode mcp tools example
```

The same commands work in Lite and Full using `/mcp`. A valid configuration uses named entries.

```json
{
  "remote-example": {
    "transport": "http",
    "url": "https://example.org/mcp",
    "token_env": "MY_MCP_TOKEN"
  },
  "example": {
    "transport": "stdio",
    "command": "/absolute/path/to/trusted-server",
    "args": []
  }
}
```

Imported servers start disabled. DefCode requires an additional confirmation to launch a local process for tool discovery. Import and export store only environment variable names for HTTP bearer tokens. Local commands use a temporary working directory and retain the permissions of the current OS user. Install and review local servers separately. This preview performs discovery through stdio and Streamable HTTP. It does not expose MCP execution to the AI agent.

Use `defcode mcp list`, `defcode mcp disable NAME`, `defcode mcp remove NAME`, or `defcode mcp export FILE` to manage configurations. An export refuses to overwrite an existing file.
