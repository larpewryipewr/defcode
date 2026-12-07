use eframe::egui;
use std::env;
use std::fs;
use std::path::PathBuf;
use std::io::{BufRead, BufReader, Write};
use std::sync::{Arc, atomic::{AtomicBool, Ordering}};
use std::process::{Command, Stdio};
use std::sync::mpsc::{self, Receiver, Sender};
use std::time::Duration;

const VERSION: &str = env!("CARGO_PKG_VERSION");
const LIME: egui::Color32 = egui::Color32::from_rgb(196, 243, 100);
const AMBER: egui::Color32 = egui::Color32::from_rgb(255, 182, 98);
const LILAC: egui::Color32 = egui::Color32::from_rgb(184, 159, 248);

enum Event {
    Delta(String),
    Done(String),
    Usage(Result<serde_json::Value, String>),
    Models(Result<serde_json::Value, String>),
}

fn engine_json(args: &[&str]) -> Result<serde_json::Value, String> {
    let output = Command::new(engine_path()).args(args).output().map_err(|e| e.to_string())?;
    if !output.status.success() {
        return Err(String::from_utf8_lossy(&output.stderr).trim().to_owned());
    }
    serde_json::from_slice(&output.stdout).map_err(|error| error.to_string())
}

fn lime_button(text: &str) -> egui::Button<'_> {
    egui::Button::new(egui::RichText::new(text).color(egui::Color32::from_rgb(22, 29, 12)).strong())
        .fill(LIME).corner_radius(22).min_size(egui::vec2(88.0, 30.0))
}

fn unix_time() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs()
}

#[derive(Clone, Copy, PartialEq)]
enum Page { Chat, History, Plugins, Memory, Settings }

