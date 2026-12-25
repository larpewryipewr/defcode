use eframe::egui;
use std::env;
use std::fs;
use std::path::PathBuf;
use std::io::{BufRead, BufReader, Write};
use std::sync::{Arc, atomic::{AtomicBool, Ordering}};
use std::process::{Command, Stdio};
use std::sync::mpsc::{self, Receiver, Sender};
use std::time::Duration;

const VERSION: &str = "0.3.0.1"; // Cargo cannot express four-part versions
const EFFORTS: [&str; 5] = ["low", "medium", "high", "xhigh", "max"];
const PUTER_MODELS: [(&str, &str); 3] = [("openai/gpt-6-luna", "GPT-6 Luna"), ("claude-sonnet-5-6", "Claude Sonnet 5.6"), ("claude-haiku-5-5", "Claude Haiku 5.5")];
const PRIMARY: egui::Color32 = egui::Color32::from_rgb(255, 202, 79);
const AMBER: egui::Color32 = egui::Color32::from_rgb(255, 202, 79);
const ICE: egui::Color32 = egui::Color32::from_rgb(135, 205, 255);

enum Event {
    Delta(String),
    Done(String),
    Usage(Result<serde_json::Value, String>),
    Models(Result<serde_json::Value, String>),
    Notice(String),
}

fn engine_json(args: &[&str]) -> Result<serde_json::Value, String> {
    let output = Command::new(engine_path()).args(args).output().map_err(|e| e.to_string())?;
    if !output.status.success() {
        return Err(String::from_utf8_lossy(&output.stderr).trim().to_owned());
    }
    serde_json::from_slice(&output.stdout).map_err(|error| error.to_string())
}

fn primary_button(text: &str) -> egui::Button<'_> {
    egui::Button::new(egui::RichText::new(text).color(egui::Color32::from_rgb(19, 19, 19)).strong())
        .fill(PRIMARY).corner_radius(5).min_size(egui::vec2(88.0, 30.0))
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
    effort: String,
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
            effort: "medium".into(),
            workspace: env::current_dir().unwrap_or_default().display().to_string(),
            timeout: 180,
        }
    }
}

impl Settings {
    fn set_provider(&mut self, name: &str) {
        self.provider = name.to_owned();
        let (url, protocol, key) = match name {
            "defcode-free" => ("", "free", "DEFCODE_FREE_TOKEN"),
            "puter" => ("https://api.puter.com", "puter", "PUTER_AUTH_TOKEN"),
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
            "custom-anthropic" => ("https://api.example.com", "anthropic", "CUSTOM_ANTHROPIC_API_KEY"),
            "opencode-zen" => ("https://opencode.ai/zen/v1", "openai", "OPENCODE_API_KEY"),
            "custom-openai" => ("https://api.example.com/v1", "openai", "CUSTOM_API_KEY"),
            _ => ("http://localhost:11434", "ollama", ""),
        };
        self.base_url = url.into();
        if name == "defcode-free" { self.model = "auto".into(); }
        if name == "puter" { self.model = PUTER_MODELS[0].0.into(); }
        self.protocol = protocol.into();
        self.api_key_env = key.into();
    }
}

