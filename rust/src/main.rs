use std::env;
use std::io::{self, Write};
use std::path::PathBuf;
use std::process::{Command, Stdio};

const VERSION: &str = "0.1.8";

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
        (_, "help")=>"Commands: :attach PATH · :model ID · :mode MODE · :theme dark|light · :settings · :pluginmenu · :help · :quit",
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
fn logo() {
    println!("████████████████████████\n████████████████████████\n████████████████████████\n█████  ██████████  ████████\n█████  ██████████  ████████\n█████  ██████████  ████████\n█████  ██████████  ████████\n████████████████████████\n████████████████████████\n████████████████████████\n████████████████████████\n████████████████████████");
    println!("                         DefCode");
}
fn render(theme: Theme, history: &[String], attached: &[String]) {
    let (fg,muted,accent,reset)=match theme {Theme::Dark=>("\x1b[97m","\x1b[90m","\x1b[96m","\x1b[0m"),Theme::Light=>("\x1b[30m","\x1b[90m","\x1b[34m","\x1b[0m")};
    print!("\x1b[2J\x1b[H");
    println!("{fg}┌──────────────────────────────────────────────────────────────────────────────┐{reset}");
    println!("{fg}│ {accent}DefCode{fg}  ·  Rust Terminal 0.1.7                                  [ {} ] │{reset}",if theme==Theme::Dark{"DARK"}else{"LIGHT"});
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
            "pluginmenu"|"plugins"=>{call_engine(&["pluginmenu".into()]);},
            "sdk"=>{call_engine(&["sdk".into()]);},
            "workspace"=>{let mut call=vec!["workspace".into()];call.extend(args.iter().cloned());call_engine(&call);},
            "agent"=>{let mut call=vec!["agent".into()];call.extend(args.iter().cloned());call_engine(&call);},
            "create"=>{let mut call=vec!["create".into()];call.extend(args.iter().cloned());call_engine(&call);},
            "update"=>{call_engine(&["update".into()]);},
            "chat"=>{call_engine(&["chat".into()]);},
            _=>{
                println!("{}",tr("thinking"));
                let mut call=vec!["ask".into(),input.into()];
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
    if args.iter().any(|a|a=="--version"||a=="-V"){println!("DefCode Rust UI v{VERSION}");return}
    if args.iter().any(|a|a=="--help"||a=="-h"){println!("DefCode Rust UI\nUsage: defcode-rs [--version|--help]\nCommands inside: :attach PATH, :theme dark|light, :model ID, :mode MODE, :quit");return}
    let code=if args.is_empty(){run_repl()}else{call_engine(&args)}; if code!=0{std::process::exit(code)}
}
