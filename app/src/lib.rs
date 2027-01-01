//! Siriusnaut 앱(Windows · 안드로이드 · 아이폰). 화면과 계산 도구는 앱 안에 들어 있고, 인터넷에서는 값만 받는다.
//! 화면이 여는 주소는 모두 이 파일의 answer()가 대답한다. 화면은 앱의 기능을 직접 부르지 못한다(허락한 명령이 없다).
//!   /…        화면과 파이썬 파일: 새로 받아 둔 것이 있으면 그것, 없으면 앱에 든 것
//!   /_raw/…   저장소의 자료: 인터넷에서 받고, 못 받으면 마지막으로 받아 둔 것(x-kept를 달아 화면이 옛 값이라고 밝히게 한다)
//!   /_cdn/…   계산 도구(Pyodide와 pandas): 앱에 든 것
//!   /_send    「이 질문 보내기」를 누른 때만
//! 사이트가 바뀌면 바뀐 화면 파일만 뒤에서 받아 두었다가 갈아 끼운다. 그래서 화면을 고칠 때마다 앱을 다시 깔 필요가 없다.
use serde::{Deserialize, Serialize};
use sha1::{Digest, Sha1};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{mpsc, Arc, RwLock};
use std::time::Duration;
use std::{fs, io, thread};
use tauri::http::{Method, Request, Response};
use tauri::webview::{PermissionKind, PermissionResponse};
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_opener::OpenerExt;

include!(concat!(env!("OUT_DIR"), "/files.rs"));

const LEVEL: u32 = 1; // 이 앱이 할 줄 아는 것의 판. 이보다 높은 것이 필요한 화면(app/make.mjs의 NEED)은 받지 않는다
const RAW: &str = "https://raw.githubusercontent.com/";
const CDN: &str = "https://cdn.jsdelivr.net/";
const REPO: &str = "WooJun-Noh/power-demand-anomaly-detection/";
const SITE: &str = "https://www.siriusnaut.com"; // 질문 받는 곳(asked/worker.js)이 아는 사이트 주소
const KEPT_WAIT: Duration = Duration::from_secs(8); // 받아 둔 옛 값이 있을 때 새 값을 기다리는 시간. sw.js의 DATA_WAIT와 같다
const WAIT: Duration = Duration::from_secs(25); // 안드로이드의 웹뷰는 30초까지만 기다린다
const LOOK: Duration = Duration::from_secs(30 * 60); // 새 화면이 나왔는지 보는 간격

#[derive(Serialize, Deserialize, Clone, Default)]
struct Screens {
    need: u32,
    commit: String,
    at: u64,
    files: BTreeMap<String, String>,
}

pub struct Store {
    dir: PathBuf,
    now: RwLock<Screens>,
    built: Screens,
    web: ureq::Agent,
    raw: String,
}

#[cfg(mobile)]
const BARS: &str = r#"addEventListener("DOMContentLoaded", () => {
  const tell = () => { const m = document.querySelector("meta[name=theme-color]"); if (m) window.Bars ? Bars.color(m.content) : fetch("/_bar?" + encodeURIComponent(m.content)); };
  tell();
  new MutationObserver(tell).observe(document.head, { childList: true, subtree: true, attributes: true, attributeFilter: ["content"] });
});"#;

/// 첫 장면은 준비가 되어 첫 그림을 놓으면 html.intro를 뗀다(site/intro.js). 그때까지 표지를 덮어 두어 빈 화면이 비치지 않게 한다
#[cfg(target_os = "ios")]
const OPEN: &str = r#"addEventListener("DOMContentLoaded", () => {
  const root = document.documentElement, look = new MutationObserver(() => go());
  const go = () => { if (root.classList.contains("intro")) return; look.disconnect(); requestAnimationFrame(() => setTimeout(() => fetch("/_open"))); };
  look.observe(root, { attributes: true, attributeFilter: ["class"] });
  go();
});"#;

/// 화면이 현재 위치를 찾을 때 웹뷰의 것 대신 앱의 것(iphone::here)을 쓰게 한다. site/where.js는 어디서나 같은 코드를 쓴다
#[cfg(target_os = "ios")]
const HERE: &str = r#"(() => {
  const find = (ok, no) => fetch("/_here").then(async r => r.ok ? ok({ coords: await r.json(), timestamp: Date.now() }) : no({ code: r.status === 403 ? 1 : 2 }), () => no({ code: 2 }));
  const p = navigator.permissions, ask = d => d.name === "geolocation" ? fetch("/_here?may").then(async r => ({ state: await r.text() })) : p.query(d);
  Object.defineProperty(navigator, "geolocation", { value: { getCurrentPosition: find } });
  Object.defineProperty(navigator, "permissions", { value: { query: ask } });
})();"#;

#[cfg(feature = "try")]
static OFF: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false); // 연결이 끊긴 때를 흉내 낸다

type Answer = Response<Vec<u8>>;

fn bundled(path: &str) -> Option<&'static [u8]> {
    FILES.iter().find(|(p, _)| *p == path).map(|(_, b)| *b)
}

