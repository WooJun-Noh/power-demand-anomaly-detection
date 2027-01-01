import sys
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from part5_money import market, nation, realty, realty_fetch as rf, stock_rules as sr  # noqa: E402

ITEM = ("<item><aptNm>가</aptNm><buildYear>2010</buildYear><cdealType>{c}</cdealType><dealAmount>50,000</dealAmount>"
        "<dealDay>3</dealDay><dealMonth>{m}</dealMonth><dealYear>{y}</dealYear><dealingGbn>중개거래</dealingGbn>"
        "<deposit>30,000</deposit><monthlyRent>0</monthlyRent><contractType>신규</contractType>"
        "<excluUseAr>84.9</excluUseAr><floor>7</floor><jibun>1</jibun><umdNm>나동</umdNm></item>")


def xml(items, total=None, code="000"):
    return (f"<response><header><resultCode>{code}</resultCode><resultMsg>OK</resultMsg></header><body><items>"
            f"{''.join(items)}</items><totalCount>{len(items) if total is None else total}</totalCount></body></response>")


def one(params, c=""):
    ym = params["DEAL_YMD"]
    return ITEM.format(c=c, y=ym[:4], m=int(ym[4:]))


class FetchTest(unittest.TestCase):
    def test_pages_are_joined_and_short_months_fail(self):
        df = rf.month("sale", "1", "202501", "k", lambda u, p: xml([one(p)], total=3))
        self.assertEqual((len(df), df.iloc[0]["price"], df.iloc[0]["ymd"]), (3, "50000", "20250103"))
        with self.assertRaises(RuntimeError):
            rf.month("sale", "1", "202501", "k", lambda u, p: xml([one(p)] if p["pageNo"] == 1 else [], total=3))

    def test_unused_fields_are_kept(self):
        extra = lambda p: one(p).replace("<floor>", "<buyerGbn>법인</buyerGbn><floor>")  # noqa: E731
        df = rf.month("sale", "1", "202501", "k", lambda u, p: xml([one(p), extra(p)]))
        self.assertEqual(sorted(df["buyerGbn"]), ["", "법인"])
        with tempfile.TemporaryDirectory() as t:  # 칸이 다른 달끼리 합쳐도 빈칸으로 남는다
            old = rf.month("sale", "1", "202412", "k", lambda u, p: xml([one(p)]))
            rf.write(t, "sale", "1", rf.pd.concat([old, df]))
            self.assertEqual(list(rf.read(t, "sale", "1")["buyerGbn"]), ["", "", "법인"])

    def test_refusal_stops_and_key_is_hidden(self):
        calls = []

        def get(u, p):
            calls.append(1)
            return "<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>LIMIT</returnAuthMsg>" \
                   "<returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"
        with tempfile.TemporaryDirectory() as t:
            failed = rf.update(t, ["1", "2"], "k", date(2026, 12, 26), get, workers=1)
        self.assertEqual((len(calls), len(failed)), (2, 2))
        self.assertNotIn("a+b", rf.scrub("x serviceKey=a%2Bb&y a+b", "a+b"))

    def test_update_refetches_recent_months_without_doubling(self):
        with tempfile.TemporaryDirectory() as t:
            seen = []

            def get(u, p):
                seen.append(p["DEAL_YMD"])
                return xml([one(p)])
            self.assertEqual(rf.update(t, ["1"], "k", date(2026, 12, 26), get), [])
            n = len(rf.read(t, "sale", "1"))
            self.assertEqual(n, 252)  # 2006-01 ~ 2026-12
            seen.clear()
            rf.update(t, ["1"], "k", date(2026, 12, 27), get)
            self.assertEqual(sorted(set(seen)), ["202609", "202610", "202611", "202612"])
            self.assertEqual(len(rf.read(t, "sale", "1")), n)

    def test_requests_are_shared_across_sido_and_completeness(self):
        with tempfile.TemporaryDirectory() as t:
            left, day = {"sale": 300, "rent": 1000}, date(2026, 12, 26)
            get = lambda u, p: xml([one(p)])  # noqa: E731
            rf.update(Path(t) / "a", ["1"], "k", day, get, left)
            self.assertTrue(rf.complete(Path(t) / "a", ["1"], day))
            book = Path(t) / "a" / "months.json"
            done = json.loads(book.read_text())
            for month, ok in (("202407", True), ("202606", False)):
                book.write_text(json.dumps({**done, "rent/1": [m for m in done["rent/1"] if m != month]}))
                self.assertEqual(rf.complete(Path(t) / "a", ["1"], day), ok)
            rf.update(Path(t) / "b", ["2"], "k", day, get, left)
            self.assertEqual(left, {"sale": 0, "rent": 1000 - 192 * 2})
            self.assertFalse(rf.complete(Path(t) / "b", ["2"], day))
            self.assertEqual(rf.read(Path(t) / "b", "sale", "2")["ymd"].min()[:6], "202301")  # 최근 달부터 48달