#[derive(Clone, serde::Serialize, serde::Deserialize)]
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
            "defcode-free" => ("", "free", "DEFCODE_FREE_TOKEN"),
            "deepseek" => ("https://api.deepseek.com", "openai", "DEEPSEEK_API_KEY"),
            "gemini" => ("https://generativelanguage.googleapis.com/v1beta/openai", "openai", "GEMINI_API_KEY"),
            "qwen" => ("https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "openai", "DASHSCOPE_API_KEY"),
            "lm-studio" => ("http://localhost:1234/v1", "openai", "LM_STUDIO_API_KEY"),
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
        if name == "defcode-free" { self.model = "auto".into(); }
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
    key_input: String,
    status: String,
    busy: bool,
    tx: Sender<Event>,
    rx: Receiver<Event>,
    sessions: Vec<Vec<Message>>,
    current: usize,
    onboarding: bool,
    system_theme: bool,
    usage: serde_json::Value,
    models: Vec<String>,
    quota_dialog: Option<String>,
    refresh_at: u64,
    cancel: Arc<AtomicBool>,
    interaction: String,
    notes: Vec<serde_json::Value>,
    note_name: String,
    note_text: String,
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
            key_input: String::new(),
            status: String::new(),
            busy: false,
            tx, rx,
            sessions: cc.storage.and_then(|storage| eframe::get_value(storage, "sessions")).unwrap_or_default(),
            current: 0,
            onboarding: !cc.storage.and_then(|storage| eframe::get_value(storage, "setup")).unwrap_or(false),
            system_theme: cc.storage.and_then(|storage| eframe::get_value(storage, "system_theme")).unwrap_or(false),
            usage: serde_json::Value::Null,
            models: vec!["auto".into()],
            quota_dialog: None,
            refresh_at: 0,
            cancel: Arc::new(AtomicBool::new(false)),
            interaction: String::new(),
            notes: Vec::new(),
            note_name: String::new(),
            note_text: String::new(),
        };
        app.light = env::var("DEFCODE_THEME").map(|v| v.eq_ignore_ascii_case("light"))
            .unwrap_or_else(|_| cc.storage.and_then(|storage| eframe::get_value(storage, "light")).unwrap_or(false));
        app.lang = cc.storage.and_then(|storage| eframe::get_value(storage, "language")).unwrap_or(app.lang);
        app.current = cc.storage.and_then(|storage| eframe::get_value::<usize>(storage, "current")).unwrap_or(0);
        app.current = app.current.min(app.sessions.len().saturating_sub(1));
        if let Some(session) = app.sessions.get(app.current) { app.messages = session.clone(); }
        else { app.sessions.push(Vec::new()); }
        cc.egui_ctx.set_visuals(if app.light { egui::Visuals::light() } else { egui::Visuals::dark() });
        app
    }

    fn tr(&self, key: &str) -> &'static str {
        match (self.lang.as_str(), key) {
            ("ru","welcome")=>"Добро пожаловать в DefCode", ("ru","chat")=>"Чат", ("ru","history")=>"История",
            ("ru","settings")=>"Настройки", ("ru","message")=>"Напишите сообщение…", ("ru","send")=>"Отправить",
            ("ru","attach")=>"Прикрепить файлы", ("ru","empty")=>"Начните новый диалог с DefCode",
            ("ru","model")=>"Модель", ("ru","provider")=>"Провайдер", ("ru","theme")=>"Тема",
            ("ru","save")=>"Сохранить настройки", ("ru","key")=>"API-ключ",
            ("ru","dark")=>"Тёмная", ("ru","light")=>"Светлая",
            ("ru","working")=>"DefCode думает…", ("ru","add_files")=>"Добавить файлы", ("ru","remove")=>"Убрать",
            ("nl","welcome")=>"Welkom bij DefCode", ("nl","chat")=>"Chat", ("nl","history")=>"Geschiedenis",
            ("nl","settings")=>"Instellingen", ("nl","message")=>"Typ een bericht…", ("nl","send")=>"Verzenden",
            ("nl","attach")=>"Bestanden toevoegen", ("nl","empty")=>"Begin een nieuw gesprek met DefCode",
            ("nl","model")=>"Model", ("nl","provider")=>"Provider", ("nl","theme")=>"Thema",
            ("nl","save")=>"Instellingen opslaan", ("nl","key")=>"API-sleutel",
            ("nl","dark")=>"Donker", ("nl","light")=>"Licht",
            ("de","welcome")=>"Willkommen bei DefCode", ("de","chat")=>"Chat", ("de","history")=>"Verlauf",
            ("de","settings")=>"Einstellungen", ("de","message")=>"Nachricht eingeben…", ("de","send")=>"Senden",
            ("de","attach")=>"Dateien anhängen", ("de","empty")=>"Beginne einen neuen Dialog mit DefCode",
            ("de","model")=>"Modell", ("de","provider")=>"Anbieter", ("de","theme")=>"Design",
            ("de","save")=>"Einstellungen speichern", ("de","key")=>"API-Schlüssel",
            ("de","dark")=>"Dunkel", ("de","light")=>"Hell",
            ("es","welcome")=>"Bienvenido a DefCode", ("es","chat")=>"Chat", ("es","history")=>"Historial",
            ("es","settings")=>"Configuración", ("es","message")=>"Escribe un mensaje…", ("es","send")=>"Enviar",
            ("es","attach")=>"Adjuntar archivos", ("es","empty")=>"Inicia una conversación con DefCode",
            ("es","model")=>"Modelo", ("es","provider")=>"Proveedor", ("es","theme")=>"Tema",
            ("es","save")=>"Guardar configuración", ("es","key")=>"Clave API",
            ("es","dark")=>"Oscuro", ("es","light")=>"Claro",
            ("fr","welcome")=>"Bienvenue dans DefCode", ("fr","chat")=>"Chat", ("fr","history")=>"Historique",
            ("fr","settings")=>"Paramètres", ("fr","message")=>"Écrivez un message…", ("fr","send")=>"Envoyer",
            ("fr","attach")=>"Joindre des fichiers", ("fr","empty")=>"Commencez une conversation avec DefCode",
            ("fr","model")=>"Modèle", ("fr","provider")=>"Fournisseur", ("fr","theme")=>"Thème",
            ("fr","save")=>"Enregistrer les paramètres", ("fr","key")=>"Clé API",
            ("fr","dark")=>"Sombre", ("fr","light")=>"Clair",
            (_, "welcome")=>"Welcome to DefCode", (_, "chat")=>"Chat", (_, "history")=>"History",
            (_, "settings")=>"Settings", (_, "message")=>"Write a message…", (_, "send")=>"Send",
            (_, "attach")=>"Attach files", (_, "empty")=>"Start a new conversation with DefCode",
            (_, "model")=>"Model", (_, "provider")=>"Provider", (_, "theme")=>"Theme",
            (_, "save")=>"Save settings", (_, "key")=>"API key",
            (_, "dark")=>"Dark", (_, "light")=>"Light",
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
        let files = std::mem::take(&mut self.attachments);
        let tx = self.tx.clone();
        let interaction = self.interaction.clone();
        let cancel = self.cancel.clone();
        cancel.store(false, Ordering::Relaxed);
        self.messages.push(Message { role: "user".into(), text: message });
        self.messages.push(Message { role: "assistant".into(), text: String::new() });
        self.input.clear();
        self.status.clear();
        self.busy = true;
        std::thread::spawn(move || {
            let result = (|| -> std::io::Result<String> {
                let mut command = Command::new(engine_path());
                command.env("PYTHONIOENCODING", "utf-8").args(["ask", "--events"]);
                if !interaction.is_empty() { command.args(["--interaction", &interaction]); }
                for path in files { command.arg("--attach").arg(path); }
                command.arg("--").arg(prompt);
                let mut child = command.stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
                let deltas = tx.clone();
                let stdout = child.stdout.take().unwrap();
                let reader = std::thread::spawn(move || {
                    for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                        if let Ok(value) = serde_json::from_str::<serde_json::Value>(&line) {
                            if let Some(text) = value["delta"].as_str() {
                                let _ = deltas.send(Event::Delta(text.into()));
                            }
                        }
                    }
                });
                let stderr = child.stderr.take().unwrap();
                let diagnostics = std::thread::spawn(move || {
                    BufReader::new(stderr).lines().map_while(Result::ok)
                        .filter(|line| !line.starts_with("DefCode Lite is thinking"))
                        .collect::<Vec<_>>().join("\n")
                });
                while child.try_wait()?.is_none() {
                    if cancel.load(Ordering::Relaxed) {
                        let _ = child.kill();
                        let _ = child.wait();
                        break;
                    }
                    std::thread::sleep(Duration::from_millis(40));
                }
                let _ = reader.join();
                Ok(if cancel.load(Ordering::Relaxed) { "Generation cancelled".into() }
                   else { diagnostics.join().unwrap_or_default().trim().into() })
            })();
            let _ = tx.send(Event::Done(result.unwrap_or_else(|e| format!("Cannot start DefCode engine: {e}"))));
        });
    }

    fn refresh_usage(&mut self) {
        self.refresh_at = unix_time() + 30;
        if self.settings.provider != "defcode-free" { return; }
        let tx = self.tx.clone();
        std::thread::spawn(move || { let _ = tx.send(Event::Usage(engine_json(&["usage", "--json"]))); });
    }

    fn refresh_models(&self) {
        let tx = self.tx.clone();
        std::thread::spawn(move || { let _ = tx.send(Event::Models(engine_json(&["models", "--json"]))); });
    }

    fn quota_bar(&self, ui: &mut egui::Ui, name: &str, compact: bool) {
        let quota = &self.usage[name];
        let limit = quota["limit"].as_u64().unwrap_or(0);
        if limit == 0 { return; }
        let used = quota["used"].as_u64().unwrap_or(0);
        let remaining = quota["remaining"].as_u64().unwrap_or(0);
        let seconds = quota["reset_at"].as_u64().unwrap_or(0).saturating_sub(unix_time());
        let title = if name == "week" { "Week" } else { "5 hours" };
        let fraction = used as f32 / limit as f32;
        let color = if name == "week" { LILAC } else if fraction >= 0.9 { AMBER } else { LIME };
        ui.label(format!("{title} · {:.0}% · {used} / {limit}", 100.0 * fraction));
        ui.add(egui::ProgressBar::new(fraction.min(1.0)).fill(color).desired_height(7.0));
        if !compact || fraction >= 0.8 {
            ui.small(format!("{remaining} tokens left · resets in {:02}:{:02}:{:02}", seconds / 3600, seconds / 60 % 60, seconds % 60));
        }
    }

    fn draw_quota_dialog(&mut self, ctx: &egui::Context) {
        let Some(window) = self.quota_dialog.clone() else { return; };
        let title = if window == "week" { "Weekly limit reached" } else { "5-hour limit reached" };
        let result = egui::Modal::new(egui::Id::new("quota_exhausted")).show(ctx, |ui| {
            ui.set_width(460.0);
            ui.heading(title);
            self.quota_bar(ui, &window, false);
            ui.add_space(12.0);
            ui.horizontal(|ui| {
                if ui.add(lime_button("Connect your own key")).clicked() {
                    self.settings.set_provider("openrouter");
                    self.page = Page::Settings;
                    self.quota_dialog = None;
                }
                if ui.button("Use local model").clicked() {
                    self.settings.set_provider("ollama");
                    self.settings.model.clear();
                    self.page = Page::Settings;
                    self.quota_dialog = None;
                }
                if ui.button("Close").clicked() { self.quota_dialog = None; }
            });
        });
        if result.should_close() { self.quota_dialog = None; }
    }

    fn draw_onboarding(&mut self, ui: &mut egui::Ui) {
        ui.add_space(48.0);
        ui.columns(2, |cols| {
            cols[0].heading(egui::RichText::new("def·code").monospace().size(24.0));
            cols[0].add_space(15.0);
            cols[0].label(egui::RichText::new("No personal API keys. More possibilities.").strong().size(32.0));
            cols[0].label("DefCode · Def Group");
            egui::Frame::group(cols[1].style()).corner_radius(18).inner_margin(18).show(&mut cols[1], |ui| {
                ui.heading("Set up DefCode");
                self.appearance(ui);
                ui.separator();
                ui.label("Choose how to connect to a model");
                if ui.button("DefCode Free AI").clicked() {
                    self.settings.set_provider("defcode-free");
                    self.onboarding = false;
                    self.page = Page::Settings;
                }
                if ui.button("Your own API key").clicked() {
                    self.settings.set_provider("openrouter");
                    self.onboarding = false;
                    self.page = Page::Settings;
                }
                if ui.add(lime_button("Continue with current settings")).clicked() { self.onboarding = false; }
            });
        });
    }

    fn appearance(&mut self, ui: &mut egui::Ui) {
        ui.horizontal_wrapped(|ui| {
            for (id, label) in [("en", "English"), ("ru", "Русский"), ("nl", "Nederlands"),
                                ("de", "Deutsch"), ("es", "Español"), ("fr", "Français")] {
                ui.selectable_value(&mut self.lang, id.into(), label);
            }
        });
        ui.horizontal(|ui| {
            if ui.selectable_label(!self.system_theme && self.light, self.tr("light")).clicked() {
                self.system_theme = false; self.light = true;
            }
            if ui.selectable_label(!self.system_theme && !self.light, self.tr("dark")).clicked() {
                self.system_theme = false; self.light = false;
            }
            if ui.selectable_label(self.system_theme, "System").clicked() { self.system_theme = true; }
        });
    }

    fn add_files(&mut self) {
        if let Some(files) = rfd::FileDialog::new().set_title(self.tr("attach")).pick_files() {
            self.attachments.extend(files);
        }
    }

    fn save_settings(&mut self) -> bool {
        let path = config_path();
        if let Some(parent) = path.parent() {
            if let Err(error) = fs::create_dir_all(parent) { self.status = format!("Cannot create config folder: {error}"); return false; }
        }
        let mut value = serde_json::json!({
            "provider": self.settings.provider.clone(),
            "model": self.settings.model.clone(),
            "base_url": self.settings.base_url.clone(),
            "protocol": self.settings.protocol.clone(),
            "api_key_env": self.settings.api_key_env.clone(),
            "mode": self.settings.mode.clone(),
            "workspace": self.settings.workspace.clone(),
            "timeout": self.settings.timeout,
        });
        if let Ok(stored) = fs::read_to_string(&path) {
            if let Ok(previous) = serde_json::from_str::<serde_json::Value>(&stored) {
                if previous["provider"] == value["provider"] {
                    value["custom_provider_name"] = previous["custom_provider_name"].clone();
                }
            }
        }
        match fs::write(&path, format!("{}\n", serde_json::to_string_pretty(&value).unwrap_or_default())) {
            Ok(()) => { self.status = format!("Saved: {}", path.display()); true },
            Err(error) => { self.status = format!("Cannot save settings: {error}"); false },
        }
    }

    fn draw_settings(&mut self, ui: &mut egui::Ui) {
        ui.heading("Appearance and API keys");
        self.appearance(ui);
        ui.add_space(12.0);
        ui.label(self.tr("provider"));
        let selected = self.settings.provider.clone();
        egui::ComboBox::from_id_salt("provider_select")
            .selected_text(&selected)
            .show_ui(ui, |ui| {
                for (id, label) in [
                    ("defcode-free","DefCode Free AI"),("deepseek","DeepSeek"),("gemini","Gemini"),("qwen","Qwen"),("lm-studio","LM Studio"),
                    ("ollama","Ollama"),("openai","OpenAI"),("anthropic","Claude Platform"),
                    ("glm","GLM / Z.ai"),("openrouter","OpenRouter"),("kimi","Kimi / Moonshot"),
                    ("openai-compatible","Local OpenAI-compatible"),("custom-openai","Custom OpenAI-compatible"),
                ] {
                    if ui.selectable_value(&mut self.settings.provider, id.into(), label).changed() {
                        self.settings.set_provider(id);
                        self.key_input.clear();
                    }
                }
            });
        ui.add_space(8.0);
        ui.label(self.tr("model"));
        ui.add(egui::TextEdit::singleline(&mut self.settings.model).desired_width(430.0).hint_text("e.g. openai/gpt-4o-mini"));
        ui.add_space(8.0);
        if self.settings.provider == "defcode-free" {
            ui.hyperlink_to("Request a Free AI invitation", "https://def-code-join.base44.app/");
            ui.small("After approval, enter the gateway URL and invitation below.");
        }
        ui.label("API endpoint");
        ui.add(egui::TextEdit::singleline(&mut self.settings.base_url).desired_width(520.0));
        ui.add_space(8.0);
        ui.label("Mode");
        egui::ComboBox::from_id_salt("mode_select").selected_text(&self.settings.mode).show_ui(ui, |ui| {
            for mode in ["Mini","Normal","Pro","Max","Small","Medium","Large"] {
                ui.selectable_value(&mut self.settings.mode, mode.into(), mode);
            }
        });
        ui.add_space(8.0);
        ui.add_space(12.0);
        let key_label = if self.settings.provider == "defcode-free" { "Gateway invitation" } else { self.tr("key") };
        ui.label(format!("{key_label} · {}", self.settings.api_key_env));
        ui.add(egui::TextEdit::singleline(&mut self.key_input).password(true).desired_width(430.0).hint_text(key_label));
        if ui.add(lime_button(self.tr("save"))).clicked() && self.save_settings() {
            self.usage = serde_json::Value::Null;
            self.models.truncate(1);
            self.refresh_at = 0;
            if self.key_input.is_empty() { return; }
            let result = (|| -> std::io::Result<_> {
                let mut child = Command::new(engine_path()).args(["key", "--stdin"])
                    .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
                child.stdin.take().unwrap().write_all(self.key_input.as_bytes())?;
                child.wait_with_output()
            })();
            match result {
                Ok(output) if output.status.success() => {
                    self.key_input.clear();
                    self.status = "Settings and API key saved.".into();
                }
                Ok(output) => self.status = String::from_utf8_lossy(&output.stderr).trim().to_owned(),
                Err(error) => self.status = format!("Cannot save API key: {error}"),
            }
        }
    }


    fn reload_memory(&mut self) {
        match engine_json(&["memory", "list"]) {
            Ok(notes) => self.notes = notes.as_array().cloned().unwrap_or_default(),
            Err(error) => self.status = error,
        }
    }

    fn edit_memory(&mut self, operation: &str) {
        let mut command = Command::new(engine_path());
        command.env("PYTHONIOENCODING", "utf-8").args(["memory", "--", operation, &self.note_name]);
        if operation == "set" { command.arg(&self.note_text); }
        match command.output() {
            Ok(output) if output.status.success() => {
                self.reload_memory();
                self.status = "Project memory updated".into();
                if operation == "delete" { self.note_name.clear(); self.note_text.clear(); }
            }
            Ok(output) => self.status = String::from_utf8_lossy(&output.stderr).trim().to_owned(),
            Err(error) => self.status = error.to_string(),
        }
    }

    fn draw_memory(&mut self, ui: &mut egui::Ui) {
        ui.heading("Project memory");
        ui.small(&self.settings.workspace);
        ui.label("Enabled notes and DEFCODE.md are sent with model requests.");
        ui.separator();
        ui.horizontal_wrapped(|ui| {
            for note in &self.notes {
                let name = note["name"].as_str().unwrap_or_default();
                let enabled = note["enabled"].as_bool().unwrap_or(false);
                let label = if enabled { name.into() } else { format!("{name} (disabled)") };
                if ui.selectable_label(self.note_name == name, label).clicked() {
                    self.note_name = name.into();
                    self.note_text = note["text"].as_str().unwrap_or_default().into();
                }
            }
        });
        ui.add(egui::TextEdit::singleline(&mut self.note_name).hint_text("Note name"));
        ui.add(egui::TextEdit::multiline(&mut self.note_text).hint_text("Project rules, decisions or preferences").desired_rows(8));
        ui.horizontal(|ui| {
            if ui.add_enabled(!self.note_name.trim().is_empty() && !self.note_text.trim().is_empty(), lime_button("Save note")).clicked() {
                self.edit_memory("set");
            }
            let existing = self.notes.iter().find(|note| note["name"].as_str() == Some(&self.note_name));
            if let Some(note) = existing {
                let enabled = note["enabled"].as_bool().unwrap_or(false);
                if ui.button(if enabled { "Disable" } else { "Enable" }).clicked() {
                    self.edit_memory(if enabled { "disable" } else { "enable" });
                }
                if ui.button("Delete").clicked() { self.edit_memory("delete"); }
            }
            if ui.button("New note").clicked() { self.note_name.clear(); self.note_text.clear(); }
        });
    }

    fn draw_plugins(&mut self, ui: &mut egui::Ui) {
        ui.heading("Plugin Manager");
        ui.hyperlink_to("DefCode Marketplace", "https://defplugin.base44.app/");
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
            ui.add_space(12.0);
            if self.messages.is_empty() {
                ui.label(egui::RichText::new("✦").size(34.0).color(LIME));
                ui.add_space(8.0);
                ui.heading(egui::RichText::new(self.tr("welcome")).size(30.0).strong());
                ui.label(egui::RichText::new(self.tr("empty")).weak());
                ui.add_space(24.0);
            }
        });

        let history_height = (available.y - 290.0).max(90.0);
        egui::ScrollArea::vertical()
            .id_salt("conversation_scroll")
            .stick_to_bottom(true)
            .max_height(history_height)
            .show(ui, |ui| {
                for item in &self.messages {
                    let is_user = item.role == "user";
                    ui.horizontal(|ui| {
                        if !is_user {
                            ui.label(egui::RichText::new("✦").color(LIME).strong());
                        }
                        let fill = if !ui.visuals().dark_mode {
                            if is_user { egui::Color32::from_rgb(235, 239, 250) } else { egui::Color32::from_rgba_unmultiplied(255,255,255,180) }
                        } else if is_user {
                            egui::Color32::from_rgb(34, 45, 28)
                        } else {
                            egui::Color32::from_rgb(23, 26, 33)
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
        let composer_fill = if !ui.visuals().dark_mode { egui::Color32::from_rgb(250, 250, 255) } else { egui::Color32::from_rgb(23, 26, 33) };
        egui::Frame::group(ui.style())
            .fill(composer_fill)
            .stroke(egui::Stroke::new(1.0_f32, if self.light { egui::Color32::from_rgb(220,222,235) } else { egui::Color32::from_rgb(66,70,91) }))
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
                    if self.settings.provider == "defcode-free" {
                        egui::ComboBox::from_id_salt("chat_model").selected_text(&self.settings.model).show_ui(ui, |ui| {
                            let mut selected = self.settings.model.clone();
                            for model in &self.models { ui.selectable_value(&mut selected, model.clone(), model); }
                            if selected != self.settings.model {
                                self.settings.model = selected;
                                self.save_settings();
                            }
                            if ui.button("Check available models").clicked() { self.refresh_models(); }
                        });
                    } else { ui.small(&self.settings.model); }
                    egui::ComboBox::from_id_salt("interaction").selected_text(if self.interaction.is_empty() { "Chat" } else { &self.interaction }).show_ui(ui, |ui| {
                        for (id, label) in [("", "Chat"), ("ask", "Ask"), ("plan", "Plan"), ("review", "Review"), ("fix", "Debug")] {
                            ui.selectable_value(&mut self.interaction, id.into(), label);
                        }
                    });
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if self.busy {
                            if ui.button("Cancel").clicked() { self.cancel.store(true, Ordering::Relaxed); }
                        } else if ui.add_enabled(!self.input.trim().is_empty(), lime_button(self.tr("send"))).clicked() {
                            self.send_message();
                        }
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


}

impl eframe::App for DefCodeApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        while let Ok(event) = self.rx.try_recv() {
            match event {
                Event::Delta(text) => {
                    if let Some(message) = self.messages.last_mut() { message.text.push_str(&text); }
                }
                Event::Done(details) => {
                    if details.contains("Insufficient quota in five_hours") {
                        self.quota_dialog = Some("five_hours".into());
                    } else if details.contains("Insufficient quota in week") {
                        self.quota_dialog = Some("week".into());
                    }
                    self.status = details;
                    if self.messages.last().is_some_and(|message| message.text.is_empty()) { self.messages.pop(); }
                    self.busy = false;
                    self.refresh_at = 0;
                }
                Event::Usage(Ok(usage)) if self.settings.provider == "defcode-free" => {
                    for name in ["five_hours", "week"] {
                        let before = self.usage[name]["reset_at"].as_u64();
                        let reset = usage[name]["reset_at"].as_u64();
                        if before.is_some() && reset > before {
                            self.status = format!("{} quota reset", if name == "week" { "Weekly" } else { "5-hour" });
                        }
                        if usage[name]["remaining"].as_u64() == Some(0) && self.usage[name]["remaining"].as_u64() != Some(0) {
                            self.quota_dialog = Some(name.into());
                        }
                    }
                    self.usage = usage;
                }
                Event::Models(Ok(models)) => {
                    self.models = std::iter::once("auto".into()).chain(models["data"].as_array().into_iter()
                        .flatten().filter_map(|row| row["id"].as_str().map(str::to_owned))).collect();
                    self.status = format!("Unavailable: {}", models["unavailable"].as_array().into_iter().flatten()
                        .filter_map(|v| v.as_str()).collect::<Vec<_>>().join(", "));
                }
                Event::Models(Err(error)) => self.status = error,
                Event::Usage(Err(error)) if self.status.is_empty() => self.status = error,
                _ => {}
            }
        }
        let mut visuals = if self.system_theme {
            match ctx.system_theme() { Some(egui::Theme::Light) => egui::Visuals::light(), _ => egui::Visuals::dark() }
        } else if self.light { egui::Visuals::light() } else { egui::Visuals::dark() };
        if visuals.dark_mode {
            visuals.panel_fill = egui::Color32::from_rgb(17, 18, 22);
            visuals.window_fill = egui::Color32::from_rgb(23, 26, 33);
        }
        ctx.set_visuals(visuals);
        ctx.request_repaint_after(Duration::from_millis(if self.busy { 60 } else { 350 }));
        if self.onboarding {
            egui::CentralPanel::default().show(ctx, |ui| self.draw_onboarding(ui));
            return;
        }
        if unix_time() >= self.refresh_at { self.refresh_usage(); }
        if self.page == Page::Chat && self.quota_dialog.is_none() {
            self.attachments.extend(ctx.input(|i| i.raw.dropped_files.iter().filter_map(|f| f.path.clone()).collect::<Vec<_>>()));
        }

        egui::TopBottomPanel::top("header").frame(egui::Frame::NONE.inner_margin(egui::Margin::symmetric(18, 12))).show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new("✦").size(23.0).color(egui::Color32::from_rgb(155,140,255)));
                ui.heading(egui::RichText::new("def·code").monospace().strong().size(21.0));
                if ui.button(&self.settings.workspace).clicked() {
                    if let Some(path) = rfd::FileDialog::new().pick_folder() {
                        self.settings.workspace = path.display().to_string(); self.save_settings();
                    }
                }
                ui.separator();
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
                    if ui.button(if self.light {"☾"} else {"☀"}).on_hover_text(self.tr("theme")).clicked() { self.system_theme = false; self.light=!self.light; }
                    egui::ComboBox::from_id_salt("language").selected_text(self.lang.to_uppercase()).show_ui(ui, |ui| {
                        for code in ["en","ru","nl","de","es","fr"] { ui.selectable_value(&mut self.lang, code.into(), code.to_uppercase()); }
                    });
                    ui.label(egui::RichText::new(format!("v{VERSION}")).weak().small());
                });
            });
        });

        egui::SidePanel::left("workspace_navigation").resizable(false).exact_width(210.0)
            .frame(egui::Frame::side_top_panel(&ctx.style()).fill(if ctx.style().visuals.dark_mode { egui::Color32::from_rgb(12, 14, 17) } else { egui::Color32::from_rgb(238, 241, 232) }).inner_margin(16))
            .show(ctx, |ui| {
                ui.spacing_mut().item_spacing.y = 10.0;
                if ui.add_enabled(!self.busy, lime_button("+ New session")).clicked() {
                    self.sessions[self.current] = std::mem::take(&mut self.messages);
                    self.current = self.sessions.len();
                    self.sessions.push(Vec::new());
                    self.attachments.clear();
                    self.input.clear();
                    self.page = Page::Chat;
                }
                egui::ScrollArea::vertical().max_height(ui.available_height() * 0.45).show(ui, |ui| {
                    for index in (0..self.sessions.len()).rev() {
                        let messages = if index == self.current { &self.messages } else { &self.sessions[index] };
                        let title = messages.first().map(|message| message.text.chars().take(30).collect::<String>())
                            .unwrap_or_else(|| "New session".into());
                        if ui.add_enabled(!self.busy, egui::Button::new(title).selected(index == self.current)).clicked() {
                            self.sessions[self.current] = std::mem::take(&mut self.messages);
                            self.current = index;
                            self.messages = self.sessions[index].clone();
                            self.input.clear();
                            self.attachments.clear();
                            self.page = Page::Chat;
                        }
                    }
                });
                for (page, label) in [
                    (Page::Chat, self.tr("chat")), (Page::History, self.tr("history")),
                    (Page::Plugins, "Plugins"), (Page::Memory, "Memory"), (Page::Settings, self.tr("settings")),
                ] {
                    if ui.selectable_label(self.page == page, label).clicked() {
                        self.page = page;
                        if page == Page::Memory { self.reload_memory(); }
                    }
                }
                ui.with_layout(egui::Layout::bottom_up(egui::Align::Min), |ui| {
                    if self.settings.provider == "defcode-free" {
                        self.quota_bar(ui, "week", false);
                        self.quota_bar(ui, "five_hours", false);
                    }
                    ui.label(&self.settings.model);
                    ui.strong(&self.settings.provider);
                    ui.separator();
                });
            });

        egui::CentralPanel::default().show(ctx, |ui| {
            ui.spacing_mut().item_spacing = egui::vec2(10.0, 8.0);
            match self.page {
                Page::Chat=>self.draw_chat(ui),
                Page::Plugins=>self.draw_plugins(ui),
                Page::Memory=>self.draw_memory(ui),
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
        if self.settings.provider == "defcode-free" { self.draw_quota_dialog(ctx); }
    }

    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        self.sessions[self.current] = self.messages.clone();
        eframe::set_value(storage, "sessions", &self.sessions);
        eframe::set_value(storage, "current", &self.current);
        eframe::set_value(storage, "setup", &!self.onboarding);
        eframe::set_value(storage, "light", &self.light);
        eframe::set_value(storage, "system_theme", &self.system_theme);
        eframe::set_value(storage, "language", &self.lang);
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
    } else if cfg!(target_os = "macos") {
        PathBuf::from(env::var_os("HOME").unwrap_or_default()).join("Library/Application Support/DefCode/config.json")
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