fn sha(parts: &[&[u8]]) -> String {
    let mut h = Sha1::new();
    parts.iter().for_each(|p| h.update(p));
    h.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

/// 쓰다가 꺼져도 반쯤 쓴 파일이 남지 않게, 다 쓴 뒤에 이름을 바꾼다
fn write(path: &Path, data: &[u8]) -> io::Result<()> {
    static N: AtomicU64 = AtomicU64::new(0);
    fs::create_dir_all(path.parent().unwrap())?;
    let part = path.with_extension(format!("{}.part", N.fetch_add(1, Ordering::Relaxed)));
    fs::write(&part, data)?;
    fs::rename(&part, path).inspect_err(|_| {
        let _ = fs::remove_file(&part);
    })
}

fn kind(path: &str) -> &'static str {
    match path.rsplit('.').next().unwrap_or("") {
        "html" => "text/html; charset=utf-8",
        "js" => "text/javascript; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "json" => "application/json; charset=utf-8",
        "svg" => "image/svg+xml",
        "woff2" => "font/woff2",
        "wasm" => "application/wasm",
        "zip" | "whl" => "application/octet-stream",
        _ => "text/plain; charset=utf-8",
    }
}

/// HTTP가 쓰는 날짜 글자(「Wed, 30 Dec 2026 12:28:02 GMT」)
fn http_date(at: u64) -> String {
    let (days, s) = ((at / 86400) as i64, at % 86400);
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z.rem_euclid(146097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let (d, m) = (doy - (153 * mp + 2) / 5 + 1, if mp < 10 { mp + 3 } else { mp - 9 });
    let y = yoe + era * 400 + i64::from(m <= 2);
    let week = ["Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"][days.rem_euclid(7) as usize];
    let month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m as usize - 1];
    format!("{week}, {d:02} {month} {y} {:02}:{:02}:{:02} GMT", s / 3600, s / 60 % 60, s % 60)
}

fn say(status: u16, path: &str, body: Vec<u8>) -> Answer {
    Response::builder().status(status).header("content-type", kind(path)).header("cache-control", "no-store").body(body).unwrap()
}

