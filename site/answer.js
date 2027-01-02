"use strict";
/* 질문에 답을 구해 그린다. 첫 화면(index.html)과 질문 화면(site/ask.html)이 함께 쓴다.
   자주 묻는 질문은 수집 실행이 미리 셈해 둔 답(ask/ready.json)을 바로 쓰고, 그 밖은 worker.js가 셈한다. */
const Ask = (() => {
const READY = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/ask/ready.json";
const LIVE = READY.replace("data/ask/ready.json", "now/ready.json");  // 「지금」 질문의 답. 수집 실행이 12분쯤마다 새로 낸다
const SEND = READY.replace("ready.json", "send.json");  // 답하지 못한 질문을 받는 곳의 주소(.github/workflows/asked.yml이 연 뒤에 적는다)
const WORKER = new URL("worker.js", document.currentScript.src), settings = new URL("settings.html", document.currentScript.src).pathname, whatif = settings.replace("settings", "whatif");
// 눌러 볼 질문. 큰 갈래 → 작은 갈래 → 질문. analyst/ask/ready.py의 QUESTIONS와 같아야 한다(tests/test_ask_page.py가 확인)
const ASKS = {
  "예상": {
    "한눈에": ["내일 추워?", "내일 미세먼지 어때?", "내일 전기 얼마나 쓸까?", "내일 도매가격 예측은?", "기름값 지난달보다 내렸어?"],
    "내일과 이번 주": ["내일 전기 얼마나 쓸까?", "내일 도매가격 예측은?", "내일 추워?", "내일 태양광 많이 나올까?", "내일 서울 미세먼지 어때?"],
    "몇 달 뒤": ["인천 집값 앞으로 오를까?", "내년에 아기가 더 많이 태어날까?", "삼성전자 앞으로 어떨까?"],
    "모든 지표": ["기준금리 오를까?", "환율 앞으로 어떻게 될까?", "휘발유값 앞으로 오를까?", "실업률 전망은?", "석 달 뒤 배추값은?"],
    "맞힌 기록": ["어제 예측 맞았어?", "전기 예측은 얼마나 맞아?", "도매가격 예측은 얼마나 맞아?", "기온 예측은 얼마나 맞아?"]},
  "지금": {
    "붐비는 곳": ["지금 홍대 붐벼?", "지금 서울에서 제일 붐비는 곳은?", "강남역은 언제 한산해?", "한강공원 중에 한산한 곳은?"],
    "차와 자전거": ["송도에 빈 충전기 있어?", "수원에 빈 주차장 있어?", "여의도에 자전거 남아 있어?"],
    "공항": ["인천공항 출국장 지금 얼마나 기다려?", "인천공항 주차장 자리 있어?"],
    "도서관과 민원실": ["성남 도서관에 자리 있어?"]},
  "날씨": {
    "예보": ["내일 비 와?", "내일 추워?", "내일 서울 추워?", "주말에 비 와?", "내일 바람 세?", "내일 체감온도는?"],
    "특보와 자외선": ["지금 기상특보 있어?", "오늘 자외선 지수 어때?", "인천에 내려진 특보 있어?", "태풍 와?", "꽃가루 심해?"],
    "미세먼지": ["지금 미세먼지 어때?", "내일 서울 미세먼지 어때?", "내일 서울 오존 어때?", "지난 주말 미세먼지 어땠어?", "이번 달 미세먼지 나쁨인 날 며칠이야?", "미세먼지가 가장 심한 지역은?", "부평구 공기 좋아졌어?", "미세먼지 심한 날 전기 더 써?"],
    "해 뜨는 때": ["내일 해 몇 시에 떠?", "오늘 해 몇 시에 져?", "낮이 가장 긴 날은 언제야?"],
    "지난 날씨": ["어제 날씨 어땠어?", "어제 제일 추운 곳은 어디야?", "작년에 제일 추웠던 날은?", "작년에 제일 더웠던 날은?"]},
  "전기": {
    "사용량": ["오늘 전기 얼마나 쓰고 있어?", "내일 전기 얼마나 쓸까?", "앞으로 일주일 예측은?", "지금 전력 예비율 얼마야?", "작년에 전기 제일 많이 쓴 날은?", "해마다 수요가 늘고 있어?", "작년 여름과 겨울 비교", "추운 날 전기를 더 써?", "전기를 어디에 가장 많이 써?"],
    "도매가격": ["내일 도매가격 예측은?", "SMP가 뭐야?", "해마다 도매가격 추이", "작년과 올해 1월 도매가격 비교"],
    "발전원": ["어제 원자력 비중은?", "내일 태양광 많이 나올까?", "태양광 비중이 늘고 있어?", "원자력이랑 석탄 중에 뭐가 더 많아?", "주말에 석탄 발전 덜 해?", "태양광은 몇 시에 제일 많이 나와?"],
    "요금": ["이번 달 전기 300kWh 썼는데 요금 얼마야?", "1500W 히터 하루 5시간 켜면 전기요금 얼마 나와?", "누진세 몇 kWh부터야?", "전기요금 10만 원이면 몇 kWh 쓴 거야?", "전기장판 하루 8시간 켜면 전기요금 얼마 나와?", "전기요금 아끼는 법 알려줘", "공장 전기는 몇 시가 제일 비싸?"],
    "전기차": ["인천에 전기차 몇 대야?", "전기차가 가장 많은 도시는?", "송도에 빈 충전기 있어?"]},
  "경제": {
    "주가지수": ["코스피 요즘 어때?", "코스닥 요즘 어때?", "코스피 사고팔면 돈 벌 수 있어?"],
    "미국 증시": ["나스닥 얼마야?", "S&P 500 1년 수익률은?", "코스피랑 나스닥 중에 뭐가 더 올랐어?", "나스닥 가장 높았던 날은?", "미국 증시 요즘 어때?"],
    "회사 주가": ["삼성전자 주가 얼마야?", "현대차 주가 어때?", "삼성전자 뉴스 알려줘", "현대차 다음 분기 실적 좋아질까?", "시가총액이 가장 큰 회사는?", "삼성전자 배당 얼마야?", "한국전력 영업이익은?", "영업이익이 가장 많은 회사는?"],
    "ETF": ["순자산이 가장 큰 ETF는?", "KODEX 200 1년 수익률은?", "1년 사이 가장 많이 오른 ETF는?", "반도체 ETF 뭐 있어?", "ETF가 뭐야?", "레버리지 ETF 오래 들고 있어도 돼?"],
    "환율": ["오늘 환율 얼마야?", "엔화 환율 얼마야?", "환율 작년보다 올랐어?"],
    "금": ["금 한 돈 얼마야?", "금값 작년보다 올랐어?", "금값 5년 전보다 얼마나 올랐어?"],
    "기름값": ["부평구에서 제일 싼 주유소는?", "기름값 지난달보다 내렸어?", "경유 얼마야?"],
    "장바구니": ["달걀 한 판 얼마야?", "장바구니 물가 어때?", "요즘 싼 과일 뭐야?", "한 달 전보다 많이 오른 채소는?", "삼겹살 가격 올랐어?", "배추 얼마야?"],
    "금리": ["대출 금리 요즘 몇 퍼센트야?", "기준금리 얼마야?", "예금 금리 올랐어?", "3억 빌리면 한 달 이자 얼마야?", "고정금리랑 변동금리 뭐가 더 낮아?", "한국이랑 미국 금리 차이는?", "저축은행 예금 금리 얼마야?"],
    "일과 물가": ["요즘 실업률 얼마야?", "물가 작년보다 얼마나 올랐어?", "라면값 많이 올랐나?", "작년보다 전기 요금 오른 거야?", "요즘 제일 많이 오른 먹거리는?", "물가가 가장 많이 오른 지역은?", "내년 최저임금 얼마야?", "월급 평균 얼마야?", "연봉 4000이면 실수령 얼마야?", "실업급여 얼마 받아?", "혼자 살면 한 달 생활비 얼마야?", "나라 빚 얼마야?", "실업률이 가장 높은 시도는?"]},
  "집값": {
    "매매": ["인천 집값 요즘 어때?", "서울 34평 아파트 얼마야?", "인천에서 집값이 제일 많이 오른 동은?", "바닷가 집값 싼 도시 어디야?", "많이 오른 동 집값이 계속 올라?", "땅값 많이 올랐어?", "땅값이 가장 많이 오른 시군구는?", "평택 땅값 올랐어?", "미분양이 가장 많은 시군구는?", "평택 미분양 얼마나 돼?", "미분양이 가장 많은 시도는?"],
    "전월세": ["서울 원룸 월세 얼마야?", "원룸 월세 작년보다 올랐어?", "서울에서 월세가 가장 많이 오른 구는?", "인천 전세 얼마야?", "인천에서 전세가율이 높은 구는?", "전세가율이 가장 높은 시도는?", "집을 샀으면 전세보다 나았어?"],
    "앞으로": ["인천 집값 앞으로 오를까?", "서울 집값 앞으로 오를까?", "부평구 집값 앞으로 오를까?"],
    "대출": ["5억 집 사면 한 달에 얼마 갚아?", "송도 아파트 사면 한 달에 얼마 갚아?", "월 150만 원씩 갚으면 얼마까지 빌려?", "3억 빌리면 30년 동안 한 달에 얼마 갚아?", "금리가 1%p 오르면?", "송도 대신 부평에 살면?", "송도에서 전세 대신 집을 사면?", "3억 빌리면 30년 말고 20년 동안 갚으면?", "규제지역 어디야?", "규제하면 집값 떨어져?", "대출 규제 때문에 집값이 내렸어?", "주담대 한도 얼마야?"],
    "청약": ["인천 청약 일정 알려줘", "이번 주 청약 뭐 있어?", "무순위 청약 있어?", "청약 당첨자 발표 언제야?"]},
  "동네": {
    "축제와 장날": ["이번 주말 축제 어디서 해?", "모란시장 장날 언제야?", "산천어축제 언제야?", "부평구에 일요일에 여는 도서관 있어?", "서울에 월요일에 여는 박물관은?", "정선 오일장 언제 서?", "가평에서 가까운 휴양림은?", "강릉 가볼 만한 곳 알려줘"],
    "밤과 휴일": ["부평구에 지금 문 연 약국 있어?", "송도에서 일요일에 하는 소아과는?", "인천에 달빛어린이병원 어디 있어?", "부평구에 공휴일에 여는 약국 있어?", "연수구 밤 10시에 여는 약국 있어?"],
    "인구": ["송도에 사람 얼마나 살아?", "인구가 가장 많이 늘어난 도시는?", "강원도 인구 10년 동안 얼마나 줄었어?", "송도는 어떤 동네야?", "인천에서 아이 키우기 좋은 동네는?", "서울에서 혼자 살기 좋은 동네는?", "인천에서 부모님 모시기 좋은 동네는?", "부평이랑 계양 중에 어디가 살기 나아?", "젊은 사람이 많고 전세가 3억 아래인 동네는?", "월세 싸고 20대 많은 동네는?", "부평구랑 연수구 인구 비교", "맞벌이 부부 얼마나 돼?", "인구가 줄어든 동네는 집값도 내렸어?", "젊은 사람이 가장 많은 동네는?", "1인 가구가 가장 많은 시도는?", "외국인이 가장 많은 시도는?", "사람들이 제일 많이 이사 온 도시는?", "서울 떠나는 사람 어디로 가?", "혼자 사는 사람이 가장 많은 구는?", "빈집이 가장 많은 시군구는?", "경로당이 가장 많은 시군구는?", "부평구 어린이집 몇 개야?"],
    "출생": ["아기가 가장 많이 태어나는 곳은?", "요즘 태어난 아기 많은 구는?", "내년에 아기가 더 많이 태어날까?", "아기 낳으면 얼마 받아?", "출산율이 어떻게 변했어?", "작년에 결혼한 사람 몇 명이야?", "혼인율이 가장 높은 시군구는?", "이혼율 얼마야?"],
    "가게와 일자리": ["인천에서 카페가 제일 많은 동은?", "강남구에 일하는 사람이 몇 명이야?", "고용률이 가장 높은 시군구는?", "일자리가 가장 많은 곳은?", "사업체가 가장 많은 도시는?"],
    "역과 학교": ["인천에서 지하철역 가까운 동네는?", "연수구 초등학교 몇 개야?", "송도에서 가장 가까운 지하철역은?", "서울에서 전세 4억 이하이고 지하철역 가까운 동네는?", "공원이 가장 많은 구는?", "인천에서 소아과 가까운 동네는?"],
    "병원과 안전": ["독감 요즘 유행이야?", "요즘 감기 환자 늘었어?", "인천에 응급실 몇 곳이야?", "송도에서 가장 가까운 응급실은?", "교통사고 사망자가 줄었어?", "교통사고가 가장 많은 시군구는?", "화재가 가장 많은 도시는?", "화재가 가장 많은 시도는?", "의사가 가장 적은 시도는?"],
    "예산": ["부평구 예산 얼마야?", "재정자립도가 가장 높은 시는?", "부평구 복지 예산 얼마야?", "인천에서 예산이 가장 많은 구는?", "부평구랑 연수구 예산 비교", "1인당 예산이 가장 많은 군은?"]}
};
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fx = typeof Motion === "undefined" ? null : Motion;  // 옛 화면이 남아 motion.js 없이 열려도 답은 나오게
// 「화요일(29일)에」 「(-3.8%)입니다」가 괄호 뒤에서 줄이 갈라지지 않게 붙인다
const tie = s => s.replace(/\)(?=[가-힣])/g, ")\u2060").replace(/㎍\/㎥/g, "µg\u2060/\u2060m³").replace(/(\d월|[\d만억천조]) (?=\d+일|원)/g, "$1\u00a0")
  .replace(/(\d[만억조]) (?=\d[\d,]*(?:[만천]|원|명|대|곳|건))/g, "$1\u00a0").replace(/(\d)(?=㎡)/g, "$1\u2060")  // 「2억 5,000만 원」과 「84㎡」도 한 덩이로
  .replace(/([^\s(<>]{6,})(\((?:<[^>]+>|[^()<> ]){1,16}\)\u2060?[^\s<]{2,})/g, (m, a, b) => m.replace(/<[^>]+>/g, "").length > 15 ? `${a}\u200b${b}` : m).replace(/(?<=[가-힣]{8})(?=입니다)/g, "\u200b");  // 띄어 쓴 데가 없는 긴 이름은 괄호 앞에서 줄을 바꾼다. 「반도체TOP10(6.6조 원)입니|다」로 꺾이던 것
const COLORS = ["series-1", "series-2", "base"];
const same = q => q.replace(/[\s?!.~]/g, "");  // 띄어쓰기와 물음표만 다른 질문은 같은 것으로 본다
const ALL = new Set(Object.values(ASKS).flatMap(subs => Object.values(subs)).flat().map(same));
const ours = new Set();  // 이 프로그램이 눌러 보라고 권한 질문. 직접 적은 것이 아니라 AI에게 확인받지 않는다
const today = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date());

// 미리 셈한 답. 날이 바뀌었으면 「오늘」 「어제」가 틀리므로 쓰지 않는다
const load = url => fetch(url, { cache: "no-cache" }).then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
  .then(d => ({ ...d, at: new Map(Object.entries(d["답"]).map(([q, r]) => [same(q), r])) })).catch(() => null);
let ready = load(READY);
// 지금 값은 40분이 지났으면 쓰지 않고 새로 받아 셈한다. 화면을 오래 열어 뒀을 때도 다시 받는다
const fresh = d => d && Date.now() - Date.parse(d["만든 시각"].replace(" ", "T") + ":00+09:00") < 24e5;
let live = null, liveAt = 0;
const now = () => {
  if (!live || Date.now() - liveAt > 6e5) { liveAt = Date.now(); live = load(LIVE); }
  return live.then(d => { const v = fresh(d) ? d : null; off = new Set((v && v["못 함"] || []).map(same)); return v; });
};
let off = new Set();  // 지금 값이 끊겨 답하지 못하는 질문

const FIRST = "계산을 준비하고 있습니다. 처음 한 번은 수십 초 걸릴 수 있습니다.";
let worker = null, tries = 0, seq = 0, made = "", stage = 0, step = FIRST;
let last = "";  // 바로 앞에 답한 질문. 「그럼 모레는?」을 이어 읽는 데 쓴다(analyst/ask/follow.py). 이 화면을 닫으면 사라진다
const jobs = new Map(), watchers = [];  // jobs: 번호 → { q: 질문, done: 답을 받을 함수 }
const OFF = { "됨": false, "답": "인터넷에 연결되어 있지 않아 답하지 못합니다. 연결한 뒤에 다시 물어봐 주세요.", "예시": [] };
const DEAD = { "됨": false, "답": "계산을 준비하지 못했습니다. 인터넷 연결을 확인하고 다시 물어봐 주세요.", "예시": [] };

/* 계산 도구를 받기 시작한다. 질문 칸을 누르면 미리 불러, 적는 동안 기다림을 줄인다. 기다리던 질문이 있으면 함께 넘긴다 */
function warm() {
  if (worker || !navigator.onLine && !App.own) return;
  const w = worker = new Worker(WORKER);
  w.onerror = () => w === worker && fail();
  w.onmessage = ({ data: m }) => {
    if (w !== worker) return;
    if (m.step) { step = m.step; stage = 1; waits(); }
    if (m.ready) { tries = 0; made = m.ready["만든 시각"]; step = "계산하고 있습니다."; stage = 2; waits(); watchers.forEach(f => f(m.ready)); }
    if (m.dead) fail();
    if (m.id) { jobs.get(m.id).done(m.r); jobs.delete(m.id); }
  };
  jobs.forEach((j, id) => w.postMessage({ id, q: j.q, home: j.home, before: j.before }));
}
/* 기다리는 화면. 처음 한 번은 계산 도구와 자료를 받느라 오래 걸리므로 어디까지 왔는지 보인다 */
const STEPS = ["도구 받기", "자료 읽기", "계산하기"];
const waits = () => document.querySelectorAll(".a .wait").forEach(w => {
  w.querySelector("p").textContent = w.dataset.say || step;
  w.querySelectorAll(".steps li").forEach((li, i) => { li.className = i < stage ? "done" : i === stage ? "now" : ""; });
});
const waiting = () => `<div class="wait">${stage < 2 ? `<ol class="steps" aria-hidden="true">${STEPS.map((s, i) => `<li>${s}${i < 2 ? "<i></i>" : ""}</li>`).join("")}</ol>` : ""}<p class="note">${step}</p><div class="sk"></div><div class="sk"></div><div class="sk"></div></div>`;
// 결론에서 가장 중요한 숫자 하나에 밑칠을 한다. 몇 %인지가 있으면 그것, 없으면 단위가 붙은 첫 숫자.
// 「121곳 가운데」 「전체(24.8%)보다」 「3억 원 이하」처럼 답이 아니라 조건인 숫자는 건너뛴다
const TERM = String.raw`(?!\d|[,.]\d|%|[\d,천만억원 ]*\)?\s?(?:가운데|중에|보다|이하|이상|미만|초과|아래|안팎|넘))`;
const PERCENT = new RegExp(String.raw`[+-]?\d[\d,.]*%` + TERM), COUNT = new RegExp(String.raw`[+-]?(?:\d[\d,.]*(?:조|억|만) ?)*\d[\d,.]*(?:MW|원\/kWh|°C|만 ?명|명|자리|곳(?!의)|건|대(?=\s?있)|[조억만천]? ?원)` + TERM);
const PRICED = /얼마(?:야|예요|에요|인가요|임|지|죠|나 해|나 하나요)?\s*[?.!]*$/;  // 값을 물은 것이면 몇 %보다 그 값에
function marked(s, q = "") {
  const m = PRICED.test(q) && COUNT.exec(s) || PERCENT.exec(s) || COUNT.exec(s);
  return m ? `${esc(s.slice(0, m.index))}<mark>${esc(m[0])}</mark>${esc(s.slice(m.index + m[0].length))}` : esc(s);
}
/* 도구를 받다가 끊기면 두 번까지 저절로 다시 받는다. 그래도 안 되면 알리고, 다음 질문 때 처음부터 다시 받는다 */
function fail() {
  worker.terminate();
  worker = null; stage = 0;
  if (++tries < 3) {
    step = "연결이 끊겨 다시 받고 있습니다.";
    waits();
    setTimeout(warm, 1500 * tries);
    return;
  }
  tries = 0; step = FIRST;
  jobs.forEach(j => j.done(DEAD));
  jobs.clear();
}

/* 질문 → [답, 자료를 모은 시각]. before: 바로 앞에 답한 질문 */
async function reply(q, before) {
  const d = await ready, hit = d && d["날"] === today() && d.at.get(same(q)), home = Prefs.get("town"), mine = r => home && r["지역마다"];  // 동네를 정해 두었으면, 지역마다 답이 다른 질문은 새로 셈한다
  if (hit && !mine(hit)) return [hit, d["만든 시각"]];
  let spare = hit && [hit, d["만든 시각"]];  // 계산 도구를 못 받으면 전국의 답이라도 보인다
  if (ALL.has(same(q))) {  // 지금 값의 질문은 12분마다 새로 내는 다른 파일에 있다
    const n = await now(), r = n && n.at.get(same(q));
    if (r && !mine(r)) return [r, n["만든 시각"]];
    if (r) spare = [r, n["만든 시각"]];
  }
  if (!navigator.onLine && stage < 2 && !App.own) return spare || [OFF, ""];  // 계산 도구를 이미 받아 둔 창이면 받아 둔 자료로 답한다
  const id = ++seq;
  const r = await new Promise(done => {
    jobs.set(id, { q, home, before, done });
    if (worker) worker.postMessage({ id, q, home, before }); else warm();
  });
  return r === DEAD && spare ? spare : [r, made];
}

// 지역을 말하지 않아 인천으로 읽었거나 같은 이름 가운데 하나를 골랐다는 알림. 물은 것에는 답했으므로 질문을 보내 달라고 하지 않는다
const PICKED = /(?:[^.]|\.(?=\d))*(?:올해는 이제 막 시작해|값은 아직 나오지 않아|(?:으?로|다고) 보고 답합니다|자료가 따로 없어|만의 자료가 없어|의 자료는 없습니다|따로 나눈 값이 없어|마다의 물가는 없어|이름이 없어|같은 이름이|이름을 넣어|84㎡|앞으로 오를지|지난 기록으로만|이번 주는 오늘 시작해서|까지만 나와 있어 그날만|학교에 다니는 학생을 센|여러 도시에 있어|모두 있어 나란히|전체를 묶은 값은|2026년 7월에|날씨가 좋은지는|살기 좋은지는|걸쳐 있어|나뉘어 있어|들어오지 않아|종합지수는 자료에 없어|새 값이 늦게 들어오고|에서 잰 값은 없어|나오지 않아|가장 최근인|때를 말하지 않아|지역을 말하지 않아|해가 져서|주의보가 내려졌는지는|지역마다의 값은 없어|무엇을 입을지|하루 최저기온으로|싼 스무 곳|관측 지점이 없어|그 도시의 값으로|출근 시간과 퇴근 시간을)[^.]*\.\s*/g;
/* 답하지 못했을 때, 그 질문을 보낼 수 있게 한다. 누르기 전에는 아무것도 보내지 않는다. 받는 곳이 열려 있지 않으면 나오지 않는다 */
const sent = new Set();
let place = null;
async function offer(box, q, wrong = false) {  // wrong: 답은 했는데 틀렸다고 누른 것. 받은 글 앞에 「틀린 답:」을 붙여 가른다
  place = place || fetch(SEND, { cache: "no-cache" }).then(r => r.ok ? r.json() : {}).then(d => d["주소"] || "").catch(() => "");
  const to = await place;
  const say = wrong ? `틀린 답: ${q}` : q;
  if (!to || say.length > 200) return;
  const e = document.createElement("div");
  e.className = "send";
  const done = "질문을 받았습니다. 고맙습니다.";
  if (sent.has(same(q))) e.innerHTML = `<p>${done}</p>`;
  else e.innerHTML = `<p>${wrong ? `보낼 질문: ${esc(q)}<br>` : ""}이 질문을 보내 주시면 다음에는 ${wrong ? "맞게 답하도록" : "답할 수 있게"} 고치는 데 쓰겠습니다. 질문 글과 날짜만 저장하고 90일이 지나면 지웁니다. 이름이나 전화번호가 들어 있다면 보내지 마세요.</p><button type="button">이 질문 보내기</button><p role="status"></p>`;
  const after = box.querySelector(".lead, .next");  // 이어서 물을 것보다 앞에
  after ? after.before(e) : box.append(e);
  if (fx) fx.enter([e]);
  const b = e.querySelector("button");
  if (b) b.addEventListener("click", async () => {
    b.disabled = true;
    const ok = await (App.own ? fetch(`/_send?q=${encodeURIComponent(say)}`) : fetch(to, { method: "POST", body: say, credentials: "omit", referrerPolicy: "no-referrer" })).then(r => r.ok).catch(() => false);
    if (ok) { sent.add(same(q)); e.innerHTML = `<p role="status">${done}</p>`; return; }
    b.disabled = false;
    e.querySelector("[role=status]").textContent = "지금은 보내지 못했습니다. 잠시 뒤에 다시 눌러 주세요.";
  });
}

/* 답한 것에도 틀렸다고 알릴 수 있게 작은 단추를 둔다. 누르면 보낼 글을 먼저 보이고, 거기서 「이 질문 보내기」를 눌러야 보낸다 */
function doubt(box, q) {
  const p = document.createElement("p"), next = box.querySelector(".next");
  p.className = "doubt";
  p.innerHTML = `<button type="button">답이 틀렸나요?</button>`;
  next ? next.before(p) : box.append(p);
  p.firstChild.addEventListener("click", () => { p.remove(); offer(box, q, true); });
}

/* 답이 어느 갈래의 것인지 「큰 갈래/작은 갈래」로. [갈래, 출처, 결론에 든 말(있을 때만)]. 위에서부터 먼저 맞는 것이고, 모르면 빈 글 */
const FIELD = [
  ["", /./, /^20\d\d년을 \d+가지로 돌아봅니다/],  // 여러 갈래를 모은 답은 어느 갈래로도 옮기지 않는다
  ["집값/대출", /실거래가, 한국은행|규제지역|주택시장 안정화 대책/],
  ["동네/병원과 안전", /질병관리청/],
  ["동네/인구", /행정안전부.*소상공인/],
  ["경제/장바구니", /소매가격|축산물품질평가원/], ["경제/금", /일반상품시세/], ["경제/미국 증시", /증권상품시세/, /나스닥 100|S&P 500|다우(?!존스)|필라델피아 반도체|미국의 주가지수/], ["경제/ETF", /증권상품시세/], ["집값/청약", /청약홈/], ["날씨/특보와 자외선", /기상특보|태풍정보|생활기상지수|꽃가루/], ["동네/밤과 휴일", /병의원 찾기/], ["동네/축제와 장날", /문화축제|전통시장표준|도서관표준|박물관미술관|휴양림표준|관광지정보표준/],
  ["전기/요금", /전기요금표/], ["경제/일과 물가", /간이세액표|구직급여|퇴직금/], ["집값/대출", /한국은행/, /갚|빌리는 셈/], ["동네/역과 학교", /버스정류장|초중등학교|도시공원|병의원 및 약국/],
  ["경제/일과 물가", /KOSIS 국가통계포털 지표 · 일과|최저임금위원회|소비자물가조사/], ["경제/금리", /한국은행/], ["동네/인구", /KOSIS 국가통계포털 지표 · 사람/], ["집값/매매", /KOSIS 국가통계포털 지표 · 집/], ["동네/병원과 안전", /KOSIS 국가통계포털 지표 · 건강/], ["전기/사용량", /KOSIS 국가통계포털 지표 · 전기/],
  ["동네/예산", /지방재정365/], ["경제/회사 주가", /전자공시|GDELT/], ["경제/기름값", /오피넷/], ["경제/환율", /환율/], ["동네/출생", /인구동향|보건복지부 2027년 예산|고용보험법/], ["동네/병원과 안전", /e-지방지표/, /교통사고|화재/], ["동네/가게와 일자리", /e-지방지표/, /사업체/], ["동네/인구", /e-지방지표|국내인구이동/], ["집값/매매", /미분양현황|지가변동률/], ["동네/가게와 일자리", /지역별고용/], ["동네/병원과 안전", /응급의료|경찰청/], ["동네/가게와 일자리", /대학알리미/], ["전기/전기차", /전기차 등록/],
  ["날씨/미세먼지", /에어코리아|대기질 예보|대기오염도|국립환경과학원|대기환경보전법/], ["지금/공항", /출국장/], ["지금/공항", /주차정보/, /공항|터미널/], ["지금/차와 자전거", /주차정보|충전소|공영자전거/], ["지금/도서관과 민원실", /열람실|민원실/], ["지금/붐비는 곳", /실시간/],
  ["동네/인구", /행정안전부/], ["동네/가게와 일자리", /소상공인|국민연금/],
  ["집값/전월세", /오피스텔/], ["집값/앞으로", /직접 만든 모델.*실거래가/], ["집값/전월세", /실거래가/, /전세|월세/], ["집값/매매", /실거래가/],
  ["경제/회사 주가", /주식시세/], ["경제/주가지수", /금융위원회/],
  ["예상/맞힌 기록", /전력거래소|직접 만든 모델/, /빗나갔|맞았|맞혔/], ["전기/도매가격", /전력거래소|직접 만든 모델/, /도매가격|SMP/], ["전기/발전원", /전력거래소/, /원자력|원전|석탄|가스|태양광|신재생|풍력|수력|발전량|발전원/], ["전기/사용량", /전력거래소|직접 만든 모델/],
  ["날씨/해 뜨는 때", /태양 위치/], ["날씨/예보", /예보/], ["날씨/지난 날씨", /기상청/]];
const field = r => r["됨"] ? (FIELD.find(([, by, say]) => by.test(r["출처"] || "") && (!say || say.test(r["한줄"] || ""))) || [""])[0] : "";

/* 한 회사의 최근 기사와 공시(analyst/ask/firm_news.py). 제목만 보이고, 누르면 언론사나 전자공시의 원문이 새 창에 열린다 */
function news(s) {
  const web = u => /^https:\/\//.test(u) ? u : "", when = d => `${+d.slice(5, 7)}월 ${+d.slice(8, 10)}일`;
  const list = (name, rows) => rows.length ? `<h3>${name}</h3><ul class="news">${rows.map(([d, by, title, u]) => `<li><a href="${esc(web(u))}" target="_blank" rel="noopener noreferrer">${esc(title)}</a><small>${esc(by ? `${by}, ` : "")}${when(d)}</small></li>`).join("")}</ul>` : "";
  const parts = [list(`${esc(s["회사"])} 기사`, s["기사"]), list(`${esc(s["회사"])} 공시`, s["공시"].map(([d, t, u]) => [d, "", t, u]))];
  const did = s["있었던 일"] ? `<p class="did">최근 30일 기사에서 찾은 일: ${esc(s["있었던 일"])}<small>AI가 제목만 읽고 나누고 세어서 틀릴 수 있습니다.</small></p>` : "";
  return `<section class="told" aria-label="${esc(s["회사"])}의 기사와 공시">${did}${(s["먼저"] ? parts.reverse() : parts).join("")}<p class="note">제목은 언론사와 회사가 쓴 그대로입니다. 같은 때에 나왔다고 해서 주가가 움직인 까닭이라는 뜻은 아닙니다. 모든 기사가 있지는 않습니다. 기사는 <a href="https://www.gdeltproject.org/" target="_blank" rel="noopener noreferrer">GDELT Project</a>가 모은 것입니다.</p></section>`;
}

/* AI가 답을 확인하게 할지 처음 한 번 묻는다. 고르기 전에는 아무것도 보내지 않는다. 켜면 이 질문부터 확인한다 */
function consent(box, go) {
  const e = document.createElement("div"), before = box.querySelector(".lead, .next, .doubt");
  e.className = "send";
  e.innerHTML = `<p><b>AI가 답을 확인하게 할까요?</b><br>켜면 직접 적으신 질문과 그 답을 미국 회사 Anthropic의 AI가 읽고, 질문과 어긋난 답이면 바꿔 계산합니다. 이름이나 전화번호는 적지 마세요. <a href="${settings}#ai">보내는 것</a></p><button type="button">AI 확인 켜기</button> <button type="button">쓰지 않기</button>`;
  before ? before.before(e) : box.append(e);
  if (fx) fx.enter([e]);
  const [on, no] = e.querySelectorAll("button");
  on.addEventListener("click", () => { Prefs.set("ai", "on"); go(); });
  no.addEventListener("click", () => { Prefs.set("ai", "off"); e.innerHTML = `<p role="status">쓰지 않습니다. 설정에서 언제든 켤 수 있습니다.</p>`; });
}
const UNSEEN = { "사람": "오늘 확인받을 수 있는 20개를 다 쓰셔서, ", "하루": "오늘 쓸 수 있는 AI의 양이 다 차서, " };
const AI = typeof Check === "undefined" ? null : Check;  // 옛 화면이 남아 check.js 없이 열려도 답은 나오게

/* box에 답을 그린다. AI 확인을 켰으면 확인받은 뒤에 그린다. 돌려주는 것은 그 답의 갈래다. again(질문)은 이어서 물을 것을 눌렀을 때 부른다. beside: 바로 옆에 이미 보이는 질문들이라 다시 권하지 않을 것 */
async function show(box, q, again, beside = []) {
  box.classList.add("a");
  const wait = say => { box.innerHTML = waiting(); box.querySelector(".wait").dataset.say = say; waits(); };
  const slow = setTimeout(() => wait(""), 150);  // 바로 나올 답에는 기다림 표시를 하지 않는다
  const before = last, first = await reply(q, before), typed = AI && !ALL.has(same(q)) && !ours.has(same(q)) && !beside.includes(q) && first[0] !== DEAD && first[0] !== OFF;
  clearTimeout(slow);
  const plain = () => { box.innerHTML = ""; return paint(box, q, first, again, beside); };
  const checked = async () => {
    const c = await AI.run(q, before, first, x => reply(x, ""), wait);
    box.innerHTML = "";
    const seen = c.how !== "못 함", fine = c.got.filter(g => g.r["됨"]), told = seen ? "" : `${UNSEEN[c.why] || "제때 확인받지 못해, "}AI가 확인하지 않은 답입니다.`;
    if (c.how === "답 못 함") return paint(box, q, [{ "됨": false, "답": `이 질문에는 답하지 못합니다. ${c.say}`, "예시": (first[0]["됨"] ? [] : first[0]["예시"]) || [] }, ""], again, beside, { seen });
    if (!c.turned || !fine.length) return paint(box, q, first, again, beside, { seen, say: told || c.say, apart: !seen && c.apart });
    let kind = "";
    fine.forEach((g, i) => {  // 바꿔 물어 얻은 답. 여럿이면 차례로 보인다
      const part = fine.length > 1 ? box.appendChild(document.createElement("div")) : box;
      if (part !== box) part.className = "turned";
      const k = paint(part, q, [g.r, g.when], again, beside, { seen, say: i ? "" : told || c.say, read: g.q, end: i === fine.length - 1 });
      kind = kind || k;
    });
    last = fine[0].r["이음"] || fine[0].q;
    return kind;
  };
  if (typed && Prefs.get("ai") === "on" && (await AI.server())) return checked();
  const kind = plain();
  if (typed && !Prefs.get("ai")) AI.server().then(to => { if (to && !Prefs.get("ai") && box.isConnected) consent(box, checked); });
  return kind;
}

/* 답 하나를 그린다. ai: AI에게 물었으면 { seen: 확인받았는지, say: 먼저 알릴 말, read: 바꿔 넣은 질문, apart: 질문과 어긋난다고 본 답인지, end: 마지막 답인지 } */
function paint(box, q, [r, when], again, beside, ai = null) {
  const whole = ai && ai.read ? q : r["이음"] || q;  // 이어 읽은 질문이면 앞의 것까지 든 글
  if (r["됨"]) last = whole;
  const more = (r["예시"] || []).filter(x => (!r["됨"] || !beside.includes(x)) && !off.has(same(x)));
  more.forEach(x => ours.add(same(x)));
  const next = more.length ? `<div class="next">${more.map(x => `<button type="button">${esc(x)}</button>`).join("")}</div>` : "";
  // 까닭이 「…답하지 못합니다.」로 시작하면 그 문장을 결론으로 올린다(같은 말을 두 번 하지 않게)
  const turn = r["만약에"] ? `<p class="turn"><a href="${whatif}#${encodeURIComponent(r["만약에"])}">조건을 바꿔 보기</a></p>` : "";  // 다달이 갚는 돈의 답. # 뒤는 서버로 가지 않는다
  const how = ai ? [ai.say, ai.apart && "질문과 다른 것에 답했을 수 있습니다.", ai.read && `「${ai.read}」라고 바꿔 묻고 계산했습니다.`].filter(Boolean).map(t => `<p class="notice">${tie(esc(t))}</p>`).join("") : "";
  const no = !r["됨"] && (/^([^.]*답하지 못합니다\.)\s*([^]*)$/.exec(r["답"]) || [0, "이 질문에는 답하지 못합니다.", r["답"]]);
  if (no) box.innerHTML = how + `<p class="head">${esc(no[1])}</p>${no[2] ? `<p>${esc(no[2])}</p>` : ""}${turn}${next ? `<p class="note lead">이런 질문에는 답할 수 있습니다.</p>${next}` : ""}`;
  else {
    const money = /실거래가|금융위원회/.test(r["출처"]);  // 버스정류장과 땅 넓이도 국토교통부 자료라 기관 이름만으로 가르지 않는다
    const place = r["동네"] ? `<p class="town"><b>${esc(r["동네"])}</b><a href="${settings}#place">바꾸기</a></p>` : "";
    box.innerHTML = place + how + (r["알림"] ? `<p class="notice">${tie(esc(r["알림"]))}</p>` : "") + `<p class="head">${tie(marked(r["한줄"], q))}</p>` + (r["본문"].length ? `<ul class="facts">${r["본문"].map(s => `<li>${tie(esc(s))}</li>`).join("")}</ul>` : "")
      + turn + `<div class="charts"></div>` + (r["소식"] ? news(r["소식"]) : "") + (r["풀이"].length ? `<div class="words">${r["풀이"].map(w => `<p>${esc(w)}</p>`).join("")}</div>` : "")
      + (r["줄"].length || r["메모"].length ? `<details><summary>숫자 자세히</summary>${md(r["줄"])}<ul class="note">${[...r["메모"], `이렇게 읽었습니다: ${r["읽은 뜻"]}`].map(m => `<li>${esc(m)}</li>`).join("")}</ul></details>` : "")
      + (money ? `<p class="note">${/직접 만든 모델/.test(r["출처"]) ? "예상은 틀릴 수 있고, 매매를 권유하는 것이 아닙니다." : "지난 기록일 뿐, 앞날을 예측하거나 매매를 권유하는 것이 아닙니다."}</p>` : "")
      + (r["출처"] ? `<p class="note">출처: ${esc(r["출처"])}${when && !/행정안전부|소상공인|국민연금|서울특별시|한국환경공단|한국교통안전공단|시행령|전기요금표|보건복지부|임대차보호법|계산한 값|규제지역|안정화 대책/.test(r["출처"]) ? `. ${esc(when.slice(5, 7).replace(/^0/, ""))}월 ${esc(when.slice(8, 10).replace(/^0/, ""))}일 ${esc(when.slice(11))}까지 모은 자료` : ""}</p>` : "") + (ai && ai.seen && ai.end !== false ? `<p class="note">질문과 맞는지 AI가 확인했습니다. AI도 틀릴 수 있습니다.</p>` : "") + next;
    for (const g of r["그래프"]) {
      const s = document.createElement("section");
      box.querySelector(".charts").append(s);
      s.spec = g;
      draw(s);
    }
  }
  if (fx) fx.enter([...box.children].flatMap(e => e.classList.contains("facts") ? [...e.children] : [e]));
  if (ai && ai.end === false) ;  // 여러 답을 이어 보일 때는 마지막에만
  else if (ai && ai.seen && !no) doubt(box, whole);
  else if (r !== DEAD && r !== OFF && (no || (r["알림"] || "").replace(PICKED, "").trim())) offer(box, whole);
  else if (r !== DEAD && r !== OFF) doubt(box, whole);
  box.querySelectorAll(".next button").forEach(b => b.addEventListener("click", () => again(b.textContent)));
  return field(r);
}

// 분석이 내는 마크다운은 굵은 글씨 · 목록 · 표뿐이다
function md(lines) {
  const inline = s => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
  let out = "", list = [], rows = [];
  const flush = () => {
    if (list.length) out += `<ul class="note">${list.map(l => `<li>${inline(l)}</li>`).join("")}</ul>`;
    if (rows.length) out += `<div class="scroll"><table>${rows.map((r, i) => `<tr>${r.map(c => i ? `<td${c.length > 22 ? ' class="long"' : ""}>${inline(c)}</td>` : `<th>${inline(c)}</th>`).join("")}</tr>`).join("")}</table></div>`;
    list = []; rows = [];
  };
  for (const l of lines.join("\n").split("\n")) {
    if (l.startsWith("- ")) list.push(l.slice(2));
    else if (l.startsWith("|")) { if (!/^\|[\s|-]+$/.test(l)) rows.push(l.slice(1, -1).split("|").map(c => c.trim())); }
    else { flush(); if (l.trim()) out += `<p class="note" style="margin:10px 0 4px">${inline(l)}</p>`; }
  }
  flush();
  return out;
}

function niceStep(raw) {
  const p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}

function draw(box, again) {  // again: 폭이 바뀌어 다시 그릴 때는 움직이지 않는다
  const g = box.spec;
  if (g.x.length > 1 && g.x.every(x => /^\d{4}-01-01$/.test(x))) g.x = g.x.map(x => `${x.slice(0, 4)}년`);  // 해마다의 값에 「17.01」이라 적지 않는다
  const S = g["값"], n = g.x.length, bar = g["꼴"] === "막대", dots = g["꼴"] === "점";
  const man = v => v ? `${+(v / 1e4).toFixed(2)}만` : "0";  // 세로축의 큰 수는 「7.5만」처럼
  const num = v => v == null ? "없음" : v.toLocaleString("ko-KR") + g["단위"];
  const dashed = i => i === 2 || S[i]["점선"];  // 예측은 점선, 실제는 실선
  const hue = i => `var(--${[...COLORS, "series-3"][i % 4]})`;
  const key = i => dots ? "" : bar ? `<svg width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="2" fill="${hue(i)}"/></svg>` : `<svg width="20" height="10" aria-hidden="true"><line x1="0" y1="5" x2="20" y2="5" stroke="var(--${COLORS[i]})" stroke-width="2"${dashed(i) ? ' stroke-dasharray="4 3"' : ""}/></svg>`;
  let legend = S.length > 1 ? S.map((s, i) => `<span>${key(i)}${esc(s["이름"])}</span>`).join("") : "";
  if ((g["점"] || []).length) legend += `<span><svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="4" fill="var(--series-2)"/></svg>평소와 다르게 쓴 때</span>`;
  box.innerHTML = `<h3>${esc(g["제목"])}${g["단위"] ? `(${esc(g["단위"])})` : ""}</h3><div class="legend">${legend}</div><div class="chart"></div>`;
  const c = box.querySelector(".chart"), W = Math.max(280, (c.clientWidth || 320) / (window.Prefs ? Prefs.scale : 1));
  const vals = S.flatMap(s => s.y).filter(v => v != null);
  if (!vals.length) { box.remove(); return; }
  let body = "", H, X, pick;
  if (bar) {  // 이름이 길어도 겹치지 않게 가로 막대로 그리고 값을 끝에 적는다
    const part = Math.max(...vals.map(v => (String(v).split(".")[1] || "").length));  // 5와 4.4가 섞이면 5.0으로 자릿수를 맞춘다
    const say = v => v.toLocaleString("ko-KR", { minimumFractionDigits: part }), k = S.length, more = k > 3 ? S.map(s => s["이름"]) : g["말"] || [], R = Math.max(...vals.map(v => say(v).length)) * 7.5 + 14 + Math.max(0, ...more.map(t => t.length * 12 + 8));  // 말: 값 옆에 덧붙이는 짧은 말(붐비는 단계)
    const name = Math.max(58, Math.max(...g.x.map(x => x.length)) * 13 + 12), over = W - name - R < 120;  // 이름이 길어 막대가 짧아지면 이름을 막대 위에 적는다
    const tall = k > 1 ? 16 : 20, step = tall + 2, row = (over ? 28 : 10) + (k > 1 ? k * step : tall), L = over ? 0 : name, lo = Math.min(0, ...vals), hi = Math.max(0, ...vals), at = v => L + (v - lo) / (hi - lo || 1) * (W - L - R);
    H = n * row + 6;
    g.x.forEach((x, i) => {
      const top = i * row + (over ? 23 : 5);
      body += `<text x="${over ? 0 : L - 8}" y="${over ? top - 6 : top + (row - 10) / 2 + 5}" text-anchor="${over ? "start" : "end"}" font-size="13" fill="var(--ink)">${esc(x)}</text>`;
      S.forEach((s, j) => {  // 두 기간을 견줄 때는 이름 하나에 막대를 나란히 놓는다
        const v = s.y[i], y = top + j * step, t = more[k > 3 ? j : i];
        if (v == null) return;
        const a = at(Math.min(0, v)), b = at(Math.max(0, v));
        body += `<rect x="${a}" y="${y}" width="${Math.max(1, b - a)}" height="${tall}" rx="3" fill="${hue(j)}" class="bar" style="transform-origin:${v < 0 ? b : a}px 0"/>`
          + `<text class="val" x="${b + 6}" y="${y + tall / 2 + 5}" font-size="12" fill="var(--sub)">${say(v)}${t ? ` · ${esc(t)}` : ""}</text>`;
      });
    });
  } else {
    H = W < 560 ? 220 : 270;
    const m = { l: 46, r: 12, t: 10, b: 28 };
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const st = niceStep((hi - lo) / 4 || Math.abs(hi) / 4 || 1);
    lo = Math.floor(lo / st) * st; hi = Math.ceil(hi / st) * st; if (hi === lo) hi = lo + st;
    const Y = v => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b);
    for (let v = lo; v <= hi + st / 1e6; v += st) body += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/><text x="${m.l - 7}" y="${Y(v) + 4}" text-anchor="end" font-size="12" fill="var(--sub)">${hi >= 20000 ? man(v) : (+v.toFixed(2)).toLocaleString("ko-KR")}</text>`;
    if (dots) {
      let a = Math.min(...g.x), b = Math.max(...g.x);
      const xs = niceStep((b - a) / 4 || 1);
      a = Math.floor(a / xs) * xs; b = Math.ceil(b / xs) * xs; if (a === b) b = a + xs;
      X = i => m.l + (g.x[i] - a) / (b - a) * (W - m.l - m.r);
      for (let v = a; v <= b + xs / 1e6; v += xs) body += `<text x="${m.l + (v - a) / (b - a) * (W - m.l - m.r)}" y="${H - 9}" text-anchor="${v > b - xs / 2 ? "end" : "middle"}" font-size="12" fill="var(--sub)">${+v.toFixed(1)}${g["x단위"]}</text>`;
      S[0].y.forEach((v, i) => { body += `<circle class="pop" cx="${X(i)}" cy="${Y(v)}" r="4" fill="var(--series-1)" fill-opacity=".7" stroke="var(--panel)"/>`; });
    } else {
      X = i => m.l + (n > 1 ? i / (n - 1) : .5) * (W - m.l - m.r);
      const many = W < 560 ? 4 : 7, days = new Set(g.x.map(x => x.slice(0, 10))).size, span = (new Date(g.x[n - 1].slice(0, 10)) - new Date(g.x[0].slice(0, 10))) / 864e5;
      const label = x => !/^\d{4}-/.test(x) ? x : days === 1 ? `${+x.slice(11, 13)}시` : span > 1500 ? `${x.slice(0, 4)}년` : span > 300 ? `${x.slice(2, 4)}년 ${+x.slice(5, 7)}월` : `${+x.slice(5, 7)}/${+x.slice(8, 10)}`;
      const long = Math.max(...[0, n >> 1, n - 1].map(i => [...label(g.x[i])].reduce((w, c) => w + (/[가-힣]/.test(c) ? 12 : 7), 0))), count = Math.min(many, n, Math.max(2, Math.floor((W - m.l - m.r) / (long * 1.5 + 8)) + 1));  // 「23년 12월」처럼 긴 날짜는 셋만 적어 서로 붙지 않게 한다
      const ticks = [...Array(count).keys()].map(k => Math.round(k * (n - 1) / Math.max(1, count - 1)));
      let prev = "";
      for (const i of ticks) {
        const t = label(g.x[i]);
        if (t !== prev) body += `<text x="${X(i)}" y="${H - 9}" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}" font-size="12" fill="var(--sub)">${esc(t)}</text>`;
        prev = t;
      }
      S.forEach((s, k) => {
        let d = "", pen = false;
        s.y.forEach((v, i) => {
          if (v == null) { pen = false; return; }
          if (!pen && s.y[i + 1] == null) body += `<circle cx="${X(i)}" cy="${Y(v)}" r="2" fill="var(--${COLORS[k]})"/>`;
          d += `${pen ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`; pen = true;
        });
        body += `<path class="flow" d="${d}" fill="none" stroke="var(--${COLORS[k]})" stroke-width="2" stroke-linejoin="round"${dashed(k) ? ' stroke-dasharray="4 3"' : ""}/>`;
      });
      if (g.x[0] === "지금") body += `<circle class="pop" cx="${X(0)}" cy="${Y(S[0].y[0])}" r="4" fill="var(--series-1)" stroke="var(--panel)" stroke-width="1.5"/>`;
      for (const i of g["점"] || []) if (S[0].y[i] != null) body += `<circle class="pop" cx="${X(i)}" cy="${Y(S[0].y[i])}" r="4" fill="var(--series-2)" stroke="var(--panel)" stroke-width="1.5"/>`;
    }
    body += `<line class="xh" y1="${m.t}" y2="${H - m.b}" stroke="var(--sub)" visibility="hidden"/>`;
    pick = px => { let best = 0; for (let i = 1; i < n; i++) if (Math.abs(X(i) - px) < Math.abs(X(best) - px)) best = i; return best; };
  }
  c.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(g["제목"])}. 숫자는 아래 자세히에 있습니다.">${body}</svg><div class="tip" hidden></div>`;
  if (fx && !again) fx.play(c);
  if (!pick) return;
  const svg = c.querySelector("svg"), tip = c.querySelector(".tip"), xh = c.querySelector(".xh");
  const move = e => {
    const rect = svg.getBoundingClientRect(), i = pick((e.clientX - rect.left) * W / rect.width), x = X(i) * rect.width / W;
    xh.setAttribute("x1", X(i)); xh.setAttribute("x2", X(i)); xh.setAttribute("visibility", "visible");
    tip.innerHTML = (dots ? `${esc(g["이름표"][i])}<br>${g.x[i]}${esc(g["x단위"])}` : esc(g.x[i])) + S.map(s => `<br>${S.length > 1 ? esc(s["이름"]) + " " : ""}<b>${num(s.y[i])}</b>`).join("");
    tip.hidden = false;
    tip.style.left = `${Math.max(0, x + 12 + tip.offsetWidth > rect.width ? x - tip.offsetWidth - 12 : x + 12)}px`;
  };
  svg.addEventListener("pointermove", move);
  svg.addEventListener("pointerdown", move);
  svg.addEventListener("pointerleave", () => { tip.hidden = true; xh.setAttribute("visibility", "hidden"); });
}

let rz, wide = innerWidth;  // 휴대폰은 주소창이 접힐 때도 resize를 낸다. 폭이 바뀐 때만 다시 그린다
addEventListener("resize", () => { if (innerWidth === wide) return; wide = innerWidth; clearTimeout(rz); rz = setTimeout(() => document.querySelectorAll(".a section").forEach(b => b.spec && b.clientWidth && draw(b, true)), 150); });
/* 오늘은 자료가 없어 답하지 못하는 질문을 목록에서 뺀다. items: 질문이 첫 자식(또는 자신)의 글인 요소들 */
const prune = items => Promise.all([ready, now()]).then(([d]) => items.forEach(el => {
  const q = same((el.firstElementChild || el).textContent), r = d && d["날"] === today() && d.at.get(q);
  if (r && !r["됨"] || off.has(q)) el.remove();
}));

return { ASKS, ours: q => ours.add(same(q)), get ready() { return ready; }, renew() { ready = load(READY); }, now, prune, off: q => off.has(same(q)), show, field, warm, onReady: f => watchers.push(f) };
})();
