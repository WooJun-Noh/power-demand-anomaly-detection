"use strict";
/* 저장소의 파이썬을 그대로 받아 브라우저 안에서 셈한다. 화면이 멈추지 않게 따로 돈다. 적은 질문은 여기서 밖으로 보내지 않는다(보내는 것은 사람이 「이 질문 보내기」를 누른 때와 「AI가 답 확인」을 켠 때뿐이고, answer.js의 offer와 check.js가 한다) */
const DATA = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/";
const LIVE = DATA.replace(/data\/$/, "now/");  // 지금 붐비는 정도와 충전기 상태. 물을 때마다 새로 받는다
// 이 목록으로 충분한지는 tests/test_ask_page.py가 확인한다
const FILES = ["analyst/store.py", "analyst/ahead.py", "analyst/analyses/anomaly.py",
  "analyst/sources/base.py", "analyst/sources/kpx_gen.py",
  "analyst/ask/analyses.py", "analyst/ask/around.py", "analyst/ask/aside.py", "analyst/ask/births.py", "analyst/ask/budget.py", "analyst/ask/company.py", "analyst/ask/college.py", "analyst/ask/data.py", "analyst/ask/easy.py", "analyst/ask/ever.py", "analyst/ask/facts.py", "analyst/ask/firm_ahead.py", "analyst/ask/firm_news.py", "analyst/ask/figures.py", "analyst/ask/fuel.py", "analyst/ask/follow.py", "analyst/ask/habit.py", "analyst/ask/heed.py", "analyst/ask/home.py", "analyst/ask/homes_ahead.py", "analyst/ask/landmark.py", "analyst/ask/lines_ahead.py", "analyst/ask/live.py", "analyst/ask/llm.py", "analyst/ask/match.py", "analyst/ask/money.py", "analyst/ask/narrator.py", "analyst/ask/nearby.py", "analyst/ask/record.py", "analyst/ask/rooms.py", "analyst/ask/sky.py", "analyst/ask/spare.py", "analyst/ask/spots.py", "analyst/ask/sun.py", "analyst/ask/talk.py", "analyst/ask/topic.py", "analyst/ask/town.py", "analyst/ask/mix.py",
  "analyst/ask/ahead.py", "analyst/ask/air.py", "analyst/ask/left.py", "analyst/ask/living.py", "analyst/ask/people.py", "analyst/ask/solar_ahead.py", "analyst/ask/gen_ahead.py", "analyst/ask/season.py", "analyst/ask/ozone.py", "analyst/ask/price_week.py", "analyst/ask/wind.py", "analyst/ask/wind_hours.py", "analyst/ask/clear.py", "analyst/ask/fog.py", "analyst/ask/far.py", "analyst/ask/feast.py", "analyst/ask/together.py", "analyst/ask/usual.py", "analyst/ask/usual.csv", "analyst/ask/months.py", "analyst/ask/months.csv", "analyst/ask/old_air.py", "analyst/ask/fuel_hours.py", "analyst/ask/margin.py", "analyst/ask/oil.py", "analyst/ask/planner.py", "analyst/ask/words.py", "analyst/ask/years.py", "analyst/ask/versus.py", "analyst/ask/dust_days.py", "analyst/ask/web.py", "part3_tool/detect.py", "part3_tool/check_weather.py",
  "analyst/ask/hours.py", "analyst/ask/births_town.py", "analyst/ask/town_stats.py", "analyst/ask/long_ago.py", "analyst/ask/lunar.py", "analyst/ask/moves.py", "analyst/ask/jobs_town.py", "analyst/ask/unsold.py", "analyst/ask/flu.py", "analyst/ask/land.py", "analyst/ask/prices.py", "analyst/ask/prices_towns.py", "analyst/ask/policy.py", "analyst/ask/days.py", "analyst/ask/closed.py", "analyst/ask/rates.py", "analyst/ask/loan.py", "analyst/ask/whatif.py", "analyst/ask/bill.py", "analyst/ask/by_day.py",
  "analyst/ask/apply.py", "analyst/ask/child_aid.py", "analyst/ask/pay.py", "analyst/ask/basket.py", "analyst/ask/gold.py", "analyst/ask/etf.py", "analyst/ask/doors.py", "analyst/ask/warn.py", "analyst/ask/visit.py", "analyst/ask/woods.py", "analyst/ask/trip.py", "analyst/ask/recap.py", "analyst/ask/zones.py", "part5_money/rules.csv", "part5_money/rules_effect.json",
  "analyst/history/kpx_2021.csv", "analyst/history/kpx_2022.csv", "analyst/history/kpx_2023.csv",
  "analyst/history/kpx_2024.csv", "analyst/history/kpx_2025.csv", "analyst/history/kpx_2026.csv", "analyst/history/weather_2025.csv",
  "analyst/history/smp_2022.csv", "analyst/history/smp_2023.csv", "analyst/history/smp_2024.csv", "analyst/history/smp_2025.csv", "analyst/history/smp_2026.csv"];

