# Security(important!)

- Do not commit provider API keys, passwords, private files or local configuration.
- Set OPENAI_API_KEY or ANTHROPIC_API_KEY through the operating system environment.
- DefCode reads only paths explicitly attached by the user. Attached content is sent to the configured model provider.
- Generated source files are written to the output directory and are never executed by DefCode.
- Plugins are arbitrary Python code running with the current user's permissions. They are not sandboxed. Review plugin source before enabling.
- Report security issues privately to the repository maintainer rather than including secrets in a public issue.

## DefCode Free AI

Provision unique gateway invitations and revoke compromised credentials. Keep the upstream API key in the server's secret manager. The desktop credential store and Android Keystore hold only credentials for the endpoints configured by each user. The gateway database holds counters and account identifiers. Disable request-body and Authorization header logging.

Enabled local notes, DEFCODE.md and attachments are included in API requests. Treat them as project data and review them before connecting a remote provider. Legacy executable plugins run with the app user's permissions. Only run code you trust.
