use eframe::egui;
use std::env;
use std::fs;
use std::path::PathBuf;
use std::io::Write;
use std::process::{Command, Stdio};
use std::sync::mpsc::{self, Receiver, Sender};
use std::time::Duration;

const VERSION: &str = "0.1.9";

#[derive(Clone, Copy, PartialEq)]
enum Page { Chat, History, Plugins, Settings }

#[derive(Clone)]
struct Message { role: String, text: String }

#[derive(Clone)]
struct Settings {
    provider: String,
    model: String,
    base_url: String,
    protocol: String,
    api_key_env: String,
    mode: String,
    workspace: String,
    timeout: u64,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            provider: "ollama".into(),
            model: String::new(),
            base_url: "http://localhost:11434".into(),
            protocol: "ollama".into(),
            api_key_env: String::new(),
            mode: "Medium".into(),
            workspace: ".".into(),
            timeout: 180,
        }
    }
}

impl Settings {
    fn set_provider(&mut self, name: &str) {
        self.provider = name.to_owned();
        let (url, protocol, key) = match name {
            "openai" => ("https://api.openai.com/v1", "openai", "OPENAI_API_KEY"),
            "anthropic" => ("https://api.anthropic.com", "anthropic", "ANTHROPIC_API_KEY"),
            "glm" => ("https://api.z.ai/api/paas/v4", "openai", "ZAI_API_KEY"),
            "openrouter" => ("https://openrouter.ai/api/v1", "openai", "OPENROUTER_API_KEY"),
            "kimi" => ("https://api.moonshot.ai/v1", "openai", "KIMI_API_KEY"),
            "openai-compatible" => ("http://localhost:1234/v1", "openai", "OPENAI_COMPATIBLE_API_KEY"),
            "custom-openai" => ("https://api.example.com/v1", "openai", "CUSTOM_API_KEY"),
            _ => ("http://localhost:11434", "ollama", ""),
        };
        self.base_url = url.into();
        self.protocol = protocol.into();
        self.api_key_env = key.into();
    }
}

struct DefCodeApp {
    page: Page,
    light: bool,
    lang: String,
    settings: Settings,
    messages: Vec<Message>,
    input: String,
    attachments: Vec<PathBuf>,
    session_key: String,
    status: String,
    busy: bool,
    tx: Sender<String>,
    rx: Receiver<String>,
}

