/* 만든 앱이 제대로 도는지 앱 안에서 해 보고 적는다(cargo의 try를 켠 때만 들어간다). 기기마다 밖에서 조종하는 법이 달라 안에서 한다.
   화면을 옮길 때마다 새로 시작되므로 어디까지 했는지 sessionStorage에 둔다. 끝나면 「끝」을 적는다 */
(() => {
  const at = +sessionStorage.tryAt || 0, off = at >= 8;
  const log = (...a) => fetch("/_log?" + encodeURIComponent([off ? "끊기" : "", at, ...a.map(x => typeof x === "string" ? x : JSON.stringify(x))].join(" ").trim())).catch(() => { });
  if (off) Object.defineProperty(navigator, "onLine", { get: () => false });
  log("열림", location.pathname);
  addEventListener("error", e => log("오류", e.message || "파일을 못 받음", e.filename || e.target && (e.target.src || e.target.href) || "", e.lineno || ""), true);
  addEventListener("unhandledrejection", e => log("오류", String(e.reason)));
  const bad = console.error;
  console.error = (...a) => { log("오류", ...a.map(String)); bad(...a); };

  const $ = s => document.querySelector(s), rest = ms => new Promise(f => setTimeout(f, ms));
  const text = s => ($(s) ? $(s).innerText : "없음").replace(/\s+/g, " ").trim().slice(0, 160);
  const until = async (f, ms) => { const t = performance.now(); while (!f() && performance.now() - t < ms) await rest(100); return `${((performance.now() - t) / 1000).toFixed(1)}초${f() ? "" : " 안에 안 됨"}`; };
  const ask = async q => {
    if (new URLSearchParams(location.search).get("q") !== q) { $("#q").value = q; $("#form").requestSubmit(); await rest(300); }
    const t0 = performance.now(), seen = [];
    const t = await until(() => { const w = text("#answers article:first-child .wait p"); if (w !== "없음" && !seen.some(x => x.startsWith(w))) seen.push(`${w} ${((performance.now() - t0) / 1000).toFixed(1)}초부터`); return $("#answers article:first-child .head"); }, 150000);
    if (seen.length) log("기다림", ...seen);
    log("물음", q, "→", text("#answers article:first-child .head"), t);
  };
  const steps = [
    async () => {
      const t = await until(() => $("#lead").innerText.trim(), 20000);
      await rest(5500);
      log("첫 화면", t, text("#head"), "|", text("#status"), "| 경고:", text("#bad"), "| 그림", document.querySelectorAll("#stage path").length, "| 넘침", document.documentElement.scrollWidth - innerWidth);
      log("앱", App.own, "움직임 줄임", matchMedia("(prefers-reduced-motion: reduce)").matches, "안", App.inside, "안전", isSecureContext, "고친 때", document.lastModified, "크기", innerWidth, innerHeight, "띠", ($("meta[name=theme-color]") || {}).content || "");
      return "site/ask.html?q=" + encodeURIComponent("부평구 인구 몇 명이야?");
    },
    async () => { await ask("부평구 인구 몇 명이야?"); await ask("지금 홍대 붐벼?"); await ask("2024년 8월 원자력 비중은?"); return "./"; },
    async () => { const t = await until(() => $("#sample") && !$("#sample").disabled, 60000); $("#sample").click(); const u = await until(() => !$("#result").hidden, 30000); log("요금 진단 준비", t, "계산", u, text("#cards")); return "dashboard.html"; },
    async () => { await rest(4000); log("매일 보고", text("main")); return "settings.html"; },
    async () => { await rest(1500); log("설정", [...document.querySelectorAll("main .row")].filter(r => !r.hidden).length, "줄, 설치 줄 숨김", $("#app").hidden); return "../"; },
    async () => { await rest(1500); log("돌아옴", "첫 장면이 또 나왔나", document.documentElement.classList.contains("intro"), text("#head")); sessionStorage.tryAt = 6; history.back(); await rest(4000); },
    async () => { log("뒤로 간 곳", location.pathname); return "../"; },
    async () => { await rest(500); return "."; },
    async () => { await until(() => $("#lead").innerText.trim(), 20000); await rest(1500); log("연결 없는 첫 화면", text("#head"), "| 경고:", text("#bad"), "| 상태", text("#status")); return "site/ask.html?q=" + encodeURIComponent("연수구 인구 몇 명이야?"); },
    async () => { await ask("연수구 인구 몇 명이야?"); await ask("지금 홍대 붐벼?"); log("끝"); }];
  const run = async () => {
    if (!steps[at]) return;
    const to = await steps[at]().catch(e => log("오류", String(e)));
    sessionStorage.tryAt = at + 1;
    if (to) location.href = to;
  };
  addEventListener("load", run);
  addEventListener("pageshow", e => { if (e.persisted) location.reload(); });  // 뒤로 갔을 때 담아 둔 화면이 그대로 나오면 다음 것을 이어서 한다
})();
