"""날마다의 살림 자료(facts/daily.py), 여는 시간(facts/doors.py), 특보와 지수(snapshots/alert.py)를 줄이는 법. 지어낸 응답으로 본다."""

import json
import re
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from facts import daily, doors
from snapshots import alert, now

TODAY = date(2026, 12, 30)


def xml(items):
    return "<response><header><resultCode>00</resultCode></header><body><items>" + "".join("<item>" + "".join(f"<{k}>{v}</{k}>" for k, v in i.items()) + "</item>" for i in items) + f"</items><totalCount>{len(items)}</totalCount></body></response>"


def green(name, day="20261229", se="소매", **more):
    return {"item_nm": name, "vrty_nm": "가을", "grd_nm": "상품", "se_nm": se, "unit": "포기", "unit_sz": "1", "exmn_ymd": day, "exmn_dd_prc": "3124", "dd1_bfr_prc": "3134", "ww1_bfr_prc": "3144", "mm1_bfr_prc": "2647", "yy1_bfr_prc": None} | more


class BasketTest(unittest.TestCase):
    def test_only_fresh_retail_prices(self):
        rows = [green(f"품목{n}") for n in range(45)] + [green("철 지난 것", "20261101"), green("도매", se="중도매")]
        got = daily.greens("k", TODAY, lambda url, p: json.dumps({"response": {"body": {"items": {"item": rows}, "totalCount": len(rows)}}}))
        self.assertEqual(len(got), 45)
        self.assertEqual(got[0], ["품목0", "가을", "상품", "1포기", "2026-12-29", 3124, 3134, 3144, 2647, None])

    def test_meat_looks_back_for_the_last_survey(self):
        def get(url, p):
            if p["standYmd"][-2:] in ("30", "23") and p["standYmd"].startswith("202612"):  # 오늘 것은 아직 없다
                return xml([])
            base = {"judgeKindNm": "소", "itemNm": p.get("itemCd", "알"), "grdNm": "1등급", "unit": "원/100g", "ntslPrc": "9,000" if p["standYmd"] > "20261225" else "8000", "minPrc": "7000", "maxPrc": "10000", "regionPrc1": "9100"}
            return xml([base | {"standYmd": p["standYmd"]}, base | {"standYmd": "평년", "ntslPrc": "1"}])
        got = daily.meats("k", TODAY, get)
        self.assertEqual(got[0][3:10], ["100g", "2026-12-29", 9000, 8000, 8000, 8000, 7000])
        self.assertEqual(got[0][11][:2], [9100, None])

    def test_one_side_failing_keeps_the_last(self):
        def get(url, p):
            raise RuntimeError("막힘")
        self.assertRaises(ValueError, daily.basket, "k", {}, TODAY, get)
        got, why = daily.basket("k", {"농산물": [["배추", "가을", "상품", "1포기", "2026-12-28", 3000]]}, TODAY, get)
        self.assertEqual(got["쌓은 값"], {"배추|가을|상품": {"2026-12-28": 3000}})
        self.assertEqual(len(why), 2)


class ApplyTest(unittest.TestCase):
    def test_home(self):
        r = {"HOUSE_MANAGE_NO": "1", "HOUSE_NM": "가나  자이", "HSSPLY_ADRES": "인천광역시 부평구 삼산동 1", "SUBSCRPT_AREA_CODE_NM": "인천", "TOT_SUPLY_HSHLDCO": 52, "RCRIT_PBLANC_DE": "2026-12-28", "RCEPT_BGNDE": "2027-01-07", "RCEPT_ENDDE": "2027-01-11", "SPSPLY_RCEPT_BGNDE": "2027-01-07", "SPSPLY_RCEPT_ENDDE": "2027-01-07",
             "GNRL_RNK1_CRSPAREA_RCPTDE": "2027-01-08", "GNRL_RNK1_ETC_AREA_ENDDE": "2027-01-08", "PRZWNER_PRESNATN_DE": "20270118", "MVN_PREARNGE_YM": "202902", "RENT_SECD_NM": "분양주택", "PARCPRC_ULS_AT": "N"}
        h = daily.home("아파트", r)
        self.assertEqual((h["이름"], h["곳"], h["접수"], h["발표"], h["입주"], h["임대"]), ("가나 자이", "인천 부평구", ["2027-01-07", "2027-01-11"], "2027-01-18", "2029-02", False))
        self.assertEqual(h["차례"], [["특별공급", "2027-01-07", "2027-01-07"], ["1순위", "2027-01-08", "2027-01-08"]])

    def test_sizes(self):
        self.assertEqual(daily.sizes([{"HOUSE_TY": "059.7537A", "SUPLY_HSHLDCO": 4, "SPSPLY_HSHLDCO": 5, "LTTOT_TOP_AMOUNT": "49400"}, {"HOUSE_TY": "084.9109A", "SUPLY_HSHLDCO": 4, "LTTOT_TOP_AMOUNT": "75,840"}, {"TP": "A", "EXCLUSE_AR": "49.3700", "SUPLY_HSHLDCO": 6, "SUPLY_AMOUNT": "59670"}]),
                         [["59A", 59.8, 9, 49400], ["84A", 84.9, 4, 75840], ["A", 49.4, 6, 59670]])


