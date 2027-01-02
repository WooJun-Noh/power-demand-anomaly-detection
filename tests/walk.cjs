// 처음 온 사람처럼 휴대폰 크기로 공개 화면을 써 본다.
// node walk.cjs <찍은 그림을 둘 폴더> [질문 파일(한 줄에 하나)] [주소]
const { chromium, devices } = require("playwright");
const { execFileSync } = require("child_process");
const fs = require("fs");
const { cuts } = require("./cut.cjs");  // 여러 폭과 큰 글자로 보려면 cut.cjs를 따로 돌린다
const [out, qfile, base = "https://www.siriusnaut.com/"] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const log = (...a) => console.log(...a);
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({ ...devices["Galaxy S9+"], locale: "ko-KR", timezoneId: "Asia/Seoul" });
  // 컨테이너의 브라우저는 pypi 인증서를 거부해 curl로 대신 받는다
  await c.route(/pypi\.org|pythonhosted\.org/, async r => {
    const u = r.request().url();
    try {
      const body = execFileSync("curl", ["-sSfL", "-H", "Accept: application/vnd.pypi.simple.v1+json", u], { maxBuffer: 1 << 28 });
      r.fulfill({ body, headers: { "access-control-allow-origin": "*", "content-type": /simple/.test(u) ? "application/vnd.pypi.simple.v1+json" : "application/octet-stream" } });
    } catch (e) { r.abort(); }
  });
  const p = await c.newPage();
  p.on("console", m => m.type() === "error" && log("[콘솔 오류]", m.text().slice(0, 300)));
  p.on("pageerror", e => log("[화면 오류]", e.message));
  p.on("response", r => r.status() >= 400 && log("[못 받음]", r.status(), r.url()));
  // 휴대폰에서는 넘친 만큼 innerWidth도 함께 커지므로 기기 폭과 비교한다
  const wide = async n => { const w = await p.evaluate(() => [document.documentElement.scrollWidth, screen.width]); if (w[0] > w[1] + 1) log(`[옆으로 넘침] ${n}`, w);
    const cut = await p.$$eval("table", a => a.filter(t => t.offsetWidth && !t.closest(".scroll") && t.offsetWidth > t.parentElement.clientWidth + 1).map(t => t.innerText.slice(0, 40)));  // 넘친 만큼 가려져 화면 폭으로는 안 잡힌다
    if (cut.length) log(`[표가 잘림] ${n}`, cut);
    for (const x of await p.evaluate(cuts)) log(`[글자] ${n}: ${x}`); };
  for (const [name, path] of [["보고", "site/dashboard.html"], ["진단", "site/"], ["질문", "site/ask.html"], ["설정", "site/settings.html"], ["출처", "site/sources.html"], ["기록", "site/updates.html"], ["아침", "site/morning.html"], ["만약에", "site/whatif.html"], ["첫화면", ""]]) {
    await p.goto(base + path, { waitUntil: "networkidle", timeout: 90000 }).catch(e => log("[열기]", name, e.message.split("\n")[0]));
    await p.screenshot({ path: `${out}/${name}.png`, fullPage: true, scale: "css" });
    await p.waitForTimeout(900);  // 숫자가 움직이는 동안 재면 겹쳤다고 잘못 안다
    await wide(name);
    log(`\n===== ${name}\n` + (await p.innerText("body")).replace(/\n{2,}/g, "\n").slice(0, 5000));
  }
  const tabs = await p.$$eval("#tabs button", a => a.map(x => x.textContent));
  for (const t of tabs) {
    await p.click(`#tabs button:text-is("${t}")`);
    await p.waitForTimeout(400);
    for (const k of await p.$$eval("#subs button", a => a.filter(x => x.offsetHeight).map(x => x.textContent))) {  // 「한눈에」의 단추는 그 화면에서 숨는다
      await p.click(`#subs button:text-is("${k}")`);
      await p.waitForTimeout(700);
      for (const s of await p.$$("#asks details:not([hidden]) > summary, #lead details > summary, #cards .fact:not([hidden]) details.day > summary")) if (await s.isVisible()) { await s.click(); await p.waitForTimeout(250); }
      await p.waitForTimeout(500);
      await wide(`${t} ${k}`);
      await p.screenshot({ path: `${out}/탭_${t}_${k}.png`, fullPage: true, scale: "css" });
      log(`\n===== 탭 ${t} › ${k}\n` + (await p.innerText("main")).replace(/\n{2,}/g, "\n"));
    }
  }
  for (const [i, q] of (qfile ? fs.readFileSync(qfile, "utf8").split("\n").map(s => s.trim()).filter(Boolean) : []).entries()) {
    const t = Date.now();
    await p.fill("#q", q); await p.press("#q", "Enter");
    const a = p.locator("#mine article").first();
    let last = "", still = 0;
    for (let k = 0; k < 400 && still < 4; k++) { await p.waitForTimeout(150); const x = await a.innerText(); still = x === last && !/준비하고 있|다시 받고 있|읽고 있|계산하고 있/.test(x) && x.length > q.length + 5 ? still + 1 : 0; last = x; }
    log(`\n### ${i + 1}. ${last.replace(/\n{2,}/g, "\n")}\n(${((Date.now() - t) / 1000).toFixed(1)}초)`);
    if (i < 3) await a.screenshot({ path: `${out}/답${i + 1}.png` });
    await p.waitForTimeout(900);
    await wide(q);
  }
  await b.close();
})();
