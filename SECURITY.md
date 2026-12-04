# Security(important!)

- Do not commit provider API keys, passwords, private files or local configuration.
- Set OPENAI_API_KEY or ANTHROPIC_API_KEY through the operating system environment.
- DefCode reads only paths explicitly attached by the user. Attached content is sent to the configured model provider.
- Generated source files are written to the output directory and are never executed by DefCode.
- Plugins are arbitrary Python code running with the current user's permissions. They are not sandboxed. Review plugin source before enabling.
- Report security issues privately to the repository maintainer rather than including secrets in a public issue.
