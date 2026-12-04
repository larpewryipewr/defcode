use std::env;
use std::fs;
use std::io::{self, Write};
use std::path::PathBuf;
use std::process::{Command, Stdio};

const VERSION: &str = "0.9.0-rust";

#[derive(Clone, Copy, PartialEq)]
enum Lang { En, Ru, Nl, De, Es, Fr }
#[derive(Clone, Copy, PartialEq)]
enum Theme { Dark, Light }

fn lang() -> Lang {
    let raw = env::var("DEFCODE_LANG").or_else(|_| env::var("LC_ALL"))
        .or_else(|_| env::var("LC_MESSAGES")).or_else(|_| env::var("LANG"))
        .unwrap_or_else(|_| "en".into()).to_lowercase();
    if raw.starts_with("ru") { Lang::Ru } else if raw.starts_with("nl") { Lang::Nl }
    else if raw.starts_with("de") { Lang::De } else if raw.starts_with("es") { Lang::Es }
    else if raw.starts_with("fr") { Lang::Fr } else { Lang::En }
}
fn tr(key: &str) -> &'static str {
    match (lang(), key) {
        (Lang::Ru,"welcome")=>"Добро пожаловать в DefCode", (Lang::Nl,"welcome")=>"Welkom bij DefCode",
        (Lang::De,"welcome")=>"Willkommen bei DefCode", (Lang::Es,"welcome")=>"Bienvenido a DefCode",
        (Lang::Fr,"welcome")=>"Bienvenue dans DefCode", (_, "welcome")=>"Welcome to DefCode",
        (Lang::Ru,"history")=>"История", (Lang::Nl,"history")=>"Geschiedenis", (Lang::De,"history")=>"Verlauf",
        (Lang::Es,"history")=>"Historial", (Lang::Fr,"history")=>"Historique", (_, "history")=>"History",
        (Lang::Ru,"empty")=>"Пока нет сообщений", (Lang::Nl,"empty")=>"Nog geen berichten",
        (Lang::De,"empty")=>"Noch keine Nachrichten", (Lang::Es,"empty")=>"Aún no hay mensajes",
        (Lang::Fr,"empty")=>"Aucun message", (_, "empty")=>"No messages yet",
        (Lang::Ru,"prompt")=>"Сообщение", (Lang::Nl,"prompt")=>"Bericht", (Lang::De,"prompt")=>"Nachricht",
        (Lang::Es,"prompt")=>"Mensaje", (Lang::Fr,"prompt")=>"Message", (_, "prompt")=>"Message",
        (Lang::Ru,"help")=>"Команды: :attach ПУТЬ · :model ID · :mode РЕЖИМ · :theme dark|light · :settings · :pluginmenu · :help · :quit",
        (Lang::Nl,"help")=>"Commando's: :attach PAD · :model ID · :mode MODE · :theme dark|light · :settings · :pluginmenu · :help · :quit",
        (Lang::De,"help")=>"Befehle: :attach PFAD · :model ID · :mode MODUS · :theme dark|light · :settings · :pluginmenu · :help · :quit",
        (Lang::Es,"help")=>"Comandos: :attach RUTA · :model ID · :mode MODO · :theme dark|light · :settings · :pluginmenu · :help · :quit",
        (Lang::Fr,"help")=>"Commandes : :attach CHEMIN · :model ID · :mode MODE · :theme dark|light · :settings · :pluginmenu · :help · :quit",
        (_, "help")=>"Commands: :attach PATH · :model ID · :mode MODE · :theme dark|light · :settings · :plugins · :pluginmenu · :help · :quit",
        (Lang::Ru,"attached")=>"Прикреплено", (Lang::Nl,"attached")=>"Bijgevoegd", (Lang::De,"attached")=>"Angehängt",
        (Lang::Es,"attached")=>"Adjunto", (Lang::Fr,"attached")=>"Joint", (_, "attached")=>"Attached",
        (Lang::Ru,"thinking")=>"DefCode думает…", (Lang::Nl,"thinking")=>"DefCode denkt…",
        (Lang::De,"thinking")=>"DefCode denkt…", (Lang::Es,"thinking")=>"DefCode está pensando…",
        (Lang::Fr,"thinking")=>"DefCode réfléchit…", (_, "thinking")=>"DefCode is thinking…",
        _=>"",
    }
}
fn engine() -> String {
    env::var("DEFCODE_ENGINE").unwrap_or_else(|_| if cfg!(windows) {"defcode.exe".into()} else {"defcode".into()})
}
fn call_engine(args: &[String]) -> i32 {
    match Command::new(engine()).args(args).stdin(Stdio::inherit()).stdout(Stdio::inherit()).stderr(Stdio::inherit()).status() {
        Ok(s)=>s.code().unwrap_or(1),
        Err(e)=>{eprintln!("DefCode engine could not be started: {e}"); eprintln!("Install the Python engine first, then retry.");127}
    }
}
fn parse_words(s: &str) -> Vec<String> {
    let mut out=Vec::new(); let mut cur=String::new(); let mut quote=None; let mut escape=false;
    for c in s.chars() {
        if escape {cur.push(c);escape=false;continue}
        if c=='\\' {escape=true;continue}
        if let Some(q)=quote {if c==q {quote=None} else {cur.push(c)};continue}
        if c=='"' || c=='\'' {quote=Some(c)} else if c.is_whitespace() {if !cur.is_empty(){out.push(std::mem::take(&mut cur));}} else {cur.push(c)}
    }
    if escape {cur.push('\\')} if !cur.is_empty(){out.push(cur)} out
}

