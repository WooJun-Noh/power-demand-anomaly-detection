"use strict";
/* 「내 아침」 화면(morning.html). 적을 말과 값은 morning.js가 고르고, 여기서는 동네를 고르게 하고 그린다. */
(() => {
const $ = id => document.getElementById(id), esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
let got = null, why = "", kept = false, next = null, drawn = "";  // next: 내일을 볼지. 고르지 않았으면 때에 따라 정한다

/* 하루의 기온. 앞날의 선을 옅게 깔고, 아래에 네 때의 비나 눈 확률을 놓는다. 글자가 늘 같은 크기이게 폭을 재서 그린다 */
function chart(s, box) {
  const W = Math.max(260, box.clientWidth), k = Prefs.scale, a = s.선, b = s.앞선, all = [...a, ...b || []].filter(v => v != null), low = Math.min(...all), high = Math.max(...all), span = Math.max(6, high - low), T = 34 * k, H = 150, R = 58 * k, X = h => 4 + h / 24 * (W - 8), Y = v => T + (high - v) / span * H;
  const path = v => { const p = v.map((t, i) => t == null ? null : [X(i * 3), Y(t)]).filter(Boolean); return p.map(([x, y], i) => i ? `C${(p[i - 1][0] + x) / 2} ${p[i - 1][1]} ${(p[i - 1][0] + x) / 2} ${y} ${x} ${y}` : `M${x} ${y}`).join(""); };
  const lo = a.indexOf(Math.min(...a)), hi = a.indexOf(Math.max(...a)), B = T + H + 36 * k, end = x => x < 30 ? "start" : x > W - 30 ? "end" : "middle";
  const mark = (i, up) => `<circle class="pop" cx="${X(i * 3)}" cy="${Y(a[i])}" r="4.5" fill="var(--c)"/><text class="deg val" x="${X(i * 3)}" y="${Y(a[i]) + (up ? -12 : 13 + 13 * k)}" text-anchor="${end(X(i * 3))}">${Math.round(a[i]) || 0}도</text>`;
  const wet = s.날씨.비, day = s.해, parts = Morning.PARTS.map((n, i) => {
    const x = X(i * 6), w = X(6) - X(0), v = wet && wet[i];
    return `<text class="part" x="${x + w / 2}" y="${B + 22 * k}" text-anchor="middle">${n}</text>${v == null ? "" : `<rect x="${x + 3}" y="${B + 32 * k}" width="${w - 6}" height="5" fill="var(--soft)"/><rect class="bar" x="${x + 3}" y="${B + 32 * k}" width="${(w - 6) * v / 100}" height="5" fill="var(--c)" style="transform-origin:${x + 3}px 0"/><text x="${x + w / 2}" y="${B + 42 * k + 13 * k}" text-anchor="middle"${v >= 40 ? ' style="fill:var(--ink);font-weight:600"' : ""}>${v < 5 ? "5% 아래" : `${Math.round(v / 5) * 5}%`}</text>`}`;
  }).join("");
  const sun = day ? `<line x1="${X(day[0] / 60)}" x2="${X(day[1] / 60)}" y1="${B}" y2="${B}" stroke="var(--ink)" stroke-width="3"/>` : "";
  const now = s.오늘 ? Morning.clock().hour : 0, at = now / 3, j = Math.floor(at), here = now && a[j + 1] != null ? a[j] + (a[j + 1] - a[j]) * (at - j) : null;
  const hhmm = v => `${Math.floor(v / 60)}시 ${v % 60}분`;
  box.innerHTML = `<div class="legend"><span><svg width="20" height="8"><path d="M0 4H20" stroke="var(--c)" stroke-width="3"/></svg>${s.오늘 ? "오늘" : "내일"} 기온</span>${b ? `<span><svg width="20" height="8"><path d="M0 4H20" stroke="var(--faint)" stroke-width="2"/></svg>${s.앞}</span>` : ""}${day ? `<span><svg width="20" height="8"><path d="M0 4H20" stroke="var(--ink)" stroke-width="3"/></svg>해가 떠 있는 때</span>` : ""}</div>
<svg viewBox="0 0 ${W} ${B + R + 4}" height="${B + R + 4}" role="img" aria-label="${esc(`${s.날} 기온은 가장 낮을 때 ${Math.round(a[lo]) || 0}도, 가장 높을 때 ${Math.round(a[hi]) || 0}도입니다.${wet ? ` 비나 눈이 올 확률은 ${Morning.PARTS.map((n, i) => wet[i] == null ? "" : `${n} ${Math.round(wet[i])}%`).filter(Boolean).join(", ")}입니다.` : ""}`)}">
<line x1="${X(0)}" x2="${X(24)}" y1="${B}" y2="${B}" stroke="var(--rail)"/>${sun}${b ? `<path d="${path(b)}" fill="none" stroke="var(--faint)" stroke-width="2"/>` : ""}<path class="flow" d="${path(a)}" fill="none" stroke="var(--c)" stroke-width="3" stroke-linecap="round"/>
${here == null ? "" : `<line x1="${X(now)}" x2="${X(now)}" y1="${Y(here)}" y2="${B}" stroke="var(--edge)" stroke-dasharray="2 3"/>`}${mark(hi, true)}${lo === hi ? "" : mark(lo, false)}${parts}</svg>
<p class="note">막대는 비나 눈이 올 확률입니다.${day ? ` 해는 ${hhmm(day[0])}에 뜨고 ${hhmm(day[1])}에 집니다.` : ""}</p>`;
}
const rows = list => `<dl class="rows">${list.map(r => `<div><dt>${esc(r.이름)}</dt><dd class="v">${esc(r.값)}</dd><dd class="m">${esc(r.차 || "")}</dd>${r.글 ? `<dd class="g">${esc(r.글)}</dd>` : ""}</div>`).join("")}</dl>`;
function draw() {
  const town = Prefs.get("town"), box = $("sheet"), home = Prefs.home;
  $("pick").hidden = !!town;
  box.hidden = !town;
  $("days").hidden = $("town").hidden = !town;
  if (!town) { $("bell").hidden = true; return choose(); }
  $("town").innerHTML = `<b>${esc(home.name)}</b><a href="settings.html#place">바꾸기</a>`;
  const say = t => { box.innerHTML = `<h1>${t}</h1>`; };
  if (!got) return why ? say(`자료를 받지 못했습니다. 연결을 확인하고 다시 열어 주세요.`) : null;
  const now = Morning.clock(), auto = Morning.start(now) !== now.day, late = next ?? auto, day = Morning.shift(now.day, late ? 1 : 0), s = Morning.sheet(got.m, town, day, { ...got, now });
  $("days").querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-pressed", String(!!i === late)));
  if (!s) return say(`${late ? "내일" : "오늘"}의 예보를 아직 받지 못했습니다. 잠시 뒤에 다시 열어 주세요.`);
  const key = JSON.stringify(s), first = drawn === "";
  if (key === drawn) return;
  drawn = key;
  const word = late ? "내일" : "오늘", made = new Date(Date.parse(got.m["만든 때"]) + 9 * 36e5), old = kept || now.at - Date.parse(got.m["만든 때"]) > 12 * 36e5;
  box.innerHTML = `<p class="date">${s.날}</p>${s.특보.map(w => `<p class="warn">${esc(home.gu || home.name)}에 ${w.때 ? `${esc(w.이름.replace(/ ?예비특보$/, ""))} 예비특보가 있습니다. ${esc(w.때.replace(/\(.*\)/, "").replace(/(\d+)월 0?(\d+)일/, (_, a, b) => `${+a}월 ${+b}일`))}부터입니다.` : `${esc(w.이름)}가 내려져 있습니다.`}${w.곳 ? ` 구역은 ${esc(w.곳)}입니다.` : ""}</p>`).join("")}<h1>${s.제목.split(/(?<=,) /).map(t => `<span>${esc(t)}</span>`).join(" ")}</h1>${s.챙길.length ? `<p class="take">${esc(s.챙길.join(" "))}</p>` : ""}<p class="ask-bell" id="toBell" hidden><a href="#bell">아침마다 알림으로 받기</a></p>
<div class="halves"><div class="sky" id="sky"></div><div><h2>${s.앞}보다</h2>${rows(s.표)}</div>
<div>${s.소식.length || s.발견.length ? `<h2>${late ? "내일" : "오늘"} 알아 둘 것</h2><ul class="news">${s.소식.map(t => `<li>${esc(t)}</li>`).join("")}${s.발견.map(f => `<li>${esc(f.제목)}${f.글 ? `<span class="note">${esc(f.글)}</span>` : ""}</li>`).join("")}</ul>` : ""}</div><div>${s.값.length ? `<h2>기름값과 시장</h2>${rows(s.값)}` : ""}</div></div>
<p class="note base">${old ? "새 자료를 받지 못해 앞서 받은 값을 보여 드립니다. " : ""}날씨는 직접 만든 모델이 ${made.getUTCMonth() + 1}월 ${made.getUTCDate()}일 ${made.getUTCHours()}시까지의 자료로 낸 예상입니다.${late ? "" : s.앞잼 ? " 어제는 실제로 잰 값입니다." : " 어제의 실제 값이 아직 다 들어오지 않아, 어제 냈던 예상과 비교했습니다."}</p>`;
  chart(s, $("sky"));
  bell();
  if (first) Motion.play($("sky"));
}

/* 아침 알림 켜고 끄기. 받을 시각은 바꾸는 대로 저장한다 */
const SAY = { no: "알림을 허용하지 않아 켜지 못했습니다.", fail: "지금은 켜지 못했습니다. 잠시 뒤에 다시 눌러 주세요." };
const KEEPS = "서버에는 알림을 보낼 주소와 시각만 저장하고, 끄면 지웁니다. 어느 동네인지는 보내지 않습니다.";
let bellNow = "", gone = true, asked = location.hash === "#bell";  // asked: 설정에서 켜고 끄러 왔는지
async function bell() {
  const st = await Bell.state(), box = $("ring"), at = +Prefs.get("bell") || 420, link = $("toBell");
  $("bell").hidden = st === "none" && !asked || !Prefs.get("town");
  if (asked && !$("bell").hidden) { asked = false; setTimeout(() => $("bell").scrollIntoView({ behavior: "instant" })); }
  if (link) link.hidden = st !== "off" && st !== "home";
  if (bellNow === st + at) return;
  bellNow = st + at;
  const times = `<select id="at" aria-label="알림을 받을 시각">${Bell.TIMES.map(t => `<option value="${t}"${t === at ? " selected" : ""}>아침 ${Bell.say(t)}</option>`).join("")}</select>`;
  box.innerHTML = st === "home" ? `<p>아이폰과 아이패드에서는 홈 화면에 추가한 뒤에 알림을 받을 수 있습니다. ${esc(App.how)}</p>`
    : st === "none" ? "<p>이 기기에서는 알림을 받을 수 없습니다. 휴대폰의 크롬이나 삼성 인터넷, 컴퓨터의 크롬이나 엣지에서 열어 보세요.</p>"
    : st === "blocked" ? "<p>이 기기에서 Siriusnaut의 알림을 막아 두었습니다. 기기나 브라우저의 설정에서 알림을 허용하고 다시 열어 주세요.</p>"
    : `<p>${st === "on" ? "매일 아침 이 화면의 첫머리를 알림으로 보내 드립니다." : "비와 추위, 특보처럼 먼저 알아야 할 것을 아침마다 알림으로 보내 드립니다."}</p><div class="set">${times}<button class="line" id="turn" type="button">${st === "on" ? "알림 끄기" : "알림 켜기"}</button></div><p class="note">${KEEPS}</p>`;
  const act = async (f, done) => {
    box.querySelectorAll("select, button").forEach(e => { e.disabled = true; });
    $("rung").textContent = "";
    let why = "fail";
    try { why = await f() || ""; } catch { }
    bellNow = "";
    await bell();
    $("rung").textContent = why ? SAY[why] : done();
  };
  const t = $("turn"), pick = $("at");
  if (!t) return;
  t.addEventListener("click", () => st === "on" ? act(async () => { gone = await Bell.off(); }, () => `껐습니다. 서버에 저장한 것${gone ? "도 지웠습니다" : "은 내일 아침에 지워집니다"}.`) : act(() => Bell.on(+pick.value), () => `켰습니다. 방금 첫 알림을 보냈고, 앞으로는 매일 아침 ${Bell.say(+Prefs.get("bell"))}에 보냅니다.`));
  pick.addEventListener("change", () => { if (st === "on") act(() => Bell.on(+pick.value), () => `매일 아침 ${Bell.say(+Prefs.get("bell"))}에 보냅니다.`); });
}

/* 동네 고르기. 저장하는 것은 설정 화면의 「내 동네」와 같다 */
const WHY = { no: "위치 사용을 허용하지 않아 찾지 못했습니다. 위에서 직접 골라 주세요.", lost: "위치를 찾지 못했습니다. 위에서 직접 골라 주세요.", out: "가까운 동네를 찾지 못했습니다. 위에서 직접 골라 주세요." };
let list = null;
const options = (first, names) => `<option value="">${first}</option>` + names.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("");
const keep = (town, how) => { Prefs.set("how", how); Prefs.set("town", town); };
async function choose() {
  if (list) return;
  try { list = (await Where.load()).시군구.map(n => [n, Prefs.place(n)]); } catch { $("found").textContent = "동네 목록을 받지 못했습니다. 잠시 뒤에 다시 열어 보세요."; return; }
  $("sido").innerHTML = options("시도", [...new Set(list.map(([, p]) => p.side))].map(s => [s, s]));
}
$("sido").addEventListener("change", () => {
  const L = list.filter(([, p]) => p.side === $("sido").value);
  if (L.length === 1) return keep(L[0][0], "pick");
  $("gu").innerHTML = options("시, 군, 구", L.map(([n, p]) => [n, p.gu]));
  $("gu").disabled = !L.length;
});
$("gu").addEventListener("change", () => $("gu").value && keep($("gu").value, "pick"));
$("here").addEventListener("click", async () => {
  $("found").textContent = "위치를 확인하고 있습니다.";
  const r = await Where.find();
  $("found").textContent = r.why ? WHY[r.why] : "";
  if (r.town) keep(r.town, "here");
});
$("days").addEventListener("click", e => { const b = e.target.closest("button"); if (b) { next = b === $("days").lastElementChild; draw(); } });

async function load() {
  try { kept = false; got = await Morning.load(async u => { const r = await fetch(u, { cache: "no-cache" }); if (u === Morning.FILES.m) kept = App.kept(r); return r; }); why = ""; } catch (e) { why = e.message; }
  draw();
}
let wide = innerWidth;
addEventListener("resize", () => { if (innerWidth !== wide) { wide = innerWidth; drawn = drawn && " "; draw(); } });
Prefs.on(() => { drawn = drawn && " "; draw(); });
App.again(load);
draw();
load();
Where.follow();
})();
