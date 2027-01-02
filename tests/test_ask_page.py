"""질문 화면(site/ask.html): 화면이 받는 파일만으로 답이 나오는지, 자료 묶음이 원본과 같은지, 못 하는 질문을 거르는지."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analyst.ask import air, apply, around, basket, bill, births_town, child_aid, data as data_mod, doors, facts, figures, gold, live, prices, rates, ready, sky, spare, town_stats, unsold, visit, warn, web  # noqa: E402
from analyst.ask.money import ro  # noqa: E402
from analyst.ask.town import Town  # noqa: E402
from part4_forecast import spots_sky  # noqa: E402
from tests.test_ask import fake_data  # noqa: E402
from tests.test_ask_money import money  # noqa: E402
from part5_money.etf import SOURCE as ETF_CREDIT  # noqa: E402

TODAY = date(2026, 12, 26)


def full():
    """쌓인 자료가 다 있는 꼴(값은 지어냄)."""
    d = fake_data()
    idx = pd.date_range("2026-11-01", "2026-12-26 23:00", freq="h")
    d.demand = data_mod.store.with_history(pd.Series(range(60000, 60000 + len(idx)), idx, dtype=float)[:-13], data_mod.load().demand)
    d.smp = pd.DataFrame({"SMP": 100.0 + idx.hour, "예측수요": 61000.0}, index=idx)
    d.gen = pd.DataFrame({k: 1000.0 * (i + 1) for i, k in enumerate(d.gen.columns)}, index=idx[:-24])
    d.smp = pd.concat([data_mod.load_smp_history(), d.smp])
    d.price_model = pd.Series(100.0 + pd.RangeIndex(24), pd.date_range("2026-12-27", periods=24, freq="h"))
    d.model = pd.Series(60000.0 + idx[-24:].hour, idx[-24:])
    d.outlook = pd.DataFrame({"기온": [2.0, -1.0, 0, 1, 3, 4, 5], "폭": [1.3, 1.3, 1.6, 1.9, 2.2, 2.6, 3.0]}, index=pd.date_range("2026-12-26", periods=7))
    d.spots_ahead = pd.DataFrame({"서울": [0.0, -3, -2, -1, 0, 1, 2], "대관령": [-5.0, -9, -8, -7, -6, -5, -4], "부산": 6.0}, index=d.outlook.index)
    d.spots_width = pd.DataFrame(1.5, index=d.outlook.index, columns=d.spots_ahead.columns)
    chance = {"서울": [5, 80, 30, 10, 0, 45, 60], "대관령": [90, 90, 20, 10, 10, 10, 10], "부산": [0, 10, 10, 10, 10, 10, 10]}
    rows = {(day, k): [d.spots_ahead.at[day, k] - 5, d.spots_ahead.at[day, k] + 4, 2.0, 2.5, v[i], v[i] // 2, v[i] // 2, v[i], v[i] // 4, 2.0, 12.0] for k, v in chance.items() for i, day in enumerate(d.outlook.index)}
    d.sky = pd.DataFrame(rows, index=spots_sky.COLUMNS, dtype=float).T
    at = pd.MultiIndex.from_product([pd.date_range("2026-12-20", "2026-12-25"), ["서울", "대관령"]])
    d.spots = pd.DataFrame({"일조": 5.0, "기온": [1.0, -4] * 6, "최저": -8.0, "최고": 9.0, "강수": 0.0, "눈": None}, index=at, dtype=float)
    d.margin = {"지금": ["2026-12-26 20:55", 100000.0, 80000.0], "날": {"2026-12-25": ["2026-12-25 18:00", 30.0, 21000.0, 91000.0, 70000.0], "2026-12-26": ["2026-12-26 09:00", 20.0, 16000.0, 96000.0, 80000.0]}}
    return d


class PageTest(unittest.TestCase):
    def test_listed_files_are_enough(self):
        js = (ROOT / "site" / "worker.js").read_text(encoding="utf-8")
        files = re.findall(r'"([^"]+)"', re.search(r"const FILES = \[(.*?)\];", js, re.S)[1])
        with tempfile.TemporaryDirectory() as tmp:
            for f in files:
                (Path(tmp) / f).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / f).parent.joinpath("__init__.py").touch()  # 화면도 이 파일은 빈 것으로 만든다
                shutil.copy(ROOT / f, Path(tmp) / f)
            code = "from analyst.ask import web; web.start(''); print(web.ask('2025년 7월에 평소와 다른 시간 있었어?'))"
            out = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True, check=True).stdout
        r = json.loads(out)
        self.assertTrue(r["됨"])
        self.assertTrue(r["그래프"][0]["점"])

    def test_patterns_are_kept(self):
        """정규식을 512개까지만 기억해 질문마다 다시 만들던 것."""
        self.assertGreaterEqual(re._MAXCACHE, 4096)

    def test_shown_questions_are_answered_ahead(self):
        """화면이 보이는 질문은 모두 미리 셈하고, 셈이 깨지지 않는다."""
        from tests.test_town import fake  # 그 파일이 이 파일을 불러온다
        js = (ROOT / "site" / "answer.js").read_text(encoding="utf-8")
        self.assertEqual(json.loads(re.search(r"const ASKS = (\{.*?\n\});", js, re.S)[1]), ready.QUESTIONS)
        d = full()
        d.money = money()
        with tempfile.TemporaryDirectory() as tmp:
            d.town = Town(json.loads(json.dumps(fake(tmp))))
        out = ready.build(d, datetime(2026, 12, 26, 21, 0))
        json.dumps(out, allow_nan=False)
        self.assertEqual(out["날"], "2026-12-26")
        self.assertTrue(all(a["됨"] for a in out["답"].values()))  # 못 한 답을 담아 두면 자료가 들어온 뒤에도 그 답이 나온다
        for q in ready.ASKED:  # 지금 값을 묻는 것은 test_live에서 본다
            self.assertTrue(q in out["답"] or q in out["못 함"], q)  # 셈하다 멈춘 것이 없다
            self.assertTrue(q in out["답"] or "날씨" in q or "일주일" in q or re.search("기온 예측은|독감|감기|10년 동안|이혼율|평택 미분양|이사 온|떠나는|혼자 사는 사람이|시군구는|빈집|어린이집|축제|장날|오일장|여는 도서관|여는 박물관|휴양림|가볼 만한 곳|청약|달걀|장바구니|과일|채소|삼겹살|배추|금 한 돈|금값|소아과는|달빛|여는 약국|전세가 3억|집값도|월세|주유소|기름값|출산율|태어[나날난]|응급실|환율|삼성전자|현대차|미세먼지|오존|부평구 공기|태양광 많이|전기차|범죄|앞으로 오를까|시가총액|한국전력 영업|영업이익이 가장|경유|금리|이자|대신|말고|라면값|전기 요금 오른|많이 오른 먹거리|결혼|실업률|물가|월급|생활비|1인 가구|외국인|미분양|어디에 가장|교통사고|사업체|땅값|전세가율이 가장 높은 시도|맞벌이|나라 빚|화재|의사가|바람 세|체감온도는|갚|지하철역|초등학교|공원|소아과|ETF|KODEX|나스닥|S&P|미국 증시|(?:키우기|살기|모시기) 좋은 동네", q), q)  # 이것들은 시험 자료에 없다. 전세와 집값은 test_match, 그 뒤는 test_oil · test_open · test_facts · test_figures · test_rates · test_prices · test_births_town · test_company · test_wind · test_people · test_loan · test_around · test_visit · test_etf · test_record · test_ozone · test_flu에서 본다

    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_a_file_that_fails_for_a_moment(self):
        """일흔 개가 넘는 파일 가운데 하나를 서버가 잠깐 못 주면(503) 화면이 답을 아예 못 하던 것. 없는 파일(404)은 다시 받지 않는다."""
        code = re.search(r"async function get\(.*?\n}", (Path(__file__).resolve().parents[1] / "site" / "worker.js").read_text(encoding="utf-8"), re.S)[0]
        run = ("setTimeout = f => queueMicrotask(f); let left, n; globalThis.fetch = async () => { const s = left[n++] ?? 200; if (!s) throw new Error('끊김'); return { ok: s < 400, status: s, text: async () => '글' }; };"
               "(async () => { for (left of [[], [503], [503, 0, 503], [503, 503, 503, 503], [404]]) { n = 0; const r = await get('a/b.py', 'text').catch(e => e.message); console.log(r, n); } })();")
        out = subprocess.run(["node", "-e", f"{code}\n{run}"], capture_output=True, text=True, check=True, encoding="utf-8").stdout
        self.assertEqual(out.split("\n")[:5], ["글 1", "글 2", "글 4", "b.py HTTP 503 4", "b.py HTTP 404 1"])

    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_my_town_never_borrows_another_place_s_future(self):
        """내 동네를 의정부로 고르면 집값에 서울의 예상이, 태어난 아기에 전국의 29만 명이 붙어 있던 것."""
        code = re.search(r"const soon = c => \{.*?\n\};", (ROOT / "index.html").read_text(encoding="utf-8"), re.S)[0]
        run = """const rows = { 집: [{ 이름: "서울 아파트값", 카드: "아파트 한 채 값$" }, { 이름: "경기 아파트값" }], 아기: [{ 이름: "태어난 아기", 카드: "태어난 아기" }] };