impl DefCodeApp {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        let (tx, rx) = mpsc::channel();
        let mut app = Self {
            page: Page::Chat,
            light: false,
            lang: detect_language(),
            settings: load_settings(),
            messages: Vec::new(),
            input: String::new(),
            attachments: Vec::new(),
            session_key: String::new(),
            status: String::new(),
            busy: false,
            tx,
            rx,
        };
        app.light = env::var("DEFCODE_THEME").map(|v| v.eq_ignore_ascii_case("light")).unwrap_or(false);
        cc.egui_ctx.set_visuals(if app.light { egui::Visuals::light() } else { egui::Visuals::dark() });
        app
    }

    fn tr(&self, key: &str) -> &'static str {
        match (self.lang.as_str(), key) {
            ("ru","welcome")=>"Добро пожаловать в DefCode", ("ru","chat")=>"Чат", ("ru","history")=>"История",
            ("ru","settings")=>"Настройки", ("ru","message")=>"Напишите сообщение…", ("ru","send")=>"Отправить",
            ("ru","attach")=>"Прикрепить файлы", ("ru","empty")=>"Начните новый диалог с DefCode",
            ("ru","model")=>"Модель", ("ru","provider")=>"Провайдер", ("ru","theme")=>"Тема",
            ("ru","save")=>"Сохранить настройки", ("ru","key")=>"API-ключ (только на время сессии)",
            ("ru","key_apply")=>"Применить ключ", ("ru","dark")=>"Тёмная", ("ru","light")=>"Светлая",
            ("ru","working")=>"DefCode думает…", ("ru","add_files")=>"Добавить файлы", ("ru","remove")=>"Убрать",
            ("nl","welcome")=>"Welkom bij DefCode", ("nl","chat")=>"Chat", ("nl","history")=>"Geschiedenis",
            ("nl","settings")=>"Instellingen", ("nl","message")=>"Typ een bericht…", ("nl","send")=>"Verzenden",
            ("nl","attach")=>"Bestanden toevoegen", ("nl","empty")=>"Begin een nieuw gesprek met DefCode",
            ("nl","model")=>"Model", ("nl","provider")=>"Provider", ("nl","theme")=>"Thema",
            ("nl","save")=>"Instellingen opslaan", ("nl","key")=>"API-sleutel (alleen deze sessie)",
            ("nl","key_apply")=>"Sleutel toepassen", ("nl","dark")=>"Donker", ("nl","light")=>"Licht",
            ("de","welcome")=>"Willkommen bei DefCode", ("de","chat")=>"Chat", ("de","history")=>"Verlauf",
            ("de","settings")=>"Einstellungen", ("de","message")=>"Nachricht eingeben…", ("de","send")=>"Senden",
            ("de","attach")=>"Dateien anhängen", ("de","empty")=>"Beginne einen neuen Dialog mit DefCode",
            ("de","model")=>"Modell", ("de","provider")=>"Anbieter", ("de","theme")=>"Design",
            ("de","save")=>"Einstellungen speichern", ("de","key")=>"API-Schlüssel (nur diese Sitzung)",
            ("de","key_apply")=>"Schlüssel anwenden", ("de","dark")=>"Dunkel", ("de","light")=>"Hell",
            ("es","welcome")=>"Bienvenido a DefCode", ("es","chat")=>"Chat", ("es","history")=>"Historial",
            ("es","settings")=>"Configuración", ("es","message")=>"Escribe un mensaje…", ("es","send")=>"Enviar",
            ("es","attach")=>"Adjuntar archivos", ("es","empty")=>"Inicia una conversación con DefCode",
            ("es","model")=>"Modelo", ("es","provider")=>"Proveedor", ("es","theme")=>"Tema",
            ("es","save")=>"Guardar configuración", ("es","key")=>"Clave API (solo esta sesión)",
            ("es","key_apply")=>"Aplicar clave", ("es","dark")=>"Oscuro", ("es","light")=>"Claro",
            ("fr","welcome")=>"Bienvenue dans DefCode", ("fr","chat")=>"Chat", ("fr","history")=>"Historique",
            ("fr","settings")=>"Paramètres", ("fr","message")=>"Écrivez un message…", ("fr","send")=>"Envoyer",
            ("fr","attach")=>"Joindre des fichiers", ("fr","empty")=>"Commencez une conversation avec DefCode",
            ("fr","model")=>"Modèle", ("fr","provider")=>"Fournisseur", ("fr","theme")=>"Thème",
            ("fr","save")=>"Enregistrer les paramètres", ("fr","key")=>"Clé API (session uniquement)",
            ("fr","key_apply")=>"Appliquer la clé", ("fr","dark")=>"Sombre", ("fr","light")=>"Clair",
            (_, "welcome")=>"Welcome to DefCode", (_, "chat")=>"Chat", (_, "history")=>"History",
            (_, "settings")=>"Settings", (_, "message")=>"Write a message…", (_, "send")=>"Send",
            (_, "attach")=>"Attach files", (_, "empty")=>"Start a new conversation with DefCode",
            (_, "model")=>"Model", (_, "provider")=>"Provider", (_, "theme")=>"Theme",
            (_, "save")=>"Save settings", (_, "key")=>"API key (this session only)",
            (_, "key_apply")=>"Apply key", (_, "dark")=>"Dark", (_, "light")=>"Light",
            (_, "working")=>"DefCode is thinking…", (_, "add_files")=>"Add files", (_, "remove")=>"Remove",
            _=>"",
        }
    }

    fn send_message(&mut self) {
        let message = self.input.trim().to_owned();
        if message.is_empty() || self.busy { return; }
        let mut prompt = String::new();
        if !self.messages.is_empty() {
            prompt.push_str("Conversation so far:\n");
            for item in self.messages.iter().rev().take(12).rev() {
                prompt.push_str(if item.role == "user" { "User: " } else { "Assistant: " });
                prompt.push_str(&item.text);
                prompt.push('\n');
            }
            prompt.push_str("\nNew user message: ");
        }
        prompt.push_str(&message);
        let files = self.attachments.clone();
        let tx = self.tx.clone();
        let engine = engine_path();
        self.messages.push(Message { role: "user".into(), text: message });
        self.input.clear();
        self.attachments.clear();
        self.status = self.tr("working").into();
        self.busy = true;
        std::thread::spawn(move || {
            let mut command = Command::new(engine);
            command.arg("ask").arg(prompt);
            for path in files { command.arg("--attach").arg(path); }
            let result = match command.output() {
                Ok(output) => {
                    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_owned();
                    let stderr = String::from_utf8_lossy(&output.stderr).trim().to_owned();
                    let stats = stderr.lines().find(|line| line.starts_with("Request stats:")).unwrap_or("").trim();
                    let notices = stderr.lines()
                        .filter(|line| !line.starts_with("DefCode Lite is thinking") && !line.starts_with("Request stats:"))
                        .collect::<Vec<_>>().join("\n");
                    if output.status.success() {
                        let mut answer = stdout;
                        if !notices.is_empty() { answer.push_str("\n\n"); answer.push_str(&notices); }
                        if !stats.is_empty() { answer.push_str("\n\n⏱ "); answer.push_str(stats); }
                        answer
                    } else if !notices.is_empty() {
                        format!("API error: {notices}")
                    } else if !stdout.is_empty() {
                        stdout
                    } else {
                        "The request failed without an error message.".into()
                    }
                }
                Err(error) => format!("Could not start the DefCode engine: {error}. Install the Python engine first (install.sh / install.ps1) or set DEFCODE_ENGINE."),
            };
            let _ = tx.send(result);
        });
    }

    fn add_files(&mut self) {
        if let Some(files) = rfd::FileDialog::new().set_title(self.tr("attach")).pick_files() {
            self.attachments.extend(files);
        }
    }

    fn save_settings(&mut self) {
        let path = config_path();
        if let Some(parent) = path.parent() {
            if let Err(error) = fs::create_dir_all(parent) { self.status = format!("Cannot create config folder: {error}"); return; }
        }
        let value = serde_json::json!({
            "provider": self.settings.provider.clone(),
            "model": self.settings.model.clone(),
            "base_url": self.settings.base_url.clone(),
            "protocol": self.settings.protocol.clone(),
            "api_key_env": self.settings.api_key_env.clone(),
            "mode": self.settings.mode.clone(),
            "workspace": self.settings.workspace.clone(),
            "timeout": self.settings.timeout,
        });
        match fs::write(&path, format!("{}\n", serde_json::to_string_pretty(&value).unwrap_or_default())) {
            Ok(()) => self.status = format!("Saved: {}", path.display()),
            Err(error) => self.status = format!("Cannot save settings: {error}"),
        }
    }

    fn draw_settings(&mut self, ui: &mut egui::Ui) {
        ui.heading(self.tr("settings"));
        ui.add_space(12.0);
        ui.label(self.tr("provider"));
        let selected = self.settings.provider.clone();
        egui::ComboBox::from_id_salt("provider_select")
            .selected_text(&selected)
            .show_ui(ui, |ui| {
                for (id, label) in [
                    ("ollama","Ollama"),("openai","OpenAI"),("anthropic","Claude Platform"),
                    ("glm","GLM / Z.ai"),("openrouter","OpenRouter"),("kimi","Kimi / Moonshot"),
                    ("openai-compatible","Local OpenAI-compatible"),("custom-openai","Custom OpenAI-compatible"),
                ] {
                    if ui.selectable_value(&mut self.settings.provider, id.into(), label).changed() {
                        self.settings.set_provider(id);
                    }
                }
            });
        ui.add_space(8.0);
        ui.label(self.tr("model"));
        ui.add(egui::TextEdit::singleline(&mut self.settings.model).desired_width(430.0).hint_text("e.g. openai/gpt-4o-mini"));
        ui.add_space(8.0);
        ui.label("API endpoint");
        ui.add(egui::TextEdit::singleline(&mut self.settings.base_url).desired_width(520.0));
        ui.add_space(8.0);
        ui.label("Mode");
        egui::ComboBox::from_id_salt("mode_select").selected_text(&self.settings.mode).show_ui(ui, |ui| {
            for mode in ["Mini","Small","Medium","Large","Max"] {
                ui.selectable_value(&mut self.settings.mode, mode.into(), mode);
            }
        });
        ui.add_space(8.0);
        ui.label(self.tr("theme"));
        ui.horizontal(|ui| {
            if ui.selectable_label(!self.light, self.tr("dark")).clicked() { self.light=false; }
            if ui.selectable_label(self.light, self.tr("light")).clicked() { self.light=true; }
        });
        ui.add_space(12.0);
        ui.label(format!("{} · {}", self.tr("key"), self.settings.api_key_env));
        ui.add(egui::TextEdit::singleline(&mut self.session_key).password(true).desired_width(430.0).hint_text("sk-…"));
        ui.horizontal(|ui| {
            if ui.button(self.tr("key_apply")).clicked() {
                if !self.settings.api_key_env.is_empty() && !self.session_key.is_empty() {
                    env::set_var(&self.settings.api_key_env, self.session_key.clone());
                    self.session_key.clear();
                    self.status = "API key set for this app session only; it is not saved to disk.".into();
                }
            }
            let configured = if self.settings.api_key_env.is_empty() || env::var(&self.settings.api_key_env).map(|v| !v.is_empty()).unwrap_or(false) { "Configured / not required" } else { "Missing environment key" };
            ui.label(configured);
        });
        ui.add_space(12.0);
        if ui.button(self.tr("save")).clicked() { self.save_settings(); }
        ui.add_space(10.0);
        ui.label("The API key is never written to config.json. The password field applies it to this running session only.");
    }


    fn draw_plugins(&mut self, ui: &mut egui::Ui) {
        ui.heading("Plugin Manager");
        ui.label("DefCode plugins: .DEF (portable), .PY (Lite), .RUST (Full)");
        ui.label("Code plugins run with your user permissions. Review source before enabling or running.");
        ui.add_space(12.0);
        if ui.button("＋ Install plugin file").clicked() {
            if let Some(path) = rfd::FileDialog::new()
                .add_filter("DefCode plugins", &["def", "DEF", "py", "PY", "rust", "RUST"])
                .pick_file()
            {
                let ext = path.extension().and_then(|v| v.to_str()).unwrap_or("").to_ascii_lowercase();
                let result = if ext == "def" || ext == "py" {
                    Command::new(engine_path()).arg("plugins").arg("install").arg(&path).output()
                } else if ext == "rust" {
                    let mut command = if cfg!(windows) { Command::new("defcode-rs.exe") } else { Command::new("defcode-rs") };
                    command.arg("plugins").arg("install").arg(&path).output()
                } else {
                    self.status = "Unsupported plugin extension.".into();
                    return;
                };
                match result {
                    Ok(output) if output.status.success() => {
                        self.status = String::from_utf8_lossy(&output.stdout).trim().to_owned();
                    }
                    Ok(output) => {
                        let stderr = String::from_utf8_lossy(&output.stderr);
                        self.status = if stderr.trim().is_empty() { "Plugin installer returned an error.".into() } else { stderr.trim().to_owned() };
                    }
                    Err(error) => self.status = format!("Could not start plugin installer: {error}"),
                }
            }
        }
        ui.add_space(12.0);
        ui.separator();
        ui.heading("Installed plugins");
        let python_dir = config_path().parent().unwrap_or_else(|| std::path::Path::new(".")).join("plugins");
        let enabled_path = config_path().parent().unwrap_or_else(|| std::path::Path::new(".")).join("enabled-plugins.json");
        let enabled: Vec<String> = fs::read_to_string(enabled_path).ok()
            .and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default();
        if let Ok(entries) = fs::read_dir(&python_dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                let is_def = path.is_file() && path.extension().and_then(|s| s.to_str()).map(|s| s.eq_ignore_ascii_case("def")).unwrap_or(false);
                let is_py = path.is_dir() && path.join("plugin.json").exists();
                if !is_def && !is_py { continue; }
                let name = if is_def { path.file_stem().unwrap_or_default().to_string_lossy().to_string() } else { path.file_name().unwrap_or_default().to_string_lossy().to_string() };
                let plugin_id = if is_def { format!("{name}.def") } else { name.clone() };
                let active = enabled.contains(&plugin_id);
                ui.horizontal(|ui| {
                    ui.label(if is_def { "DEF" } else { "PY" });
                    ui.label(egui::RichText::new(&name).strong());
                    ui.label(if active { "Enabled" } else { "Disabled" });
                    if ui.small_button(if active { "Disable" } else { "Enable" }).clicked() {
                        let action = if active { "disable" } else { "enable" };
                        let result = if action == "enable" && is_py {
                            match Command::new(engine_path())
                                .args(["plugins", action, &plugin_id])
                                .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped())
                                .spawn() {
                                Ok(mut child) => {
                                    if let Some(mut input) = child.stdin.take() { let _ = input.write_all(b"YES\n"); }
                                    child.wait_with_output()
                                }
                                Err(error) => Err(error),
                            }
                        } else {
                            Command::new(engine_path()).args(["plugins", action, &plugin_id]).output()
                        };
                        match result {
                            Ok(output) if output.status.success() => self.status = format!("{name}: {action} completed."),
                            Ok(output) => self.status = {
                                let stderr = String::from_utf8_lossy(&output.stderr).trim().to_owned();
                                if stderr.is_empty() { String::from_utf8_lossy(&output.stdout).trim().to_owned() } else { stderr }
                            },
                            Err(error) => self.status = format!("Plugin manager error: {error}"),
                        }
                    }
                });
            }
        }
        let rust_dir = if cfg!(windows) {
            env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")).join("DefCode").join("plugins")
        } else {
            env::var_os("XDG_DATA_HOME").map(PathBuf::from).unwrap_or_else(|| env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")).join(".local/share")).join("defcode-rust").join("plugins")
        };
        if let Ok(entries) = fs::read_dir(rust_dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                let extension = path.extension().and_then(|s| s.to_str()).unwrap_or("");
                if extension.eq_ignore_ascii_case("enabled") { continue; }
                if path.is_file() && extension.eq_ignore_ascii_case("def") {
                    let name = path.file_stem().unwrap_or_default().to_string_lossy().to_string();
                    let active = path.with_file_name(format!("{name}.def.enabled")).exists();
                    ui.horizontal(|ui| {
                        ui.label("DEF");
                        ui.label(egui::RichText::new(&name).strong());
                        ui.label(if active { "Enabled" } else { "Disabled" });
                        if ui.small_button(if active { "Disable" } else { "Enable" }).clicked() {
                            let action = if active { "disable" } else { "enable" };
                            let mut command = if cfg!(windows) { Command::new("defcode-rs.exe") } else { Command::new("defcode-rs") };
                            match command.args(["plugins", action, &name]).output() {
                                Ok(output) if output.status.success() => self.status = format!("{name}: {action} completed."),
                                Ok(output) => self.status = String::from_utf8_lossy(&output.stderr).trim().to_owned(),
                                Err(error) => self.status = format!("Rust DEF plugin manager error: {error}"),
                            }
                        }
                    });
                } else if path.is_file() {
                    ui.horizontal(|ui| {
                        ui.label("RUST");
                        ui.label(path.file_name().unwrap_or_default().to_string_lossy().to_string());
                    });
                }
            }
        }
        ui.add_space(8.0);
        ui.label(egui::RichText::new("Portable .DEF plugins can provide system instructions across Lite and Full. .PY code plugins belong to Lite; .RUST source plugins are compiled by the Rust Full client.").weak().small());
    }

    fn draw_chat(&mut self, ui: &mut egui::Ui) {
        let available = ui.available_size();
        ui.vertical_centered(|ui| {
            ui.add_space((available.y * 0.12).clamp(28.0, 100.0));
            if self.messages.is_empty() {
                ui.label(egui::RichText::new("✦").size(34.0).color(egui::Color32::from_rgb(150, 135, 255)));
                ui.add_space(8.0);
                ui.heading(egui::RichText::new(self.tr("welcome")).size(30.0).strong());
                ui.label(egui::RichText::new("What are we building today?").size(16.0).weak());
                ui.add_space(24.0);
            }
        });

        let history_height = (available.y * 0.43).max(120.0);
        egui::ScrollArea::vertical()
            .id_salt("conversation_scroll")
            .stick_to_bottom(true)
            .max_height(history_height)
            .show(ui, |ui| {
                for item in &self.messages {
                    let is_user = item.role == "user";
                    ui.horizontal(|ui| {
                        if !is_user {
                            ui.label(egui::RichText::new("✦").color(egui::Color32::from_rgb(155, 140, 255)).strong());
                        }
                        let fill = if self.light {
                            if is_user { egui::Color32::from_rgb(235, 239, 250) } else { egui::Color32::from_rgba_unmultiplied(255,255,255,180) }
                        } else if is_user {
                            egui::Color32::from_rgb(42, 48, 68)
                        } else {
                            egui::Color32::from_rgba_unmultiplied(27, 30, 43, 210)
                        };
                        egui::Frame::group(ui.style())
                            .fill(fill)
                            .corner_radius(egui::CornerRadius::same(16))
                            .inner_margin(egui::Margin::symmetric(16, 11))
                            .show(ui, |ui| {
                                ui.set_max_width(ui.available_width().min(760.0));
                                ui.label(egui::RichText::new(if is_user { "You" } else { "DefCode" }).strong().size(12.0));
                                ui.add_space(4.0);
                                ui.add(egui::Label::new(item.text.clone()).wrap());
                            });
                    });
                    ui.add_space(10.0);
                }
                if self.busy {
                    ui.horizontal(|ui| {
                        ui.spinner();
                        ui.label(egui::RichText::new(self.tr("working")).weak());
                    });
                }
            });

        ui.add_space(10.0);
        let composer_fill = if self.light { egui::Color32::from_rgb(250, 250, 255) } else { egui::Color32::from_rgb(25, 28, 40) };
        egui::Frame::group(ui.style())
            .fill(composer_fill)
            .stroke(egui::Stroke::new(1.0, if self.light { egui::Color32::from_rgb(220,222,235) } else { egui::Color32::from_rgb(66,70,91) }))
            .corner_radius(egui::CornerRadius::same(20))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                let message_hint = self.tr("message");
                ui.add(egui::TextEdit::multiline(&mut self.input)
                    .desired_rows(3)
                    .desired_width(f32::INFINITY)
                    .hint_text(message_hint)
                    .frame(false));
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    if ui.button(egui::RichText::new("＋").size(19.0)).on_hover_text(self.tr("attach")).clicked() {
                        self.add_files();
                    }
                    if !self.attachments.is_empty() {
                        ui.label(egui::RichText::new(format!("{} file(s)", self.attachments.len())).weak().small());
                    }
                    ui.separator();
                    ui.label(egui::RichText::new(&self.settings.model).weak().small());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        let send = ui.add_enabled(!self.busy && !self.input.trim().is_empty(), egui::Button::new(egui::RichText::new("↑").size(18.0)).corner_radius(egui::CornerRadius::same(12)));
                        if send.clicked() { self.send_message(); }
                        ui.label(egui::RichText::new(&self.settings.mode).weak().small());
                    });
                });
                if !self.attachments.is_empty() {
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        let mut remove = None;
                        for (i, path) in self.attachments.iter().enumerate() {
                            let name = path.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_else(|| path.display().to_string());
                            if ui.small_button(format!("📎 {} ×", name)).clicked() { remove = Some(i); }
                        }
                        if let Some(i) = remove { self.attachments.remove(i); }
                    });
                }
            });
        ui.add_space(5.0);
        ui.vertical_centered(|ui| {
            ui.label(egui::RichText::new("DefCode can make mistakes. Check important results.").weak().size(10.0));
        });
    }

    fn draw_aurora(&self, ui: &egui::Ui) {
        let rect=ui.max_rect();
        let painter=ui.painter();
        let colors=if self.light {
            [egui::Color32::from_rgba_unmultiplied(90,160,230,18),egui::Color32::from_rgba_unmultiplied(160,115,220,15),egui::Color32::from_rgba_unmultiplied(70,200,170,13)]
        } else {
            [egui::Color32::from_rgba_unmultiplied(75,95,210,35),egui::Color32::from_rgba_unmultiplied(120,60,180,28),egui::Color32::from_rgba_unmultiplied(30,150,155,22)]
        };
        let time=ui.ctx().input(|input| input.time) as f32;
        let drift=(time*0.17).sin()*0.035;
        let sweep=(time*0.13).cos()*0.045;
        let points=[
            egui::pos2(rect.left()+rect.width()*(0.72+drift),rect.top()+90.0+(time*0.3).sin()*10.0),
            egui::pos2(rect.left()+rect.width()*(0.48+sweep),rect.top()+rect.height()*0.66),
            egui::pos2(rect.left()+rect.width()*(0.92-drift),rect.top()+rect.height()*(0.78+sweep*0.35))
        ];
        for (center,color) in points.iter().zip(colors.iter()) {
            for step in (1..=5).rev() {
                painter.circle_filled(*center, 45.0*step as f32, egui::Color32::from_rgba_unmultiplied(color.r(),color.g(),color.b(),color.a()/step as u8));
            }
        }
    }
}

