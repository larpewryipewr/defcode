use std::env;
use std::io::{self, Write};
use std::process::{Command, Stdio};

const VERSION: &str = "0.1.5";

fn banner() {
    println!();
    println!("\x1b[1;36mDefCode\x1b[0m \x1b[90mRust Terminal UI v{}\x1b[0m", VERSION);
    println!("A Rust terminal front-end for the DefCode engine.");
    println!("Commands: :model ID · :mode Mini|Small|Medium|Large|Max · :settings · :pluginmenu · :update · :help · :quit");
}

fn engine() -> String {
    env::var("DEFCODE_ENGINE").unwrap_or_else(|_| {
        if cfg!(windows) { "defcode.exe".to_string() } else { "defcode".to_string() }
    })
}

fn call_engine(args: &[String]) -> i32 {
    let program = engine();
    match Command::new(&program).args(args).stdin(Stdio::inherit()).stdout(Stdio::inherit()).stderr(Stdio::inherit()).status() {
        Ok(status) => status.code().unwrap_or(1),
        Err(error) => {
            eprintln!("DefCode engine could not be started: {error}");
            eprintln!("Install the Python DefCode engine first or set DEFCODE_ENGINE to its executable path.");
            127
        }
    }
}

fn words(input: &str) -> Vec<String> {
    input.split_whitespace().map(|part| part.to_string()).collect()
}

fn run_repl() -> i32 {
    banner();
    let stdin = io::stdin();
    loop {
        print!("\n\x1b[1;32mDefCode › \x1b[0m");
        if io::stdout().flush().is_err() { return 1; }
        let mut line = String::new();
        match stdin.read_line(&mut line) {
            Ok(0) => return 0,
            Ok(_) => {}
            Err(error) => { eprintln!("Input error: {error}"); return 1; }
        }
        let input = line.trim();
        if input.is_empty() { continue; }
        let command = input.trim_start_matches(|c| c == ':' || c == '/' || c == '!');
        let parts = words(command);
        if parts.is_empty() { continue; }
        let name = parts[0].to_ascii_lowercase();
        let args = &parts[1..];

        match name.as_str() {
            "quit" | "exit" | "q" => return 0,
            "help" => {
                println!(":model MODEL_ID       Change the current model");
                println!(":mode MODE            Change Mini, Small, Medium, Large or Max");
                println!(":settings             Open Python engine settings");
                println!(":pluginmenu           Open plugin manager");
                println!(":sdk                  Detect installed SDKs");
                println!(":workspace [PATH]     Select project folder");
                println!(":agent DESCRIPTION    Create a project in the workspace");
                println!(":update               Update the Python engine from GitHub");
                println!(":chat                 Open the full DefCode engine terminal");
                println!(":quit                 Exit this Rust interface");
            }
            "model" => {
                if args.is_empty() { println!("Usage: :model MODEL_ID"); continue; }
                let mut call = vec!["config".into(), "set".into(), "model".into()];
                call.extend(args.iter().cloned());
                call_engine(&call);
            }
            "mode" => {
                if args.is_empty() { println!("Usage: :mode Mini|Small|Medium|Large|Max"); continue; }
                let mut call = vec!["config".into(), "set".into(), "mode".into()];
                call.extend(args.iter().cloned());
                call_engine(&call);
            }
            "settings" | "config" => { call_engine(&["setup".into()]); }
            "pluginmenu" | "plugins" => { call_engine(&["pluginmenu".into()]); }
            "sdk" => { call_engine(&["sdk".into()]); }
            "workspace" => {
                let call = vec!["workspace".into(), args.join(" ")];
                call_engine(&call);
            }
            "agent" => {
                if args.is_empty() { println!("Usage: :agent DESCRIPTION"); continue; }
                let call = vec!["agent".into(), args.join(" ")];
                call_engine(&call);
            }
            "create" => {
                if args.len() < 2 { println!("Usage: :create ready|project DESCRIPTION"); continue; }
                let call = vec!["create".into(), args[0].clone(), args[1..].join(" ")];
                call_engine(&call);
            }
            "update" => { call_engine(&["update".into()]); }
            "chat" => { call_engine(&[]); }
            _ => {
                let call = vec!["ask".into(), input.to_string()];
                call_engine(&call);
            }
        }
    }
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    if args.iter().any(|arg| arg == "--version" || arg == "-V") {
        println!("DefCode Rust UI v{VERSION}");
        return;
    }
    if args.iter().any(|arg| arg == "--help" || arg == "-h") {
        println!("DefCode Rust terminal UI\nUsage: defcode-rs [--version|--help]\nWithout arguments starts the interactive terminal.\nThe Python DefCode engine must be installed.");
        return;
    }
    let code = if args.is_empty() { run_repl() } else { call_engine(&args) };
    if code != 0 { std::process::exit(code); }
}
