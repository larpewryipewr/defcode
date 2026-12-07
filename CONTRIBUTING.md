# Contributing to DefCode

DefCode is maintained by Def Group and licensed under MIT. Preserve third-party notices when bundling dependencies.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
cargo test --manifest-path rust/Cargo.toml --locked
cargo check --manifest-path desktop/Cargo.toml --all-targets --locked
```

For Mobile, use Java 17, Android SDK 35 and Gradle 8.10.2. From `mobile/` run `gradle testDebugUnitTest lintDebug assembleDebug`. Test with a deployment that issues a dedicated test invitation.

Keep real credentials out of fixtures and CI logs. Use the OpenRouter catalog check and the HTTP test fixture to develop the gateway. Report security issues through the process in [SECURITY.md](SECURITY.md).