fn decode(s: &str) -> String {
    let b = s.as_bytes();
    let (mut out, mut i) = (Vec::new(), 0);
    while i < b.len() {
        match (b[i], b.get(i + 1..i + 3).and_then(|h| std::str::from_utf8(h).ok()).and_then(|h| u8::from_str_radix(h, 16).ok())) {
            (b'%', Some(x)) => {
                out.push(x);
                i += 3;
            }
            (x, _) => {
                out.push(x);
                i += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

impl Store {
    pub fn new(dir: PathBuf, raw: &str) -> Self {
        #[allow(deprecated)]
        let _ = rustls::crypto::ring::default_provider().install_default();
        #[cfg(not(target_os = "android"))]
        let tls = ureq::tls::TlsConfig::builder().root_certs(ureq::tls::RootCerts::PlatformVerifier).build();
        #[cfg(target_os = "android")]
        let tls = ureq::tls::TlsConfig::builder().build();
        let web = ureq::Agent::config_builder().tls_config(tls).user_agent("Siriusnaut").http_status_as_error(false).timeout_connect(Some(Duration::from_secs(10))).timeout_global(Some(Duration::from_secs(120))).build().into();
        let built: Screens = serde_json::from_slice(bundled("screens.json").expect("screens.json")).expect("screens.json");
        // 받아 둔 화면이 앱에 든 것보다 새것이고 파일이 다 있을 때만 쓴다. 앱을 새로 깔면 앱에 든 것이 더 새것일 수 있다
        let got = fs::read(dir.join("screens.json")).ok().and_then(|b| serde_json::from_slice::<Screens>(&b).ok());
        let good = got.filter(|s| s.at > built.at && s.need <= LEVEL && s.files.iter().all(|(p, h)| built.files.get(p) == Some(h) || dir.join("screens").join(h).is_file()));
        Store { dir, now: RwLock::new(good.unwrap_or_else(|| built.clone())), built, web, raw: raw.into() }
    }

    fn get(&self, url: &str) -> Result<(u16, Vec<u8>), String> {
        #[cfg(feature = "try")]
        if OFF.load(Ordering::Relaxed) {
            return Err("끊긴 것으로 침".into());
        }
        let mut r = self.web.get(url).header("cache-control", "no-cache").call().map_err(|e| e.to_string())?;
        let body = r.body_mut().with_config().limit(64 << 20).read_to_vec().map_err(|e| e.to_string())?;
        Ok((r.status().as_u16(), body))
    }

    fn screen(&self, path: &str) -> Option<(Vec<u8>, u64)> {
        let now = self.now.read().unwrap();
        let h = now.files.get(path)?;
        if self.built.files.get(path) == Some(h) {
            return bundled(path).map(|b| (b.to_vec(), now.at));
        }
        let b = fs::read(self.dir.join("screens").join(h)).ok()?;
        Some((b, now.at))
    }

    /// 화면은 사이트와 똑같은 파일이다. 밖을 가리키는 두 주소만 앱 안의 것으로 바꿔 준다
    fn page(self: &Arc<Self>, path: &str) -> Answer {
        let path = if path.is_empty() || path.ends_with('/') { format!("{path}index.html") } else { path.to_string() };
        if let Some((b, at)) = self.screen(&path) {
            let b = if path.ends_with(".html") || path.ends_with(".js") { String::from_utf8_lossy(&b).replace(RAW, "/_raw/").replace(CDN, "/_cdn/").into_bytes() } else { b };
            let mut r = say(200, &path, b);
            r.headers_mut().insert("last-modified", http_date(at).parse().unwrap());
            return r;
        }
        // 목록에 없는 파일을 새 화면이 찾으면 저장소에서 받아 준다
        self.value(&format!("{REPO}main/{path}"))
    }

    /// 자료. 새것을 먼저 받고, 못 받거나 늦으면 마지막으로 받아 둔 것을 준다
    fn value(self: &Arc<Self>, path: &str) -> Answer {
        if !path.starts_with(REPO) || path.contains("..") {
            return say(404, path, vec![]);
        }
        let rest = &path[REPO.len()..];
        let keep = rest.starts_with("data/dashboard/") || rest.starts_with("data/ask/") || rest.starts_with("main/") || rest == "now/ready.json"; // 「지금」 값은 금세 옛것이 되어 받아 두지 않는다
        let at = self.dir.join("values").join(sha(&[path.as_bytes()]));
        let kept = fs::read(&at).ok().filter(|_| keep);
        let (tx, rx) = mpsc::channel();
        let (me, url) = (self.clone(), format!("{}{path}", self.raw));
        thread::spawn(move || {
            let r = me.get(&url);
            if let (true, Ok((200, b))) = (keep, &r) {
                let _ = write(&at, b); // 늦게 온 것도 담아 두었다가 다음에 쓴다
            }
            let _ = tx.send(r);
        });
        match (rx.recv_timeout(if kept.is_some() { KEPT_WAIT } else { WAIT }), kept) {
            (Ok(Ok((200, b))), _) => say(200, path, b),
            (_, Some(b)) => {
                let mut r = say(200, path, b);
                r.headers_mut().insert("x-kept", "1".parse().unwrap());
                r
            }
            (Ok(Ok((status, _))), _) => say(status, path, vec![]),
            _ => say(504, path, vec![]),
        }
    }

    fn tool(&self, path: &str) -> Answer {
        if let Some(b) = bundled(&format!("_cdn/{path}")) {
            return say(200, path, b.to_vec());
        }
        // 새 화면이 앱에 든 것과 다른 판을 쓰면 인터넷에서 받는다
        match path.starts_with("pyodide/").then(|| self.get(&format!("{CDN}{path}"))) {
            Some(Ok((status, b))) => say(status, path, b),
            Some(Err(_)) => say(504, path, vec![]),
            None => say(404, path, vec![]),
        }
    }

    /// 「이 질문 보내기」. 받는 곳은 우리 사이트에서 온 것만 받으므로(asked/worker.js) 앱이 대신 보낸다. 질문 글 말고는 아무것도 보내지 않는다
    fn send(&self, query: &str) -> Answer {
        let q = query.strip_prefix("q=").map(decode).unwrap_or_default();
        let to = self.get(&format!("{}{REPO}data/ask/send.json", self.raw)).ok().and_then(|(_, b)| serde_json::from_slice::<BTreeMap<String, String>>(&b).ok()).and_then(|m| m.get("주소").cloned());
        let ok = match to {
            Some(to) if to.starts_with("https://") && !q.is_empty() && q.chars().count() <= 200 => self.web.post(&to).header("origin", SITE).header("content-type", "text/plain;charset=UTF-8").send(q.as_str()).is_ok_and(|r| r.status().is_success()),
            _ => false,
        };
        say(if ok { 200 } else { 502 }, "", vec![])
    }

    fn answer(self: &Arc<Self>, request: &Request<Vec<u8>>) -> Answer {
        let path = decode(request.uri().path().trim_start_matches('/'));
        let mut r = match path.split_once('/') {
            Some(("_raw", rest)) => self.value(rest),
            Some(("_cdn", rest)) => self.tool(rest),
            _ if path == "_send" => self.send(request.uri().query().unwrap_or("")),
            _ if path == "sw.js" => say(404, "", vec![]), // 브라우저에 담아 두는 일은 앱이 대신한다
            #[cfg(target_os = "ios")]
            _ if path == "_bar" => {
                iphone::color(&decode(request.uri().query().unwrap_or("")));
                say(200, "", vec![])
            }
            #[cfg(target_os = "ios")]
            _ if path == "_open" => {
                iphone::open();
                say(200, "", vec![])
            }
            #[cfg(target_os = "ios")]
            _ if path == "_here" && request.uri().query() == Some("may") => say(200, "", iphone::may().into()),
            #[cfg(target_os = "ios")]
            _ if path == "_here" => match iphone::here() {
                Ok((lat, lon, rough)) => say(200, "here.json", format!(r#"{{"latitude":{lat},"longitude":{lon},"accuracy":{rough}}}"#).into()),
                Err(status) => say(status, "", vec![]),
            },
            #[cfg(feature = "try")] // 밖에서 화면을 찍고 나면 이 파일을 둔다(app-iphone.yml)
            _ if path == "_shot" => say(if self.dir.join(format!("shot-{}", request.uri().query().unwrap_or(""))).is_file() { 200 } else { 404 }, "", vec![]),
            #[cfg(feature = "try")]
            _ if path == "_log" => {
                let q = decode(request.uri().query().unwrap_or(""));
                OFF.store(q.starts_with("끊기"), Ordering::Relaxed);
                println!("TRY {q}");
                let at = self.dir.join("try.log"); // 아이폰은 println이 밖에서 보이지 않는다
                let _ = fs::create_dir_all(&self.dir).and_then(|_| fs::OpenOptions::new().create(true).append(true).open(at)).and_then(|mut f| io::Write::write_all(&mut f, format!("TRY {q}\n").as_bytes()));
                say(200, "", vec![])
            }
            _ => self.page(&path),
        };
        if request.method() == Method::HEAD {
            r.body_mut().clear();
        }
        r
    }

    /// 사이트가 바뀌었으면 바뀐 파일만 받는다. 파일마다 git의 이름(sha1)과 맞는지 보고, 다 받은 뒤에 한꺼번에 갈아 끼운다
    fn renew(&self) -> Result<bool, String> {
        let (status, b) = self.get(&format!("{}{REPO}app/screens.json", self.raw))?;
        let new: Screens = if status == 200 { serde_json::from_slice(&b).map_err(|e| e.to_string())? } else { return Ok(false) };
        if new.need > LEVEL || new.at <= self.now.read().unwrap().at || !new.files.contains_key("index.html") {
            return Ok(false);
        }
        let dir = self.dir.join("screens");
        for (p, h) in &new.files {
            let at = dir.join(h);
            if self.built.files.get(p) == Some(h) || at.is_file() {
                continue;
            }
            let (status, b) = self.get(&format!("{}{REPO}{}/{p}", self.raw, new.commit))?;
            if status != 200 || sha(&[format!("blob {}\0", b.len()).as_bytes(), &b]) != *h {
                return Err(format!("{p}: 받은 파일이 목록과 다름({status})"));
            }
            write(&at, &b).map_err(|e| e.to_string())?;
        }
        write(&self.dir.join("screens.json"), &b).map_err(|e| e.to_string())?;
        let old = std::mem::replace(&mut *self.now.write().unwrap(), new);
        // 바로 앞의 것은 열려 있는 화면이 아직 쓸 수 있어 한 번 더 두고, 그보다 옛것은 지운다
        let now = self.now.read().unwrap();
        for f in fs::read_dir(&dir).into_iter().flatten().flatten() {
            let n = f.file_name().to_string_lossy().into_owned();
            if !now.files.values().chain(old.files.values()).any(|h| *h == n) {
                let _ = fs::remove_file(f.path());
            }
        }
        Ok(true)
    }
}

/// 아이폰: 화면이 시계 줄 아래에서 시작하게 하고, 남은 자리를 화면의 색으로 칠한다. 첫 화면이 준비될 때까지 켜지는 화면의 표지를 그대로 둔다
#[cfg(target_os = "ios")]
mod iphone {
    use objc2::{class, ffi, msg_send, runtime::{AnyObject, ClassBuilder, Imp, Sel}, sel, Encode, Encoding};
    use std::ptr::null_mut;
    use std::sync::atomic::{AtomicIsize, AtomicPtr, Ordering::Relaxed};
    use std::sync::{mpsc::{channel, Sender}, Mutex, Once, OnceLock};
    use std::time::Duration;

    pub static APP: OnceLock<tauri::AppHandle> = OnceLock::new();
    static BACK: AtomicPtr<AnyObject> = AtomicPtr::new(null_mut()); // 웹뷰를 담은 바탕. 앱이 켜져 있는 동안 없어지지 않는다
    static COVER: AtomicPtr<AnyObject> = AtomicPtr::new(null_mut()); // 첫 화면을 기다리는 동안 덮어 두는 표지
    static CLOCK: AtomicIsize = AtomicIsize::new(3); // 시계 줄의 글자색. 3은 검은색, 1은 흰색(UIStatusBarStyle)

    pub fn fit(view: *mut AnyObject) {
        unsafe {
            let back: *mut AnyObject = msg_send![view, superview];
            if back.is_null() {
                return;
            }
            let _: () = msg_send![view, setTranslatesAutoresizingMaskIntoConstraints: false];
            let _: () = msg_send![view, setAllowsBackForwardNavigationGestures: true]; // 아이폰에는 뒤로 가는 단추가 없어 화면 가장자리를 밀어 돌아간다
            let safe: *mut AnyObject = msg_send![back, safeAreaLayoutGuide];
            let pairs: [(*mut AnyObject, *mut AnyObject); 4] = [
                (msg_send![view, topAnchor], msg_send![safe, topAnchor]),
                (msg_send![view, leadingAnchor], msg_send![safe, leadingAnchor]),
                (msg_send![view, trailingAnchor], msg_send![safe, trailingAnchor]),
                (msg_send![view, bottomAnchor], msg_send![back, bottomAnchor]),
            ];
            for (a, b) in pairs {
                let c: *mut AnyObject = msg_send![a, constraintEqualToAnchor: b];
                let _: () = msg_send![c, setActive: true];
            }
            let white: *mut AnyObject = msg_send![class!(UIColor), whiteColor];
            let _: () = msg_send![back, setBackgroundColor: white];
            BACK.store(back, Relaxed);
            cover(back);
        }
    }

    /// 켜지는 화면(iphone/LaunchScreen.storyboard)을 그대로 한 장 더 덮는다. 그러지 않으면 표지와 첫 장면 사이에 빈 화면이 보인다
    unsafe fn cover(back: *mut AnyObject) {
        let name: *mut AnyObject = msg_send![class!(NSString), stringWithUTF8String: c"LaunchScreen".as_ptr()];
        let board: *mut AnyObject = msg_send![class!(UIStoryboard), storyboardWithName: name, bundle: null_mut::<AnyObject>()];
        let first: *mut AnyObject = msg_send![board, instantiateInitialViewController];
        let top: *mut AnyObject = msg_send![first, view];
        if top.is_null() {
            return;
        }
        let _: () = msg_send![back, addSubview: top];
        let _: () = msg_send![top, setTranslatesAutoresizingMaskIntoConstraints: false];
        let pairs: [(*mut AnyObject, *mut AnyObject); 2] = [(msg_send![top, topAnchor], msg_send![back, topAnchor]), (msg_send![top, bottomAnchor], msg_send![back, bottomAnchor])];
        let sides: [(*mut AnyObject, *mut AnyObject); 2] = [(msg_send![top, leadingAnchor], msg_send![back, leadingAnchor]), (msg_send![top, trailingAnchor], msg_send![back, trailingAnchor])];
        for (a, b) in pairs.into_iter().chain(sides) {
            let c: *mut AnyObject = msg_send![a, constraintEqualToAnchor: b];
            let _: () = msg_send![c, setActive: true];
        }
        COVER.store(top, Relaxed); // 바탕이 붙들고 있다가 떼어 낼 때 없어진다
    }

    extern "C-unwind" fn clock(_: *mut AnyObject, _: Sel) -> isize {
        CLOCK.load(Relaxed)
    }

    /// 덮어 둔 표지를 걷는다. 첫 장면이 그려지기 시작했거나 나오지 않기로 한 때 온다(OPEN)
    pub fn open() {
        let _ = APP.get().map(|a| a.run_on_main_thread(|| unsafe {
            let top = COVER.swap(null_mut(), Relaxed);
            if !top.is_null() {
                let _: () = msg_send![top, removeFromSuperview];
            }
        }));
    }

    /// 화면이 그려질 준비가 되었을 때와 색이 바뀔 때마다 온다(BARS)
    pub fn color(hex: &str) {
        let (Some(n), Some(app)) = (hex.trim().strip_prefix('#').filter(|h| h.len() == 6).and_then(|h| u32::from_str_radix(h, 16).ok()), APP.get()) else { return };
        let _ = app.run_on_main_thread(move || unsafe {
            let back = BACK.load(Relaxed);
            if back.is_null() {
                return;
            }
            let part = |at: u32| f64::from(n >> at & 255) / 255.0;
            let c: *mut AnyObject = msg_send![class!(UIColor), colorWithRed: part(16), green: part(8), blue: part(0), alpha: 1.0f64];
            let _: () = msg_send![back, setBackgroundColor: c];
            // 시계 줄의 글자가 바탕에 묻히지 않게 한다. 기기는 밝은데 화면만 어둡게 고른 때와 첫 장면의 검은 바탕에서 필요하다
            CLOCK.store(if 0.299 * part(16) + 0.587 * part(8) + 0.114 * part(0) > 0.5 { 3 } else { 1 }, Relaxed);
            let window: *mut AnyObject = msg_send![back, window];
            let root: *mut AnyObject = if window.is_null() { window } else { msg_send![window, rootViewController] };
            if !root.is_null() {
                static ADD: Once = Once::new();
                ADD.call_once(|| {
                    let f: extern "C-unwind" fn(*mut AnyObject, Sel) -> isize = clock;
                    ffi::class_addMethod((*root).class() as *const _ as *mut _, sel!(preferredStatusBarStyle), std::mem::transmute::<_, Imp>(f), c"q@:".as_ptr());
                });
                let _: () = msg_send![root, setNeedsStatusBarAppearanceUpdate];
            }
        });
    }

    /* 현재 위치. 웹뷰의 것을 그대로 쓰면 앱의 물음에 이어 「localhost」가 한 번 더 묻고, 그 물음에는 우리 이름이 없다. 그래서 앱이 직접 찾아 준다(HERE) */
    type Found = Result<(f64, f64, f64), u16>; // 위도, 경도, 오차(m). 못 찾으면 화면에 돌려줄 번호: 403은 허락하지 않음, 504는 찾지 못함
    static WAITS: Mutex<Vec<Sender<Found>>> = Mutex::new(Vec::new());
    static MANAGER: AtomicPtr<AnyObject> = AtomicPtr::new(null_mut()); // 한 번 만들면 그대로 둔다

    #[repr(C)]
    struct Spot {
        lat: f64,
        lon: f64,
    }
    unsafe impl Encode for Spot {
        const ENCODING: Encoding = Encoding::Struct("CLLocationCoordinate2D", &[f64::ENCODING, f64::ENCODING]);
    }

    fn tell(r: Found) {
        for w in WAITS.lock().unwrap().drain(..) {
            let _ = w.send(r);
        }
    }

    /// 허락받았는지: 0은 아직 묻지 않음, 1·2는 안 됨, 3·4는 됨(CLAuthorizationStatus)
    unsafe fn go(m: *mut AnyObject) {
        if WAITS.lock().unwrap().is_empty() {
            return;
        }
        let may: i32 = msg_send![m, authorizationStatus];
        match may {
            0 => msg_send![m, requestWhenInUseAuthorization],
            1 | 2 => tell(Err(403)),
            _ => msg_send![m, requestLocation],
        }
    }
    extern "C-unwind" fn changed(_: *mut AnyObject, _: Sel, m: *mut AnyObject) {
        let may: i32 = unsafe { msg_send![m, authorizationStatus] };
        if may != 0 {
            unsafe { go(m) } // 만든 직후에도 한 번 온다. 아직 묻지 않은 것이면 물음에 답할 때 다시 온다
        }
    }
    extern "C-unwind" fn got(_: *mut AnyObject, _: Sel, _: *mut AnyObject, all: *mut AnyObject) {
        unsafe {
            let at: *mut AnyObject = msg_send![all, lastObject];
            if !at.is_null() {
                let (p, rough): (Spot, f64) = (msg_send![at, coordinate], msg_send![at, horizontalAccuracy]);
                tell(Ok((p.lat, p.lon, rough)));
            }
        }
    }
    extern "C-unwind" fn lost(_: *mut AnyObject, _: Sel, _: *mut AnyObject, e: *mut AnyObject) {
        let code: isize = unsafe { msg_send![e, code] };
        tell(Err(if code == 1 { 403 } else { 504 }));
    }

    unsafe fn manager() -> *mut AnyObject {
        let m = MANAGER.load(Relaxed);
        if !m.is_null() {
            return m;
        }
        let mut c = ClassBuilder::new(c"SiriusnautHere", class!(NSObject)).expect("한 번만 만든다");
        c.add_method(sel!(locationManagerDidChangeAuthorization:), changed as extern "C-unwind" fn(_, _, _));
        c.add_method(sel!(locationManager:didUpdateLocations:), got as extern "C-unwind" fn(_, _, _, _));
        c.add_method(sel!(locationManager:didFailWithError:), lost as extern "C-unwind" fn(_, _, _, _));
        let ear: *mut AnyObject = msg_send![c.register(), new];
        let m: *mut AnyObject = msg_send![class!(CLLocationManager), new];
        let _: () = msg_send![m, setDesiredAccuracy: 100.0f64]; // 시군구만 알면 된다
        let _: () = msg_send![m, setDelegate: ear];
        MANAGER.store(m, Relaxed);
        m
    }

    /// 묻는 창에 답할 때까지 기다리므로 넉넉히 둔다
    pub fn here() -> Found {
        let (tx, rx) = channel();
        WAITS.lock().unwrap().push(tx);
        APP.get().and_then(|a| a.run_on_main_thread(|| unsafe { go(manager()) }).ok()).ok_or(504u16)?;
        rx.recv_timeout(Duration::from_secs(120)).unwrap_or(Err(504))
    }

    /// 이미 허락받았는지. 새로 묻지 않는다
    pub fn may() -> &'static str {
        let (tx, rx) = channel();
        let _ = APP.get().map(|a| a.run_on_main_thread(move || unsafe {
            let n: i32 = msg_send![manager(), authorizationStatus];
            let _ = tx.send(n);
        }));
        match rx.recv_timeout(Duration::from_secs(5)) {
            Ok(3 | 4) => "granted",
            Ok(1 | 2) => "denied",
            _ => "prompt",
        }
    }
}

/// 작업 표시줄과 Alt+Tab의 아이콘. Tauri는 제목 줄의 작은 것만 넣어 주어, 실행 파일에 든 큰 것을 직접 넣는다
#[cfg(windows)]
fn big_icon(window: windows_sys::Win32::Foundation::HWND) {
    use windows_sys::Win32::{System::LibraryLoader::GetModuleHandleW, UI::WindowsAndMessaging::*};
    // 32512: tauri-build가 실행 파일의 아이콘에 붙이는 번호
    unsafe {
        let icon = LoadImageW(GetModuleHandleW(std::ptr::null()), 32512 as _, IMAGE_ICON, GetSystemMetrics(SM_CXICON), GetSystemMetrics(SM_CYICON), 0);
        if !icon.is_null() {
            SendMessageW(window, WM_SETICON, ICON_BIG as usize, icon as isize);
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default();
    #[cfg(target_os = "ios")] // 기억 공간이 모자라면 아이폰이 화면만 끄기도 한다. 그대로 두면 빈 화면이 남아 다시 연다
    let builder = builder.on_web_content_process_terminate(|view| {
        let _ = view.reload();
    });
    builder
        .plugin(tauri_plugin_opener::init())
        .register_asynchronous_uri_scheme_protocol("siriusnaut", |ctx, request, responder| {
            let store = ctx.app_handle().state::<Arc<Store>>().inner().clone();
            thread::spawn(move || responder.respond(store.answer(&request)));
        })
        .setup(|app| {
            let store = Arc::new(Store::new(app.path().app_local_data_dir()?, RAW));
            app.manage(store.clone());
            thread::spawn(move || {
                thread::sleep(Duration::from_secs(3)); // 첫 화면이 값을 받는 동안은 비켜 준다
                loop {
                    if let Err(e) = store.renew() {
                        eprintln!("새 화면을 받지 못함: {e}");
                    }
                    thread::sleep(LOOK);
                }
            });
            // 화면은 이 표시를 보고 앱 안인 것을 안다(site/app.js의 App.own)
            let me = format!("Object.defineProperty(navigator, 'siriusnaut', {{ value: Object.freeze({{ os: '{}', version: '{}' }}) }});", std::env::consts::OS, env!("CARGO_PKG_VERSION"));
            #[cfg(mobile)] // 시계 줄과 단추 줄의 색을 화면에 맞춘다(안드로이드는 MainActivity.kt의 Bars, 아이폰은 iphone::color)
            let me = format!("{me}\n{BARS}");
            #[cfg(target_os = "ios")]
            let me = format!("{me}\n{OPEN}\n{HERE}");
            #[cfg(feature = "try")] // 화면 안에서 스스로 해 보고 적는다(app/try.js). 나누어 주는 앱에는 들어가지 않는다
            let me = format!("{me}\n{}", include_str!("../try.js"));
            let opener = app.handle().clone();
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::CustomProtocol("siriusnaut://localhost/".parse()?))
                .use_https_scheme(true)
                .initialization_script(me)
                .background_color(tauri::utils::config::Color(255, 255, 255, 255)) // 첫 장면이 흰 바탕의 표지에서 시작한다
                .on_permission_request(|_, kind| if kind == PermissionKind::Geolocation { PermissionResponse::Default } else { PermissionResponse::Deny })
                .on_navigation(move |url| {
                    let own = url.scheme() == "siriusnaut" || url.host_str() == Some("siriusnaut.localhost") || url.scheme() == "blob" || url.as_str() == "about:blank";
                    if !own && matches!(url.scheme(), "https" | "http" | "mailto" | "tel") {
                        let _ = opener.opener().open_url(url.as_str(), None::<&str>); // 바깥 주소는 쓰던 브라우저로 연다
                    }
                    own
                });
            #[cfg(desktop)]
            let window = window.title("Siriusnaut").inner_size(1180.0, 820.0).min_inner_size(340.0, 480.0).prevent_overflow().center();
            #[cfg(target_os = "ios")] // 화면이 첫 색을 보내기 전에 있어야 덮어 둔 표지가 걷힌다
            let _ = iphone::APP.set(app.handle().clone());
            #[cfg_attr(not(any(windows, target_os = "ios")), allow(unused_variables))]
            let window = window.build()?;
            #[cfg(target_os = "ios")]
            window.with_webview(|w| iphone::fit(w.inner() as _))?;
            #[cfg(windows)]
            big_icon(window.hwnd()?.0 as _);
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("앱을 열지 못함");
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use std::io::{BufRead, BufReader, Write};
    use std::sync::Mutex;

    type Pages = Arc<Mutex<HashMap<String, Vec<u8>>>>;

    /// raw.githubusercontent.com을 흉내 낸다. 두지 않은 것은 404
    fn server() -> (String, Pages) {
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let (to, pages) = (format!("http://{}/", l.local_addr().unwrap()), Pages::default());
        let all = pages.clone();
        thread::spawn(move || {
            for mut c in l.incoming().flatten() {
                let mut lines = BufReader::new(c.try_clone().unwrap()).lines();
                let path = lines.next().unwrap().unwrap().split(' ').nth(1).unwrap()[1..].to_string();
                while !lines.next().unwrap().unwrap().is_empty() {}
                let b = all.lock().unwrap().get(path.strip_prefix(REPO).unwrap_or(&path)).cloned();
                let head = format!("HTTP/1.1 {}\r\ncontent-length: {}\r\nconnection: close\r\n\r\n", if b.is_some() { "200 OK" } else { "404 Not Found" }, b.as_ref().map_or(0, Vec::len));
                let _ = c.write_all(&[head.as_bytes(), &b.unwrap_or_default()].concat());
            }
        });
        (to, pages)
    }
    fn dir(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("siriusnaut-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        d
    }
    fn ask(s: &Arc<Store>, path: &str) -> Answer {
        s.answer(&Request::builder().uri(format!("siriusnaut://localhost{path}")).body(vec![]).unwrap())
    }
    fn blob(b: &[u8]) -> String {
        sha(&[format!("blob {}\0", b.len()).as_bytes(), b])
    }

    #[test]
    fn screens_come_from_the_app() {
        let s = Arc::new(Store::new(dir("own"), "http://127.0.0.1:1/"));
        let home = ask(&s, "/?q=%EB%82%B4%EC%9D%BC");
        let text = String::from_utf8(home.body().clone()).unwrap();
        assert!(text.contains("<title>") && text.contains("\"/_raw/WooJun-Noh/") && !text.contains(RAW));
        assert!(home.headers()["last-modified"].to_str().unwrap().ends_with(" GMT"));
        assert!(String::from_utf8_lossy(ask(&s, "/site/worker.js").body()).contains("\"/_cdn/pyodide/"));
        assert_eq!(ask(&s, "/_cdn/pyodide/v0.26.4/full/pyodide.asm.wasm").headers()["content-type"], "application/wasm");
        for (p, h) in &s.built.files {
            assert_eq!(blob(bundled(p).unwrap()), *h, "{p}");
            assert_eq!(ask(&s, &format!("/{p}")).status(), 200, "{p}");
        }
        assert_eq!(ask(&s, "/sw.js").status(), 404);
        assert_eq!(ask(&s, "/_raw/other/repo/x").status(), 404);
        assert_eq!(ask(&s, &format!("/_raw/{REPO}data/../../x")).status(), 404);
    }

    #[test]
    fn old_values_are_marked() {
        let (to, pages) = server();
        let (d, today) = (dir("value"), format!("/_raw/{REPO}data/dashboard/today.json"));
        let s = Arc::new(Store::new(d.clone(), &to));
        assert_eq!(ask(&s, &today).status(), 404);
        pages.lock().unwrap().insert("data/dashboard/today.json".into(), b"{}".to_vec());
        let r = ask(&s, &today);
        assert!(r.status() == 200 && !r.headers().contains_key("x-kept"));
        let cut = Arc::new(Store::new(d, "http://127.0.0.1:1/"));
        let r = ask(&cut, &today);
        assert!(r.body() == b"{}" && r.headers()["x-kept"] == "1");
        assert_eq!(ask(&cut, &format!("/_raw/{REPO}data/dashboard/none.json")).status(), 504);
    }

    #[test]
    fn new_screens_replace_old_ones_only_when_whole() {
        let (to, pages) = server();
        let d = dir("new");
        let s = Arc::new(Store::new(d.clone(), &to));
        assert_eq!(s.renew(), Ok(false)); // 목록이 아직 없는 때
        let page = b"<title>new</title>".to_vec();
        let mut new = s.built.clone();
        (new.at, new.commit) = (new.at + 10, "c1".into());
        new.files.insert("index.html".into(), blob(&page));
        let list = |n: &Screens| serde_json::to_vec(n).unwrap();
        let put = |k: &str, v: Vec<u8>| { pages.lock().unwrap().insert(k.into(), v); };
        put("app/screens.json", list(&new));
        put("c1/index.html", b"broken".to_vec());
        assert!(s.renew().is_err());
        assert_ne!(ask(&s, "/").body(), &page);
        put("c1/index.html", page.clone());
        assert_eq!(s.renew(), Ok(true));
        assert_eq!(ask(&s, "/").body(), &page);
        assert_eq!(s.renew(), Ok(false));
        assert_eq!(ask(&Arc::new(Store::new(d.clone(), &to)), "/").body(), &page); // 다시 열어도 새 화면
        new.at += 10;
        new.need = LEVEL + 1; // 앱을 새로 깔아야 쓸 수 있는 화면은 받지 않는다
        put("app/screens.json", list(&new));
        assert_eq!(s.renew(), Ok(false));
        fs::remove_file(d.join("screens").join(blob(&page))).unwrap(); // 받아 둔 것이 상했으면 앱에 든 것으로
        assert_ne!(ask(&Arc::new(Store::new(d, &to)), "/").body(), &page);
    }

    #[test]
    fn dates() {
        assert_eq!(http_date(0), "Thu, 01 Jan 1970 00:00:00 GMT");
        assert_eq!(http_date(1798633682), "Wed, 30 Dec 2026 12:28:02 GMT");
        assert_eq!(http_date(1709164800), "Thu, 29 Feb 2024 00:00:00 GMT");
        assert_eq!(decode("%EB%82%B4%20%zz"), "내 %zz");
    }
}
