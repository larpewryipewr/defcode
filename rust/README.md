# DefCode Rust Terminal UI

This is the Rust terminal interface for DefCode 0.1.5. It provides a native Rust REPL and safe argument-vector delegation to the DefCode Python engine. It does not interpret chat text as a shell command and never invokes a command shell.

Install the Python engine first with install.sh / install.ps1 / install.bat. Then build and run:

~~~sh
cargo build --release
./target/release/defcode-rs
~~~

Set DEFCODE_ENGINE if the Python engine executable is not named defcode or is not on PATH.

Current commands: :model, :mode, :settings, :pluginmenu, :update, :chat and :quit.