class NationTest(unittest.TestCase):
    def test_slim_keeps_last_month(self):
        idx = {f"2026-{m:02d}": m for m in range(1, 12)}
        s = nation.slim({"지수": idx, "구": [{"구": "가", "지수": idx}]})
        self.assertEqual(list(s["지수"]), ["2026-02", "2026-05", "2026-08", "2026-11"])


def fake(growth=0.01, n_units=60, months=120, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for m in range(months):
        # 뒤로 갈수록 비싼 단지가 더 많이 팔린다 — 평균만 보면 실제보다 많이 오른 것처럼 보인다
        for u in rng.choice(n_units, 30, p=(w := np.exp(np.arange(n_units) * m / 3000)) / w.sum()):
            rows.append((f"1|나동|{u}|가|84", pd.Period("2015-01", "M") + m,
                         20000 * (1 + u / 20) * np.exp(growth * m + rng.normal(0, 0.03))))
    d = pd.DataFrame(rows, columns=["unit", "month", "won"])
    return d.assign(code="1", dong="나동", apt="가", m2=84.0, built="2010", floor="5", day=d["month"].dt.to_timestamp())


class RealtyTest(unittest.TestCase):
    def test_index_recovers_growth_despite_mix_shift(self):
        d = fake()
        s = realty.index(d)
        self.assertAlmostEqual(np.log(s.iloc[-1] / s.iloc[0]), 0.01 * 119, delta=0.03)
        self.assertAlmostEqual(realty.change(d, 12, d["month"].max()), (np.exp(0.12) - 1) * 100, delta=1.5)

    def test_change_ignores_new_homes_and_stale_areas(self):
        d = fake(-0.005)
        new = fake(0.02, seed=1)
        new = new[new["month"] >= pd.Period("2022-01", "M")].assign(unit=lambda x: x["unit"] + "새집")
        end = d["month"].max()
        self.assertAlmostEqual(realty.change(pd.concat([d, new]), 60, end), (np.exp(-0.3) - 1) * 100, delta=1.5)
        self.assertIsNone(realty.change(d, 12, end + 9))

    def test_yearly_median_of_84(self):
        d = pd.DataFrame({"month": pd.PeriodIndex(["2020-03"] * 20 + ["2021-05"] * 19, freq="M"), "m2": 84.0, "won": 30000})
        d.loc[:9, "won"] = 40000
        big = d.assign(m2=120.0, won=90000)
        self.assertEqual({"2020": 35000}, realty.yearly(pd.concat([d, big])))  # 거래가 모자란 해와 다른 면적은 뺀다

    def test_small_flats_and_years_of_a_dong(self):
        d = pd.DataFrame({"month": pd.PeriodIndex(["2020-03"] * 8 + ["2021-05"] * 7, freq="M"), "m2": 84.0, "won": 30000})
        self.assertEqual([None] * 4 + [30000, None], realty.by_year(d, 2021))  # 거래가 모자란 해는 비운다
        self.assertIsNone(realty.by_year(d[8:], 2021))
        both = pd.concat([d, d.assign(m2=59.0, won=20000)])
        since = pd.Period("2021-01", "M")
        self.assertEqual({"59㎡(만원)": 20000, "전세 59㎡(만원)": None}, realty.small_flat(both, d, since))

    def test_rents_of_the_same_flats(self):
        """새로 지은 비싼 아파트가 늘어도 오른 것으로 보지 않고, 보증금을 올리고 월세를 내린 계약은 그대로로 본다."""
        row = lambda apt, ymd, area, won, deposit=1000, how="신규": {"dong": "가동", "jibun": "1", "apt": apt, "area": str(area), "ymd": ymd, "monthly": str(won), "deposit": str(deposit), "contract": how}  # noqa: E731
        rows = [r for n in range(30) for r in (row(f"큰{n}", "20250310", 84.9, 95), row(f"큰{n}", "20260310", 84.9, 105), row(f"작은{n}", "20250310", 30, 50), row(f"작은{n}", "20260310", 30, 45, 2000),
                                               row(f"새집{n}", "20260310", 84.9, 300), row(f"큰{n}", "20260410", 84.9, 60, how="갱신"), row(f"반전세{n}", "20250310", 84.9, 30, 50000), row(f"반전세{n}", "20260310", 84.9, 90, 50000))]
        with tempfile.TemporaryDirectory() as tmp:
            rf.write(tmp, "rent", "11110", pd.DataFrame(rows).reindex(columns=rf.COLS["rent"]))
            got = realty.rent_moves(tmp, ["11110", "11140"], pd.Period("2026-12", "M"))
            none = realty.rent_moves(tmp, ["11140"], pd.Period("2026-12", "M"))
        self.assertEqual((got["모두"]["작은"][:2], got["모두"]["모두"][1], none), ([0.0, 30], 60, {"모두": {}}))
        self.assertAlmostEqual(got["11110"]["모두"][0], 5, delta=1)  # 큰 집은 10% 오르고 작은 집은 그대로

    def test_dearest_quarter(self):
        """가장 비쌌던 석 달과 지금의 차이. 지금이 가장 비싸면 0이다."""
        end, rows = pd.Period("2026-12", "M"), []
        for n in range(84):
            m = end - n
            won = 100 * (1 + .25 * (1 - abs(n - 60) / 24) if abs(n - 60) < 24 else 1)  # 예순 달 앞에 가장 비쌌던 집 서른 곳
            rows += [{"unit": f"u{k}", "month": m, "won": won * (k + 1)} for k in range(30)]
        d = pd.DataFrame(rows)
        got = realty.peak(d, end)
        self.assertEqual(got["때"], ["2021-10", "2021-12"])
        self.assertEqual(got["그때보다(%)"], realty.change(d, 60, end))
        up = d.assign(won=d["won"].where(d["month"] <= end - 3, d["won"] * 2))
        self.assertEqual(realty.peak(up, end), {"때": ["2026-10", "2026-12"], "그때보다(%)": 0.0})
        self.assertIsNone(realty.peak(d[d["month"] > end - 24], end))

    def test_change_since_before_covid(self):
        d = fake(0.01, months=140)  # 2015-01 ~ 2026-08
        got = realty.older(d, d["month"].max())
        self.assertAlmostEqual(got["코로나 전(%)"], (np.exp(0.8) - 1) * 100, delta=3)  # 80달
        self.assertAlmostEqual(got["2년(%)"], (np.exp(0.24) - 1) * 100, delta=2)

    def test_buy_tax_steps(self):
        np.testing.assert_allclose(realty.buy_tax([50000, 75000, 120000]) * 100, [1.1, 2.2, 3.3])

    def test_flat_prices_make_buying_lose_and_boom_wins(self):
        for g, better in ((0.0, False), (0.01, True)):
            s = fake(g)
            b = realty.buy_or_rent(s, s.assign(won=s["won"] * 0.6), 4, 0.03)
            self.assertGreater(len(b), 50)
            self.assertEqual(bool(b["차이"].median() > 0), better)

    def test_buy_or_rent_by_hand(self):
        q = lambda p: pd.Period(p, "M")  # noqa: E731
        f = lambda rows: pd.DataFrame([{"unit": "u", "month": q(m), "day": q(m).to_timestamp(), "won": w}  # noqa: E731
                                       for m, w in rows])
        b = realty.buy_or_rent(f([("2015-01", 10000), ("2017-01", 12000)]), f([("2015-01", 6000)]), 2, 0.0)
        start = 10000 * (1 + 0.011 + realty.FEE_SALE)
        rentside = start - 6000 * realty.FEE_RENT + 2 * 10000 * (realty.HOLD_TAX + realty.FIX)
        self.assertAlmostEqual(b["차이"].iloc[0], (12000 * (1 - realty.FEE_SALE) - rentside) / 100, places=6)

    def test_persistence_is_near_zero_for_noise(self):
        rng, rows = np.random.default_rng(3), []
        for dong in range(30):
            for u in range(8):
                for m in range(0, 96, 3):
                    rows.append((f"1|{dong}동|{u}|가|84", pd.Period("2015-01", "M") + m, 30000 * np.exp(rng.normal(0, 0.05))))
        d = pd.DataFrame(rows, columns=["unit", "month", "won"])
        p = realty.persistence(d.assign(day=d["month"].dt.to_timestamp()))
        self.assertLess(abs(p["상관"].mean()), 0.12)


class StockTest(unittest.TestCase):
    def test_run_costs_and_tax(self):
        w, n = sr.run([0.1, 0.1], [True, True], [0, 0], cost=0.01, tax=0.2)
        gross = 0.99 * 1.21 * 0.99
        self.assertAlmostEqual(w, gross - 0.2 * (gross - 0.99))
        self.assertEqual(n, 1)
        self.assertAlmostEqual(sr.run([0.5, 0.5], [False, False], [0.01, 0.01])[0], 1.01 ** 2)

    def test_signal_does_not_see_the_future(self):
        idx = pd.date_range("2000-01-01", periods=60, freq="MS")
        d = pd.DataFrame({"주가": np.linspace(100, 160, 60), "배당": 0.0, "물가": 100.0, "장기금리": 3.0}, index=idx)
        e = d.copy()
        e.loc[idx[50]:, "주가"] = 1.0
        a = sr.compare(d, "2002-01", idx[49])
        b = sr.compare(e, "2002-01", idx[49])
        pd.testing.assert_frame_equal(a, b)

    def test_market_state_and_rules(self):
        days = pd.bdate_range("2020-01-02", "2026-12-24")

        def get(url, p):
            rows = [{"idxNm": "코스피", "basDt": f"{d:%Y%m%d}", "clpr": str(1000 + i)} for i, d in enumerate(days)]
            n, k = p["numOfRows"], p["pageNo"]
            return {"response": {"header": {"resultCode": "00"}, "body": {
                "totalCount": len(rows), "items": {"item": rows[(k - 1) * n:k * n]}}}}
        s = market.fetch("코스피", "k", get)
        self.assertEqual(len(s), len(days))
        st = market.state(s)
        self.assertEqual((st["날"], st["최고에서(%)"]), ("2026-12-24", 0.0))
        r = market.rules(s)
        self.assertEqual(r["끝"], "2026-11")
        self.assertGreater(r["사서 들고 있기"]["한 해(%)"], r["떨어지면 사기"]["한 해(%)"])


if __name__ == "__main__":
    unittest.main()
