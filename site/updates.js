"use strict";
/* 업데이트 기록(updates.html). 기록은 PR이 합쳐질 때마다 site/updates.py가 만들어 updates 브랜치에 올린다. 글은 PR 제목 그대로다 */
(() => {
const $ = id => document.getElementById(id), put = (tag, text, ...kids) => { const e = document.createElement(tag); if (text) e.textContent = text; e.append(...kids); return e; };
const FIRST = 8, PULL = "https://github.com/WooJun-Noh/power-demand-anomaly-detection/pull/";
const near = d => ["오늘", "어제"][Math.round((new Date().setHours(0, 0, 0, 0) - new Date(`${d}T00:00`)) / 864e5)] || Aside.day(d);
const week = d => "일월화수목금토"[new Date(`${d}T00:00`).getDay()];
const row = ([n, title]) => { const a = put("a", "", put("span", title), put("small", `#${n}`)); a.href = PULL + n; return put("li", "", a); };
const fold = (name, items) => put("details", "", put("summary", name), put("ul", "", ...items.map(row)));

/* 달라진 것은 여덟 가지까지 펼쳐 두고, 나머지와 고친 것, 자료 수집처럼 화면에 보이지 않는 일은 접어 둔다 */
function day(d, items) {
  const [news, fixed, back] = [0, 1, 2].map(k => items.filter(i => i[2] === k)), e = put("section", "", put("header", "", put("div", "", put("h2", Aside.day(d)), Object.assign(put("p", `${week(d)}요일, ${items.length}번`), { className: "note" }))));
  const open = news.length > FIRST + 2 ? news.slice(0, FIRST) : news;
  if (open.length) e.append(put("ul", "", ...open.map(row)));
  if (open.length < news.length) e.append(fold(`달라진 것 ${news.length - open.length}가지 더`, news.slice(FIRST)));
  if (fixed.length) e.append(fold(`고친 것 ${fixed.length}가지`, fixed));
  if (back.length) e.append(fold(`자료 수집과 시험 ${back.length}가지`, back));
  e.className = "day";
  return e;
}

/* 기록이 시작된 날(또는 29일 전)부터 오늘까지. 쉰 날도 빈 자리로 둔다 */
function plot(book) {
  const at = Object.keys(book.날).sort(), all = [], end = new Date(), pad = n => String(n).padStart(2, "0");
  for (let t = new Date(`${at[0]}T00:00`); t <= end; t.setDate(t.getDate() + 1)) all.push(`${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`);
  const days = all.slice(-30), count = d => (book.날[d] || []).length, top = Math.max(...days.map(count));
  const bars = days.map(d => { const b = put("span", "", document.createElement("i")); b.style.setProperty("--h", count(d) ? `max(3px, ${count(d) / top * 100}%)` : "0"); b.dataset.d = d; return b; });
  const box = put("div", "", ...bars), said = put("p"), rest = days.findLast(count);
  const tell = d => { for (const b of bars) b.classList.toggle("on", b.dataset.d === d); said.replaceChildren(`${Aside.day(d)} `, put("b", `${count(d)}번`)); };
  box.className = "plot";
  box.setAttribute("role", "img");
  box.setAttribute("aria-label", `${Aside.day(days[0])}부터 날마다 업데이트한 수. 가장 많은 날은 ${Aside.day(days.find(d => count(d) === top))}, ${top}번`);
  for (const t of ["pointerover", "pointerdown"]) box.addEventListener(t, e => { const b = e.target.closest("[data-d]"); if (b) tell(b.dataset.d); });
  box.addEventListener("pointerleave", e => { if (e.pointerType === "mouse") tell(rest); });
  tell(rest);
  $("days").replaceChildren(Object.assign(put("p", "날마다 업데이트한 수"), { className: "note" }), box, said);
}

fetch("https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/updates/updates.json", { cache: "no-cache" }).then(r => r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))).then(book => {
  const [d, t] = book.마지막.split(" ");
  $("said").textContent = `${Aside.day(book.처음)}부터 ${book.수.toLocaleString("ko-KR")}번 업데이트했습니다. 마지막은 ${near(d)} ${t}입니다.`;
  $("list").replaceChildren(...Object.entries(book.날).map(([d, items]) => day(d, items)));
  if (Object.keys(book.날).length) plot(book); else $("days").remove();
  $("rest").hidden = false;
}).catch(e => { $("days").remove(); $("said").textContent = `기록을 불러오지 못했습니다(${e.message}). 잠시 뒤에 새로 고쳐 보세요.`; });
})();
