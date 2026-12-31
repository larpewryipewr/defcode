use eframe::egui::*;
use serde_json::{json, Value as V};
use std::{
    io::{BufRead, BufReader, Write},
    process::{Child, Command, Stdio},
    sync::mpsc::{channel, Receiver},
    time::{Duration, Instant},
};
const ICE: Color32 = Color32::from_rgb(115, 224, 198);
const BG: Color32 = Color32::from_rgb(16, 17, 20);
const PANEL: Color32 = Color32::from_rgb(24, 25, 30);
fn strval(v: &V) -> String {
    v.as_str().unwrap_or_default().into()
}
struct App {
    child: Child,
    rx: Receiver<V>,
    state: V,
    id: String,
    draft: String,
    rows: Vec<(String, String)>,
    ask: Vec<V>,
    busy: bool,
    plan: bool,
    light: bool,
    files: bool,
    ready: bool,
    tick: Instant,
    error: String,
}
impl App {
    fn new(ctx: Context) -> Self {
        let mut exe = std::env::current_exe().unwrap();
        exe.set_file_name(if cfg!(windows) {
            "helium.exe"
        } else {
            "helium"
        });
        let project = std::env::args_os().nth(1).unwrap_or_else(|| ".".into());
        let mut child = Command::new(exe)
            .arg("gui")
            .arg(project)
            .arg("--bridge")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .expect("Place helium beside helium-native");
        let out = child.stdout.take().unwrap();
        let (tx, rx) = channel();
        std::thread::spawn(move || {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                if let Ok(v) = serde_json::from_str(&line) {
                    if tx.send(v).is_err() {
                        return;
                    }
                    ctx.request_repaint();
                }
            }
            let _ = tx.send(json!({"type":"error","message":"Сервис Helium остановлен"}));
            ctx.request_repaint();
        });
        let mut a = Self {
            child,
            rx,
            state: V::Null,
            id: String::new(),
            draft: String::new(),
            rows: vec![],
            ask: vec![],
            busy: false,
            plan: false,
            light: false,
            files: true,
            ready: false,
            tick: Instant::now(),
            error: String::new(),
        };
        a.call("state", json!({}));
        a
    }
    fn call(&mut self, method: &str, params: V) {
        if let Some(w) = self.child.stdin.as_mut() {
            if writeln!(w, "{}", json!({"method":method,"params":params})).is_err() {
                self.error = "Нет связи с Helium".into();
                self.busy = false;
            }
        }
    }
    fn event(&mut self, v: V) {
        let id = strval(&v["id"]);
        let r = &v["result"];
        match strval(&v["type"]).as_str() {
            "result" => match strval(&v["method"]).as_str() {
                "state" => {
                    self.error = strval(&r["engineError"]);
                    self.ready = self.error.is_empty();
                    self.state = r.clone()
                }
                "usage" => self.state["usage"] = r.clone(),
                "history" => {
                    self.busy = false;
                    for m in r.as_array().into_iter().flatten() {
                        self.rows.push((strval(&m["kind"]), strval(&m["text"])))
                    }
                }
                _ => {}
            },
            "error" => {
                self.error = strval(&v["message"]);
                self.busy = false
            }
            "session" => self.id = id,
            "title" => self.call("state", json!({})),
            _ if id != self.id => {}
            "delta" => {
                let key = strval(&v["key"]);
                if self.rows.last().map(|x| &x.0) != Some(&key) {
                    self.rows.push((key, String::new()))
                }
                self.rows
                    .last_mut()
                    .unwrap()
                    .1
                    .push_str(&strval(&v["text"]))
            }
            "tool" => self.rows.push((
                "tool".into(),
                format!(
                    "{}  {}\n{}",
                    strval(&v["name"]),
                    strval(&v["detail"]),
                    strval(&v["patch"])
                ),
            )),
            "ask" => self.ask.push(v),
            "done" => {
                self.busy = false;
                self.ask.clear();
                self.error = strval(&v["error"]);
                if !strval(&v["diff"]).is_empty() {
                    self.rows.push(("diff".into(), strval(&v["diff"])))
                }
                self.call("state", json!({}));
            }
            _ => {}
        }
    }
    fn send(&mut self) {
        let text = std::mem::take(&mut self.draft);
        self.rows.push(("user".into(), text.clone()));
        self.busy = true;
        self.error.clear();
        self.call(
            "send",
            json!({"id":self.id,"text":text,"files":[],"agent":if self.plan{"plan"}else{"build"}}),
        );
    }
}
impl Drop for App {
    fn drop(&mut self) {
        self.call("quit", json!({}));
        self.child.stdin.take();
        for _ in 0..30 {
            if let Ok(Some(_)) = self.child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &Context, _: &mut eframe::Frame) {
        while let Ok(v) = self.rx.try_recv() {
            self.event(v)
        }
        ctx.request_repaint_after(Duration::from_secs(2));
        if self.ready && self.tick.elapsed() > Duration::from_secs(15) {
            self.call("usage", json!({}));
            self.tick = Instant::now()
        }
        let mut theme = if self.light {
            Visuals::light()
        } else {
            Visuals::dark()
        };
        if !self.light {
            theme.panel_fill = PANEL;
            theme.window_fill = BG;
            theme.override_text_color = Some(Color32::from_rgb(230, 232, 238))
        }
        ctx.set_visuals(theme);
        let acc = if self.light {
            Color32::from_rgb(0, 110, 95)
        } else {
            ICE
        };
        let usage = &self.state["usage"];
        let rest = usage["remaining"].as_u64().unwrap_or(1000000);
        let locked = self.state["settings"]["provider"] == "helium" && rest == 0;
        let chats = self.state["chats"].as_array().cloned().unwrap_or_default();
        SidePanel::left("sessions")
            .exact_width(222.)
            .show(ctx, |ui| {
                ui.spacing_mut().item_spacing = vec2(8., 10.);
                ui.add_space(12.);
                ui.heading(RichText::new("  Helium Code  1.2").color(acc));
                ui.add_space(8.);
                if ui
                    .add_enabled(
                        !self.busy,
                        Button::new("+  Новый чат").min_size(vec2(197., 36.)),
                    )
                    .clicked()
                {
                    self.rows.clear();
                    self.id.clear();
                    self.draft.clear();
                    self.error.clear()
                }
                ui.small("СЕССИИ");
                ScrollArea::vertical()
                    .max_height((ui.available_height() - 175.).max(60.))
                    .show(ui, |ui| {
                        for c in chats {
                            let id = strval(&c["id"]);
                            if ui
                                .add_enabled(
                                    !self.busy,
                                    Button::new(strval(&c["title"]))
                                        .selected(self.id == id)
                                        .truncate(),
                                )
                                .clicked()
                            {
                                self.id = id;
                                self.rows.clear();
                                self.busy = true;
                                self.call("history", json!({"id":self.id}));
                            }
                        }
                    });
                ui.with_layout(Layout::bottom_up(Align::Min), |ui| {
                    if ui.button("Ключи и плагины  ↗").clicked() {
                        self.call("browser", json!({}))
                    }
                    if ui.button("Обновить настройки").clicked() {
                        self.call("state", json!({}))
                    }
                    ui.separator();
                    ui.add(
                        ProgressBar::new(rest as f32 / 1e6)
                            .fill(acc)
                            .desired_height(5.),
                    );
                    ui.small(format!("Helium · осталось {rest} / 1M"));
                });
            });
        TopBottomPanel::top("bar")
            .exact_height(50.)
            .show(ctx, |ui| {
                ui.horizontal_centered(|ui| {
                    let path = strval(&self.state["project"]);
                    ui.strong(path.rsplit(['/', '\\']).next().unwrap_or(""));
                    ui.small(strval(&self.state["branch"]));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.toggle_value(&mut self.files, "Файлы");
                        if ui.button("Тема").clicked() {
                            self.light = !self.light
                        }
                        ui.small("OpenCode 2.7.0");
                    });
                });
            });
        if self.files && ctx.screen_rect().width() > 940. {
            SidePanel::right("tree")
                .default_width(210.)
                .show(ctx, |ui| {
                    ui.add_space(12.);
                    ui.strong("Файлы проекта");
                    ui.separator();
                    ScrollArea::vertical().show(ui, |ui| {
                        for f in self.state["files"].as_array().into_iter().flatten() {
                            let name = strval(f);
                            if ui
                                .add(
                                    Button::new(RichText::new(&name).monospace())
                                        .frame(false)
                                        .truncate(),
                                )
                                .on_hover_text(&name)
                                .clicked()
                            {
                                self.draft += &format!("@{name} ");
                            }
                        }
                    });
                });
        }
        CentralPanel::default().frame(Frame::new().fill(if self.light{Color32::WHITE}else{BG}).inner_margin(22)).show(ctx,|ui|{
 ui.with_layout(Layout::bottom_up(Align::Min),|ui|{
 let enter=ui.input_mut(|i|i.consume_key(Modifiers::NONE,Key::Enter));
 let mut submit=false;
 Frame::new().fill(if self.light{Color32::from_gray(240)}else{Color32::from_rgb(32,34,41)}).inner_margin(14).corner_radius(12).show(ui,|ui|{
 ui.horizontal(|ui|{
 ui.selectable_value(&mut self.plan,true,"План");ui.selectable_value(&mut self.plan,false,"Сборка");ui.small(strval(&self.state["settings"]["model"]));
 ui.with_layout(Layout::right_to_left(Align::Center),|ui|{
 if self.busy{if ui.button("Стоп").clicked()&&!self.id.is_empty(){self.call("stop",json!({"id":self.id}))}}
 else{submit=ui.add_enabled(self.ready&&!locked,Button::new(RichText::new("Отправить").color(Color32::BLACK)).fill(ICE)).clicked()}
 });});
 let w=ui.available_width();let input=ui.add(TextEdit::multiline(&mut self.draft).desired_rows(3).desired_width(w).frame(false).hint_text("Опишите задачу…    @файл"));
 submit|=enter&&input.has_focus();
 });
 if submit&&self.ready&&!self.busy&&!locked&&!self.draft.trim().is_empty(){self.send()}
 if locked{ui.colored_label(Color32::LIGHT_RED,"Лимит Helium исчерпан");}
 if !self.error.is_empty(){ui.colored_label(Color32::LIGHT_RED,&self.error);}
 if self.busy{ui.spinner();}
 if let Some(a)=self.ask.first().cloned(){ui.horizontal_wrapped(|ui|{
 ui.label(format!("{} {}",strval(&a["action"]),a["resources"]));
 for (name,decision) in [("Отклонить","reject"),("Разрешить один раз","once")]{if ui.button(name).clicked(){self.call("permission",json!({"id":self.id,"requestID":a["requestID"],"decision":decision}));self.ask.remove(0);}}
 });}
 ui.add_space(14.);
 ui.allocate_ui_with_layout(ui.available_size(),Layout::top_down(Align::Min),|ui|{
 if self.rows.is_empty(){
 ui.vertical_centered(|ui|{ui.add_space((ui.available_height()/2.-72.).max(0.));
 let (rect,_)=ui.allocate_exact_size(vec2(64.,64.),Sense::hover());
 for k in 0..6{let v=Vec2::angled(k as f32*std::f32::consts::PI/3.);let o=rect.center();let stroke=Stroke::new(4.,acc);ui.painter().line_segment([o,o+v*30.],stroke);for side in [-1.,1.]{ui.painter().line_segment([o+v*17.,o+v*25.+v.rot90()*side*9.],stroke);}}
 ui.label(RichText::new("Helium Code").strong().size(38.));ui.monospace(if self.ready{"1.2  /  OpenCode 2.7.0"}else{"Подключение…"});});
 }else{ScrollArea::vertical().stick_to_bottom(true).show(ui,|ui|for (kind,text) in &self.rows{
 ui.add_space(10.);ui.colored_label(acc,match kind.as_str(){"user"=>"Вы","tool"=>"Инструмент","diff"=>"Изменения",_=>"Helium Code"});
 ui.add(Label::new(RichText::new(text).size(16.)).wrap().selectable(true));});}
 });
 });
 });
    }
}
fn main() -> eframe::Result {
    let opts = eframe::NativeOptions {
        viewport: ViewportBuilder::default()
            .with_inner_size([1220., 780.])
            .with_min_inner_size([760., 500.]),
        ..Default::default()
    };
    eframe::run_native(
        "Helium Code 1.2",
        opts,
        Box::new(|cc| Ok(Box::new(App::new(cc.egui_ctx.clone())))),
    )
}
