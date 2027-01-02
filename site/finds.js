"use strict";
/* 오늘의 발견. 받은 자료를 모두 훑어 찾은 평소와 다른 일(analyst/finds → data 브랜치 dashboard/finds.json)을 근거 그래프와 함께 말한다.
   넓은 컴퓨터에서는 오른쪽 자리에 두고, 그보다 좁으면 맨 위에 한 줄로 두었다가 누르면 펼친다(우준 12/31 「맨 위에 생각보다 크게 있어서」).
   오늘 찾은 것이 없으면 없다고 밝히고 최근의 것을 날짜와 함께 둔다. 자료를 받지 못하면 자리째 비운다 */
const Finds = (() => {
const URL_FINDS = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/dashboard/finds.json", MOST = 7;
const box = document.getElementById("finds");
let had = "";

const nf = (v, d) => (d != null ? v.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d }) : Math.abs(v) >= 100 ? v.toLocaleString("ko-KR", { maximumFractionDigits: 0 }) : v.toLocaleString("ko-KR", { maximumFractionDigits: Math.abs(v) < 10 ? 2 : 1 })).replace("-", "−");
const unit = u => (/^µg/.test(u) ? "" : /^(호|명|건|곳|포인트)$/.test(u) || /^[a-z]/i.test(u) && u !== "mm" ? " " : "") + u;
const keep = t => tie(esc(t)).replace(/(\d(?:년|개월)) (?=\d+개월|만에|이후)/g, "$1\u00a0").replace(/(?<=[가-힣])\((?=[\d−-])/g, "\u2060(");  // 「10개월 만에」와 「3월 4일(1,778원)」이 줄에서 갈라지지 않게
const at = t => t.length === 7 ? `${t.slice(0, 4)}년 ${+t.slice(5)}월` : `${t.slice(0, 4) === TODAY.slice(0, 4) ? "" : `${t.slice(0, 4)}년 `}${+t.slice(5, 7)}월 ${+t.slice(8)}일`;
const time = t => Date.parse(t.length === 7 ? `${t}-01` : t);

/* 근거 그래프. 지금의 높이로 그은 점선이 마지막으로 이만했던 때까지 이어진다. 그 사이에 선이 점선을 넘지 않는 것이 「몇 년 만에」의 근거다.
   하루 소식은 기록을 따지지 않으므로 점선 없이, 견준 두 값(앞 → 짚은)에 점을 찍고 값은 선에 겹치지 않게 맨 위에 적는다 */
function plot(el, g, source) {
  const z = Prefs.scale, W = Math.max(260, el.clientWidth / z), H = W > 480 ? 208 : 172, v = g.값, T = g.때.map(time), n = v.length, now = g.짚은, was = g.그때, old = g.앞;
  const up = old != null || v[now] >= (Math.max(...v) + Math.min(...v)) / 2, top = up ? 26 : 8, low = up ? 26 : 46, dd = g.자리, span = Math.max(...v) - Math.min(...v) || 1, lo = Math.min(...v), hi = Math.max(...v);
  const step = [1, 2, 5].flatMap(a => [.01, .1, 1, 10, 100, 1e3, 1e4, 1e5, 1e6].map(b => a * b)).sort((a, b) => a - b).find(s => span / s <= 4.2) || span;
  const Y = [];
  for (let y = Math.ceil(lo / step - 1e-9) * step; y <= hi + 1e-9; y += step) Y.push(+y.toFixed(4));
  const L = Math.max(...Y.map(y => nf(y).length)) * 7.4 + 10, R = 8;
  const x = i => L + (T[i] - T[0]) / (T[n - 1] - T[0] || 1) * (W - L - R), y = a => top + (hi - a) / (hi - lo || 1) * (H - top - low - 10) + 5;
  let s = Y.map(a => `<line x1="${L}" x2="${W - R}" y1="${y(a)}" y2="${y(a)}" stroke="${a === 0 && lo < 0 ? "var(--edge)" : "var(--grid)"}"/><text x="${L - 8}" y="${y(a) + 4.5}" text-anchor="end">${nf(a)}</text>`).join("");
  const from = was == null ? L : x(was), P = v.map((a, i) => `${x(i).toFixed(1)} ${y(a).toFixed(1)}`).join("L");
  s += `${old == null ? `<line x1="${from}" x2="${x(now)}" y1="${y(v[now])}" y2="${y(v[now])}" stroke="var(--edge)" stroke-width="1.5" stroke-dasharray="2 4"/>` : ""}<path class="flow" d="M${P}" fill="none" stroke="var(--ink)" stroke-width="${n > 90 ? 1.7 : 2.2}" stroke-linejoin="round" stroke-linecap="round"/>`;
  const dot = (i, r) => `<circle class="pop" cx="${x(i)}" cy="${y(v[i])}" r="${r}" fill="${i === now ? "var(--ink)" : "var(--bg)"}" stroke="${i === now ? "var(--bg)" : "var(--ink)"}" stroke-width="2"/>`;
  const name = i => `${at(g.때[i])} ${nf(v[i], dd)}${unit(g.단위)}`, wide = t => [...t].reduce((a, c) => a + (/[가-힣]/.test(c) ? 13 : 8.2), 0);
  const tag = (i, end) => { const t = name(i), w = wide(t), a = end ? "end" : x(i) - w / 2 < L ? "start" : "middle"; return `<text class="nm" x="${end ? W - R + 4 : a === "start" ? Math.max(L - 4, x(i) - 6) : x(i)}" y="${old != null ? 12 : y(v[i]) + (up ? -12 : 22)}" text-anchor="${a}">${t}</text>`; };
  if (was != null || old != null) s += dot(was ?? old, 4.5);
  s += dot(now, 5);
  const w = was == null ? 0 : wide(name(was)), gap = was != null && Math.max(L - 4 + w, x(was) + w / 2) + 14 < W - R + 4 - wide(name(now));  // 자리가 모자라면 그때의 값은 글(「2022년 12월(38%) 이후」)에만 둔다
  s += tag(now, true) + (gap ? tag(was) : "");
  const a = g.때[0], b = g.때[n - 1], label = t => t.length === 7 || T[n - 1] - T[0] > 4e10 ? `${t.slice(0, 4)}년 ${+t.slice(5, 7)}월` : at(t);
  s += `<text x="${L}" y="${H - 5}">${label(a)}</text><text x="${W - R}" y="${H - 5}" text-anchor="end">${label(b)}</text>`;
  el.innerHTML = `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(g.이름)} 그래프. ${was == null ? "" : `${name(was)}, `}${name(now)}">${s}<line class="x" y1="${Math.max(0, top - 6)}" y2="${H - low}" stroke="var(--edge)" visibility="hidden"/></svg><div class="tip" hidden></div></div><p class="unit">${esc(g.이름)}${g.단위 ? `(${esc(g.단위)})` : ""}. 출처: ${esc(source)}</p>`;
  const svg = el.querySelector(".chart > svg"), tip = el.querySelector(".tip"), cross = svg.querySelector(".x");
  const show = e => {
    const r = svg.getBoundingClientRect(), px = (e.clientX - r.left) / r.width * W;
    let i = 0;
    for (let k = 1; k < n; k++) if (Math.abs(x(k) - px) < Math.abs(x(i) - px)) i = k;
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
    tip.innerHTML = `${at(g.때[i])}<br><b>${nf(v[i], dd)}${unit(g.단위)}</b>`;
    tip.hidden = false;
    const q = x(i) / W * r.width;
    tip.style.left = Math.max(0, q > r.width / 2 ? q - tip.offsetWidth - 10 : q + 10) + "px";
  };
  svg.addEventListener("pointermove", show); svg.addEventListener("pointerdown", show);
  svg.addEventListener("pointerleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
}

/* 근거 글 · 그래프 · 이어서 할 일 둘(물어보기, 그 갈래로 가기). 오른쪽 자리는 좁으므로 거기서 물은 것의 답은 넓은 가운데에 편다 */
function fill(el, f) {
  Ask.ours(f.물음);
  el.innerHTML = `<p class="why">${keep(f.글)}</p><div class="plot"></div><div class="acts"><button type="button" class="ask-it">${esc(f.물음)}</button><button type="button" class="go-it">「${esc(f.갈래.split("/")[1])}」 보기</button></div><div class="got" hidden></div>`;
  el.querySelector(".ask-it").addEventListener("click", e => {
    rest();
    if (rail.matches) return mine(f.물음);
    const a = el.querySelector(".got"); e.target.disabled = true; a.hidden = false; Ask.show(a, f.물음, mine);
  });
  el.querySelector(".go-it").addEventListener("click", () => { rest(); pickTopic(...f.갈래.split("/")); (View.wide.matches ? $("view") : $("tabs")).scrollIntoView({ block: "start", behavior: Motion.scroll() }); });
  plot(el.querySelector(".plot"), f.그래프, f.출처);
}
const day = f => dayGap(f.날) === 0 ? "오늘" : dayName(f.날);

/* 보일 차례. 오늘 찾은 것, 하루 소식(어제 평소보다 크게 움직인 것), 고른 동네의 것, 지난 두 주의 것 순서다. 하루 소식은 날마다 바뀌고, 이틀이 넘은 것은 보이지 않는다 */
function sort(d) {
  const h = Prefs.home, side = h && h.side, keys = h ? [h.name, side, ...(/^(광주|전남)$/.test(side) ? ["전남광주"] : [])] : [];
  const all = [...d.오늘, ...d.요즘], near = [...new Set(keys)].flatMap(k => d.동네[k] || []), seen = new Set();
  const today = all.filter(f => dayGap(f.날) === 0);
  return { fresh: today.length > 0, near, list: [...today, ...(d.소식 || []).filter(f => dayGap(f.날) >= -1), ...near, ...all].filter(f => !seen.has(f.열쇠) && seen.add(f.열쇠)).slice(0, MOST) };
}

/* 하나씩 차례로 펼친다. 직접 고르거나 멈추면 그대로 두고, 읽는 중(포인터나 초점이 안에 있을 때)이거나 화면을 내려 다른 것을 볼 때는 기다린다.
   움직임을 줄인 사람에게는 저절로 넘기지 않는다. 휴대폰에서는 접힌 한 줄의 글만 바뀐다 */
const wide = matchMedia("(min-width: 1280px)"), calm = () => !!document.querySelector(".view.glanced"), rail = { get matches() { return wide.matches && !calm(); } }, PACE = [12, 8, 5];  // 하나를 보이는 초: 느리게 · 보통 · 빠르게(설정)
const PLAY = '<svg width="14" height="16" viewBox="0 0 14 16" aria-hidden="true"><path d="M1 1l12 7-12 7z" fill="currentColor"/></svg>', STOP = '<svg width="14" height="16" viewBox="0 0 14 16" aria-hidden="true"><path d="M1 1h4v14H1zM9 1h4v14H9z" fill="currentColor"/></svg>';
let items = [], spot = 0, held = false, timer = 0, over = false;
const open = () => rail.matches || box.classList.contains("open");
const going = () => !held && !Prefs.calm && items.length > 1;
function face() {
  const b = box.querySelector(".play");
  if (!b) return;
  b.hidden = items.length < 2 || !rail.matches;
  b.innerHTML = going() ? STOP : PLAY;
  b.setAttribute("aria-label", going() ? "차례로 넘기기 멈춤" : "차례로 넘기기");
}
function wait() {
  clearTimeout(timer);
  if (going()) timer = setTimeout(() => {
    const busy = calm() || document.hidden || over || box.contains(document.activeElement) && document.activeElement.matches(":focus-visible") || scrollY > innerHeight / 2 || !rail.matches && open();
    if (!busy) turn((spot + 1) % items.length);
    wait();
  }, (PACE[Prefs.get("pace")] || PACE[1]) * 1000);
}
function rest() { held = true; clearTimeout(timer); face(); }
function turn(i, first) {
  spot = i;
  box.querySelectorAll(".says > span").forEach((e, k) => { e.classList.toggle("on", k === i); e.setAttribute("aria-hidden", String(k !== i)); });
  const all = box.querySelectorAll(".list > li"), change = () => all.forEach((li, k) => {
    const on = k === i && open(), el = li.lastElementChild;
    li.classList.toggle("on", on);
    li.firstElementChild.setAttribute("aria-expanded", String(on));
    el.hidden = !on;
    if (!on) el.replaceChildren();
    else if (!el.firstChild) { fill(el, items[k]); if (!first) Motion.enter([el]); Motion.play(el.querySelector(".chart")); }
  });
  first ? change() : Motion.glide(all, change);  // 앞의 것이 접히고 다음 것이 펼쳐지며 줄이 한꺼번에 튀지 않게
  const li = rail.matches && box.querySelector(".list > .on");  // 낮은 화면에서는 오른쪽 자리가 따로 밀리므로, 펼친 것이 보이게 민다
  if (li && !first) { const top = li.offsetTop, end = top + li.offsetHeight; box.scrollTo({ top: end > box.scrollTop + box.clientHeight || top < box.scrollTop ? Math.max(0, Math.min(top - 12, end - box.clientHeight + 24)) : box.scrollTop, behavior: Motion.scroll() }); }
}
function draw(d) {
  const { fresh, near, list } = sort(d), many = Number(d["훑은 수"]).toLocaleString("ko-KR"), key = JSON.stringify([list, fresh, many]);
  if (key === had) return;
  if (had && (box.classList.contains("open") || box.querySelector(".got:not([hidden])"))) return;  // 읽는 중이면 그대로 둔다
  const was = items[spot];
  had = key;
  items = list;
  box.hidden = false;
  box.classList.remove("wait");
  const when = f => f.소식 ? `하루 소식, ${f.때} 값` : near.includes(f) ? "내 동네" : `${day(f)} 찾음`, name = f => f.소식 ? "하루 소식" : near.includes(f) ? "내 동네" : dayGap(f.날) === 0 ? "오늘의 발견" : "최근 발견";
  const head = !list.length ? `자료 ${many}가지를 살폈습니다. 평소와 크게 다른 것은 없습니다.` : fresh ? `자료 ${many}가지를 살펴 찾았습니다.` : `자료 ${many}가지를 살폈지만 오늘은 새로 찾은 것이 없습니다.`;
  box.innerHTML = `${list.length ? `<button type="button" class="line" aria-expanded="false" aria-controls="findsAll"><span class="says">${list.map(f => `<span><b>${name(f)}</b> <i>${keep(f.짧게 || f.제목)}</i></span>`).join("")}</span><svg viewBox="0 0 14 8" aria-hidden="true"><path d="M1 1l6 6 6-6"/></svg></button>` : ""}
    <div class="all" id="findsAll"><div class="cap"><h2>오늘의 발견</h2><button type="button" class="play"></button></div><p class="how">${head}</p>
    <ol class="list">${list.map(f => `<li><button type="button" aria-expanded="false"><span>${keep(f.제목)}</span><small>${when(f)}</small></button><div class="in" hidden></div></li>`).join("")}</ol></div>`;
  const line = box.querySelector(".line");
  if (line) line.addEventListener("click", () => { const on = box.classList.toggle("open"); line.setAttribute("aria-expanded", String(on)); turn(spot); if (!on) wait(); });
  box.querySelector(".play").addEventListener("click", () => { if (going()) return rest(); held = false; face(); if (going()) { turn((spot + 1) % items.length); wait(); } else turn((spot + 1) % items.length); });
  box.querySelectorAll(".list > li > button").forEach((b, i) => b.addEventListener("click", () => { rest(); if (i !== spot || !b.parentElement.classList.contains("on")) turn(i); }));
  if (list.length) turn(Math.max(0, was ? list.findIndex(f => f.열쇠 === was.열쇠) : 0), true);
  face();
  wait();
}
box.addEventListener("pointerenter", e => { over = e.pointerType === "mouse"; });
box.addEventListener("pointerleave", () => { over = false; });
let last = null;
const load = () => take(URL_FINDS).then(([d]) => { last = d; draw(d); }).catch(() => { if (!last) box.hidden = true; });
/* 폭이나 글자 크기가 바뀌면 펼친 것의 그래프를 다시 그린다. 답을 펼쳐 둔 것은 그래프만 바꾼다 */
let width = innerWidth;
const again = () => { if (!items.length) return; const p = box.querySelector(".in:not([hidden]) .plot"); if (p && open()) plot(p, items[spot].그래프, items[spot].출처); else turn(spot, true); face(); };
addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; again(); } });
Prefs.on(() => { if (last) { draw(last); again(); wait(); } });
/* 첫 화면과 다른 갈래를 오갈 때 자리(아래의 한 줄과 오른쪽)가 바뀐다 */
const fit = () => { if (!items.length) return; box.classList.remove("open"); const b = box.querySelector(".line"); if (b) b.setAttribute("aria-expanded", "false"); turn(spot, true); face(); };
return { load, fit };
})();
