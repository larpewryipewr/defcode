use eframe::egui;
use std::env;
use std::path::PathBuf;
use std::process::Command;
use std::sync::mpsc::{self, Receiver, Sender};
use std::time::Duration;

#[derive(Clone, Copy, PartialEq)]
enum Mood { Idle, Thinking, Happy, Sad }

struct PetApp {
    input: String,
    answer: String,
    attachments: Vec<PathBuf>,
    busy: bool,
    walking: bool,
    mood: Mood,
    last_position: Option<egui::Pos2>,
    tx: Sender<String>,
    rx: Receiver<String>,
}
impl PetApp {
    fn new() -> Self {
        let (tx, rx) = mpsc::channel();
        Self {
            input: String::new(),
            answer: "Привет! Я питомец Helium Code. Напиши мне задачу.".into(),
            attachments: Vec::new(),
            busy: false,
            walking: true,
            mood: Mood::Idle,
            last_position: None,
            tx,
            rx,
        }
    }

    fn engine() -> String {
        if let Ok(path) = env::var("DEFCODE_ENGINE") {
            if !path.trim().is_empty() { return path; }
        }
        if let Ok(exe) = env::current_exe() {
            let local = exe.with_file_name(if cfg!(windows) {"defcode.exe"} else {"defcode"});
            if local.is_file() {return local.to_string_lossy().into_owned();}
        }
        if cfg!(windows) {
            env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(|| PathBuf::from("."))
                .join("DefCode").join("venv").join("Scripts").join("defcode.exe")
                .to_string_lossy().to_string()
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
        self.mood = Mood::Thinking;
        self.busy = true;

        std::thread::spawn(move || {
            let mut command = Command::new(engine);
            command.arg("ask").arg(prompt);
            for file in files { command.arg("--attach").arg(file); }
            let response = match command.output() {
                Ok(output) => {
                    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_owned();
                    let stderr = String::from_utf8_lossy(&output.stderr).trim().to_owned();
                    let stats = stderr.lines().find(|line| line.starts_with("Request stats:")).unwrap_or("").trim();
                    let notices = stderr.lines()
                        .filter(|line| !line.starts_with("Helium Code Lite is thinking") && !line.starts_with("❄ Охлаждаю") && !line.starts_with("Request stats:"))
                        .collect::<Vec<_>>().join("\n");
                    if output.status.success() {
                        let mut answer = stdout;
                        if !notices.is_empty() { answer.push_str("\n\n"); answer.push_str(&notices); }
                        if !stats.is_empty() { answer.push_str("\n\n⏱ "); answer.push_str(stats); }
                        answer
                    } else if !notices.is_empty() {
                        format!("Helium Code error: {notices}")
                    } else if !stdout.is_empty() {
                        stdout
                    } else {
                        "Запрос не выполнен: движок не вернул сообщение об ошибке.".into()
                    }
                }
                Err(error) => format!("Не удалось запустить Helium Code Lite: {error}. Сначала установи Python engine."),
            };
            let _ = tx.send(response);
        });
    }

    fn move_across_desktop(&mut self, ctx: &egui::Context, time: f32) {
        let (monitor_size, pointer_down) = ctx.input(|input| {
            (input.viewport().monitor_size, input.pointer.any_down())
        });
        if !self.walking || pointer_down { return; }

        if let Some(size) = monitor_size {
            let width = 340.0;
            let height = 330.0;
            let margin = 14.0;
            let max_x = (size.x - width - margin * 2.0).max(0.0);
            let max_y = (size.y - height - margin * 2.0).max(0.0);
            let x = margin + ((time * 0.19).sin() * 0.5 + 0.5) * max_x;
            let y = margin + ((time * 0.13).cos() * 0.5 + 0.5) * max_y;
            let next = egui::pos2(x, y);
            if self.last_position.map_or(true, |last| last.distance(next) > 5.0) {
                ctx.send_viewport_cmd(egui::ViewportCommand::OuterPosition(next));
                self.last_position = Some(next);
            }
        }
    }
}

impl eframe::App for PetApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if let Ok(answer) = self.rx.try_recv() {
            self.mood = if answer.starts_with("Helium Code error:") || answer.starts_with("API error:") {
                Mood::Sad
            } else {
                Mood::Happy
            };
            self.answer = answer;
            self.busy = false;
        }

        let time = ctx.input(|input| input.time) as f32;
        self.move_across_desktop(ctx, time);
        ctx.set_visuals(egui::Visuals::dark());
        ctx.request_repaint_after(Duration::from_millis(35));

        let panel = egui::Frame::NONE
            .fill(egui::Color32::from_rgba_unmultiplied(17, 19, 32, 232))
            .stroke(egui::Stroke::new(1.0, egui::Color32::from_rgba_unmultiplied(145, 128, 255, 125)))
            .corner_radius(egui::CornerRadius::same(20))
            .inner_margin(egui::Margin::same(12));

