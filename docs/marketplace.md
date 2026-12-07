# DefCode Marketplace integration

The official site is [DefCode Marketplace](https://defplugin.base44.app/). Its browser bundle uses the Base44 SDK and a Plugin entity. A supported public API and publishing contract could not be verified. The browser's private implementation paths are not part of this proposal.

In the CLI, `defcode marketplace` opens the official site. Once the operator provides a catalog URL, set `DEFCODE_MARKETPLACE_CATALOG_URL`. The catalog is cached locally. Run `defcode marketplace refresh` to update it, `defcode marketplace search TEXT` to search by name, format or category, and `defcode marketplace info ID` to inspect metadata and the source URL. `defcode marketplace install ID` checks SHA-256 and installs a disabled DEF plugin after confirmation.

The Marketplace maintainer can export a read-only HTTPS JSON catalog at a URL of their choosing. Clients should be configured with that exact URL. Suggested version-one response:

```json
{
  "schema_version": 1,
  "plugins": [{
    "id": "code-review",
    "name": "Code Review",
    "version": "1.0.0",
    "author": "Example",
    "license": "MIT",
    "description": "Review instructions",
    "format": "def",
    "category": "Coding Tools",
    "defcode_min": "0.2.5",
    "platforms": ["linux", "windows", "macos"],
    "source_url": "https://example.org/source",
    "download_url": "https://example.org/code-review.def",
    "sha256": "<64 lowercase hex characters>"
  }]
}
```

Downloads are optional metadata. For installation, pin artifacts to immutable revisions, verify SHA-256 against the authenticated catalog, and show the source and permissions to the user before enabling any plugin. Treat code-hosting and download redirects as new trust decisions. Use ETags for catalog refresh and label cached data with its fetch date. Publishing needs a separate authenticated server contract.

Existing .def plugins are UTF-8 JSON with a declarative system prompt. Python v1 uses a plugin.json entrypoint and register(api). Full accepts single-file .rs plugins through rustc, with legacy .RUST support. Those native plugins require explicit compilation and execution confirmation. Legacy Python and native plugin execution has the permissions of the DefCode process.
