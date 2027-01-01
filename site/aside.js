"use strict";
/* 설정, 자료 출처, 업데이트 기록이 함께 쓰는 것: 「뒤로」(Esc도), 컴퓨터 화면의 왼쪽 목록, 자료가 언제 것인지 적는 말 */
window.Aside = (() => {
const $ = id => document.getElementById(id);
/* 보던 화면으로 돌아간다. 사이트 안에서 왔으면 그 화면의 보던 자리로, 주소로 바로 들어왔으면 첫 화면으로 */
let leaving = false;
function leave() {
  if (leaving) return;
  leaving = true;
  const from = document.referrer.startsWith(location.origin + "/") && document.referrer.split("#")[0] !== location.href.split("#")[0] ? document.referrer : "../";
  if (from === "../" || history.length < 2) return location.assign(from);
  history.back();
  setTimeout(() => { if (!document.hidden) location.assign(from); }, 700);
}
addEventListener("pageshow", () => { leaving = false; });
$("back").addEventListener("click", leave);
addEventListener("keydown", e => { if (e.key === "Escape" && !e.isComposing && e.target.tagName !== "SELECT" && !(e.target.id === "q" && e.target.value)) leave(); });

/* 컴퓨터 화면의 왼쪽 목록. 지금 보는 묶음에 큰 점을 둔다. 업데이트 기록에는 없다 */
if ($("toc")) {
  const parts = [...document.querySelectorAll(".part")];
  $("toc").innerHTML = parts.map(p => `<a href="#${p.id}"${p.hidden ? " hidden" : ""}>${p.querySelector("h2").textContent}</a>`).join("");
  const links = [...$("toc").children];
  $("toc").addEventListener("click", e => { const a = e.target.closest("a"); if (!a) return; e.preventDefault(); parts[links.indexOf(a)].scrollIntoView({ block: "start", behavior: Motion.scroll() }); });  // 주소를 바꾸면 「뒤로」가 이 화면 안에서 맴돈다
  const mark = () => { const end = scrollY + innerHeight > document.documentElement.scrollHeight - 4 && scrollY > 0, at = end ? parts.length - 1 : Math.max(0, parts.findLastIndex(p => !p.hidden && p.getBoundingClientRect().top < 160)); links.forEach((a, i) => i === at ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")); };
  addEventListener("scroll", mark, { passive: true });
  mark();
}

const day = d => `${+d.slice(0, 4) === new Date().getFullYear() ? "" : `${+d.slice(0, 4)}년 `}${+d.slice(5, 7)}월 ${+d.slice(8, 10)}일`;
const today = () => fetch("https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/dashboard/today.json", { cache: "no-cache" }).then(r => r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)));
return { leave, day, today, time: d => `${day(d.갱신)} ${d.갱신.slice(11, 16)}` };
})();