struct HeliumApp {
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
    sidebar: bool,
    menu_open: bool,
    logo: egui::TextureHandle,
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

impl HeliumApp {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        let (tx, rx) = mpsc::channel();
        let icon = icon();
        let image = egui::ColorImage::from_rgba_unmultiplied([icon.width as usize, icon.height as usize], &icon.rgba);
        let logo = cc.egui_ctx.load_texture("helium", image, egui::TextureOptions::LINEAR);
        cc.egui_ctx.all_styles_mut(|style| {
            for (name,font) in &mut style.text_styles {
                font.family = egui::FontFamily::Monospace;
                font.size = match name {egui::TextStyle::Heading=>22.0, egui::TextStyle::Small=>13.0, _=>15.0};
            }
        });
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
            logo, sidebar: false, menu_open: false,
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
            ("ru","welcome")=>"Добро пожаловать в Helium Code", ("ru","chat")=>"Чат", ("ru","history")=>"История",
            ("ru","settings")=>"Настройки", ("ru","message")=>"Напишите сообщение…", ("ru","send")=>"Отправить",
            ("ru","attach")=>"Прикрепить файлы", ("ru","empty")=>"Начните новый диалог с Helium Code",
            ("ru","model")=>"Модель", ("ru","provider")=>"Провайдер", ("ru","theme")=>"Тема",
            ("ru","save")=>"Сохранить настройки", ("ru","key")=>"API-ключ",
            ("ru","dark")=>"Тёмная", ("ru","light")=>"Светлая",
            ("ru","working")=>"Охлаждаю идеи…", ("ru","add_files")=>"Добавить файлы", ("ru","remove")=>"Убрать",
            ("nl","welcome")=>"Welkom bij Helium Code", ("nl","chat")=>"Chat", ("nl","history")=>"Geschiedenis",
            ("nl","settings")=>"Instellingen", ("nl","message")=>"Typ een bericht…", ("nl","send")=>"Verzenden",
            ("nl","attach")=>"Bestanden toevoegen", ("nl","empty")=>"Begin een nieuw gesprek met Helium Code",
            ("nl","model")=>"Model", ("nl","provider")=>"Provider", ("nl","theme")=>"Thema",
            ("nl","save")=>"Instellingen opslaan", ("nl","key")=>"API-sleutel",
            ("nl","dark")=>"Donker", ("nl","light")=>"Licht",
            ("de","welcome")=>"Willkommen bei Helium Code", ("de","chat")=>"Chat", ("de","history")=>"Verlauf",
            ("de","settings")=>"Einstellungen", ("de","message")=>"Nachricht eingeben…", ("de","send")=>"Senden",
            ("de","attach")=>"Dateien anhängen", ("de","empty")=>"Beginne einen neuen Dialog mit Helium Code",
            ("de","model")=>"Modell", ("de","provider")=>"Anbieter", ("de","theme")=>"Design",
            ("de","save")=>"Einstellungen speichern", ("de","key")=>"API-Schlüssel",
            ("de","dark")=>"Dunkel", ("de","light")=>"Hell",
            ("es","welcome")=>"Bienvenido a Helium Code", ("es","chat")=>"Chat", ("es","history")=>"Historial",
            ("es","settings")=>"Configuración", ("es","message")=>"Escribe un mensaje…", ("es","send")=>"Enviar",
            ("es","attach")=>"Adjuntar archivos", ("es","empty")=>"Inicia una conversación con Helium Code",
            ("es","model")=>"Modelo", ("es","provider")=>"Proveedor", ("es","theme")=>"Tema",
            ("es","save")=>"Guardar configuración", ("es","key")=>"Clave API",
            ("es","dark")=>"Oscuro", ("es","light")=>"Claro",
            ("fr","welcome")=>"Bienvenue dans Helium Code", ("fr","chat")=>"Chat", ("fr","history")=>"Historique",
            ("fr","settings")=>"Paramètres", ("fr","message")=>"Écrivez un message…", ("fr","send")=>"Envoyer",
            ("fr","attach")=>"Joindre des fichiers", ("fr","empty")=>"Commencez une conversation avec Helium Code",
            ("fr","model")=>"Modèle", ("fr","provider")=>"Fournisseur", ("fr","theme")=>"Thème",
            ("fr","save")=>"Enregistrer les paramètres", ("fr","key")=>"Clé API",
            ("fr","dark")=>"Sombre", ("fr","light")=>"Clair",
            (_, "welcome")=>"Welcome to Helium Code", (_, "chat")=>"Chat", (_, "history")=>"History",
            (_, "settings")=>"Settings", (_, "message")=>"Write a message…", (_, "send")=>"Send",
            (_, "attach")=>"Attach files", (_, "empty")=>"Start a new conversation with Helium Code",
            (_, "model")=>"Model", (_, "provider")=>"Provider", (_, "theme")=>"Theme",
            (_, "save")=>"Save settings", (_, "key")=>"API key",
            (_, "dark")=>"Dark", (_, "light")=>"Light",
            (_, "working")=>"Helium Code is thinking…", (_, "add_files")=>"Add files", (_, "remove")=>"Remove",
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
                        .filter(|line| !line.starts_with("Helium Code Lite is thinking") && !line.starts_with("❄ Охлаждаю"))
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
            let _ = tx.send(Event::Done(result.unwrap_or_else(|e| format!("Cannot start Helium Code engine: {e}"))));
        });
    }

    fn refresh_usage(&mut self) {
        self.refresh_at = unix_time() + 30;
        if self.settings.provider != "defcode-free" { return; }
        let tx = self.tx.clone();
        std::thread::spawn(move || { let _ = tx.send(Event::Usage(engine_json(&["usage", "--json"]))); });
    }

    fn engine_action(&mut self, args: [&'static str; 2]) {
        let name = args.join(" ");
        self.status = format!("{name}…");
        let tx = self.tx.clone();
        std::thread::spawn(move || {
            let result = (|| -> std::io::Result<String> {
                let mut child = Command::new(engine_path()).env("PYTHONIOENCODING", "utf-8").args(args)
                    .stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
                // Forward lines as they arrive: GitHub sign-in prints a code the user has to type.
                let mut last = String::new();
                for line in BufReader::new(child.stdout.take().unwrap()).lines().map_while(Result::ok) {
                    last = line.clone();
                    let _ = tx.send(Event::Notice(line));
                }
                let output = child.wait_with_output()?;
                Ok(if output.status.success() { if last.is_empty() { format!("{name}: OK") } else { last } }
                   else { String::from_utf8_lossy(&output.stderr).trim().to_owned() })
            })();
            let _ = tx.send(Event::Notice(result.unwrap_or_else(|error| error.to_string())));
        });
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
        let color = if name == "week" { ICE } else if fraction >= 0.9 { AMBER } else { PRIMARY };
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
                if ui.add(primary_button("Connect your own key")).clicked() {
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
            "effort": self.settings.effort.clone(),
            "workspace": self.settings.workspace.clone(),
            "timeout": self.settings.timeout,
        });
        if let Ok(stored) = fs::read_to_string(&path) {
            if let Ok(previous) = serde_json::from_str::<serde_json::Value>(&stored) {
                for key in ["permission","language","theme"] {
                    if !previous[key].is_null() { value[key] = previous[key].clone(); }
                }
                if previous["provider"] == value["provider"] {
                    value["favorites"] = previous["favorites"].clone();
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
        ui.heading(if self.lang=="ru" {"Настроим Helium Code"} else {"Set up Helium Code"});
        self.appearance(ui);
        ui.add_space(12.0);
        ui.label(self.tr("provider"));
        let selected = self.settings.provider.clone();
        egui::ComboBox::from_id_salt("provider_select")
            .selected_text(&selected)
            .show_ui(ui, |ui| {
                for (id, label) in [
                    ("puter","Puter.js (GPT-6 Luna, Sonnet 5.6, Haiku 5.5)"),("defcode-free","Helium Code Free AI"),("deepseek","DeepSeek"),("gemini","Gemini"),("qwen","Qwen"),("lm-studio","LM Studio"),
                    ("ollama","Ollama"),("openai","OpenAI"),("anthropic","Claude Platform"),
                    ("glm","GLM / Z.ai"),("openrouter","OpenRouter"),("kimi","Kimi / Moonshot"),
                    ("openai-compatible","Local OpenAI-compatible"),("custom-openai","Custom OpenAI-compatible"),("custom-anthropic","Other Anthropic API"),("opencode-zen","OpenCode Zen"),
                ] {
                    if ui.selectable_value(&mut self.settings.provider, id.into(), label).changed() {
                        self.settings.set_provider(id);
                        if id != "defcode-free" && id != "puter" {self.settings.model.clear();}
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
        ui.label(if self.lang=="ru" {"Адрес API"} else {"API endpoint"});
        ui.add(egui::TextEdit::singleline(&mut self.settings.base_url).desired_width(520.0));
        ui.add_space(8.0);
        if self.settings.provider == "puter" {
            ui.label(if self.lang=="ru" {"Модель Puter"} else {"Puter model"});
            for (id, label) in PUTER_MODELS { ui.radio_value(&mut self.settings.model, id.into(), label); }
            ui.label(if self.lang=="ru" {"Режим (от низкого до максимума)"} else {"Reasoning effort"});
            ui.horizontal_wrapped(|ui| {
                for effort in EFFORTS { ui.selectable_value(&mut self.settings.effort, effort.into(), effort); }
            });
            ui.horizontal(|ui| {
                if ui.button("1. Install Puter.js").clicked() { self.engine_action(["puter", "install"]); }
                if ui.button("2. Sign in with Puter").clicked() { self.engine_action(["puter", "login"]); }
            });
            ui.small("Node.js 20+ · 750 000 tokens / 5 h · usage is billed to your Puter account");
            ui.hyperlink_to("Powered by Puter", "https://developer.puter.com");
        } else {
            ui.label(if self.lang=="ru" {"Режим"} else {"Mode"});
            egui::ComboBox::from_id_salt("mode_select").selected_text(&self.settings.mode).show_ui(ui, |ui| {
                for mode in ["Mini","Normal","Pro","Max","Small","Medium","Large"] {
                    ui.selectable_value(&mut self.settings.mode, mode.into(), mode);
                }
            });
        }
        ui.add_space(8.0);
        if ui.button("Connect GitHub").clicked() { self.engine_action(["github", "connect"]); }
        ui.add_space(12.0);
        let key_label = if self.settings.provider == "defcode-free" { "Gateway invitation" } else { self.tr("key") };
        ui.label(if self.settings.api_key_env.is_empty() {key_label.into()} else {format!("{key_label} · {}", self.settings.api_key_env)});
        ui.add(egui::TextEdit::singleline(&mut self.key_input).password(true).desired_width(430.0).hint_text(key_label));
        if ui.add(primary_button(self.tr("save"))).clicked() && self.save_settings() {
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
        ui.label("Enabled notes and HELIUM.md (or DEFCODE.md) are sent with model requests.");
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
            if ui.add_enabled(!self.note_name.trim().is_empty() && !self.note_text.trim().is_empty(), primary_button("Save note")).clicked() {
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
        ui.hyperlink_to("Helium Code Marketplace", "https://defplugin.base44.app/");
        ui.label("Helium Code plugins: .DEF (portable), .PY (Lite), .RUST (Full)");
        ui.label("Code plugins run with your user permissions. Review source before enabling or running.");
        ui.add_space(12.0);
        if ui.button("＋ Install plugin file").clicked() {
            if let Some(path) = rfd::FileDialog::new()
                .add_filter("Helium Code plugins", &["def", "DEF", "py", "PY", "rs", "RS", "rust", "RUST"])
                .pick_file()
            {
                let ext = path.extension().and_then(|v| v.to_str()).unwrap_or("").to_ascii_lowercase();
                let result = if ext == "def" || ext == "py" {
                    Command::new(engine_path()).arg("plugins").arg("install").arg(&path).output()
                } else if ext == "rust" || ext == "rs" {
                    let mut command = rust_client();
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
                            let mut command = rust_client();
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

    fn shortcut(&mut self, command: &str) -> bool {
        match command {
            "/model" | "/connect" => self.page = Page::Settings,
            "/memory" => { self.reload_memory(); self.page = Page::Memory; }
            "/plugins" => self.page = Page::Plugins,
            "/sessions" => self.sidebar = !self.sidebar,
            "/plan" => self.interaction = "plan".into(),
            "/build" => self.interaction.clear(),
            "@file" | "@файл" | "/attach" => self.add_files(),
            _ => return false,
        }
        true
    }

    fn draw_chat(&mut self, ui: &mut egui::Ui) {
        let ru = self.lang == "ru";
        let dark = ui.visuals().dark_mode;
        let link = if dark { ICE } else { egui::Color32::from_rgb(24,92,151) };
        let gold = if dark { AMBER } else { egui::Color32::from_rgb(145,85,0) };
        let commands = [
            ("/model", if ru {"выбрать модель или провайдера"} else {"select provider or model"}),
            ("/memory", if ru {"открыть память проекта"} else {"open project memory"}),
            (if ru {"@файл"} else {"@file"}, self.tr("attach")),
            ("/plan", if ru {"составить план"} else {"plan the task"}),
            ("/build", if ru {"вернуться к сборке"} else {"switch to build mode"}),
            ("/sessions", if ru {"показать или скрыть сессии"} else {"toggle sessions"}),
            ("/plugins", if ru {"открыть плагины"} else {"open plugins"}),
        ];
        let menu = self.menu_open || self.input == "/";
        let reserve = 110.0 + if self.attachments.is_empty() {0.0} else {40.0}
            + if self.status.is_empty() {0.0} else {44.0};
        let height = (ui.available_height()-reserve).max(170.0);
        ui.allocate_ui_with_layout(egui::vec2(ui.available_width(), height), egui::Layout::top_down(egui::Align::Min), |ui| {
            if menu || self.messages.is_empty() {
                if !menu {
                    ui.vertical_centered(|ui| {
                        ui.add_space(((height - 288.0)*0.43).max(4.0));
                        ui.add(egui::Image::new((self.logo.id(), egui::vec2(112.0,112.0))).corner_radius(24));
                        ui.add_space(6.0);
                        ui.label(egui::RichText::new("Helium Code").strong().size(32.0));
                        ui.add_space(5.0);
                        ui.label(egui::RichText::new(if ru {"ИИ-агент для кода на вашем компьютере"} else {"Your desktop coding agent"}).weak().size(15.0));
                    });
                }
                let count = if menu { commands.len() } else { 3 };
                ui.add_space((ui.available_height() - count as f32 * 31.0 - 14.0).max(0.0));
                for (cmd, hint) in commands.iter().take(count) {
                    let row = ui.horizontal(|ui| {
                        let origin = ui.cursor().left();
                        ui.colored_label(link,*cmd);
                        ui.add_space((origin + 100.0 - ui.cursor().left()).max(0.0));
                        ui.label(*hint);
                    });
                    if ui.interact(row.response.rect, ui.id().with(cmd), egui::Sense::click())
                        .on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                        self.shortcut(cmd);
                        if self.input == "/" { self.input.clear(); }
                        self.menu_open = false;
                    }
                }
            } else {
                egui::ScrollArea::vertical().id_salt("conversation_scroll").stick_to_bottom(true)
                    .max_height(height).auto_shrink([false,false]).show(ui, |ui| {
                    for item in &self.messages {
                        let user = item.role == "user";
                        let fill = if !user {egui::Color32::TRANSPARENT} else if dark {egui::Color32::from_gray(43)} else {egui::Color32::from_gray(227)};
                        egui::Frame::NONE.fill(fill).corner_radius(5).inner_margin(12).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.horizontal_top(|ui| {
                                ui.colored_label(if user {gold} else {link}, if user {"❯"} else {"●"});
                                ui.add(egui::Label::new(&item.text).wrap().selectable(true));
                            });
                        });
                    }
                    if self.busy {
                        ui.horizontal(|ui| {ui.spinner(); ui.weak(self.tr("working"));});
                    }
                });
            }
        });
        if !self.attachments.is_empty() {
            egui::ScrollArea::horizontal().id_salt("attached").show(ui, |ui| {
                ui.horizontal(|ui| {
                    let mut remove = None;
                    for (i,p) in self.attachments.iter().enumerate() {
                        if ui.small_button(format!("× {}",p.file_name().unwrap_or_default().to_string_lossy())).clicked() {
                            remove = Some(i);
                        }
                    }
                    if let Some(i) = remove {self.attachments.remove(i);}
                });
            });
        }
        let mut submit = false;
        egui::Frame::NONE.inner_margin(egui::Margin::symmetric(13,10)).corner_radius(6)
            .stroke(egui::Stroke::new(1.0,egui::Color32::from_gray(140))).show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new("❯").color(gold).size(20.0));
                let hint = if ru {"Что сделаем?"} else {self.tr("message")};
                let enter = ui.input(|i| i.key_pressed(egui::Key::Enter) && !i.modifiers.shift);
                let width = ui.available_width() - 172.0;
                let edit = ui.add(egui::TextEdit::multiline(&mut self.input)
                    .desired_width(width).desired_rows(1).hint_text(hint).frame(false)
                    .return_key(egui::KeyboardShortcut::new(egui::Modifiers::SHIFT, egui::Key::Enter)));
                if edit.has_focus() && enter && !self.busy { submit = true; }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if self.busy {
                        if ui.button(if ru {"Стоп"} else {"Cancel"}).clicked() { self.cancel.store(true, Ordering::Relaxed); }
                    } else if ui.add_enabled(!self.input.trim().is_empty(), primary_button(self.tr("send"))).clicked() {
                        submit = true;
                    }
                    if ui.button("+").on_hover_text(self.tr("attach")).clicked() { self.add_files(); }
                });
            });
        });
        if submit {
            if self.shortcut(&self.input.trim().to_owned()) { self.input.clear(); }
            else if self.input != "/" { self.menu_open = false; self.send_message(); }
        }
        ui.horizontal(|ui| {
            let build = if ru {"● Сборка"} else {"● Build"};
            let plan = if ru {"◇ План"} else {"◇ Plan"};
            let chosen = match self.interaction.as_str() {"plan"=>plan,""=>build,m=>m};
            egui::ComboBox::from_id_salt("interaction").selected_text(chosen).show_ui(ui, |ui| {
                for (id,name) in [("",build),("plan",plan),("ask","Ask"),("review","Review"),("fix","Debug")] {
                    ui.selectable_value(&mut self.interaction,id.into(),name);
                }
            });
            if ui.available_width()>660.0 { ui.weak(if ru {"Tab — сменить режим"} else {"Tab to switch"}); }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui.button(if ru {"/ команды"} else {"/ commands"}).clicked() {
                    if self.input == "/" {self.input.clear();}
                    self.menu_open = !menu;
                }
                if self.settings.provider=="defcode-free" {
                    egui::ComboBox::from_id_salt("chat_model").selected_text(&self.settings.model).show_ui(ui, |ui| {
                        let mut selected = self.settings.model.clone();
                        for model in &self.models {ui.selectable_value(&mut selected, model.clone(),model);}
                        if selected != self.settings.model {self.settings.model=selected; self.save_settings();}
                        if ui.button("↻ Models").clicked(){self.refresh_models();}
                    });
                } else if self.settings.provider=="puter" {
                    let before = (self.settings.model.clone(), self.settings.effort.clone());
                    egui::ComboBox::from_id_salt("puter_effort").selected_text(&self.settings.effort).show_ui(ui, |ui| {
                        for effort in EFFORTS { ui.selectable_value(&mut self.settings.effort, effort.into(), effort); }
                    });
                    let label = PUTER_MODELS.iter().find(|m| m.0 == self.settings.model).map(|m| m.1).unwrap_or(&self.settings.model).to_owned();
                    egui::ComboBox::from_id_salt("puter_model").selected_text(label).show_ui(ui, |ui| {
                        for (id, name) in PUTER_MODELS { ui.selectable_value(&mut self.settings.model, id.into(), name); }
                    });
                    if before != (self.settings.model.clone(), self.settings.effort.clone()) { self.save_settings(); }
                } else {
                    let name = if self.settings.model.is_empty() { self.tr("model") } else { &self.settings.model };
                    if ui.small_button(format!("[{}]",name.chars().take(24).collect::<String>())).clicked() {self.page=Page::Settings;}
                }
                if self.settings.provider!="puter" { ui.weak(&self.settings.mode); }
            });
        });
    }

}

