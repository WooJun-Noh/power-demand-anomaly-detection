/* 만든 앱이 제대로 도는지 앱 안에서 해 보고 적는다(cargo의 try를 켠 때만 들어간다). 기기마다 밖에서 조종하는 법이 달라 안에서 한다.
   화면을 옮길 때마다 새로 시작되므로 어디까지 했는지 sessionStorage에 둔다. 끝나면 「끝」을 적는다 */
(() => {
  const at = +sessionStorage.tryAt || 0, off = at >= 13;  // 마지막 둘은 연결이 끊긴 것으로 치고 한다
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
  /* 밖에서 로그를 보고 있다가 화면을 찍는다(app-iphone.yml). 다 찍을 때까지 기다린다. 다른 기기에서는 찍지 않는다. name은 파일 이름이라 영문으로 */
  const shot = async name => { if (App.own.os !== "ios") return; log("그림", name); for (let n = 0; n < 120 && !(await fetch(`/_shot?${name}`)).ok; n++) await rest(500); };
  const tab = async (a, b) => { for (const [box, t] of [["#tabs", a], ["#subs", b]]) { const e = [...document.querySelectorAll(`${box} button`)].find(x => x.textContent.trim() === t); if (!e) return log("오류", "갈래가 없음", a, b); e.click(); await rest(1200); } await rest(1500); };
  /* 첫 장면이 정말 보였는지. 떠 있던 때와 화면이 그려진 간격을 적는다. 느린 기기에서는 스스로 그만둔다(intro.js) */
  const film = at ? null : (() => {
    const r = { from: 0, to: 0, gaps: [] };
    let last = 0;
    const look = now => { const on = !!$(".intro-dark"); if (on) { r.from ||= Math.round(now); if (last) r.gaps.push(Math.round(now - last)); last = now; } else if (r.from) { r.to = Math.round(now); return; } requestAnimationFrame(look); };
    requestAnimationFrame(look);
    return r;
  })();
  // 단계마다 여는 화면. 한 단계가 실패해도 다음 것으로 넘어간다
  const WHERE = ["/", "/site/ask.html?q=부평구 인구 몇 명이야?", "/site/", "/site/dashboard.html", "/site/settings.html", "/", "/site/settings.html", "/site/ask.html", "/", "/site/morning.html", "/site/whatif.html", "/site/updates.html", "/", "/", "/site/ask.html?q=연수구 인구 몇 명이야?"];
  const steps = [
    async () => {
      const t = await until(() => $("#lead").innerText.trim(), 20000);
      await rest(5500);
      log("첫 장면", film.from ? `${film.from}~${film.to}ms` : "없었음", "그려진 수", film.gaps.length, "앞의 간격", film.gaps.slice(0, 16).join(" "), "| 읽음", Math.round(performance.getEntriesByType("navigation")[0].domContentLoadedEventStart), ...performance.getEntriesByType("resource").filter(r => /logo\.svg|intro\.js|woff2/.test(r.name)).map(r => `${r.name.split("/").pop()} ${Math.round(r.startTime)}~${Math.round(r.responseEnd)}`));
      log("첫 화면", t, text("#head"), "|", text("#status"), "| 경고:", text("#bad"), "| 그림", document.querySelectorAll("#stage path").length, "| 넘침", document.documentElement.scrollWidth - innerWidth);
      log("앱", App.own, "움직임 줄임", matchMedia("(prefers-reduced-motion: reduce)").matches, "안", App.inside, "안전", isSecureContext, "고친 때", document.lastModified, "크기", innerWidth, innerHeight, "띠", ($("meta[name=theme-color]") || {}).content || "");
    },
    async () => { await ask("부평구 인구 몇 명이야?"); await ask("지금 홍대 붐벼?"); await ask("2024년 8월 원자력 비중은?"); await shot("answer"); },
    async () => { const t = await until(() => $("#sample") && !$("#sample").disabled, 60000); $("#sample").click(); const u = await until(() => !$("#result").hidden, 30000); log("요금 진단 준비", t, "계산", u, text("#cards")); await shot("bill"); },
    async () => { await rest(4000); log("매일 보고", text("main")); },
    async () => { await rest(1500); log("설정", [...document.querySelectorAll("main .row")].filter(r => !r.hidden).length, "줄, 설치 줄 숨김", $("#app").hidden); },
    async () => { await rest(1500); log("돌아옴", "첫 장면이 또 나왔나", document.documentElement.classList.contains("intro"), text("#head")); sessionStorage.tryAt = 6; history.back(); await rest(4000); },
    async () => { log("뒤로 간 곳", location.pathname); },
    async () => {  // 답을 AI가 확인하는 것. 예시 질문에 없는 말이어야 물어본다
      Prefs.set("ai", "on");  // 설정 화면에서는 「저장」을 눌러야 남아 여기서 켠다
      await ask("연수구랑 부평구 중에 어디가 사람이 더 많아?");
      log("AI 확인", [...document.querySelectorAll("#answers article:first-child .note, #answers article:first-child .notice")].map(e => e.innerText).filter(x => /AI|바꿔/.test(x)).join(" | ") || "말이 없음");
      await shot("ai");
      Prefs.set("ai", "off");
    },
    async () => {  // 그래프의 예상 점선
      await until(() => $("#lead").innerText.trim(), 20000);
      for (const [a, b, name] of [["전기", "사용량", "power"], ["날씨", "예보", "weather"], ["경제", "회사 주가", "stock"], ["예상", "내일과 이번 주", "ahead"]]) {
        await tab(a, b);
        log("예상 점선", a, b, document.querySelectorAll('#stage path[stroke-dasharray="1 5"]').length, "넘침", document.documentElement.scrollWidth - innerWidth, text("#head"));
        await shot(name);
      }
    },
    async () => {  // 현재 위치로 내 동네를 찾고, 그 동네의 아침을 본다
      await until(() => !$("#pick").hidden, 10000);
      $("#here").click();
      if (App.own.os === "ios") { await rest(1500); await shot("where"); }
      const t = await until(() => Prefs.get("town") || !/확인하고/.test(text("#found")), 25000);
      await rest(1500);
      log("내 아침", Prefs.get("town") || "동네를 못 찾음", t, text("#found"), text("#sheet"));
      await shot("morning");
    },
    async () => { const t = await until(() => !$("#tool").hidden, 20000); log("만약에", t, text("#say"), text("#gap")); await shot("whatif"); Prefs.reset(); Prefs.set("ai", "off"); Prefs.set("theme", "dark"); },
    async () => { await rest(2000); log("업데이트 기록, 어두운 화면", ($("meta[name=theme-color]") || {}).content, text("main")); await shot("dark"); Prefs.set("theme", "auto"); log("복사", !!navigator.clipboard, "위치", !!navigator.geolocation); },
    async () => { await rest(500); },
    async () => { await until(() => $("#lead").innerText.trim(), 20000); await rest(1500); log("연결 없는 첫 화면", text("#head"), "| 경고:", text("#bad"), "| 상태", text("#status")); },
    async () => { await ask("연수구 인구 몇 명이야?"); await ask("지금 홍대 붐벼?"); log("끝"); if (App.own.os === "ios") { await rest(4000); location.href = "https://www.data.go.kr/"; } }];  // 마지막은 바깥 주소가 사파리로 열리는지
  const run = async () => {
    if (!steps[at]) return;
    await steps[at]().catch(e => log("오류", String(e)));
    sessionStorage.tryAt = at + 1;
    if (at !== 5 && WHERE[at + 1]) location.href = new URL(WHERE[at + 1], location.href);  // 다섯째는 뒤로 가기로 넘어간다
  };
  addEventListener("load", run);
  addEventListener("pageshow", e => { if (e.persisted) location.reload(); });  // 뒤로 갔을 때 담아 둔 화면이 그대로 나오면 다음 것을 이어서 한다
})();
