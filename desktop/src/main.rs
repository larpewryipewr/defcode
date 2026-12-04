use eframe::egui;
use std::env;
use std::fs;
use std::path::PathBuf;
use std::process::Command;
use std::sync::mpsc::{self, Receiver, Sender};
use std::time::Duration;

const VERSION: &str = "0.1.8";

#[derive(Clone, Copy, PartialEq)]
enum Page { Chat, History, Settings }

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
                    if output.status.success() { stdout } else if stderr.is_empty() { stdout } else { format!("API error: {stderr}") }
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

    fn draw_chat(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.set_width(190.0);
            egui::Frame::group(ui.style()).show(ui, |ui| {
                ui.set_min_width(172.0);
                ui.heading("DefCode");
                ui.label("AI workspace");
                ui.add_space(12.0);
                if ui.button("＋  New chat").clicked() { self.messages.clear(); }
                ui.separator();
                ui.label(self.tr("history"));
                let recent_user_messages: Vec<_> = self.messages.iter().filter(|m| m.role=="user").rev().take(8).collect();
                for item in recent_user_messages.into_iter().rev() {
                    let title = if item.text.chars().count()>23 { format!("{}…", item.text.chars().take(22).collect::<String>()) } else { item.text.clone() };
                    ui.label(egui::RichText::new(title).size(12.0));
                }
                ui.add_space(12.0);
                ui.label("GitHub: larpewryipewr/defcode");
                ui.hyperlink_to("defcode.nekoweb.org", "https://defcode.nekoweb.org/");
            });
            ui.separator();
            ui.vertical(|ui| {
                ui.set_width(ui.available_width());
                ui.heading(self.tr("welcome"));
                ui.label(format!("{} · {} · v{}", self.settings.provider, self.settings.model, VERSION));
                ui.add_space(8.0);
                let height = (ui.available_height() - 150.0).max(150.0);
                egui::ScrollArea::vertical().stick_to_bottom(true).max_height(height).show(ui, |ui| {
                    if self.messages.is_empty() {
                        ui.add_space(45.0);
                        ui.vertical_centered(|ui| {
                            ui.heading(self.tr("empty"));
                            ui.label("Ask questions, build projects, or attach a file.");
                        });
                    }
                    for item in &self.messages {
                        let user = item.role=="user";
                        let bubble = if self.light {
                            if user { egui::Color32::from_rgb(225,235,255) } else { egui::Color32::from_rgb(246,246,250) }
                        } else if user { egui::Color32::from_rgb(43,54,78) } else { egui::Color32::from_rgb(35,38,48) };
                        egui::Frame::group(ui.style()).fill(bubble).show(ui, |ui| {
                            ui.label(egui::RichText::new(if user {"You"} else {"DefCode"}).strong());
                            ui.add(egui::Label::new(item.text.clone()).wrap());
                        });
                        ui.add_space(7.0);
                    }
                    if self.busy { ui.spinner(); ui.label(self.tr("working")); }
                });
                ui.separator();
                ui.horizontal(|ui| {
                    if ui.button("＋").on_hover_text(self.tr("attach")).clicked() { self.add_files(); }
                    ui.label(format!("{}: {}", self.tr("add_files"), self.attachments.len()));
                    if ui.button(self.tr("send")).clicked() { self.send_message(); }
                });
                if !self.attachments.is_empty() {
                    egui::ScrollArea::horizontal().max_height(35.0).show(ui, |ui| {
                        ui.horizontal(|ui| {
                            let mut remove = None;
                            for (i,path) in self.attachments.iter().enumerate() {
                                ui.label(path.file_name().map(|name| name.to_string_lossy().to_string()).unwrap_or_else(|| path.display().to_string()));
                                if ui.small_button("×").clicked() { remove=Some(i); }
                            }
                            if let Some(i)=remove { self.attachments.remove(i); }
                        });
                    });
                }
                let message_hint = self.tr("message");
                ui.add(egui::TextEdit::multiline(&mut self.input).desired_rows(3).desired_width(f32::INFINITY).hint_text(message_hint));
            });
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

        egui::TopBottomPanel::top("header").show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.heading(egui::RichText::new("◧ DefCode").strong().size(22.0));
                ui.label(egui::RichText::new(self.tr("welcome")).weak());
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.button(if self.light {"☾"} else {"☀"}).on_hover_text(self.tr("theme")).clicked() { self.light=!self.light; }
                    egui::ComboBox::from_id_salt("language").selected_text(self.lang.to_uppercase()).show_ui(ui, |ui| {
                        for code in ["en","ru","nl","de","es","fr"] { ui.selectable_value(&mut self.lang, code.into(), code.to_uppercase()); }
                    });
                });
            });
        });

        egui::TopBottomPanel::bottom("bottom_nav").show(ctx, |ui| {
            ui.horizontal_centered(|ui| {
                if ui.selectable_label(self.page==Page::Chat, self.tr("chat")).clicked() { self.page=Page::Chat; }
                if ui.selectable_label(self.page==Page::History, self.tr("history")).clicked() { self.page=Page::History; }
                if ui.selectable_label(self.page==Page::Settings, self.tr("settings")).clicked() { self.page=Page::Settings; }
                ui.separator();
                ui.label(egui::RichText::new(format!("DefCode {VERSION}")).weak().small());
            });
        });

        egui::CentralPanel::default().show(ctx, |ui| {
            self.draw_aurora(ui);
            match self.page {
                Page::Chat=>self.draw_chat(ui),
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
