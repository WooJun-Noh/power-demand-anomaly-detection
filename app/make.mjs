/* 앱 안에 담을 것을 app/web/에 모은다. 설치 파일을 만들기 전에 한 번 돌린다(app/build.rs가 이것을 실행 파일 안에 넣는다).
     node app/make.mjs          화면과 파이썬 파일 + 계산 도구(Pyodide와 pandas)
     node app/make.mjs --list   화면과 파이썬 파일의 목록만 적는다. 설치된 앱이 새 화면을 받을 때 보는 것이다(.github/workflows/app-screens.yml)
   담을 화면의 목록은 따로 두지 않고 sw.js의 SHELL과 site/worker.js의 FILES를 읽는다. */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const APP = dirname(fileURLToPath(import.meta.url)), ROOT = dirname(APP), WEB = join(APP, "web"), CACHE = join(APP, "cache");
const NEED = 1;  // 새 화면이 앱의 새 기능(main.rs의 LEVEL)을 필요로 하게 되면 둘을 함께 올린다. 그러면 옛 앱은 그 화면을 받지 않고 쓰던 것을 쓴다
const read = p => readFileSync(join(ROOT, p), "utf8");
const names = (file, word) => [...new RegExp(`const ${word} = \\[([^]*?)\\];`).exec(read(file))[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
const hash = (kind, data) => createHash(kind).update(data).digest("hex");
const blob = data => hash("sha1", Buffer.concat([Buffer.from(`blob ${data.length}\0`), data]));  // git이 파일마다 붙이는 이름과 같다

export const screens = () => [...new Set([
  ...names("sw.js", "SHELL").map(p => p.replace(/^\.\//, "")).map(p => p === "" || p.endsWith("/") ? p + "index.html" : p),
  "site/worker.js", ...names("site/worker.js", "FILES"), "part3_tool/detect.py", "part3_tool/peak.py", "part3_tool/bill.py",
  ...readdirSync(join(ROOT, "analyst/history")).filter(f => f.endsWith(".json")).map(f => `analyst/history/${f}`)])].sort();  // 뒤엣것은 물었을 때 찾는 표(발전원 · 예산)

function list() {
  const git = (...a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
  return { need: NEED, commit: git("rev-parse", "HEAD"), at: +git("log", "-1", "--format=%ct"), files: Object.fromEntries(screens().map(p => [p, blob(readFileSync(join(ROOT, p)))])) };
}

async function get(url, sha) {
  const at = join(CACHE, url.split("/").pop());
  if (existsSync(at) && (!sha || hash("sha256", readFileSync(at)) === sha)) return readFileSync(at);
  for (let n = 1; ; n++) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const data = Buffer.from(await r.arrayBuffer());
      if (sha && hash("sha256", data) !== sha) throw new Error("받은 파일이 약속된 것과 다름");
      writeFileSync(at, data);
      return data;
    } catch (e) {
      if (n === 4) throw new Error(`${url}: ${e.message}`);
      await new Promise(f => setTimeout(f, 2000 * n));
    }
  }
}

/* 계산 도구. 화면은 cdn.jsdelivr.net에서 받는 줄 알지만 앱은 이것을 준다. 어느 판을 쓰는지는 worker.js에 적힌 주소를 따른다 */
async function tools() {
  const base = /https:\/\/cdn\.jsdelivr\.net\/(pyodide\/v[\d.]+\/full\/)pyodide\.js/.exec(read("site/worker.js"))[1], from = `https://cdn.jsdelivr.net/${base}`;
  const lock = JSON.parse(await get(`${from}pyodide-lock.json`)), pack = lock.packages;
  // 공휴일 표(holidays)는 PyPI에서 받게 되어 있다. pandas를 받을 때 함께 오게 해 두면 micropip이 이미 있는 것으로 보고 인터넷을 찾지 않는다
  const pypi = JSON.parse(await (await fetch("https://pypi.org/pypi/holidays/json")).text());
  const wheel = pypi.urls.find(u => u.filename.endsWith("-py3-none-any.whl"));
  pack.holidays = { name: "holidays", version: pypi.info.version, file_name: wheel.filename, install_dir: "site", sha256: wheel.digests.sha256, package_type: "package", imports: ["holidays"], depends: ["python-dateutil"], unvendored_tests: false };
  pack.pandas.depends.push("holidays");
  const want = new Set(), add = n => { if (!want.has(n)) { want.add(n); pack[n].depends.forEach(d => add(d.toLowerCase())); } };
  ["pandas", "micropip"].forEach(add);
  const out = join(WEB, "_cdn", base);
  mkdirSync(out, { recursive: true });
  for (const f of ["pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip"]) writeFileSync(join(out, f), await get(from + f));
  for (const n of want) writeFileSync(join(out, pack[n].file_name), await get(n === "holidays" ? wheel.url : from + pack[n].file_name, pack[n].sha256));
  writeFileSync(join(out, "pyodide-lock.json"), JSON.stringify(lock));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.argv.includes("--list")) console.log(JSON.stringify(list()));
  else {
    rmSync(WEB, { recursive: true, force: true });
    mkdirSync(CACHE, { recursive: true });
    for (const p of screens()) cpSync(join(ROOT, p), join(WEB, p));
    writeFileSync(join(WEB, "screens.json"), JSON.stringify(list()));
    await tools();
  }
}