fn rust_plugin_dir() -> PathBuf {
    let base = if cfg!(windows) {
        env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")).join("DefCode")
    } else {
        env::var_os("XDG_DATA_HOME").map(PathBuf::from).unwrap_or_else(|| env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")).join(".local/share")).join("defcode-rust")
    };
    base.join("plugins")
}
fn valid_plugin_name(name: &str) -> bool {
    !name.is_empty() && name.len() <= 40 && name.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-' || c == '_')
}
fn plugin_enabled_marker(path: &std::path::Path) -> PathBuf {
    let mut name = path.file_name().unwrap_or_default().to_os_string();
    name.push(".enabled");
    path.with_file_name(name)
}
fn plugin_list() {
    let dir = rust_plugin_dir();
    if let Err(e) = fs::create_dir_all(&dir) { eprintln!("Cannot open plugin directory: {e}"); return; }
    println!("DefCode Full · Rust Plugin Manager");
    println!("Folder: {}", dir.display());
    let Ok(items) = fs::read_dir(&dir) else { return };
    let mut any = false;
    for item in items.flatten() {
        let path = item.path();
        if path.extension().and_then(|s| s.to_str()).map(|s| s.eq_ignore_ascii_case("def") || s.eq_ignore_ascii_case("rust")).unwrap_or(false) {
            any = true;
            println!("  {} [{}] · {}", path.file_name().unwrap_or_default().to_string_lossy(),
                if plugin_enabled_marker(&path).exists() { "enabled" } else { "disabled" },
                if path.extension().and_then(|s| s.to_str()).map(|s| s.eq_ignore_ascii_case("def")).unwrap_or(false) { "portable DEF" } else { "Rust source plugin" });
        } else if path.is_file() && (path.extension().and_then(|s| s.to_str()).map(|s| s.eq_ignore_ascii_case("exe")).unwrap_or(false) || !path.extension().is_some()) {
            any = true;
            println!("  {} [compiled]", path.file_name().unwrap_or_default().to_string_lossy());
        }
    }
    if !any { println!("  No plugins installed yet."); }
    println!("Commands: :plugins install FILE.DEF|FILE.RUST · :plugins enable NAME · :plugins disable NAME · :plugins run NAME [ARGS]");
}
fn install_rust_plugin(raw: &str) -> Result<String, String> {
    let source = PathBuf::from(raw.trim_matches('"')).canonicalize().map_err(|e| format!("Cannot read plugin path: {e}"))?;
    let ext = source.extension().and_then(|s| s.to_str()).unwrap_or("").to_ascii_lowercase();
    let raw_name = source.file_stem().and_then(|s| s.to_str()).unwrap_or("").to_ascii_lowercase().replace(' ', "-");
    if !valid_plugin_name(&raw_name) { return Err("Plugin filename must use a-z, 0-9, _ or -.".into()); }
    let dir = rust_plugin_dir();
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    if ext == "def" {
        let raw = fs::read_to_string(&source).map_err(|e| e.to_string())?;
        let data: serde_json::Value = serde_json::from_str(&raw).map_err(|e| format!("Invalid DEF JSON: {e}"))?;
        if data.get("format").and_then(|v| v.as_str()).unwrap_or("DEF").to_ascii_uppercase() != "DEF" {
            return Err("DEF manifest must contain format: DEF.".into());
        }
        let name = data.get("name").and_then(|v| v.as_str()).unwrap_or(&raw_name);
        if !valid_plugin_name(name) { return Err("DEF name is invalid.".into()); }
        let prompt = data.get("system_prompt").or_else(|| data.get("prompt")).and_then(|v| v.as_str()).unwrap_or("");
        if prompt.len() > 8000 { return Err("DEF system_prompt exceeds 8000 characters.".into()); }
        let dest = dir.join(format!("{name}.def"));
        if dest.exists() { return Err(format!("Plugin {name} already exists.")); }
        fs::copy(source, &dest).map_err(|e| e.to_string())?;
        return Ok(format!("{name}.def (portable DEF)"));
    }
    if ext != "rust" { return Err("DefCode Full accepts .DEF and .RUST plugins. Python .PY plugins belong to DefCode Lite.".into()); }
    let dest = if cfg!(windows) { dir.join(format!("{raw_name}.exe")) } else { dir.join(&raw_name) };
    if dest.exists() { return Err(format!("Plugin {raw_name} already exists.")); }
    let temp = env::temp_dir().join(format!("defcode-plugin-{raw_name}.rs"));
    fs::copy(&source, &temp).map_err(|e| e.to_string())?;
    let output = Command::new("rustc").arg("--edition=2021").arg(&temp).arg("-o").arg(&dest).output()
        .map_err(|e| format!("Rust compiler unavailable: {e}"))?;
    let _ = fs::remove_file(&temp);
    if !output.status.success() {
        let _ = fs::remove_file(&dest);
        return Err(String::from_utf8_lossy(&output.stderr).to_string());
    }
    Ok(format!("{raw_name} (compiled Rust plugin)"))
}
fn set_rust_plugin_enabled(raw: &str, enabled: bool) -> Result<(), String> {
    let name = raw.to_ascii_lowercase();
    if !valid_plugin_name(&name) { return Err("Invalid plugin name.".into()); }
    let dir = rust_plugin_dir();
    let mut path = dir.join(format!("{name}.def"));
    if !path.exists() {
        path = if cfg!(windows) { dir.join(format!("{name}.exe")) } else { dir.join(&name) };
    }
    if !path.exists() { return Err(format!("Plugin {name} is not installed.")); }
    let marker = plugin_enabled_marker(&path);
    if enabled { fs::write(marker, b"enabled").map_err(|e| e.to_string())?; }
    else if marker.exists() { fs::remove_file(marker).map_err(|e| e.to_string())?; }
    Ok(())
}
fn run_rust_plugin(args: &[String]) -> i32 {
    if args.is_empty() { eprintln!("Usage: :plugins run NAME [ARGS]"); return 2; }
    let name = args[0].to_ascii_lowercase();
    if !valid_plugin_name(&name) { eprintln!("Invalid plugin name."); return 2; }
    let dir = rust_plugin_dir();
    let path = if cfg!(windows) { dir.join(format!("{name}.exe")) } else { dir.join(&name) };
    if !path.exists() { eprintln!("Compiled plugin not found: {name}"); return 2; }
    if !plugin_enabled_marker(&path).exists() { eprintln!("Plugin is disabled. Run :plugins enable {name} first."); return 2; }
    println!("This plugin is native code and runs with your user permissions. Review its source first.");
    print!("Type RUN to execute {name}: ");
    let _ = io::stdout().flush();
    let mut confirm = String::new();
    if io::stdin().read_line(&mut confirm).is_err() || confirm.trim() != "RUN" { println!("Cancelled."); return 1; }
    match Command::new(path).args(&args[1..]).status() {
        Ok(status) => status.code().unwrap_or(1),
        Err(error) => { eprintln!("Could not start plugin: {error}"); 1 }
    }
}
fn rust_plugin_command(args: &[String]) {
    if args.is_empty() || args[0] == "list" { plugin_list(); return; }
    match args[0].as_str() {
        "install" if args.len() >= 2 => match install_rust_plugin(&args[1]) { Ok(s) => println!("Installed: {s}"), Err(e) => eprintln!("Install failed: {e}") },
        "enable" if args.len() >= 2 => match set_rust_plugin_enabled(&args[1], true) { Ok(()) => println!("{} enabled.", args[1]), Err(e) => eprintln!("{e}") },
        "disable" if args.len() >= 2 => match set_rust_plugin_enabled(&args[1], false) { Ok(()) => println!("{} disabled.", args[1]), Err(e) => eprintln!("{e}") },
        "run" if args.len() >= 2 => { let code = run_rust_plugin(&args[1..]); if code != 0 { eprintln!("Plugin exited with code {code}."); } },
        _ => println!("Usage: :plugins [list|install FILE.DEF|FILE.RUST|enable NAME|disable NAME|run NAME [ARGS]]"),
    }
}
fn add_def_context(prompt: &str) -> String {
    let dir = rust_plugin_dir();
    let mut additions = Vec::new();
    let Ok(items) = fs::read_dir(dir) else { return prompt.to_string() };
    for item in items.flatten() {
        let path = item.path();
        if !path.extension().and_then(|s| s.to_str()).map(|s| s.eq_ignore_ascii_case("def")).unwrap_or(false) || !plugin_enabled_marker(&path).exists() { continue; }
        if let Ok(raw) = fs::read_to_string(&path) {
            if let Ok(data) = serde_json::from_str::<serde_json::Value>(&raw) {
                if let Some(text) = data.get("system_prompt").or_else(|| data.get("prompt")).and_then(|v| v.as_str()) {
                    if !text.trim().is_empty() { additions.push(text.to_string()); }
                }
            }
        }
    }
    if additions.is_empty() { prompt.to_string() } else { format!("{prompt}\n\nEnabled DEF plugin context:\n{}", additions.join("\n\n")) }
}

fn logo() {
    println!("████████████████████████\n████████████████████████\n████████████████████████\n█████  ██████████  ████████\n█████  ██████████  ████████\n█████  ██████████  ████████\n█████  ██████████  ████████\n████████████████████████\n████████████████████████\n████████████████████████\n████████████████████████\n████████████████████████");
    println!("                         DefCode");
}
fn render(theme: Theme, history: &[String], attached: &[String]) {
    let (fg,muted,accent,reset)=match theme {Theme::Dark=>("\x1b[97m","\x1b[90m","\x1b[96m","\x1b[0m"),Theme::Light=>("\x1b[30m","\x1b[90m","\x1b[34m","\x1b[0m")};
    print!("\x1b[2J\x1b[H");
    println!("{fg}┌──────────────────────────────────────────────────────────────────────────────┐{reset}");
    println!("{fg}│ {accent}DefCode{fg}  ·  Rust Full 0.9.0-rust                                  [ {} ] │{reset}",if theme==Theme::Dark{"DARK"}else{"LIGHT"});
    println!("{fg}├──────────────────────┬───────────────────────────────────────────────────────┤{reset}");
    println!("{fg}│ {accent}{}{fg}             │ {accent}{} - GitHub: github.com/larpewryipewr/defcode{fg}       │{reset}",tr("history"),tr("welcome"));
    println!("{fg}│                      │ {muted}Telegram: defc0de_0 · https://defcode.nekoweb.org/{fg}│{reset}");
    if history.is_empty() {println!("{fg}│  {muted}{}             │{fg}                                                       │{reset}",tr("empty"));}
    for item in history.iter().rev().take(7).rev() {
        let short=if item.chars().count()>68 {format!("{}…",item.chars().take(67).collect::<String>())} else {item.clone()};
        println!("{fg}│  {short:<20}│                                                       │{reset}");
    }
    println!("{fg}├──────────────────────┴───────────────────────────────────────────────────────┤{reset}");
    println!("{fg}│ {accent}{}: {muted}{} {fg}│{reset}",tr("attached"),if attached.is_empty(){"—".to_string()}else{attached.join(", ")});
    println!("{fg}└──────────────────────────────────────────────────────────────────────────────┘{reset}");
    let _=io::stdout().flush();
}
fn run_repl()->i32 {
    let mut theme=if env::var("DEFCODE_THEME").map(|v|v.eq_ignore_ascii_case("light")).unwrap_or(false){Theme::Light}else{Theme::Dark};
    let mut history:Vec<String>=Vec::new(); let mut attachments:Vec<String>=Vec::new();
    logo();
    println!("{} · GitHub: github.com/larpewryipewr/defcode · Telegram: defc0de_0 · https://defcode.nekoweb.org/",tr("welcome"));
    println!("Attach text, images and videos with :attach PATH. Video frames require FFmpeg.");
    println!("{}",tr("help"));
    loop {
        render(theme,&history,&attachments);
        print!("\x1b[1;36mDefCode › \x1b[0m");
        if io::stdout().flush().is_err(){return 1}
        let mut line=String::new(); match io::stdin().read_line(&mut line){Ok(0)=>return 0,Ok(_)=>{},Err(e)=>{eprintln!("{e}");return 1}}
        let input=line.trim(); if input.is_empty(){continue}
        let normalized=input.trim_start_matches(|c|c==':'||c=='/'||c=='!');
        let parts=parse_words(normalized); if parts.is_empty(){continue}
        let name=parts[0].to_lowercase(); let args=&parts[1..];
        match name.as_str() {
            "quit"|"exit"|"q"=>return 0,
            "help"=>println!("{}",tr("help")),
            "attach"=>{
                if args.is_empty(){println!("Usage: :attach PATH (quote paths containing spaces)");continue}
                let p=PathBuf::from(args.join(" ")).expand_home();
                if !p.exists(){eprintln!("Attachment path does not exist: {}",p.display());continue}
                attachments.push(p.to_string_lossy().to_string());
                println!("{}: {}",tr("attached"),p.display());
            },
            "clear-attachments"|"detach"=>{attachments.clear();println!("Attachments cleared.");},
            "theme"=>{if let Some(v)=args.first(){theme=if v.eq_ignore_ascii_case("light"){Theme::Light}else{Theme::Dark};}},
            "model"|"mode"=>{
                if args.is_empty(){println!("Usage: :{name} VALUE");continue}
                let mut call=vec!["config".into(),"set".into(),if name=="model"{"model".into()}else{"mode".into()}];call.extend(args.iter().cloned());call_engine(&call);
            },
            "settings"|"config"=>{call_engine(&["setup".into()]);},
            "pluginmenu"=>{rust_plugin_command(&[]);},
            "plugins"|"plugin"=>{rust_plugin_command(args);},
            "sdk"=>{call_engine(&["sdk".into()]);},
            "workspace"=>{let mut call=vec!["workspace".into()];call.extend(args.iter().cloned());call_engine(&call);},
            "agent"=>{let mut call=vec!["agent".into()];call.extend(args.iter().cloned());call_engine(&call);},
            "create"=>{let mut call=vec!["create".into()];call.extend(args.iter().cloned());call_engine(&call);},
            "update"=>{call_engine(&["update".into()]);},
            "chat"=>{call_engine(&["chat".into()]);},
            _=>{
                println!("{}",tr("thinking"));
                let mut call=vec!["ask".into(),add_def_context(input)];
                for path in &attachments {call.push("--attach".into());call.push(path.clone());}
                let code=call_engine(&call);
                history.push(format!("> {input}"));
                if code!=0 {println!("DefCode returned exit code {code}");}
            }
        }
    }
}
trait ExpandHome { fn expand_home(&self)->PathBuf; }
impl ExpandHome for PathBuf { fn expand_home(&self)->PathBuf { let s=self.to_string_lossy(); if s=="~" {if let Ok(h)=env::var("HOME"){return PathBuf::from(h)}} if let Some(rest)=s.strip_prefix("~/"){if let Ok(h)=env::var("HOME"){return PathBuf::from(h).join(rest)}} self.clone() } }
fn main(){
    let args:Vec<String>=env::args().skip(1).collect();
    if args.iter().any(|a|a=="--version"||a=="-V"){println!("DefCode Full {VERSION}");return}
    if args.iter().any(|a|a=="--help"||a=="-h"){println!("DefCode Rust UI\nUsage: defcode-rs [--version|--help]\nCommands inside: :attach PATH, :theme dark|light, :model ID, :mode MODE, :plugins, :quit");return}
    let code=if args.is_empty(){run_repl()}else if args[0]=="plugins" { rust_plugin_command(&args[1..]); 0 } else if args[0]=="pluginmenu" { rust_plugin_command(&[]); 0 } else {call_engine(&args)}; if code!=0{std::process::exit(code)}
}
