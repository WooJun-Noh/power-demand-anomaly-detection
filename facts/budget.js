/* 지방재정365에서 시도 · 시군구의 예산을 받는다. 한 해에 한 번, 봄에 그해 본예산이 올라온 뒤에 한다.

1. 국내 컴퓨터의 브라우저로 https://www.lofin365.go.kr/portal/LF5110000.do?pdtaId=Q4TLVPMKD4Q8YJMQR0HC923491&rdIncrYn=N&frstParamYn=Y 를 연다(로그인은 필요 없다).
2. 아래 YEARS와 FIELDS를 새 해에 맞게 고치고, 이 파일을 개발자 도구의 콘솔에 붙여 넣는다. 1~2분 뒤에 budget_raw.json이 내려받아진다.
3. python -m facts.budget budget_raw.json 으로 줄인다. 군위군처럼 시도를 옮기거나 이름을 바꾼 곳이 생기면 MOVED에 더한다. */
(async () => {
  const YEARS = [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026], FIELDS = [2021, 2025, 2026];
  const LAST = YEARS.at(-1), MOVED = { 4771000: "2772000" }; // 군위군(경북에서 대구로)
  const ID = {
    총: "Q4TLVPMKD4Q8YJMQR0HC923491", 자립: "1D2M7AA8N4AZX4V7K4LJ449150", 자주: "2I6ZFCAX2TQC7YRB0XL4469502", 인당: "E8CLIL7H1FHQ3F38ON5W225441",
    복지: "GPDLGPKZ4DFOPD1B77XA157412", 채무: "AQ1PTH5E3I4CK89VE729438382", 축제: "4GXFFPAQJNAF11K7QDHN1451581", 분야: "LCOX3MRMBRJIE4IJRFYJ127613",
  };
  const KINDS = ["일반공공행정", "공공질서및안전", "교육", "문화및관광", "환경", "사회복지", "보건", "농림해양수산", "산업ㆍ중소기업및에너지", "교통및물류", "국토및지역개발", "과학기술", "예비비", "기타"];
  const rows = async (name, year) => {
    const out = [];
    for (let page = 1; ; page++) {
      const r = await lofin365.ajaxPostJson("/lf/pfinDtaOpen/dtst/dtstSvi/retvDtstDtsExcelDown.do", { ...$("#frm").serializeObject(), pdtaId: ID[name], inqFyr: year, curPage: page, pageSize: 1000, ext: "json" });
      const got = (Object.values(r).find(Array.isArray) || []).filter((x) => +x.fyr === year);
      out.push(...got);
      if (got.length < 1000) return out;
    }
  };
  const at = {}, code = (x) => MOVED[x.lafCd] || x.lafCd, won = (v) => Math.round(v / 1e6); // 백만 원
  for (const x of await rows("총", LAST)) at[x.lafCd] = { 이름: x.lafHgNm, 시도: x.waLafHgNm, 총: [], 일반: [], 기금: [], 자립: [], 자립옛: [], 복지: [], 축제: [], 분야: {} };
  for (const y of YEARS) {
    for (const x of await rows("총", y)) at[code(x)]?.총.push(won(+x.genAcntAmt + +x.pbcoSpcAcntAmt + +x.etcSpcAcntAmt)), at[code(x)]?.일반.push(won(x.genAcntAmt)), at[code(x)]?.기금.push(won(x.fndAmt));
    for (const x of await rows("자립", y)) at[code(x)]?.자립.push(+x.rate2), at[code(x)]?.자립옛.push(+x.rate1); // rate2가 2014년에 바뀐 계산법
    for (const x of await rows("복지", y)) at[code(x)]?.복지.push(+x.rate);
    for (const x of await rows("축제", y)) at[code(x)]?.축제.push(won(x.smyCnttAmt2));
  }
  for (const y of FIELDS) {
    const sum = {};
    for (const x of await rows("분야", y)) (sum[code(x)] ||= KINDS.map(() => 0))[KINDS.indexOf(x.fldNm.replace(/\s/g, ""))] += +x.bfaeTotlAmt;
    for (const [c, v] of Object.entries(sum)) if (at[c]) at[c].분야[y] = v.map(won);
  }
  for (const x of await rows("채무", LAST - 1)) Object.assign(at[code(x)] || {}, { 채무: [+x.rate, won(x.pfaAmt1)] }); // 채무는 한 해 앞의 것까지 나온다
  for (const x of await rows("자주", LAST)) Object.assign(at[code(x)] || {}, { 자주: +x.rate2 });
  for (const x of await rows("인당", LAST)) Object.assign(at[code(x)] || {}, { 인당: +x.rate, 인구: +x.pptnNum });
  window.BUDGET = JSON.stringify({ 칸: KINDS, 단위: "백만원", 해: YEARS, 곳: at });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([window.BUDGET], { type: "application/json" }));
  a.download = "budget_raw.json";
  if (!window.NO_SAVE) a.click();
})();
