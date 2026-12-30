"use strict";
/* 휴대폰과 컴퓨터에 설치하는 앱. 다섯 화면의 <head>에서 prefs.js 다음에 받는다. 연결이 없을 때 쓸 것을 담는 일은 저장소 맨 위의 sw.js가 한다.
   own: 설치 파일로 깐 앱(저장소의 app/)이면 { os, version }. 화면과 계산 도구가 앱 안에 있어 연결이 없어도 셈할 수 있다
   inside: 주소창 없이 앱으로 열렸는지, kept(응답): 연결이 없어 담아 둔 옛 값인지, again(f): 자료를 새로 받을 때가 되면 f를 부른다, install(f): 설치할 수 있는지가 바뀌면 f를 부른다 */
window.App = (() => {
  const top = new URL("../", document.currentScript.src).pathname, ua = navigator.userAgent;
  const native = navigator.siriusnaut || null;
  const inside = !!native || matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  if ("serviceWorker" in navigator && !native) addEventListener("load", () => navigator.serviceWorker.register(`${top}sw.js`).catch(() => { }));

  /* 설치. 브라우저가 스스로 띄우는 권유는 막아 두고, 설정 화면의 단추를 누른 때만 묻는다 */
  let offer = null;
  const asks = [], tell = () => { for (const f of asks) f(); };
  addEventListener("beforeinstallprompt", e => { e.preventDefault(); offer = e; tell(); });
  addEventListener("appinstalled", () => { offer = null; tell(); });
  async function prompt() {
    const e = offer;
    offer = null;  // 한 번만 물을 수 있다. 취소하면 브라우저가 새로 보내 준다
    if (e) await e.prompt();
    tell();
  }
  /* 아이폰과 아이패드는 단추로 설치할 수 없어 방법을 적는다. 다른 앱 안에서 열린 창에는 「홈 화면에 추가」가 없어 적지 않는다 */
  const phone = /iPhone|iPod/.test(ua), apple = phone || /iPad/.test(ua) || /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
  const own = /Safari\//.test(ua) && !/KAKAOTALK|NAVER|Instagram|FBA[NV]|Line\//i.test(ua), safari = own && /Version\/(\d+)/.exec(ua);
  const how = !apple || !own || inside ? "" : `${phone && safari && +safari[1] >= 26 ? "주소창 옆의 점 세 개를 누르고 「공유」에서" : "공유 단추를 누르고"} 「홈 화면에 추가」를 고르세요.`;

  /* 앱은 며칠씩 열린 채로 있기도 한다. 십 분이 지나면 자료를 새로 받게 하고, 그사이 사이트가 바뀌었으면 쓰던 것이 없을 때 새 화면으로 바꾼다 */
  const EVERY = 6e5, todo = [];
  let last = Date.now(), hand = last;
  for (const t of ["pointerdown", "keydown", "wheel", "touchmove"]) addEventListener(t, () => { hand = Date.now(); }, { passive: true, capture: true });
  const newer = () => fetch(location.pathname, { method: "HEAD", cache: "no-cache" }).then(r => r.ok && Date.parse(r.headers.get("last-modified")) - Date.parse(document.lastModified) > 1000).catch(() => false);
  const busy = () => Prefs.edited || !!document.querySelector("#mine article, #answers article, main details[open]") || [...document.querySelectorAll("input[type=text], input[type=file]")].some(i => i.value || i === document.activeElement);
  async function look(back) {  // back: 다른 앱에 갔다가 막 돌아온 때
    const now = last = Date.now();
    for (const f of todo) f();
    if (!inside || !await newer() || document.hidden || busy() || (back ? hand > now || Date.now() - now > 5000 : Date.now() - hand < 12e4)) return;
    try { sessionStorage.siriusnautQuiet = 1; } catch { }  // 스스로 바꾸는 것이라 첫 장면을 다시 보이지 않는다
    location.reload();
  }
  const check = back => { if (!document.hidden && Date.now() - last > EVERY) look(back); };
  document.addEventListener("visibilitychange", () => check(true));
  addEventListener("pageshow", e => { if (e.persisted) check(true); });
  setInterval(check, 6e4, false);

  return { own: native, inside, how, prompt, get can() { return !!offer && !inside; }, install: f => asks.push(f), again: f => todo.push(f), kept: r => r.headers.get("x-kept") === "1" };
})();