impl eframe::App for DefCodeApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if let Ok(answer)=self.rx.try_recv() {
            self.messages.push(Message { role:"assistant".into(), text:answer });
            self.busy=false;
            self.status.clear();
        }
        ctx.set_visuals(if self.light { egui::Visuals::light() } else { egui::Visuals::dark() });
        ctx.request_repaint_after(Duration::from_millis(90));

        egui::TopBottomPanel::top("header").frame(egui::Frame::NONE.inner_margin(egui::Margin::symmetric(18, 12))).show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new("✦").size(23.0).color(egui::Color32::from_rgb(155,140,255)));
                ui.heading(egui::RichText::new("DefCode").strong().size(21.0));
                ui.label(egui::RichText::new("AI workspace · Rust GUI").weak().small());
                if ui.button("🐾 Pet").on_hover_text("Launch the animated desktop pet").clicked() {
                    let executable = env::current_exe().ok().and_then(|p| p.parent().map(|d| d.to_path_buf()));
                    if let Some(dir) = executable {
                        let pet = dir.join(if cfg!(windows) { "defcode-pet.exe" } else { "defcode-pet" });
                        match Command::new(pet).spawn() {
                            Ok(_) => self.status = "DefCode Pet launched.".into(),
                            Err(error) => self.status = format!("Could not launch pet: {error}"),
                        }
                    }
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.button(if self.light {"☾"} else {"☀"}).on_hover_text(self.tr("theme")).clicked() { self.light=!self.light; }
                    egui::ComboBox::from_id_salt("language").selected_text(self.lang.to_uppercase()).show_ui(ui, |ui| {
                        for code in ["en","ru","nl","de","es","fr"] { ui.selectable_value(&mut self.lang, code.into(), code.to_uppercase()); }
                    });
                    ui.label(egui::RichText::new(format!("v{VERSION}")).weak().small());
                });
            });
        });

        egui::TopBottomPanel::bottom("bottom_nav").frame(egui::Frame::NONE.inner_margin(egui::Margin::symmetric(0, 10))).show(ctx, |ui| {
            ui.vertical_centered(|ui| {
                egui::Frame::group(ui.style())
                    .fill(if self.light { egui::Color32::from_rgb(250,250,255) } else { egui::Color32::from_rgb(25,28,40) })
                    .stroke(egui::Stroke::new(1.0, if self.light { egui::Color32::from_rgb(225,227,238) } else { egui::Color32::from_rgb(58,62,82) }))
                    .corner_radius(egui::CornerRadius::same(22))
                    .inner_margin(egui::Margin::symmetric(18, 8))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            for (page, icon, label) in [
                                (Page::Chat, "✧", self.tr("chat")),
                                (Page::History, "◷", self.tr("history")),
                                (Page::Plugins, "⌘", "Plugins"),
                                (Page::Settings, "⚙", self.tr("settings")),
                            ] {
                                let active = self.page == page;
                                let text = if active { format!("{}  {}", icon, label) } else { icon.to_owned() };
                                if ui.selectable_label(active, text).clicked() { self.page = page; }
                            }
                        });
                    });
            });
        });

        egui::SidePanel::left("history_rail")
            .resizable(true)
            .default_width(205.0)
            .min_width(170.0)
            .max_width(260.0)
            .frame(egui::Frame::NONE.inner_margin(egui::Margin::symmetric(12, 14)))
            .show(ctx, |ui| {
                ui.heading(egui::RichText::new("Workspace").size(17.0));
                ui.add_space(10.0);
                if ui.add_sized([ui.available_width(), 34.0], egui::Button::new("＋  New chat")).clicked() {
                    self.page = Page::Chat;
                }
                ui.add_space(10.0);
                ui.label(egui::RichText::new("RECENT MESSAGES").weak().size(10.0));
                egui::ScrollArea::vertical().max_height(ui.available_height() - 150.0).show(ui, |ui| {
                    let recent: Vec<String> = self.messages.iter().filter(|m| m.role == "user").rev().take(12)
                        .map(|m| m.text.chars().take(34).collect::<String>()).collect();
                    if recent.is_empty() {
                        ui.label(egui::RichText::new("Your conversations will appear here").weak().small());
                    } else {
                        for line in recent.iter().rev() {
                            if ui.selectable_label(false, line).clicked() { self.page = Page::History; }
                        }
                    }
                });
                ui.with_layout(egui::Layout::bottom_up(egui::Align::Min), |ui| {
                    ui.separator();
                    if ui.button("⚙  Settings").clicked() { self.page = Page::Settings; }
                    if ui.button("⌘  Plugin Manager").clicked() { self.page = Page::Plugins; }
                    ui.label(egui::RichText::new("DefCode Full · GUI 0.1.9").weak().small());
                });
            });

        egui::CentralPanel::default().show(ctx, |ui| {
            self.draw_aurora(ui);
            match self.page {
                Page::Chat=>self.draw_chat(ui),
                Page::Plugins=>self.draw_plugins(ui),
                Page::History=>{
                    ui.heading(self.tr("history"));
                    egui::ScrollArea::vertical().show(ui, |ui| {
                        for message in &self.messages {
                            ui.label(egui::RichText::new(if message.role=="user" {"You"} else {"DefCode"}).strong());
                            ui.label(&message.text);
                            ui.separator();
                        }
                    });
                },
                Page::Settings=>self.draw_settings(ui),
            }
            if !self.status.is_empty() { ui.separator(); ui.label(&self.status); }
        });
    }
}

