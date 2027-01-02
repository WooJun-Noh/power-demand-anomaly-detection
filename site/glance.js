"use strict";
/* 첫 화면의 「한눈에」. 내일의 네 칸만 먼저 보이고, 나머지는 누르면 나온다. 칸마다 제 경계와 제 「오늘」을 갖는다. 지난 값의 가는 선이 오늘의 점까지 오고, 거기서 내일로 굵은 선이 꺾인다.
   값과 오를지 내릴지는 analyst/glance.py가 정한다. 색(오름 빨강, 내림 파랑)은 방향을 맞혀 온 기록이 있는 것(믿음 「또렷」)에만 칠한다. 나머지는 회색이고, 방향을 모르는 것은 범위만 펼친다 */
const Glance = (() => {
const NEAR = { 경기: "서울", 강원: "서울", 세종: "대전", 충북: "대전", 충남: "대전", 전북: "광주", 전남: "광주", 경북: "대구", 경남: "부산" };  // 기온을 여덟 도시만 내므로 가까운 곳의 것을 이름과 함께 보인다
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v, d = 0) => v.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/^-(0(\.0+)?)$/, "$1").replace("-", "−");
const last = t => (t.charCodeAt(t.length - 1) - 0xac00) % 28 > 0;  // 받침이 있는지
const day = k => { const t = new Date(`${k}T00:00Z`); return `${t.getUTCMonth() + 1}월 ${t.getUTCDate()}일 ${"일월화수목금토"[t.getUTCDay()]}요일`; };
const after = k => new Date(Date.parse(k) + 864e5).toISOString().slice(0, 10);
const say = (v, r) => `${num(r.백 || r.단위 === "MW" ? Math.round(v / 100) * 100 : v, r.자리)}${r.단위}`;
/* 곳마다 다른 것은 내 동네(없으면 서울)의 것을 고른다 */
function here(r, home) {
  if (!r.곳) return r;
  const c = home && [home.side, NEAR[home.side]].find(k => r.곳[k]) || "서울", at = r.곳[c] ? c : Object.keys(r.곳)[0];
  return { ...r, ...r.곳[at], 어디: at };
}
const word = r => r.믿음 === "모름" ? "모름" : r.말 === 0 ? "비슷" : `${r.말 > 0 ? "오름" : "내림"}${r.믿음 === "조금" ? " 쪽" : ""}`;
const tone = r => r.믿음 === "또렷" && r.말 ? r.말 > 0 ? "up" : "down" : r.믿음 === "모름" ? "dim" : r.말 ? "weak" : "flat";
/* 맨 위의 큰 값과 한 문장 */
function head(g, home) {
  const rows = g.내일.map(r => here(r, home)), pick = (w, end) => {
    const a = rows.filter(r => word(r) === w).map(r => r.이름.replace("값", "").replace("전기 ", ""));
    const b = a.includes("휘발유") && a.includes("경유") ? [...a.filter(x => !/유$/.test(x)), "기름값"] : a;
    return b.length ? `${b.join(", ")}${last(b[b.length - 1]) ? "은" : "는"} ${end}` : "";
  };
  const t = [pick("오름", "오르고"), pick("내림", "내리고"), pick("비슷", "오늘과 비슷하고")].filter(Boolean).join(", ");
  return { title: "내일", big: day(after(g.오늘)).replace(/ (?=.요일)/, " "), line: `${t.replace(/오르고$/, "오를").replace(/내리고$/, "내릴").replace(/비슷하고$/, "비슷할")} 것으로 봅니다.`, ai: false };
}
/* 한 칸의 그림. 왼쪽은 지난 값, 짧은 세로줄이 오늘이고 바로 아래의 오늘 값으로 이어진다. 그 오른쪽이 앞날이다 */
const NOW_AT = .5;  // 오늘의 자리. home.css의 .gl .was-at과 같아야 한다
function picture(r, w, h) {
  const g = r.그림, old = g ? g.지난.slice(0, -1) : r.지난, now = g ? g.지난[g.지난.length - 1] : r.오늘, to = g ? g.앞[g.앞.length - 1] : [r.내일, r.내일 - r.폭, r.내일 + r.폭];
  const x0 = w * NOW_AT, x1 = w - 9, all = [...old, now, ...to].filter(v => v != null), lo = Math.min(...all), hi = Math.max(...all), X = i => 2 + i / old.length * (x0 - 2), Y = v => 9 + (hi - v) / (hi - lo || 1) * (h - 18), p = v => v.toFixed(1);
  let d = "", pen = 0;
  [...old, now].forEach((v, i) => { if (v == null) { pen = 0; return; } d += `${pen ? "L" : "M"}${p(X(i))} ${p(Y(v))}`; pen = 1; });
  const fan = g ? [[x0, now, now], ...g.앞.map((a, i) => [x0 + (x1 - x0) * (i + 1) / g.앞.length, a[1], a[2]]).filter(a => a[1] != null)] : [[x0, now, now], [x1, to[1], to[2]]];
  const go = r.믿음 === "모름" ? "" : `<path class="go" pathLength="1" d="M${p(x0)} ${p(Y(now))}L${p(x1)} ${p(Y(to[0]))}"/><circle class="end" cx="${p(x1)}" cy="${p(Y(to[0]))}" r="5"/>`;
  return `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><path class="ax" d="M${p(x0)} ${p(Y(now))}V${h}"/><path class="fan" d="M${fan.map(a => `${p(a[0])} ${p(Y(a[2]))}`).join("L")}L${[...fan].reverse().map(a => `${p(a[0])} ${p(Y(a[1]))}`).join("L")}Z"/><path class="was" d="${d}"/>${go}<circle class="now" cx="${p(x0)}" cy="${p(Y(now))}" r="3.5"/></svg>`;
}
/* 지표 하나가 한 칸이다(우준 1/2 「그래프의 경계도 없고 … 초미세먼지의 그래프가 2,3번째 그래프가 다 그걸 가리키는 듯한」). 이름과 오를지 내릴지는 제 그림 바로 위에, 오늘과 내일의 값은 그림의 두 점 바로 아래에 둔다. 맞힌 비율은 아래의 접은 표에 있다 */
function line(r) {
  const far = !!r.그림, k = r.기록, way = word(r), name = r.어디 ? `${r.어디} ${r.이름}` : r.이름, then = far ? r.앞.replace(/쯤$/, "") : say(r.내일, r), now = far ? r.지금 : say(r.오늘, { ...r, 단위: "", 백: r.단위 === "MW" }), at = far ? r.지금때 ? [r.지금때.replace(/\(.*/, ""), "다음 석 달"] : ["지금", "석 달 뒤"] : [r.앞때, r.뒷때];
  const read = `${name}. ${far ? "석 달쯤 뒤" : r.뒷때} ${way}. ${far ? `${r.지금때 || "지금"} ${r.지금}, ${r.끝} ${r.앞}` : `${r.앞때} ${num(r.오늘, r.자리)}${r.단위}, ${r.뒷때} ${num(r.내일, r.자리)}${r.단위}`}. ${k ? `지난 예상은 방향을 ${k.맞힘}% 맞혔습니다.` : "맞혀 온 기록이 적습니다."}`;
  return `<li><a href="#${esc(r.길)}" class="${tone(r)}" aria-label="${esc(read)}"><span class="nm">${esc(name)}</span><b>${way}</b><i></i><span class="was-at">${now}<small>${at[0]}</small></span><span class="to">${then}<small>${at[1]}</small></span></a></li>`;
}
const FIRST = ["낮 기온", "초미세먼지", "휘발유값", "전력 사용"];  // 열자마자 보일 것. 나머지(경유값, 전기 도매가격)는 그 분야의 갈래와 아래의 표에 있다
const board = rows => `<ul>${rows.map(line).join("")}</ul>`;
let open = false;  // 석 달 뒤를 펼쳐 두었는지. 새 값이 와서 다시 그려도 그대로 둔다
function draw(el, m) {
  const gap = Math.round((Date.parse(after(m.of.오늘)) - Date.parse(new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date()))) / 864e5), when = ["오늘", "내일"][gap] || "";  // 날이 바뀌고 새 자료가 오기 전에는 그 「내일」이 오늘이다
  const g = m.of, was = when === "내일" ? "오늘" : "전날", date = day(after(g.오늘)), some = g.내일.filter(r => FIRST.includes(r.이름)), near = (some.length ? some : g.내일).map(r => ({ ...here(r, Prefs.home), 앞때: was, 뒷때: when || "그날" }));
  const far = g.뒤.filter(r => r.믿음 !== "모름"), dim = g.뒤.filter(r => r.믿음 === "모름").map(r => r.이름.replace(/ 100$| 500$| 한 돈$/, "").replace("1달러", "달러"));
  el.innerHTML = `<div class="glance"><section class="gl"><h2>${when ? `${when}, ${date.split(" ").pop()}` : date}</h2>${board(near)}<p class="note">예상이라 틀릴 수 있고, 매매 권유가 아닙니다.</p></section>${g.뒤.length ? `<details class="gl"${open ? " open" : ""}><summary>주가, 금리, 집값은 석 달 뒤로 보기</summary>${far.length ? board(far) : ""}<p class="note">${far.some(r => r.믿음 === "조금") ? "회색은 맞혀 온 기록이 모자라 믿기 어려운 것입니다. " : ""}${dim.length ? `${esc(dim.join(", "))}${last(dim[dim.length - 1]) ? "은" : "는"} 오를지 내릴지 알 수 없습니다.` : ""}</p></details>` : ""}</div>`;
  const paint = (box, rows, still) => {
    const all = [...box.querySelectorAll("i")], size = all.map(i => [i.clientWidth, i.clientHeight]);
    all.forEach((i, n) => { i.innerHTML = picture(rows[n], ...size[n]); });
    if (still || !Motion.on()) return;
    /* 처음 보일 때 한 번, 오늘에서 내일로 선이 꺾이며 나온다 */
    all.forEach((i, n) => {
      const a = i.querySelector(".go"), b = i.querySelector(".end"), wait = 180 + 60 * n, how = { duration: 420, delay: wait, easing: "cubic-bezier(.2, .75, .25, 1)", fill: "backwards" };
      if (!a) return;
      a.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], how);
      b.animate([{ opacity: 0 }, { opacity: 1 }], { ...how, duration: 160, delay: wait + 300 });
    });
  };
  paint(el.querySelector("section"), near, el.classList.contains("still"));
  const more = el.querySelector("details");
  if (!more) return;
  if (open) paint(more, far, true);
  more.addEventListener("toggle", () => { if (more.open === open) return; open = more.open; if (open) paint(more, far); });  // 접혀 있는 동안은 폭을 잴 수 없어 펼칠 때 그린다
}
return { head, draw, here, word };
})();
