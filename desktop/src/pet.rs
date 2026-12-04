use eframe::egui;
use std::env;
use std::path::PathBuf;
use std::process::Command;
use std::sync::mpsc::{self, Receiver, Sender};
use std::time::Duration;

struct PetApp {
    input: String,
    answer: String,
    attachments: Vec<PathBuf>,
    busy: bool,
    tx: Sender<String>,
    rx: Receiver<String>,
}
impl PetApp {
    fn new() -> Self {
        let (tx, rx) = mpsc::channel();
        Self { input: String::new(), answer: "Привет! Я питомец DefCode. Напиши мне задачу.".into(),
            attachments: Vec::new(), busy: false, tx, rx }
    }
    fn engine() -> String {
        if let Ok(path) = env::var("DEFCODE_ENGINE") { if !path.trim().is_empty() { return path; } }
        if cfg!(windows) {
            env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(|| PathBuf::from("."))
                .join("DefCode").join("venv").join("Scripts").join("defcode.exe").to_string_lossy().to_string()
        } else {
            env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from("."))
                .join(".local/share/defcode/venv/bin/defcode").to_string_lossy().to_string()
        }
    }
    fn send(&mut self) {
        let prompt = self.input.trim().to_owned();
        if prompt.is_empty() || self.busy { return; }
        let files = self.attachments.clone();
        let tx = self.tx.clone();
        let engine = Self::engine();
        self.input.clear();
        self.attachments.clear();
        self.answer = "Питомец думает…".into();
        self.busy = true;
        std::thread::spawn(move || {
            let mut command = Command::new(engine);
            command.arg("ask").arg(prompt);
            for file in files { command.arg("--attach").arg(file); }
            let response = match command.output() {
                Ok(output) => {
                    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_owned();
                    let stderr = String::from_utf8_lossy(&output.stderr).trim().to_owned();
                    if output.status.success() { stdout } else if stderr.is_empty() { stdout } else { format!("DefCode error: {stderr}") }
                }
                Err(error) => format!("Не удалось запустить DefCode Lite: {error}. Сначала установи Python engine.")
            };
            let _ = tx.send(response);
        });
    }
}
impl eframe::App for PetApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if let Ok(answer) = self.rx.try_recv() { self.answer = answer; self.busy = false; }
        ctx.set_visuals(egui::Visuals::dark());
        ctx.request_repaint_after(Duration::from_millis(45));
        egui::CentralPanel::default().frame(egui::Frame::NONE.fill(egui::Color32::from_rgba_unmultiplied(19, 20, 33, 248))
            .inner_margin(egui::Margin::same(12))).show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new("✦ DefCode Pet").strong().size(17.0).color(egui::Color32::from_rgb(170, 150, 255)));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| { ui.label(egui::RichText::new("drag window to move").weak().small()); });
            });
            let (rect, _) = ui.allocate_exact_size(egui::vec2(ui.available_width(), 116.0), egui::Sense::hover());
            let painter = ui.painter_at(rect);
            let t = ctx.input(|i| i.time) as f32;
            let x = rect.left() + 48.0 + ((t * 1.15).sin() * 0.5 + 0.5) * (rect.width() - 96.0).max(0.0);
            let y = rect.center().y + (t * 5.0).sin() * 7.0;
            let body = egui::pos2(x, y);
            painter.circle_filled(egui::pos2(body.x, body.y + 27.0), 28.0, egui::Color32::from_rgba_unmultiplied(0,0,0,90));
            painter.circle_filled(body, 31.0, egui::Color32::from_rgb(135, 111, 245));
            painter.circle_filled(egui::pos2(body.x-11.0,body.y-5.0), 5.0, egui::Color32::WHITE);
            painter.circle_filled(egui::pos2(body.x+11.0,body.y-5.0), 5.0, egui::Color32::WHITE);
            painter.circle_filled(egui::pos2(body.x-10.0,body.y-5.0), 2.4, egui::Color32::from_rgb(32,30,50));
            painter.circle_filled(egui::pos2(body.x+12.0,body.y-5.0), 2.4, egui::Color32::from_rgb(32,30,50));
            painter.line_segment([egui::pos2(body.x-7.0,body.y+10.0),egui::pos2(body.x+7.0,body.y+10.0)], egui::Stroke::new(2.0,egui::Color32::WHITE));
            let leg = (t * 12.0).sin() * 7.0;
            painter.line_segment([egui::pos2(body.x-12.0,body.y+25.0),egui::pos2(body.x-15.0+leg,body.y+38.0)],egui::Stroke::new(4.0,egui::Color32::from_rgb(185,170,255)));
            painter.line_segment([egui::pos2(body.x+12.0,body.y+25.0),egui::pos2(body.x+15.0-leg,body.y+38.0)],egui::Stroke::new(4.0,egui::Color32::from_rgb(185,170,255)));
            ui.add_space(4.0);
            egui::ScrollArea::vertical().max_height(90.0).show(ui, |ui| {
                ui.label(egui::RichText::new(&self.answer).size(12.0));
            });
            let hint = if self.busy { "DefCode is working…" } else { "Напиши питомцу задачу…" };
            ui.add(egui::TextEdit::singleline(&mut self.input).hint_text(hint).desired_width(f32::INFINITY));
            ui.horizontal(|ui| {
                if ui.button("＋ Файлы").clicked() {
                    if let Some(files) = rfd::FileDialog::new().pick_files() { self.attachments.extend(files); }
                }
                if !self.attachments.is_empty() { ui.label(format!("{} файлов",self.attachments.len())); }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.add_enabled(!self.busy && !self.input.trim().is_empty(),egui::Button::new("Отправить ↗")).clicked() { self.send(); }
                });
            });
        });
    }
}
fn main() -> eframe::Result {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([360.0, 360.0])
            .with_min_inner_size([300.0, 300.0]).with_title("DefCode Pet")
            .with_window_level(egui::WindowLevel::AlwaysOnTop),
        ..Default::default()
    };
    eframe::run_native("DefCode Pet", options, Box::new(|_| Ok(Box::new(PetApp::new()))))
}
