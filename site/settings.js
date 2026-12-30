"use strict";
/* 설정 화면(settings.html). 고르는 동안은 이 화면에서만 입어 보고(Prefs.draft), 「저장」을 누르면 저장하고 보던 화면으로 돌아간다. 「뒤로」나 브라우저의 뒤로 가기, Esc로 나가면 저장하지 않는다. 고르면 실제로 바뀌는 것만 둔다 */
(() => {
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
Prefs.draft();
/* 여럿 가운데 하나를 고르는 자리: 열쇠 → [[값, 적을 말]] */
const PICKS = {
  theme: [["auto", "기기대로"], ["light", "밝게"], ["dark", "어둡게"]],
  size: [[1, "보통"], [1.125, "크게"], [1.25, "더 크게"]],
  motion: [["auto", "기기대로"], ["less", "줄이기"]],
  pace: [[0, "느리게"], [1, "보통"], [2, "빠르게"]],
  intro: [[true, "켬"], [false, "끔"]]
};
// 첫 화면의 갈래. analyst/ask/ready.py의 QUESTIONS와 같아야 한다(tests/test_settings.py)
const TREE = {
  "전기": ["사용량", "도매가격", "발전원", "요금", "전기차"],
  "집값": ["매매", "전월세", "대출", "청약", "앞으로"],
  "경제": ["주가지수", "회사 주가", "환율", "금", "금리", "기름값", "장바구니", "일과 물가"],
  "날씨": ["예보", "지난 날씨", "미세먼지", "해 뜨는 때", "특보와 자외선"],
  "동네": ["인구", "출생", "가게와 일자리", "역과 학교", "병원과 안전", "밤과 휴일", "예산"],
  "지금": ["붐비는 곳", "차와 자전거", "공항", "도서관과 민원실"],
  "예상": ["내일과 이번 주", "몇 달 뒤", "맞힌 기록"]
};
const rows = [...document.querySelectorAll("[data-pick]")];
for (const row of rows) choices(row, row.dataset.pick, PICKS[row.dataset.pick], v => save(row.dataset.pick, v));
function choices(row, k, all, f) {
  const box = document.createElement("div");
  box.className = "choose";
  box.setAttribute("role", "radiogroup");
  box.setAttribute("aria-label", row.querySelector("h3").textContent);
  box.style.setProperty("--n", all.length);
  box.innerHTML = all.map(([, t], i) => `<label><input type="radio" name="${k}" value="${i}">${t}</label>`).join("") + "<i></i>";
  box.addEventListener("change", e => f(all[+e.target.value][0]));
  row.append(box);
}
$("open").innerHTML = '<option value="">전기, 사용량</option>' + Object.entries(TREE).map(([a, subs]) => `<optgroup label="${a}">${subs.map(b => `${a}/${b}`).filter(p => p !== "전기/사용량").map(p => `<option value="${p}">${p.replace("/", ", ")}</option>`).join("")}</optgroup>`).join("");
$("open").addEventListener("change", () => save("open", $("open").value));
$("clear").addEventListener("click", () => { asking++; how = ""; found(""); Prefs.reset(); fill(); });
const save = (k, v) => Prefs.set(k, v);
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
document.querySelector(".gear").addEventListener("click", e => e.preventDefault());  // 이미 설정 화면이다
$("save").addEventListener("click", () => { if (Prefs.save()) leave(); else $("said").textContent = "이 브라우저가 저장을 막아 두어 저장하지 못했습니다."; });
addEventListener("keydown", e => { if (e.key === "Escape" && !e.isComposing && e.target.tagName !== "SELECT" && !(e.target.id === "q" && e.target.value)) leave(); });

/* 내 동네. 고르기 목록의 이름은 where.json의 것이고, 화면에는 「전남광주」를 광주와 전남으로 나누어 적는다 */
const HOWS = [["", "전국"], ["pick", "직접 고르기"], ["here", "현재 위치"]], WHY = {
  no: "브라우저가 위치를 막아 두었습니다. 브라우저의 사이트 설정에서 허용하시거나, 동네를 직접 골라 주세요.",
  lost: "위치를 찾지 못했습니다. 동네를 직접 골라 주세요.",
  out: "우리나라 밖으로 잡혔습니다. 동네를 직접 골라 주세요."
};
let how = Prefs.get("how"), kept = how, all = null, asking = 0;  // how: 지금 고른 법. 직접 고르기만 누르고 아직 동네를 고르지 않은 때가 있어 저장한 것과 따로 둔다
choices($("how"), "how", HOWS, choose);
const found = t => { $("found").textContent = t; };
async function choose(v) {
  const me = ++asking;
  how = v;
  found("");
  if (v === "") { save("town", ""); return save("how", ""); }
  if (v === "pick") { if (Prefs.get("town")) save("how", "pick"); return fill(); }
  found("위치를 확인하고 있습니다.");
  fill();
  const r = await Where.find();
  if (me !== asking) return;  // 기다리는 사이에 다른 것을 골랐다
  if (r.why) { how = "pick"; if (Prefs.get("town")) save("how", "pick"); found(WHY[r.why]); return fill(); }
  save("how", "here");
  save("town", r.town);
  found(r.rough ? "위치가 정확하지 않을 수 있습니다. 다르면 직접 골라 주세요." : "");
}
const list = () => Where.load().then(t => { all = t.시군구.map(n => [n, Prefs.place(n)]); fill(); }, () => found("동네 목록을 받지 못했습니다. 잠시 뒤에 다시 열어 보세요."));
const options = (first, names) => `<option value="">${first}</option>` + names.map(([v, t]) => `<option value="${v}">${t}</option>`).join("");
function gus(side) {
  const L = side ? all.filter(([, p]) => p.side === side) : [];
  $("gu").innerHTML = options("시, 군, 구", L.map(([n, p]) => [n, p.gu || p.side]));
  $("gu").disabled = !L.length;
  return L;
}
$("sido").addEventListener("change", () => { asking++; found(""); const L = gus($("sido").value); if (L.length === 1) { $("gu").value = L[0][0]; pick(); } });
$("gu").addEventListener("change", pick);
function pick() {
  if (!$("gu").value) return;
  save("town", $("gu").value);  // 이름을 먼저 바꿔야 고르는 칸이 앞의 동네로 돌아가지 않는다
  how = "pick";
  save("how", "pick");
  found("");
}
function place() {
  const box = $("how").lastElementChild, at = HOWS.findIndex(h => h[0] === how), home = Prefs.home;
  box.querySelectorAll("input")[at].checked = true;
  box.style.setProperty("--at", at);
  $("pick").hidden = !how;
  if (!how) { $("sido").value = ""; $("gu").innerHTML = ""; return; }
  if (!all) return void list();
  if (!$("sido").options.length) $("sido").innerHTML = options("시도", [...new Set(all.map(([, p]) => p.side))].map(s => [s, s]));
  if (home && $("gu").value !== Prefs.get("town")) { $("sido").value = home.side; gus(home.side); $("gu").value = Prefs.get("town"); }
  else if (!$("sido").value) gus("");
}
/* 고른 것을 화면에 맞춘다. 다른 탭에서 바꾼 것도 따라온다 */
function fill() {
  for (const row of rows) {
    const k = row.dataset.pick, at = Math.max(0, PICKS[k].findIndex(p => p[0] === Prefs.get(k))), box = row.lastElementChild;
    box.querySelectorAll("input")[at].checked = true;
    box.style.setProperty("--at", at);
  }
  if (Prefs.get("how") !== kept) how = kept = Prefs.get("how");
  place();
  $("open").value = Prefs.get("open");
  $("clear").disabled = Prefs.plain();
  $("save").disabled = !Prefs.edited;
}
Prefs.on(fill);
fill();

/* 앱 설치. 설치할 수 있는 브라우저에서만 보인다. 아이폰은 단추로 설치할 수 없어 방법을 적는다. 이미 앱이면 없다 */
const app = () => { $("app").hidden = !App.can && !App.how; $("app").classList.toggle("text", !!App.how); $("install").hidden = !App.can; $("steps").hidden = !App.how; $("steps").textContent = App.how; };
$("install").addEventListener("click", App.prompt);
App.install(app);
app();

/* 컴퓨터 화면의 왼쪽 목록. 지금 보는 묶음에 큰 점을 둔다 */
const parts = [...document.querySelectorAll(".part")];
$("toc").innerHTML = parts.map(p => `<a href="#${p.id}">${p.querySelector("h2").textContent}</a>`).join("");
const links = [...$("toc").children];
$("toc").addEventListener("click", e => { const a = e.target.closest("a"); if (!a) return; e.preventDefault(); parts[links.indexOf(a)].scrollIntoView({ block: "start", behavior: Motion.scroll() }); });  // 주소를 바꾸면 「뒤로」가 이 화면 안에서 맴돈다
const mark = () => { const end = scrollY + innerHeight > document.documentElement.scrollHeight - 4 && scrollY > 0, at = end ? parts.length - 1 : Math.max(0, parts.findLastIndex(p => p.getBoundingClientRect().top < 160)); links.forEach((a, i) => i === at ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")); };
addEventListener("scroll", mark, { passive: true });
mark();

/* 자료마다 언제 것인지. [이름, 꺼내는 법, 출처] */
const day = d => `${+d.slice(0, 4) === new Date().getFullYear() ? "" : `${+d.slice(0, 4)}년 `}${+d.slice(5, 7)}월 ${+d.slice(8, 10)}일`, month = m => `${m.slice(0, 4)}년 ${+m.slice(5)}월`;
const WHEN = [
  ["전력 사용", d => `${day(d.수요.시각)} ${+d.수요.시각.slice(11, 13)}시`, "한국전력거래소"],
  ["전기 도매가격", d => day(d.가격.실제.날짜), "한국전력거래소"],
  ["아파트 실거래가", d => `${day(d.집값["마지막 거래"])} 거래`, "국토교통부"],
  ["오피스텔과 빌라 월세", d => day(d.월세.날), "국토교통부"],
  ["주가지수", d => `${day(d.주가.코스피.날)} 종가`, "금융위원회, 한국거래소"],
  ["환율", d => day(d.생활.환율.날), "한국수출입은행"],
  ["은행 금리", d => d.금리.때, "한국은행"],
  ["기름값", d => day(d.생활.기름값.날), "한국석유공사 오피넷"],
  ["물가", d => d.통계.물가.때, "국가데이터처"],
  ["지난 날씨", d => day(d.날씨.날.at(-1)[0]), "기상청"],
  ["인구", d => month(d.동네.달.인구), "행정안전부"],
  ["가게", d => month(d.동네.달.가게), "소상공인시장진흥공단"],
  ["일자리", d => month(d.동네.달.일자리), "국민연금공단"],
  ["태어난 아기", d => `${d.생활.출생.해}년 ${d.생활.출생.달}월`, "국가데이터처"],
  ["예산", d => `${d.예산.해}년`, "지방재정365"]
];
fetch("https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/dashboard/today.json", { cache: "no-cache" }).then(r => r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))).then(d => {
  $("fresh").textContent = `${day(d.갱신)} ${d.갱신.slice(11, 16)}`;
  $("when").innerHTML = WHEN.map(([n, f, by]) => { let t; try { t = f(d); } catch { return ""; } return `<li><span>${n}<small>${by}</small></span><b>${esc(t)}</b></li>`; }).join("");
}).catch(e => { $("fresh").textContent = `자료를 불러오지 못했습니다(${e.message}). 잠시 뒤에 새로 고쳐 보세요.`; });
})();