        egui::CentralPanel::default().frame(panel).show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new("✦ Helium Code Pet").strong().size(16.0)
                    .color(egui::Color32::from_rgb(180, 164, 255)));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.small_button("×").on_hover_text("Close pet").clicked() {
                        ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                    }
                    if ui.small_button(if self.walking { "Ⅱ" } else { "▶" })
                        .on_hover_text(if self.walking { "Pause walking" } else { "Resume walking" }).clicked() {
                        self.walking = !self.walking;
                    }
                });
            });

            let (rect, response) = ui.allocate_exact_size(
                egui::vec2(ui.available_width(), 88.0),
                egui::Sense::click()
            );
            if response.clicked() { self.mood = Mood::Happy; }
            let painter = ui.painter_at(rect);
            let body = egui::pos2(
                rect.center().x + (time * 3.2).sin() * 5.0,
                rect.center().y + (time * 5.0).sin() * 3.0
            );
            let purple = egui::Color32::from_rgb(139, 116, 255);
            painter.circle_filled(egui::pos2(body.x, body.y + 24.0), 26.0,
                egui::Color32::from_rgba_unmultiplied(0, 0, 0, 75));
            painter.add(egui::Shape::convex_polygon(
                vec![
                    egui::pos2(body.x - 22.0, body.y - 15.0),
                    egui::pos2(body.x - 16.0, body.y - 39.0),
                    egui::pos2(body.x - 3.0, body.y - 23.0),
                ], purple, egui::Stroke::NONE
            ));
            painter.add(egui::Shape::convex_polygon(
                vec![
                    egui::pos2(body.x + 22.0, body.y - 15.0),
                    egui::pos2(body.x + 16.0, body.y - 39.0),
                    egui::pos2(body.x + 3.0, body.y - 23.0),
                ], purple, egui::Stroke::NONE
            ));
            painter.circle_filled(body, 30.0, purple);
            painter.circle_filled(egui::pos2(body.x - 10.0, body.y - 5.0), 5.2, egui::Color32::WHITE);
            painter.circle_filled(egui::pos2(body.x + 10.0, body.y - 5.0), 5.2, egui::Color32::WHITE);
            painter.circle_filled(egui::pos2(body.x - 9.0, body.y - 5.0), 2.3, egui::Color32::from_rgb(32, 30, 50));
            painter.circle_filled(egui::pos2(body.x + 11.0, body.y - 5.0), 2.3, egui::Color32::from_rgb(32, 30, 50));

            match self.mood {
                Mood::Thinking => {
                    painter.circle_filled(egui::pos2(body.x, body.y + 12.0), 2.5, egui::Color32::WHITE);
                }
                Mood::Happy => {
                    let points = (-4..=4).map(|i| {
                        let x = i as f32 * 2.0;
                        egui::pos2(body.x + x, body.y + 8.0 + (x * x) * 0.055)
                    }).collect::<Vec<_>>();
                    painter.add(egui::Shape::line(points, egui::Stroke::new(2.0, egui::Color32::WHITE)));
                }
                Mood::Sad => {
                    painter.line_segment(
                        [egui::pos2(body.x - 7.0, body.y + 15.0), egui::pos2(body.x + 7.0, body.y + 15.0)],
                        egui::Stroke::new(2.0, egui::Color32::WHITE)
                    );
                    painter.circle_filled(egui::pos2(body.x + 25.0, body.y - 5.0), 3.0,
                        egui::Color32::from_rgb(100, 190, 255));
                }
                Mood::Idle => {
                    painter.line_segment(
                        [egui::pos2(body.x - 6.0, body.y + 11.0), egui::pos2(body.x + 6.0, body.y + 11.0)],
                        egui::Stroke::new(2.0, egui::Color32::WHITE)
                    );
                }
            }

            let step = (time * 13.0).sin() * 7.0;
            painter.line_segment(
                [egui::pos2(body.x - 12.0, body.y + 25.0), egui::pos2(body.x - 15.0 + step, body.y + 36.0)],
                egui::Stroke::new(4.0, egui::Color32::from_rgb(190, 178, 255))
            );
            painter.line_segment(
                [egui::pos2(body.x + 12.0, body.y + 25.0), egui::pos2(body.x + 15.0 - step, body.y + 36.0)],
                egui::Stroke::new(4.0, egui::Color32::from_rgb(190, 178, 255))
            );

            ui.add_space(2.0);
            egui::ScrollArea::vertical().max_height(66.0).show(ui, |ui| {
                ui.label(egui::RichText::new(&self.answer).size(12.0));
            });
            ui.add(egui::TextEdit::singleline(&mut self.input)
                .hint_text(if self.busy { "Helium Code is working…" } else { "Напиши питомцу задачу…" })
                .desired_width(f32::INFINITY));
            ui.horizontal(|ui| {
                if ui.button("＋ Файлы").clicked() {
                    if let Some(files) = rfd::FileDialog::new().pick_files() {
                        self.attachments.extend(files);
                    }
                }
                if !self.attachments.is_empty() {
                    ui.label(format!("{} файлов", self.attachments.len()));
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.add_enabled(!self.busy && !self.input.trim().is_empty(),
                        egui::Button::new("Отправить ↗")).clicked() {
                        self.send();
                    }
                });
            });
            ui.label(egui::RichText::new(
                if self.walking { "Питомец гуляет поверх рабочего стола · нажми Ⅱ для паузы" }
                else { "Питомец на паузе · нажми ▶, чтобы продолжить" }
            ).weak().small());
        });
    }
}

fn main() -> eframe::Result {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([340.0, 330.0])
            .with_min_inner_size([300.0, 300.0])
            .with_position([24.0, 70.0])
            .with_title("Helium Code Pet").with_icon(eframe::icon_data::from_png_bytes(include_bytes!("../../assets/defcode-icon-256.png")).expect("Helium icon"))
            .with_decorations(false)
            .with_transparent(true)
            .with_window_level(egui::WindowLevel::AlwaysOnTop),
        ..Default::default()
    };
    eframe::run_native("Helium Code Pet", options, Box::new(|_| Ok(Box::new(PetApp::new()))))
}
