//! app/web/에 모아 둔 것(app/make.mjs)을 모두 실행 파일 안에 넣는다. 그래서 설치 파일 하나만 있으면 된다.
use std::{env, fs, path::Path};

fn walk(dir: &Path, top: &Path, out: &mut String) {
    let mut all: Vec<_> = fs::read_dir(dir).expect("app/web/이 없습니다. 먼저 node app/make.mjs를 돌리세요").map(|e| e.unwrap().path()).collect();
    all.sort();
    for p in all {
        if p.is_dir() {
            walk(&p, top, out);
        } else {
            let name = p.strip_prefix(top).unwrap().to_str().unwrap().replace('\\', "/");
            out.push_str(&format!("({name:?}, include_bytes!({:?})),\n", p.to_str().unwrap()));
        }
    }
}

fn main() {
    let web = Path::new(&env::var("CARGO_MANIFEST_DIR").unwrap()).join("web");
    println!("cargo:rerun-if-changed={}", web.display());
    let mut out = String::from("pub static FILES: &[(&str, &[u8])] = &[\n");
    walk(&web, &web, &mut out);
    out.push_str("];\n");
    fs::write(Path::new(&env::var("OUT_DIR").unwrap()).join("files.rs"), out).unwrap();
    tauri_build::build()
}
