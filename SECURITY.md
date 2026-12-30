# Helium Code 1.2

- Never commit keys, pairing codes, private certificates or runtime databases. Use your own provider accounts. Desktop keys in auth.json are protected by filesystem permissions, not encrypted. Android stores the PC pairing secret using Android Keystore. Other Android provider keys remain in WebView app storage.
- The GUI and its OpenCode service run locally. Keep the GUI link private. Review file and shell permissions and the context a provider receives. Separate Duet directories do not sandbox code.
- Android can use the built-in provider only via an explicitly enabled PC link. The PC listens on the selected IPv4 address and TCP port 47821 with HTTPS. Use a trusted LAN or USB. Never expose it to the internet. Pair only with codes from your own PC. The code includes a private access token and a public certificate. Anyone who obtains a code can use the corresponding Helium quota while the service is running. Revoke compromised codes on the PC and pair again.
- The local 5-hour ledger is an application control, not a provider billing guarantee. Telemetry and prompts are not written to the ledger. Usage estimates and per-profile scope are documented in docs/release-1.2.md.
- Enabling a native plugin allows arbitrary code with the user's permissions. Locally linked files may change after the initial review. Inspect skills, commands, dependencies and scripts before enabling. Do not import from untrusted directories.
- Report security issues privately to the repository maintainer. Never include API keys, pairing codes, GUI links or prompts in public issues.