impl eframe::App for HeliumApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        while let Ok(event) = self.rx.try_recv() {
            match event {
                Event::Delta(text) => {
                    if let Some(message) = self.messages.last_mut() { message.text.push_str(&text); }
                }
                Event::Notice(text) => self.status = text,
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
            visuals.panel_fill = egui::Color32::from_rgb(9, 9, 9);
            visuals.window_fill = egui::Color32::from_rgb(27, 27, 27);
        }
        visuals.hyperlink_color = if visuals.dark_mode { ICE } else { egui::Color32::from_rgb(16,87,146) };
        visuals.selection.bg_fill = egui::Color32::from_rgb(64,78,88);
        visuals.text_cursor.stroke.color = AMBER;
        if visuals.dark_mode {
            visuals.override_text_color = Some(egui::Color32::from_gray(241));
            visuals.widgets.inactive.bg_fill = egui::Color32::from_gray(39);
            visuals.widgets.inactive.weak_bg_fill = egui::Color32::from_gray(39);
        }
        ctx.set_visuals(visuals);
        ctx.request_repaint_after(Duration::from_millis(if self.busy { 60 } else { 350 }));
        if self.page == Page::Chat && self.quota_dialog.is_none() {
            if ctx.input_mut(|i| i.consume_key(egui::Modifiers::NONE, egui::Key::Tab)) {
                self.interaction = if self.interaction=="plan" {String::new()} else {"plan".into()};
            }
            if ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
                if self.busy {self.cancel.store(true,Ordering::Relaxed);}
                else if self.input == "/" {self.input.clear();}
                self.menu_open = false;
            }
        }
        if unix_time() >= self.refresh_at { self.refresh_usage(); }
        if self.page == Page::Chat && self.quota_dialog.is_none() {
            self.attachments.extend(ctx.input(|i| i.raw.dropped_files.iter().filter_map(|f| f.path.clone()).collect::<Vec<_>>()));
        }

        egui::TopBottomPanel::top("header").frame(egui::Frame::NONE.inner_margin(egui::Margin::symmetric(18, 12))).show(ctx, |ui| {
            ui.horizontal(|ui| {
                if ui.button("☰").clicked() {self.sidebar = !self.sidebar;}
                ui.add(egui::Image::new((self.logo.id(),egui::vec2(25.0,25.0))).corner_radius(5));
                ui.weak("helium —");
                let workspace = PathBuf::from(&self.settings.workspace);
                let home = env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from);
                let display = home.and_then(|h| workspace.strip_prefix(h).ok().map(|p| format!("~/{}", p.display())))
                    .unwrap_or_else(|| self.settings.workspace.clone());
                let path = &display;
                let short = if path.chars().count()>34 {format!("…{}",path.chars().skip(path.chars().count()-33).collect::<String>())} else {path.clone()};
                if ui.add(egui::Button::new(short).frame(false)).on_hover_text(&self.settings.workspace).clicked() {
                    if let Some(path) = rfd::FileDialog::new().pick_folder() {
                        self.settings.workspace = path.display().to_string(); self.save_settings();
                    }
                }
                ui.separator();
                if ui.button("Pet").on_hover_text("Launch the animated desktop pet").clicked() {
                    let executable = env::current_exe().ok().and_then(|p| p.parent().map(|d| d.to_path_buf()));
                    if let Some(dir) = executable {
                        let pet = dir.join(if cfg!(windows) { "defcode-pet.exe" } else { "defcode-pet" });
                        match Command::new(pet).spawn() {
                            Ok(_) => self.status = "Helium Code Pet launched.".into(),
                            Err(error) => self.status = format!("Could not launch pet: {error}"),
                        }
                    }
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.button(if self.page == Page::Chat {self.tr("settings")} else {self.tr("chat")}).clicked() {
                        self.page = if self.page == Page::Chat {Page::Settings} else {Page::Chat};
                    }
                    if ui.button(if self.light {"☾"} else {"☀"}).on_hover_text(self.tr("theme")).clicked() { self.system_theme = false; self.light=!self.light; }
                    egui::ComboBox::from_id_salt("language").selected_text(self.lang.to_uppercase()).show_ui(ui, |ui| {
                        for code in ["en","ru","nl","de","es","fr"] { ui.selectable_value(&mut self.lang, code.into(), code.to_uppercase()); }
                    });
                    ui.label(egui::RichText::new(format!("v{VERSION}")).weak().small());
                });
            });
        });

        if self.sidebar {
        egui::SidePanel::left("workspace_navigation").resizable(false).exact_width(210.0)
            .frame(egui::Frame::side_top_panel(&ctx.style()).fill(if ctx.style().visuals.dark_mode { egui::Color32::from_rgb(17, 17, 17) } else { egui::Color32::from_rgb(244, 244, 244) }).inner_margin(16))
            .show(ctx, |ui| {
                ui.spacing_mut().item_spacing.y = 10.0;
                if ui.add_enabled(!self.busy, primary_button("+ New session")).clicked() {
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

        }
        egui::CentralPanel::default().frame(egui::Frame::central_panel(&ctx.style()).inner_margin(24)).show(ctx, |ui| {
            if ui.visuals().dark_mode {
                let r = ui.max_rect().expand(24.0);
                let mut mesh = egui::Mesh::default();
                for point in [r.left_top(),r.right_top(),r.left_bottom(),r.right_bottom()] {
                    mesh.colored_vertex(point,egui::Color32::from_gray(if point.y==r.top() {8} else {38}));
                }
                mesh.add_triangle(0,1,2);
                mesh.add_triangle(1,2,3);
                ui.painter().add(egui::Shape::mesh(mesh));
            }
            ui.spacing_mut().item_spacing = egui::vec2(10.0, 8.0);
            match self.page {
                Page::Chat=>self.draw_chat(ui),
                Page::Plugins=>self.draw_plugins(ui),
                Page::Memory=>self.draw_memory(ui),
                Page::History=>{
                    ui.heading(self.tr("history"));
                    egui::ScrollArea::vertical().show(ui, |ui| {
                        for message in &self.messages {
                            ui.label(egui::RichText::new(if message.role=="user" {"You"} else {"Helium Code"}).strong());
                            ui.label(&message.text);
                            ui.separator();
                        }
                    });
                },
                Page::Settings=>{egui::ScrollArea::vertical().max_height(ui.available_height()-60.0).show(ui, |ui| self.draw_settings(ui));},
            }
            if !self.status.is_empty() { ui.separator(); ui.label(&self.status); }
        });
        if self.settings.provider == "defcode-free" { self.draw_quota_dialog(ctx); }
    }

    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        self.sessions[self.current] = self.messages.clone();
        eframe::set_value(storage, "sessions", &self.sessions);
        eframe::set_value(storage, "current", &self.current);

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
    settings.effort=get("effort").unwrap_or(settings.effort);
    settings.workspace=get("workspace").unwrap_or(settings.workspace);
    settings.timeout=value.get("timeout").and_then(|v|v.as_u64()).unwrap_or(settings.timeout);
    settings
}

fn rust_client() -> Command {
    let name = if cfg!(windows) { "defcode-rs.exe" } else { "defcode-rs" };
    let local = env::current_exe().ok().map(|p| p.with_file_name(name));
    Command::new(local.filter(|p| p.is_file()).unwrap_or_else(|| PathBuf::from(name)))
}

fn engine_path() -> String {
    if let Ok(path)=env::var("DEFCODE_ENGINE") { if !path.trim().is_empty() { return path; } }
    if let Ok(exe) = env::current_exe() {
        let local = exe.with_file_name(if cfg!(windows) {"defcode.exe"} else {"defcode"});
        if local.is_file() {return local.to_string_lossy().into_owned();}
    }
    let installed=if cfg!(windows) {
        env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(||PathBuf::from(".")).join("DefCode").join("venv").join("Scripts").join("defcode.exe")
    } else {
        env::var_os("HOME").map(PathBuf::from).unwrap_or_else(||PathBuf::from(".")).join(".local").join("share").join("defcode").join("venv").join("bin").join("defcode")
    };
    if installed.exists() { installed.to_string_lossy().to_string() } else if cfg!(windows) { "defcode.exe".into() } else { "defcode".into() }
}

fn icon() -> egui::IconData {
    eframe::icon_data::from_png_bytes(include_bytes!("../../assets/defcode-icon-256.png")).expect("Helium icon")
}
fn main() -> eframe::Result {
    let options=eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([1180.0,780.0]).with_min_inner_size([840.0,600.0]).with_title("Helium Code").with_icon(icon()),
        ..Default::default()
    };
    eframe::run_native("DefCode", options, Box::new(|cc| Ok(Box::new(HeliumApp::new(cc)))))
}
