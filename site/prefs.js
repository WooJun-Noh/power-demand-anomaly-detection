"use strict";
/* 설정에서 고른 것. 다섯 화면의 <head>에서 맨 먼저 받아, 화면이 그려지기 전에 색과 글자 크기를 입힌다(다른 색이 번쩍이지 않게).
   이 브라우저의 저장소(localStorage)에만 두고 어디에도 보내지 않는다. 고르는 화면은 settings.html이다.
   theme: "auto" | "light" | "dark", size: 글자의 배수, motion: "auto" | "less", intro: 첫 장면, open: 처음 보일 갈래(「날씨/예보」), pace: 지도가 넘어가는 빠르기(0~2),
   town: 내 동네(site/map.json의 시군구 이름, 「전남광주 여수시」. 비면 전국), how: 동네를 정한 법("" | "pick" | "here") */
window.Prefs = (() => {
  const KEY = "siriusnaut", BASE = { theme: "auto", size: 1, motion: "auto", intro: true, open: "", pace: 1, town: "", how: "" };
  const root = document.documentElement, night = matchMedia("(prefers-color-scheme: dark)"), still = matchMedia("(prefers-reduced-motion: reduce)"), heard = [];
  let own = {};
  const read = () => { try { own = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { own = {}; } };
  const get = k => own[k] ?? BASE[k];
  const dark = () => get("theme") === "dark" || get("theme") !== "light" && night.matches, calm = () => get("motion") === "less" || still.matches;
  function wear() {
    root.dataset.theme = dark() ? "dark" : "light";
    root.toggleAttribute("data-still", calm());
    root.style.fontSize = get("size") === 1 ? "" : `${get("size") * 100}%`;
    let bar = document.querySelector("meta[name=theme-color]");  // 휴대폰 브라우저의 위쪽 띠
    if (!bar) { bar = document.createElement("meta"); bar.name = "theme-color"; document.head.append(bar); }
    bar.content = dark() ? "#161616" : "#ffffff";
  }
  const tell = () => { wear(); for (const f of heard) f(); }, again = () => { read(); tell(); };
  /* 저장하지 못하는 브라우저(비공개 창 등)에서는 false를 돌려준다. 그 화면에서만 바뀐다 */
  function keep() {
    let ok = true;
    try { Object.keys(own).length ? localStorage.setItem(KEY, JSON.stringify(own)) : localStorage.removeItem(KEY); } catch { ok = false; }
    tell();
    return ok;
  }
  const set = (k, v) => { if (v === BASE[k]) delete own[k]; else own[k] = v; return keep(); };
  /* 「전남광주 여수시」 → { name: "전남 여수시", side: "전남", gu: "여수시" }. 화면에는 합치기 전의 이름으로 적는다 */
  const GWANGJU = ["동구", "서구", "남구", "북구", "광산구"];
  function place(town) {
    const [a, ...gu] = town.split(" "), side = a === "전남광주" ? GWANGJU.includes(gu[0]) ? "광주" : "전남" : a;
    return a ? { name: [side, ...gu].join(" "), side, gu: gu.join(" ") } : null;
  }
  read();
  wear();
  night.addEventListener("change", tell);
  still.addEventListener("change", tell);
  addEventListener("storage", e => { if (e.key === KEY || e.key === null) again(); });  // 다른 탭에서 바꿨을 때
  addEventListener("pageshow", e => { if (e.persisted) again(); });  // 설정을 바꾸고 뒤로 가기로 돌아왔을 때
  addEventListener("pagereveal", e => { if (e.viewTransition && calm()) e.viewTransition.skipTransition(); });
  return { get, set, place, get home() { return place(get("town")); }, clear: () => { own = {}; try { localStorage.removeItem("siriusnautWord"); } catch { } return keep(); }, changed: () => Object.keys(own).length > 0, on: f => heard.push(f), get dark() { return dark(); }, get calm() { return calm(); }, get scale() { return get("size"); } };
})();