fn detect_language() -> String {
    let raw=env::var("DEFCODE_LANG").or_else(|_|env::var("LC_ALL")).or_else(|_|env::var("LC_MESSAGES")).or_else(|_|env::var("LANG")).unwrap_or_else(|_|"en".into()).to_lowercase();
    for code in ["ru","nl","de","es","fr"] { if raw.starts_with(code) { return code.into(); } }
    "en".into()
}

fn config_path() -> PathBuf {
    if cfg!(windows) {
        env::var_os("APPDATA").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")).join("DefCode").join("config.json")
    } else {
        env::var_os("XDG_CONFIG_HOME").map(PathBuf::from).unwrap_or_else(|| env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")).join(".config")).join("defcode").join("config.json")
    }
}

fn load_settings() -> Settings {
    let mut settings=Settings::default();
    let Ok(data)=fs::read_to_string(config_path()) else { return settings; };
    let Ok(value)=serde_json::from_str::<serde_json::Value>(&data) else { return settings; };
    let get=|key:&str| value.get(key).and_then(|v|v.as_str()).map(str::to_owned);
    settings.provider=get("provider").unwrap_or(settings.provider);
    settings.model=get("model").unwrap_or_default();
    settings.base_url=get("base_url").unwrap_or(settings.base_url);
    settings.protocol=get("protocol").unwrap_or(settings.protocol);
    settings.api_key_env=get("api_key_env").unwrap_or_default();
    settings.mode=get("mode").unwrap_or(settings.mode);
    settings.workspace=get("workspace").unwrap_or(settings.workspace);
    settings.timeout=value.get("timeout").and_then(|v|v.as_u64()).unwrap_or(settings.timeout);
    settings
}

fn engine_path() -> String {
    if let Ok(path)=env::var("DEFCODE_ENGINE") { if !path.trim().is_empty() { return path; } }
    let installed=if cfg!(windows) {
        env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(||PathBuf::from(".")).join("DefCode").join("venv").join("Scripts").join("defcode.exe")
    } else {
        env::var_os("HOME").map(PathBuf::from).unwrap_or_else(||PathBuf::from(".")).join(".local").join("share").join("defcode").join("venv").join("bin").join("defcode")
    };
    if installed.exists() { installed.to_string_lossy().to_string() } else if cfg!(windows) { "defcode.exe".into() } else { "defcode".into() }
}

fn main() -> eframe::Result {
    let options=eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([1180.0,780.0]).with_min_inner_size([840.0,600.0]).with_title("DefCode"),
        ..Default::default()
    };
    eframe::run_native("DefCode", options, Box::new(|cc| Ok(Box::new(DefCodeApp::new(cc)))))
}