let at; const where = () => at, later = p => ({ 줄: rows[p] }), Prefs = { home: null };
for (const [home, tab, title] of [[null, "집", "서울 아파트 한 채 값"], [{ side: "경기", name: "의정부시" }, "집", "경기 아파트 한 채 값"], [{ side: "부산", name: "해운대구" }, "집", "부산 아파트 한 채 값"], [{ side: "경기", name: "의정부시" }, "아기", "의정부시에서 태어난 아기"]]) {
  Prefs.home = home; at = tab; console.log((soon({ title }) || { 이름: "없음" }).이름); }"""
        out = subprocess.run(["node", "-e", f"{code}\n{run}"], capture_output=True, text=True, check=True, encoding="utf-8").stdout
        self.assertEqual(out.split("\n")[:4], ["서울 아파트값", "경기 아파트값", "없음", "없음"])

    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_opening_questions_are_ready_and_short(self):
        """첫 장면의 질문은 넣으면 바로 답이 나오고, 휴대폰에서 로고 사이에 들어갈 만큼 짧아야 한다."""
        words = json.loads(re.sub(r",\s*\]$", "]", re.search(r"const WORDS = (\[.*?\n  \]);", (ROOT / "site" / "intro.js").read_text(encoding="utf-8"), re.S)[1]))
        shown = {q for subs in ready.QUESTIONS.values() for qs in subs.values() for q in qs}
        for q in (q for qs in words for q in qs):
            self.assertIn(q, shown)
            self.assertLessEqual(len(q), 13, q)

    def test_answer_knows_its_tab(self):
        """직접 물은 답의 출처와 첫 문장으로 갈래를 고른다. 첫 화면의 갈래 이름과 같아야 하고, 전기와 날씨를 엮은 것만 전기로 간다."""
        js = (ROOT / "site" / "answer.js").read_text(encoding="utf-8")
        still = re.search(r"when && !/([^/]+)/\.test", js)[1]  # 법과 요금표로 정해진 값에 「1월 1일 10:50까지 모은 자료」를 붙이지 않는다
        for v in (child_aid.CREDIT, child_aid.LEAVE_CREDIT, bill.CREDIT, bill.WORK_CREDIT):
            self.assertRegex(v, still)
        code = js[js.index("const FIELD = ["):js.index("/* box에 답을 그린다.")]
        homes = "국토교통부 실거래가(공공데이터포털)"
        rows = [("한국전력거래소, 기상청", "", "전기/사용량"), ("한국전력거래소", "어제 평균 도매가격은 127원이었습니다.", "전기/도매가격"), ("한국전력거래소", "원자력은 27.1%였습니다.", "전기/발전원"), ("직접 만든 모델, 한국전력거래소", "평균 2.0% 빗나갔습니다.", "예상/맞힌 기록"),
                ("직접 만든 모델, " + homes, "", "집값/앞으로"), (homes, "서울은 1년 사이 올랐습니다.", "집값/매매"), (homes, "인천 전세는 3억 원입니다.", "집값/전월세"), ("행정안전부 주민등록 인구, " + homes, "", "동네/인구"),
                ("직접 만든 모델, 국가데이터처 인구동향조사(KOSIS)", "", "동네/출생"), ("국가데이터처 국내인구이동통계(KOSIS)", "", "동네/인구"), ("국가데이터처 지역별고용조사(KOSIS)", "", "동네/가게와 일자리"), ("국립중앙의료원 전국 응급의료기관 정보, 소상공인시장진흥공단 상가(상권)정보", "", "동네/병원과 안전"), ("소상공인시장진흥공단 상가(상권)정보", "", "동네/가게와 일자리"),
                (basket.CREDIT["농"], "", "경제/장바구니"), (basket.CREDIT["축"], "", "경제/장바구니"), (gold.CREDIT, "", "경제/금"), (ETF_CREDIT, "나스닥 100은 12월 28일에 27,924.64로 끝났습니다.", "경제/미국 증시"), (ETF_CREDIT, "TIGER 미국나스닥100은 1년 사이 20.5% 올랐습니다.", "경제/ETF"), *((c, "", "동네/축제와 장날") for c in visit.CREDIT.values()), (apply.CREDIT, "", "집값/청약"), (warn.CREDIT + " 기상특보", "", "날씨/특보와 자외선"), (warn.CREDIT + " 생활기상지수", "", "날씨/특보와 자외선"), (doors.CREDIT, "", "동네/밤과 휴일"), (rates.CREDIT, "", "경제/금리"), (rates.CREDIT, "3억 원을 빌려 30년 동안 갚으면 한 달에 160만 원쯤입니다.", "집값/대출"), (bill.CREDIT, "", "전기/요금"),
                *[(v, "", "동네/역과 학교") for v in around.CREDIT.values()], ("행정안전부 주민등록 인구, 소상공인시장진흥공단 상가(상권)정보, " + around.CREDIT["공원"], "", "동네/인구"), (prices.CREDIT, "", "경제/일과 물가"), (births_town.CREDIT, "", "동네/출생"), (child_aid.CREDIT, "", "동네/출생"), (child_aid.LEAVE_CREDIT, "", "동네/출생"), (town_stats.CREDIT, "", "동네/인구"), (town_stats.VITAL, "", "동네/출생"), (unsold.CREDIT, "", "집값/매매"),
                (facts.CAR_CREDIT + ", 한국환경공단 전기자동차 충전소 정보", "", "전기/전기차"), (facts.AIR_CREDIT, "", "날씨/미세먼지"), (air.CREDIT, "", "날씨/미세먼지"), (air.AHEAD_CREDIT, "", "날씨/미세먼지"),
                (spare.GATE_BY, "", "지금/공항"), (spare.PARK_BY, "수원에는 빈자리가 있습니다.", "지금/차와 자전거"), (spare.PARK_BY, "인천공항 주차장에는 빈자리가 있습니다.", "지금/공항"), (spare.HALL_BY, "", "지금/도서관과 민원실"), (live.SEOUL, "", "지금/붐비는 곳"),
                *[(figures.CREDIT + k, "", v) for k, v in (("일과 물가", "경제/일과 물가"), ("집", "집값/매매"), ("사람", "동네/인구"), ("건강과 안전", "동네/병원과 안전"), ("전기", "전기/사용량"))],
                ("금융위원회 지수시세정보(한국거래소), 공공데이터포털", "", "경제/주가지수"), (sky.CREDIT[4:], "", "날씨/예보"), ("", "", "")]
        out = subprocess.run(["node", "-e", f"{code};console.log(JSON.stringify({json.dumps([r[:2] for r in rows])}.map(([s, t]) => field({{'됨': true, '출처': s, '한줄': t}}))))"], capture_output=True, text=True, check=True, encoding="utf-8").stdout
        self.assertEqual(json.loads(out), [r[2] for r in rows])
        self.assertLessEqual({r[2] for r in rows if r[2]} | set(re.findall(r'\["([^"/]+/[^"]+)", /', code)), {f"{big}/{small}" for big, subs in ready.QUESTIONS.items() for small in subs})

    def test_answer_is_cut_into_pieces(self):
        """조각을 이으면 답 전체다. 결론은 한 문장이고, 못 넣은 말은 결론이 아니라 알림에 있다."""
        d = full()
        d.money = money()
        for q in ("오늘 전기 얼마나 쓰고 있어?", "작년 여름과 겨울 비교", "집값 떨어질까?", "인구가 줄어드는 동네는 집값도 떨어졌어?", "코스피 사고팔면 돈 벌 수 있어?", "SMP가 뭐야?"):
            r = web.reply(q, d, TODAY)
            self.assertEqual(" ".join(x for x in (r["알림"], r["한줄"], *r["본문"]) if x), r["답"], q)
            self.assertNotRegex(r["한줄"], r"답에 넣지 못했|답합니다\.$|^앞으로 오를지", q)
        self.assertIn("앞으로 오를지", web.reply("집값 떨어질까?", d, TODAY)["알림"])
        self.assertIn("인천으로 답합니다", web.reply("집값 떨어질까?", d, TODAY)["알림"])
        self.assertEqual(web.reply("연수구 집값", d, TODAY)["알림"], "")

    def test_first_visitor_questions(self):
        """처음 온 사람이 적을 법한 말. 인사 · 낱말 뜻 · 지난 날씨와 기온 예상, 비 예상에 답한다."""
        d = full()
        d.money = money()
        for q, want in (("안녕", "날씨를 물어보세요"), ("뭐 물어볼 수 있어?", "날씨를 물어보세요"), ("SMP가 뭐야?", "발전소가"), ("코스피가 뭐야", "유가증권시장"),
                        ("지금 전기 많이 쓰는 편이야?", "일주일 전 같은 시각"), ("전기", "일주일 전 같은 시각"), ("작년에 제일 추웠던 날은?", "가장 추웠던 날은 2025년 1월"), ("작년 여름 날씨", "전국 평균기온은"),
                        ("추운 날 전기를 더 써?", "2025년 1~2월의 평일"), ("코스닥은?", "종가는")):
            r = web.reply(q, d, TODAY)
            self.assertTrue(r["됨"], q)
            self.assertIn(want, r["답"], q)
        self.assertIn("올 것으로 예상합니다", web.reply("내일 비 와?", d, TODAY)["한줄"])
        self.assertTrue(web.reply("어제 서울 날씨", d, TODAY)["됨"])

    def test_number_particle(self):
        self.assertEqual([ro(x) for x in ("740.53", "740.51", "4,000.50", "5,223.44")], ["740.53으로", "740.51로", "4,000.50으로", "5,223.44로"])

    def test_pack_round_trip(self):
        d = full()
        new = data_mod.unpack(json.loads(json.dumps(data_mod.pack(d))))
        for name in data_mod.FREQ:
            a, b = (getattr(x, name).dropna(how="all") for x in (d, new))  # 묶음은 빈 날도 칸을 채워 둔다
            kw = {"check_names": False, "check_freq": False, "atol": 0.006, "rtol": 0}
            (pd.testing.assert_series_equal if isinstance(a, pd.Series) else pd.testing.assert_frame_equal)(a, b, **kw)

    def test_questions_can_and_cannot(self):
        d = full()
        for name, least in (("questions_can.json", 50), ("questions_can_holdout.json", 23)):
            qs = json.loads((ROOT / "analyst" / "ask" / name).read_text(encoding="utf-8"))
            hit = [q for q in qs["답해야 함"] if web.reply(q, d, TODAY)["됨"]]
            hit += [q for q in qs["못 한다고 해야 함"] if not web.reply(q, d, TODAY)["됨"]]
            self.assertGreaterEqual(len(hit), least, sorted(set(sum(qs.values(), [])) - set(hit)))

    def test_every_kind_has_answer_and_chart(self):
        d = full()
        for q in ("2025년 3월 요약", "2025년 3월과 4월 비교", "2025년 3월 기온과 수요", "어제 SMP", "오늘 예측", "해마다 수요 추이", "어제 발전원 비중"):
            r = web.reply(q, d, TODAY)
            self.assertTrue(r["됨"] and r["그래프"], q)
            json.dumps(r, allow_nan=False)
            for g in r["그래프"]:
                self.assertTrue(all(len(s["y"]) == len(g["x"]) for s in g["값"]), q)

    def test_price_forecast_and_history(self):
        d = full()
        r = web.reply("내일 저녁 6시 도매가격은?", d, TODAY)
        self.assertTrue(r["답"].startswith("18시 예측값은 118.0원/kWh"), r["답"])
        self.assertEqual(r["그래프"][0]["값"][0]["이름"], "우리 모델")
        self.assertTrue(r["그래프"][0]["값"][0]["점선"])  # 예측은 점선, 실제는 실선
        self.assertNotIn("점선", web.reply("어제 SMP", d, TODAY)["그래프"][0]["값"][0])
        r = web.reply("2022년과 2025년 SMP 비교", d, TODAY)
        self.assertIn("2025년보다 평균 82.99원/kWh 비쌌습니다", r["답"])
        self.assertIn("2022년 193.75원/kWh", web.reply("해마다 도매가격 추이", d, TODAY)["답"])
        d.price_model = d.price_model[:0]
        self.assertFalse(web.reply("내일 도매가격은?", d, TODAY)["됨"])

    def test_asked_hour_comes_first(self):
        self.assertTrue(web.reply("오늘 저녁 7시 예측은?", full(), TODAY)["답"].startswith("19시 예측값은 60,019MW"))

    def test_not_judged_is_not_called_normal(self):
        d = full()
        d.demand = d.demand["2026-12-12":]
        self.assertIn("아직 알 수 없습니다", web.reply("12월 20일 평소와 달랐어?", d, TODAY)["답"])


if __name__ == "__main__":
    unittest.main()