async function get(url, kind) {
  let r = await fetch(url, { cache: "no-cache" }).catch(() => null);
  for (let i = 1; i < 4 && (!r || r.status >= 500); i++) {  // 파일이 일흔 개가 넘어, 서버가 잠깐 하나를 못 주면(503) 답을 아예 못 하던 것
    await new Promise(ok => setTimeout(ok, 700 * i));
    r = i < 3 ? await fetch(url, { cache: "no-cache" }).catch(() => null) : await fetch(url, { cache: "no-cache" });
  }
  if (!r.ok) throw new Error(`${url.split("/").pop()} HTTP ${r.status}`);
  return kind === "text" ? r.text() : new Uint8Array(await r.arrayBuffer());
}

async function boot() {
  const files = Promise.all(FILES.map(f => get("../" + f)));
  const pack = get(DATA + "ask/pack.json", "text").catch(() => "");  // 못 받으면 2021~2025년 자료로만 답하고 그렇게 알린다
  const money = Promise.all(["nation", "market"].map(k => get(`${DATA}dashboard/${k}.json`, "text").catch(() => "")));  // 못 받으면 집값 · 주식은 자료가 없다고 답한다
  const places = get(DATA + "ask/places.json", "text").catch(() => "");  // 못 받으면 동네 자료가 없다고 답한다
  files.catch(() => {});  // 파이썬을 받는 동안 먼저 실패해도 아래 await에서 한 번만 알린다
  importScripts("https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js");
  const py = await loadPyodide();
  await py.loadPackage(["pandas", "micropip"]);
  await py.runPythonAsync(`import micropip\nawait micropip.install("holidays")`);
  postMessage({ step: "자료를 읽고 있습니다." });
  const got = await files;
  FILES.forEach((f, i) => {
    const path = "/app/" + f, dir = path.slice(0, path.lastIndexOf("/"));
    py.FS.mkdirTree(dir);
    py.FS.writeFile(dir + "/__init__.py", "");  // 설명만 든 파일이고, GitHub Pages는 밑줄로 시작하는 파일을 내주지 않을 수 있어 받지 않고 만든다
    py.FS.writeFile(path, got[i]);
  });
  py.runPython(`import os, sys\nos.environ.pop("LANG", None)\nsys.path.insert(0, "/app")\nfrom analyst.ask import web`);
  const text = await pack, [nation, market] = await money;
  const start = py.runPython("web.start"), cover = start(text, nation, market, await places);
  start.destroy();
  postMessage({ ready: { "만든 시각": text ? JSON.parse(text)["만든 시각"] : "", "기간": cover.split("\n") } });
  return Object.fromEntries(["ask", "give", "again"].map(k => [k, py.runPython("web." + k)]));
}

// Pyodide가 wasm을 받다가 끊기면 loadPyodide가 실패로 끝나지 않고 계속 기다린다. 그대로 두면 화면도 「준비하고 있습니다」에서 멈춘다
const stuck = e => { console.error(e.reason); postMessage({ dead: true }); };
addEventListener("unhandledrejection", stuck);

const ask = boot();
ask.then(() => removeEventListener("unhandledrejection", stuck), () => {});
ask.catch(e => { console.error(e); postMessage({ dead: true }); });  // 파이썬 오류는 수십 줄이라 화면에는 까닭만 적는다
onmessage = async e => {
  const f = await ask.catch(() => null);
  if (!f) return;
  let r;
  try {
    r = JSON.parse(f.ask(e.data.q, e.data.home || "", e.data.before || ""));
    // 받는 것은 정해진 이름의 파일뿐이다. 지난 해의 지역 날씨와 미세먼지 · 주가 표(ask/ · dashboard/)는 자료 자리에서, 나머지는 지금 값 자리에서 받는다. 동네를 물으면 그 시군구의 충전소 목록 하나를 받고, 적은 질문은 보내지 않는다. 설정한 동네(home)로 답할 때도 같다
    for (let n = 0; r["받을 것"] && n < 24; n++) {
      const paths = [r["받을 것"], ...r["함께"] || []];  // 한 시도의 급속 충전기를 셀 때는 시군구마다 하나씩 여럿이다
      const got = await Promise.all(paths.map(p => get((/^analyst\//.test(p) ? "../" : /^(ask|dashboard)\//.test(p) ? DATA : LIVE) + p, "text").catch(() => "")));
      paths.forEach((p, i) => f.give(p, got[i]));
      r = JSON.parse(f.again(e.data.q, e.data.home || "", e.data.before || ""));
    }
    if (r["받을 것"]) throw new Error("지금 값을 다 받지 못함");
  }
  catch (err) { r = { "됨": false, "답": "계산하다가 문제가 생겨 답하지 못했습니다. 조금 다르게 물어봐 주세요.", "예시": [] }; console.error(err); }
  postMessage({ id: e.data.id, r });
};
