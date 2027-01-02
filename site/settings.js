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
  intro: [[true, "켬"], [false, "끔"]],
  ai: [["off", "끔"], ["on", "켬"]]  // 아직 묻지 않았으면 맨 앞의 「끔」으로 보인다
};
// 첫 화면의 갈래. analyst/ask/ready.py의 QUESTIONS와 같아야 한다(tests/test_settings.py)
const TREE = {
  "예상": ["한눈에", "내일과 이번 주", "몇 달 뒤", "모든 지표", "맞힌 기록"],
  "지금": ["붐비는 곳", "차와 자전거", "공항", "도서관과 민원실"],
  "날씨": ["예보", "특보와 자외선", "미세먼지", "해 뜨는 때", "지난 날씨"],
  "전기": ["사용량", "도매가격", "발전원", "요금", "전기차"],
  "경제": ["주가지수", "미국 증시", "회사 주가", "ETF", "환율", "금", "기름값", "장바구니", "금리", "일과 물가"],
  "집값": ["매매", "전월세", "앞으로", "대출", "청약"],
  "동네": ["축제와 장날", "밤과 휴일", "인구", "출생", "가게와 일자리", "역과 학교", "병원과 안전", "예산"]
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
$("open").innerHTML = '<option value="">예상, 한눈에</option>' + Object.entries(TREE).map(([a, subs]) => `<optgroup label="${a}">${subs.map(b => `${a}/${b}`).filter(p => p !== "예상/한눈에").map(p => `<option value="${p}">${p.replace("/", ", ")}</option>`).join("")}</optgroup>`).join("");
$("open").addEventListener("change", () => save("open", $("open").value));
$("clear").addEventListener("click", () => { asking++; how = ""; found(""); Prefs.reset(); fill(); });
const save = (k, v) => Prefs.set(k, v);
document.querySelector(".gear").addEventListener("click", e => e.preventDefault());  // 이미 설정 화면이다
$("save").addEventListener("click", () => { if (Prefs.save()) Aside.leave(); else $("said").textContent = "이 브라우저가 저장을 막아 두어 저장하지 못했습니다."; });

/* 내 동네. 고르기 목록의 이름은 where.json의 것이고, 화면에는 「전남광주」를 광주와 전남으로 나누어 적는다 */
const HOWS = [["", "전국"], ["pick", "직접 고르기"], ["here", "현재 위치"]], WHY = {
  no: App.own ? "위치를 쓰도록 허용되어 있지 않습니다. 기기의 설정에서 Siriusnaut의 위치를 허용하시거나, 동네를 직접 골라 주세요." : "브라우저가 위치를 막아 두었습니다. 브라우저의 사이트 설정에서 허용하시거나, 동네를 직접 골라 주세요.",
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

/* 고르던 중에 자료 출처를 보고 「뒤로」로 돌아오면 고르던 것을 이어 간다. 다른 길로 다시 열면 버린다 */
const HELD = "siriusnautTrial";
$("sources").addEventListener("click", () => { try { if (Prefs.edited) sessionStorage[HELD] = JSON.stringify(Prefs.trial); } catch { } });
addEventListener("pageshow", e => { try {
  const held = JSON.parse(sessionStorage[HELD] || "{}"), back = e.persisted || performance.getEntriesByType("navigation")[0].type === "back_forward";
  sessionStorage.removeItem(HELD);
  if (back) for (const k in held) Prefs.set(k, held[k]);
} catch { } });

/* 앱 설치. 설치할 수 있는 브라우저에서만 보인다. 아이폰은 단추로 설치할 수 없어 방법을 적는다. 이미 앱이면 없다 */
const app = () => { $("app").hidden = !App.can && !App.how; $("app").classList.toggle("text", !!App.how); $("install").hidden = !App.can; $("steps").hidden = !App.how; $("steps").textContent = App.how; };
$("install").addEventListener("click", App.prompt);
App.install(app);
app();

/* AI 확인. 서버가 열려 있을 때만 보인다 */
Check.server().then(to => { $("ai").hidden = document.querySelector('.toc a[href="#ai"]').hidden = !to; if (to && location.hash === "#ai") $("ai").scrollIntoView(); });

/* 자료를 마지막으로 새로 받은 때 */
Aside.today().then(d => { $("fresh").textContent = Aside.time(d); }, e => { $("fresh").textContent = `자료를 불러오지 못했습니다(${e.message}). 잠시 뒤에 새로 고쳐 보세요.`; });
})();
