"use strict";
/* 오늘의 발견. 받은 자료를 모두 훑어 찾은 평소와 다른 일(analyst/finds → data 브랜치 dashboard/finds.json)을 첫 화면 맨 위에서 근거 그래프와 함께 말한다.
   맨 앞의 하나만 펼쳐 보이고 나머지는 접어 둔다. 오늘 찾은 것이 없으면 없다고 밝히고 가장 최근의 것을 날짜와 함께 둔다. 자료를 받지 못하면 자리째 비운다 */
const Finds = (() => {
const URL_FINDS = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/dashboard/finds.json", MOST = 8;
const box = document.getElementById("finds");
let had = "";

const nf = (v, d) => (d != null ? v.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d }) : Math.abs(v) >= 100 ? v.toLocaleString("ko-KR", { maximumFractionDigits: 0 }) : v.toLocaleString("ko-KR", { maximumFractionDigits: Math.abs(v) < 10 ? 2 : 1 })).replace("-", "−");
const unit = u => (/^(호|명|건|곳|포인트)$/.test(u) || /^[a-z]/i.test(u) && u !== "mm" ? " " : "") + u;
const keep = t => tie(esc(t)).replace(/(\d(?:년|개월)) (?=\d+개월|만에|이후)/g, "$1\u00a0").replace(/(?<=[가-힣])\((?=[\d−-])/g, "\u2060(");  // 「10개월 만에」와 「3월 4일(1,778원)」이 줄에서 갈라지지 않게
const at = t => t.length === 7 ? `${t.slice(0, 4)}년 ${+t.slice(5)}월` : `${t.slice(0, 4) === TODAY.slice(0, 4) ? "" : `${t.slice(0, 4)}년 `}${+t.slice(5, 7)}월 ${+t.slice(8)}일`;
const time = t => Date.parse(t.length === 7 ? `${t}-01` : t);

/* 근거 그래프. 지금의 높이로 그은 점선이 마지막으로 이만했던 때까지 이어진다. 그 사이에 선이 점선을 넘지 않는 것이 「몇 년 만에」의 근거다 */
function plot(el, g, source) {
  const z = Prefs.scale, W = Math.max(260, el.clientWidth / z), H = W > 480 ? 208 : 172, v = g.값, T = g.때.map(time), n = v.length, now = g.짚은, was = g.그때;
  const up = v[now] >= (Math.max(...v) + Math.min(...v)) / 2, top = up ? 26 : 8, low = up ? 26 : 46, dd = g.자리, span = Math.max(...v) - Math.min(...v) || 1, lo = Math.min(...v), hi = Math.max(...v);
  const step = [1, 2, 5].flatMap(a => [.01, .1, 1, 10, 100, 1e3, 1e4, 1e5, 1e6].map(b => a * b)).sort((a, b) => a - b).find(s => span / s <= 4.2) || span;
  const Y = [];
  for (let y = Math.ceil(lo / step - 1e-9) * step; y <= hi + 1e-9; y += step) Y.push(+y.toFixed(4));
  const L = Math.max(...Y.map(y => nf(y).length)) * 7.4 + 10, R = 8;
  const x = i => L + (T[i] - T[0]) / (T[n - 1] - T[0] || 1) * (W - L - R), y = a => top + (hi - a) / (hi - lo || 1) * (H - top - low - 10) + 5;
  let s = Y.map(a => `<line x1="${L}" x2="${W - R}" y1="${y(a)}" y2="${y(a)}" stroke="${a === 0 && lo < 0 ? "var(--edge)" : "var(--grid)"}"/><text x="${L - 8}" y="${y(a) + 4.5}" text-anchor="end">${nf(a)}</text>`).join("");
  const from = was == null ? L : x(was), P = v.map((a, i) => `${x(i).toFixed(1)} ${y(a).toFixed(1)}`).join("L");
  s += `<line x1="${from}" x2="${x(now)}" y1="${y(v[now])}" y2="${y(v[now])}" stroke="var(--edge)" stroke-width="1.5" stroke-dasharray="2 4"/><path class="flow" d="M${P}" fill="none" stroke="var(--ink)" stroke-width="${n > 90 ? 1.7 : 2.2}" stroke-linejoin="round" stroke-linecap="round"/>`;
  const dot = (i, r) => `<circle class="pop" cx="${x(i)}" cy="${y(v[i])}" r="${r}" fill="${i === now ? "var(--ink)" : "var(--bg)"}" stroke="${i === now ? "var(--bg)" : "var(--ink)"}" stroke-width="2"/>`;
  const name = i => `${at(g.때[i])} ${nf(v[i], dd)}${unit(g.단위)}`, wide = t => [...t].reduce((a, c) => a + (/[가-힣]/.test(c) ? 13 : 8.2), 0);
  const tag = (i, end) => { const t = name(i), w = wide(t), a = end ? "end" : x(i) - w / 2 < L ? "start" : "middle"; return `<text class="nm" x="${end ? W - R + 4 : a === "start" ? Math.max(L - 4, x(i) - 6) : x(i)}" y="${y(v[i]) + (up ? -12 : 22)}" text-anchor="${a}">${t}</text>`; };
  if (was != null) s += dot(was, 4.5);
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

/* 근거 글 · 그래프 · 이어서 할 일 둘(물어보기, 그 갈래로 가기) */
function fill(el, f, title) {
  el.innerHTML = `<div>${title ? `<p class="say">${keep(f.제목)}</p>` : ""}<p class="why">${keep(f.글)}</p><div class="acts"><button type="button" class="ask-it">${esc(f.물음)}</button><button type="button" class="go-it">「${esc(f.갈래.split("/")[1])}」 보기</button></div></div><div class="plot"></div><div class="got" hidden></div>`;
  el.classList.add("one");
  el.querySelector(".ask-it").addEventListener("click", e => { const a = el.querySelector(".got"); e.target.disabled = true; a.hidden = false; Ask.show(a, f.물음, mine); });
  el.querySelector(".go-it").addEventListener("click", () => { pickTopic(...f.갈래.split("/")); (View.wide.matches ? $("view") : $("tabs")).scrollIntoView({ block: "start", behavior: Motion.scroll() }); });
  el.draw = () => plot(el.querySelector(".plot"), f.그래프, f.출처);
  el.draw();
}
const day = f => dayGap(f.날) === 0 ? "오늘" : dayName(f.날);

/* 맨 앞의 것과, 접어 둘 나머지. 동네를 정한 사람에게는 그 동네의 것을 나머지의 맨 앞에 둔다 */
function sort(d) {
  const h = Prefs.home, side = h && h.side, keys = h ? [h.name, side, ...(/^(광주|전남)$/.test(side) ? ["전남광주"] : [])] : [];
  const all = [...d.오늘, ...d.요즘], near = [...new Set(keys)].flatMap(k => d.동네[k] || []), seen = new Set();
  const today = all.filter(f => dayGap(f.날) === 0), rest = [...all.slice(1).filter(f => today.includes(f)), ...near, ...all.slice(1)];
  const lead = all[0] || near[0];
  if (lead) seen.add(lead.열쇠);
  return { lead, fresh: today.length > 0, near, rest: rest.filter(f => !seen.has(f.열쇠) && seen.add(f.열쇠)).slice(0, MOST) };
}
function draw(d) {
  const { lead, fresh, near, rest } = sort(d), many = Number(d["훑은 수"]).toLocaleString("ko-KR"), key = JSON.stringify([lead, rest, fresh, many]);
  if (key === had) return;
  if (had && box.querySelector("details[open], .got:not([hidden])")) return;  // 읽는 중이면 그대로 둔다
  had = key;
  box.hidden = false;
  box.classList.remove("wait");
  const head = fresh ? `자료 ${many}가지를 살펴 찾았습니다.` : lead ? `자료 ${many}가지를 살폈지만 오늘은 새로 찾은 것이 없습니다. 아래는 ${near.includes(lead) ? "내 동네에서 이어지고 있는 일입니다." : `${day(lead)}${/일$/.test(day(lead)) ? "에" : ""} 찾은 것입니다.`}` : `자료 ${many}가지를 살폈습니다. 평소와 크게 다른 것은 없습니다.`;
  box.innerHTML = `<h2><b>오늘의 발견</b>${head}</h2>`;
  if (!lead) return;
  const one = document.createElement("div");
  box.append(one);
  fill(one, lead, true);
  Motion.play(one.querySelector(".chart"));
  if (!rest.length) return;
  const more = document.createElement("details");
  more.className = "rest";
  more.innerHTML = `<summary>다른 발견 ${rest.length}개</summary>${rest.map(f => `<details class="row"><summary>${keep(f.제목)}<small>${near.includes(f) ? "내 동네" : `${day(f)} 찾음`}</small></summary><div class="in"></div></details>`).join("")}`;
  more.querySelectorAll(".row").forEach((r, i) => r.addEventListener("toggle", () => { if (r.open && !r.done) { r.done = true; fill(r.lastElementChild, rest[i]); Motion.play(r.querySelector(".chart")); } }));
  box.append(more);
}
let last = null;
const load = () => take(URL_FINDS).then(([d]) => { last = d; draw(d); }).catch(() => { if (!last) box.hidden = true; });
let width = innerWidth;
const again = () => box.querySelectorAll(".one").forEach(e => { if (e.draw && e.offsetWidth) e.draw(); });
addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; again(); } });
Prefs.on(() => { if (last) { draw(last); again(); } });
return { load };
})();
