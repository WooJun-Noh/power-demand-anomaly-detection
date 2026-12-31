// 글자가 잘리거나, 겹치거나, 낱말 가운데에서 꺾이는 곳을 찾는다.
// node tests/cut.cjs [주소] [그림을 둘 폴더] : 네 화면과 첫 화면의 모든 갈래를 휴대폰과 컴퓨터의 여러 폭, 큰 글자, 긴 동네 이름으로 돌린다. walk.cjs도 cuts를 쓴다
const cuts = () => {
  const W = screen.width, out = new Set(), lines = [], name = s => s.trim().replace(/\s+/g, " ").slice(0, 28);
  const seen = e => e.checkVisibility({ opacityProperty: true, visibilityProperty: true, contentVisibilityAuto: true }) && !e.closest(".sr, .tip, script, style, option");
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), r = document.createRange();
  for (let n; (n = walk.nextNode());) {
    const e = n.parentElement, t = n.data;
    if (!t.trim() || !e || !seen(e)) continue;
    r.selectNodeContents(n);
    const all = [...r.getClientRects()].filter(q => q.width > .5);
    if (!all.length) continue;
    for (let a = e; a && a !== document.documentElement; a = a.parentElement) {  // 가리는 상자의 밖으로 나갔는가
      const s = getComputedStyle(a);
      if (s.position === "fixed") break;
      if (s.overflowX === "visible" || a.tagName === "BODY") continue;
      const b = a.getBoundingClientRect(), slide = /auto|scroll/.test(s.overflowX);
      if (all.some(q => q.right > b.right + 1.5 || q.left < b.left - 1.5)) { out.add(`${slide ? "밀어야 보임" : "잘림"}: ${name(t)} (${a.id || a.className.baseVal || a.className || a.tagName})`); break; }
    }
    if (all.some(q => q.right > W + 1 || q.left < -1) && !e.closest(".scroll, .body, .subs")) out.add(`화면 밖: ${name(t)}`);
    if (all.length > 1 && !e.closest("svg")) for (let i = 1, was; i < t.length; i++) {  // 낱말 가운데에서 꺾였는가
      r.setStart(n, i); r.setEnd(n, i + 1);
      const q = r.getClientRects()[0];
      if (q && was && q.top > was + 6 && /[가-힣A-Za-z0-9]/.test(t[i - 1]) && /[가-힣A-Za-z0-9]/.test(t[i])) { out.add(`낱말이 꺾임: ${t.slice(Math.max(0, i - 8), i)}|${t.slice(i, i + 6)}`); break; }
      if (q) was = q.top;
    }
    for (const q of all) lines.push([name(t), q, e]);
  }
  for (let i = 0; i < lines.length; i++) for (let k = i + 1; k < lines.length; k++) {  // 다른 글과 겹치는가
    const [s, a, x] = lines[i], [t, b, y] = lines[k];
    if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > Math.min(a.height, b.height) * .4 && !x.closest(".jumps") && !y.closest(".jumps")) out.add(`겹침: ${s} / ${t}`);
  }
  const pen = document.createElement("span");  // 재는 자
  pen.style.cssText = "position:absolute;visibility:hidden;white-space:pre";
  document.body.append(pen);
  for (const f of document.querySelectorAll("select, input[type=text]")) {  // 고르는 칸과 적는 칸의 글
    if (!seen(f)) continue;
    const s = getComputedStyle(f), t = f.tagName === "SELECT" ? f.selectedOptions[0]?.text || "" : f.value || f.placeholder, room = f.offsetWidth - 3 - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - (f.tagName === "SELECT" ? 22 : 0);
    pen.style.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
    pen.textContent = t;
    if (pen.offsetWidth > room + 1) out.add(`칸보다 긺: ${t}`);
  }
  pen.remove();
  if (document.documentElement.scrollWidth > W + 1) out.add(`옆으로 넘침 ${document.documentElement.scrollWidth}`);
  return [...out];
};
module.exports = { cuts };
if (require.main === module) (async () => {
  const { chromium } = require("playwright"), fs = require("fs");
  const [base = "https://www.siriusnaut.com/", out] = process.argv.slice(2);
  if (out) fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(), LONG = "경남 창원시 마산합포구", kept = new Map(), found = new Map();
  // [폭, 높이, 화면 배율, 글자 배수, 동네]. 1536과 1280은 1920짜리 Windows 화면의 배율 125%와 150%
  const looks = [[320, 640, 2, 1, ""], [320, 640, 2, 1.25, LONG], [360, 740, 3, 1, LONG], [360, 740, 3, 1.25, ""], [390, 844, 3, 1, ""], [390, 844, 3, 1.25, LONG], [430, 932, 3, 1, LONG], [600, 900, 2, 1.25, LONG], [768, 1024, 2, 1, LONG],
    [1000, 700, 1, 1.25, LONG], [1093, 615, 1.25, 1, LONG], [1280, 720, 1.5, 1, ""], [1280, 720, 1.5, 1.25, LONG], [1536, 864, 1.25, 1, LONG], [1536, 864, 1.25, 1.25, ""], [1920, 1080, 1, 1, LONG], [2560, 1440, 1, 1.25, LONG]];
  const jobs = looks.flatMap(l => [0, 1, 2, 3].map(k => [l, k]));
  const work = async () => { while (jobs.length) {
    const [[w, h, d, size, town], part] = jobs.shift(), look = `${w}px${size > 1 ? " 큰 글자" : ""}${town ? " 동네" : ""}`;
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: d, isMobile: w < 700, hasTouch: w < 700, colorScheme: size > 1 ? "dark" : "light", locale: "ko-KR", timezoneId: "Asia/Seoul", reducedMotion: "reduce" });
    await c.addInitScript(p => localStorage.setItem("siriusnaut", p), JSON.stringify({ size, town, how: town && "pick" }));
    await c.route(/raw\.githubusercontent/, async r => { const u = r.request().url(); if (!kept.has(u)) kept.set(u, r.fetch().then(async x => ({ status: x.status(), headers: x.headers(), body: await x.body() }))); try { await r.fulfill(await kept.get(u)); } catch { await r.abort().catch(() => { }); } });
    const p = await c.newPage(), look1 = async at => { for (const x of await p.evaluate(cuts)) { const k = `${at}: ${x}`; found.set(k, [...(found.get(k) || []), look]); } if (out) await p.screenshot({ path: `${out}/${w}_${size}_${town ? 1 : 0}_${at.replace(/\//g, "_")}.png`, fullPage: true, scale: "css" }); };
    p.on("pageerror", e => console.log("[화면 오류]", look, e.message));
    if (!part) for (const [n, path] of [["보고", "site/dashboard.html"], ["진단", "site/"], ["질문", "site/ask.html"], ["설정", "site/settings.html"], ["출처", "site/sources.html"], ["기록", "site/updates.html"], ["아침", "site/morning.html"], ["만약에", "site/whatif.html"]]) {
      await p.goto(base + path, { waitUntil: "networkidle" }); await p.waitForTimeout(200);
      await p.evaluate(() => { for (const e of document.querySelectorAll("details")) e.open = true; }); await p.waitForTimeout(150);
      await look1(n);
    }
    else {
      await p.goto(base, { waitUntil: "networkidle" }); await p.waitForTimeout(300);
      const all = await p.evaluate(() => Object.entries(Ask.ASKS).flatMap(([a, s]) => Object.keys(s).map(k => `${a}/${k}`)));
      for (const at of all.filter((_, i) => i % 3 === part - 1)) {
        await p.evaluate(at => { location.hash = at; }, at); await p.waitForTimeout(450);
        const mine = await p.$(".whole"); if (mine) await p.evaluate(() => document.querySelector(".whole").click());
        await look1(at);
        if (![320, 390, 1280].includes(w) || (w === 390) === size > 1) continue;  // 펼친 것은 네 가지로만 본다
        await p.evaluate(() => { for (const e of document.querySelectorAll("main details")) e.open = true; const f = document.querySelector(".finds .line"); if (f && f.offsetHeight) f.click(); }); await p.waitForTimeout(250);  // 표와 예시 질문의 답까지
        await look1(`${at} 펼침`);
      }
    }
    await c.close();
  } };
  await Promise.all(Array.from({ length: 8 }, work));
  await b.close();
  for (const [k, l] of [...found].sort()) console.log(k, `[${[...new Set(l)].join(", ")}]`);
  console.log(`찾은 곳 ${found.size}`);
})();