class DoorsTest(unittest.TestCase):
    def test_week(self):
        w = doors.week({"dutyTime1s": "0900", "dutyTime1c": "1800", "dutyTime6s": "2000", "dutyTime6c": "0200", "dutyTime7s": "0000", "dutyTime7c": "0000", "dutyTime8s": "0000", "dutyTime8c": "2400"})
        self.assertEqual(w, ["0900-1800", "", "", "", "", "2000-2600", "", "0000-2400"])

    def test_which_clinics_are_kept(self):
        self.assertFalse(doors.late(["0900-1830"] * 5 + ["0900-1300", "", ""]))
        for w in (["0900-2100"] + [""] * 7, ["0900-1800"] * 5 + ["0900-1800", "", ""], [""] * 6 + ["0900-1300", ""]):
            self.assertTrue(doors.late(w))

    def test_place_and_name(self):
        self.assertEqual(doors.spot({"dutyAddr": "경기도 수원시 팔달구 매산로 1 (매산로1가)", "wgs84Lon": "127.00001", "wgs84Lat": "37.2"}), ("경기 수원시", "팔달구 매산로 1 (매산로1가)", 127.0, 37.2))
        self.assertEqual(doors.spot({"dutyAddr": "세종특별자치시 한누리대로 1", "wgs84Lon": "0", "wgs84Lat": "0"}), ("세종 세종시", "한누리대로 1", None, None))
        self.assertEqual(doors.name("(의)가산의료재단광동병원"), "가산의료재단광동병원")


NOW = datetime(2026, 12, 30, 19, 40, tzinfo=now.KST)
STATUS = {"t6": "o 건조주의보 : 강원도(동해평지, 속초평지), 경상북도(울진평지)\r\no 한파경보 : 대구광역시(군위 제외), 서울특별시", "t7": "(1) 풍랑 예비특보\r\no 12월 31일 새벽(00시~06시) : 남해동부바깥먼바다, 제주도남동쪽바깥먼바다", "tmFc": 202612301000}


class AlertTest(unittest.TestCase):
    def test_status(self):
        got = alert.warnings(STATUS)
        self.assertEqual(got["발표"], "2026-12-30T10:00")
        self.assertEqual(got["지금"], [["건조주의보", [["강원도", ["동해평지", "속초평지"], False], ["경상북도", ["울진평지"], False]]], ["한파경보", [["대구광역시", ["군위"], True], ["서울특별시", [], False]]]])
        self.assertEqual(got["예비"], [["풍랑 예비특보", "12월 31일 새벽(00시~06시)", [["남해동부바깥먼바다", [], False], ["제주도남동쪽바깥먼바다", [], False]]]])
        self.assertEqual(alert.warnings({"t6": "o 없음", "t7": "o 없음", "tmFc": 202612301000})["지금"], [])
        self.assertRaises(ValueError, alert.warnings, {"t6": "다른 글", "tmFc": 202612301000})

    def test_build_keeps_what_it_could_not_get(self):
        calls = []

        def get(path, params, key, size, **_):
            calls.append(path.split("/")[-1])
            if "Pwn" in path:
                return [STATUS]
            if "UVIdx" in path:
                return [{"areaNo": f"{11110 + n}00000", "h0": "0", "h3": "1"} for n in range(210)] + [{"areaNo": "1111051500", "h0": "9"}] if params["time"] == "2026123015" else []
            if path.endswith("TyphoonInfo"):
                return [{"tmFc": 202612301600, "typSeq": 3, "tmSeq": 1, "typName": "상우", "typTm": 202612301500, "typLoc": "괌 서쪽 해상", "typWs": 32}]
            return [{"tm": 202612311500, "fcLocKo": "괌 서쪽 먼 해상", "ws": 35}]
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(alert.build(Path(d), "k", NOW, now.load, now.write, get), ["자외선", "태풍", "특보"])
            got = now.load(Path(d) / alert.FILE)
            self.assertEqual((got["자외선"]["발표"], len(got["자외선"]["곳"]), got["자외선"]["곳"]["11110"][:3]), ("2026-12-30T15:00", 210, [0, 1, None]))
            self.assertEqual((got["태풍"]["태풍"][0]["이름"], got["태풍"]["태풍"][0]["앞날"][0]["바람"]), ("상우", 35))
            self.assertNotIn("getOakPollenRiskIdxV3", calls)

            def fail(*_, **__):
                raise RuntimeError("막힘")
            self.assertEqual(alert.build(Path(d), "k", NOW + timedelta(hours=2), now.load, now.write, fail), ["자외선", "태풍", "특보"])
            self.assertEqual(alert.build(Path(d), "k", NOW + timedelta(hours=4), now.load, now.write, fail), ["자외선", "태풍"])

    def test_pollen_only_in_season(self):
        asked = []

        def get(path, params, key, size, **_):
            asked.append((path.split("/")[-1], params.get("time")))
            return [STATUS] if "Pwn" in path else [{"areaNo": "2800000000", "today": "", "tomorrow": "2", "dayaftertomorrow": "3", "todaysaftertomorrow": "1"}] if "Pollen" in path else []
        with tempfile.TemporaryDirectory() as d:
            alert.build(Path(d), "k", NOW.replace(month=4), now.load, now.write, get)
            self.assertEqual(now.load(Path(d) / alert.FILE)["꽃가루"]["종류"], {"참나무": {"28000": [None, 2, 3, 1]}, "소나무": {"28000": [None, 2, 3, 1]}})
        self.assertIn(("getOakPollenRiskIdxV3", "2026043018"), asked)
        self.assertFalse([a for a in asked if re.search("Weeds", a[0])])


if __name__ == "__main__":
    unittest.main()
