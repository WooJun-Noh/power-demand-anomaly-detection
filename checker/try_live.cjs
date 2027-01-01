/* 공개된 화면에서 실제 AI로 시험 질문을 물어본다(.github/workflows/checker.yml). 화면에 주소를 알리기 전에도 되게, 주소 파일만 이 창에서 바꿔 끼운다.
   node checker/try_live.cjs <서버 주소> <질문 수> <결과 파일> */
const { chromium } = require("playwright-core"), fs = require("fs"), path = require("path");
const [, , url, n, out] = process.argv;
(async () => {
  const items = JSON.parse(fs.readFileSync(path.join(__dirname, "../tests/ai_try/fresh.json"), "utf8"))["문항"], step = Math.max(1, Math.floor(items.length / Math.min(20, +n))), rows = [];
  let left = Math.min(20, +n);
  const b = await chromium.launch({ channel: "chrome" }), c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: "ko-KR", timezoneId: "Asia/Seoul", serviceWorkers: "block" });
  await c.addInitScript(() => { localStorage.siriusnaut = JSON.stringify({ intro: false, ai: "on" }); });
  await c.route(/ask\/check\.json/, r => r.fulfill({ body: JSON.stringify({ "주소": url }), headers: { "access-control-allow-origin": "*", "content-type": "application/json" } }));
  let calls = [];
  c.on("response", async r => { if (r.url().startsWith(url)) calls.push({ "번호": r.status(), "초": Math.round(r.request().timing().responseStart / 100) / 10, ...await r.json().catch(() => ({})) }); });
  for (let i = 0; i < items.length && left > 0; i += step) {
    const p = await c.newPage(), it = items[i];
    p.on("pageerror", e => console.log("화면 오류", e.name));
    await p.goto("https://www.siriusnaut.com/site/ask.html");
    for (const q of it["질문"].slice(0, left)) {
      left--; calls = [];
      const at = Date.now();
      await p.fill("#q", q); await p.press("#q", "Enter");
      const a = p.locator("#answers article").first();
      await a.locator(".head").first().waitFor({ timeout: 240000 }); await p.waitForTimeout(600);
      const text = await a.innerText(), how = /AI가 확인하지 않은/.test(text) ? "확인 못 함" : calls.length ? calls.at(-1)["정함"] : "안 물음";
      rows.push({ "번호": it["번호"], "질문": q, "맞는 답": it["맞는 답"], "답": text.slice(0, 900), "부른 것": calls });
      console.log(it["번호"], how, "부름", calls.length, "AI 초", calls.map(x => x["초"]).join(" + "), "모두", Math.round((Date.now() - at) / 100) / 10);
    }
    await p.close();
  }
  fs.writeFileSync(out, JSON.stringify(rows, null, 1) + "\n");
  await b.close();
})().catch(e => { console.error(e.name, e.message.split("\n")[0]); process.exit(1); });
