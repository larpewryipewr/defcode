# DefCode 0.2.5 — Free Intelligence Update

**No personal API keys. More possibilities.**

Def Group · Powered by AI · MIT

This preview groups all editions and platforms into a single release. Free AI requires a sponsor-operated gateway and a DefCode invitation. See [gateway setup](https://github.com/larpewryipewr/defcode/blob/v0.2.5/docs/free-ai.md).

- Windows x64 has standalone EXEs and a portable ZIP. Extract the ZIP and open a terminal in its directory to run `./defcode.exe` or `./defcode-rs.exe`.
- Debian/Ubuntu and Fedora x86_64 have DEB and RPM packages. Install Lite alongside Full if you use the terminal or GUI frontend.
- Linux x86_64 also has AppImages and a portable TAR.GZ.
- The macOS PKG contains GUI, Pet, Full and Lite. Separate terminal binaries are available for Intel and Apple Silicon. The preview is unsigned.
- Android Mobile 0.1.0 is a debug-signed APK for testing.

After publication, install the terminal versions with the scripts from the same tag.

```sh
curl -fsSL https://raw.githubusercontent.com/larpewryipewr/defcode/v0.2.5/get-defcode.sh -o get-defcode.sh
sh get-defcode.sh lite --version 0.2.5
sh get-defcode.sh full --version 0.2.5
```

```powershell
Invoke-WebRequest https://raw.githubusercontent.com/larpewryipewr/defcode/v0.2.5/get-defcode.ps1 -OutFile get-defcode.ps1
.\get-defcode.ps1 -Edition lite -Version 0.2.5
.\get-defcode.ps1 -Edition full -Version 0.2.5
```

This preview covers the streaming gateway, server quotas, Desktop sessions and settings, project notes, CLI modes and the native Mobile chat. The autonomous agent, MCP tool execution, the full editor, Marketplace publishing, Liquid Glass and complete platform/localization parity remain in development.
