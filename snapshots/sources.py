"""지난 값을 다시 받을 수 없는 자료의 원천. 하나하나가 「그 순간의 값」이라 놓치면 되살릴 수 없다.

원천마다 이용 조건을 함께 적어 두고 저장 파일의 첫 줄에도 남긴다(나중에 사업 · 모델 학습에 쓸 때 근거).
행은 응답의 칸 이름을 바꾸지 않고 그대로 둔다.
"""

import functools
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

PORTAL = "https://apis.data.go.kr/"
KOGL1 = "공공누리 제1유형(출처표시, 상업적 이용 · 변경 가능)"
FREE = "이용허락범위 제한 없음"
SEOUL_TERMS = "별도 이용조건(출처표시, 데이터 설명의 유의사항)"  # 2026-12-27에 페이지를 다시 읽고 고침. 그 전 회차에는 공공누리 제1유형이라고 적혀 있다


class NotApproved(RuntimeError):
    """포털 활용신청을 아직 하지 않은 자료."""


class NoKey(RuntimeError):
    """인증키가 저장소에 없음."""


@functools.cache
def reached(host=urllib.parse.urlsplit(PORTAL).netloc):
    """이 서버에서 포털에 연결(TLS까지)이 맺어지는지 실행마다 한 번만 본다(analyst/sources/base.py의 reachable과 같은 방법).
    Actions 서버 가운데 포털이 막는 주소가 있는데, 자료마다 기다리면 한 회차가 28분을 끌어 지금 값이 멈춘다(2026-12-30)."""
    for _ in range(3):
        conn = http.client.HTTPSConnection(host, timeout=10)
        try:
            conn.connect()
            return True
        except OSError:
            continue
        finally:
            conn.close()
    return False


def get(url, timeout=30, retries=2):
    """본문을 글로 돌려준다. 오류 문구에 주소(인증키가 들어 있음)를 넣지 않는다."""
    if url.startswith(PORTAL) and not reached():
        raise RuntimeError("포털에 닿지 않는 서버")
    last = "?"
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as res:
                return res.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", "replace")
            if "SERVICE_KEY_IS_NOT_REGISTERED" in body:
                raise NotApproved("활용신청 전") from None
            reason = re.search(r"returnAuthMsg\W+([^\"<]+)", body)
            last = f"HTTP {err.code} {reason[1] if reason else ''}".strip()
            if err.code < 500:
                break
        except (OSError, urllib.error.URLError) as err:
            last = type(err).__name__
        if attempt < retries - 1:
            time.sleep(3)
    raise RuntimeError(f"요청 실패: {last}")


def parse(text):
    """JSON이나 XML 응답을 사전으로. 포털 자료는 JSON을 달라고 해도 XML로 오는 일이 있다."""
    text = text.strip()
    if not text.startswith("<"):
        return json.loads(text)

    def node(e):
        kids = list(e)
        if not kids:
            return (e.text or "").strip()
        out = {}
        for k in kids:
            v = node(k)
            if k.tag in out:
                if not isinstance(out[k.tag], list):
                    out[k.tag] = [out[k.tag]]
                out[k.tag].append(v)
            else:
                out[k.tag] = v
        return out
    root = ET.fromstring(text)
    return {root.tag: node(root)}


def find(obj, name):
    if isinstance(obj, dict):
        if name in obj:
            return obj[name]
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            got = find(v, name)
            if got is not None:
                return got
    return None


def rows_of(resp):
    """응답에서 행 목록을 찾는다. item이 하나면 목록이 아니라 사전으로 오기도 한다."""
    item = find(resp, "item")
    if isinstance(item, dict):
        return [item]
    if isinstance(item, list):
        return item

    def walk(o):
        if isinstance(o, list):
            return o if o and all(isinstance(x, dict) for x in o) else None
        if isinstance(o, dict):
            for v in o.values():
                got = walk(v)
                if got:
                    return got
        return None
    return walk(resp) or []


def page_of(path, params, key, page, size, fetch=get, *how):
    """한 쪽의 응답. how는 get에 넘길 기다릴 시간과 시도 수."""
    q = urllib.parse.urlencode({"serviceKey": key, "pageNo": page, "numOfRows": size, **params})
    url = f"{PORTAL}{path}?{q}"
    resp = parse(fetch(url, *how) if fetch is get else fetch(url))
    code = find(resp, "resultCode")
    if str(code) in ("3", "03", "K3"):  # NODATA. 창구나 출국장이 닫힌 때
        return {"totalCount": 0}
    if code is not None and str(code) not in ("0", "00", "000", "K0"):
        raise RuntimeError(f"API 오류 {code} {find(resp, 'resultMsg')}")
    return resp


def pages(path, params, key, size=1000, fetch=get, workers=1, timeout=30, short=0.01):
    """모든 쪽의 행. 한 쪽이라도 실패하면 그 회차 전체를 버린다(반쪽 표를 온전한 것으로 남기지 않는다)."""
    one = lambda page: page_of(path, params, key, page, size, fetch, timeout)  # noqa: E731
    first = one(1)
    out = list(rows_of(first))
    try:
        total = int(find(first, "totalCount"))
    except (TypeError, ValueError):
        raise RuntimeError("totalCount가 없어 다 받았는지 알 수 없음") from None
    with ThreadPoolExecutor(workers) as pool:
        for resp in pool.map(one, range(2, -(-total // size) + 1)):
            out += rows_of(resp)
    # 쪽을 넘기는 사이 행이 드나드는 자료가 있어 short 비율까지는 모자라도 받아들인다
    if len(out) < total * (1 - short):
        raise RuntimeError(f"{total}줄 중 {len(out)}줄만 옴")
    return out


# ── 서울 실시간 도시데이터 ─────────────────────────────────────────

SEOUL = "http://openapi.seoul.go.kr:8088"
# 2026-12-26에 POI001~135를 모두 불러 값이 온 121곳. 아래 빈 번호와 132부터는 ERROR-500이 왔다.
# 서울시가 장소를 늘리면 번호를 더해야 한다
_EMPTY = {22, 28, 57, 62, 65, 69, 75, 97, 99, 113}
PLACES = [f"POI{i:03d}" for i in range(1, 132) if i not in _EMPTY]
SAMPLE = "광화문·덕수궁"  # 인증키 없이 열려 있는 한 곳


def seoul_row(d):
    """한 곳의 응답(약 170KB)에서 사람 · 소비 · 이동 · 날씨만 남긴다. 도로 선분 좌표 · 행사 안내 · 버스 정류장 목록은 버린다."""
    drop = ("AREA_CONGEST_MSG", "ROAD_MSG")
    first = lambda k: (d.get(k) or [{}])[0] if isinstance(d.get(k), list) else (d.get(k) or {})
    clean = lambda x: {k: v for k, v in x.items() if k not in drop and not k.endswith("_MSG")}
    road = d.get("ROAD_TRAFFIC_STTS")
    weather = first("WEATHER_STTS")
    return {
        "AREA_NM": d.get("AREA_NM"), "AREA_CD": d.get("AREA_CD"),
        "LIVE_PPLTN_STTS": clean(first("LIVE_PPLTN_STTS")),
        "LIVE_CMRCL_STTS": clean(first("LIVE_CMRCL_STTS")),
        "LIVE_SUB_PPLTN": first("LIVE_SUB_PPLTN"), "LIVE_BUS_PPLTN": first("LIVE_BUS_PPLTN"),
        "AVG_ROAD_DATA": clean(road.get("AVG_ROAD_DATA") or {}) if isinstance(road, dict) else {},
        "PRK_STTS": [{k: p.get(k) for k in ("PRK_CD", "CPCTY", "CUR_PRK_CNT", "CUR_PRK_TIME")}
                     for p in d.get("PRK_STTS") or [] if isinstance(p, dict) and p.get("CUR_PRK_YN") == "Y"],
        "SBIKE_STTS": [{k: p.get(k) for k in ("SBIKE_SPOT_ID", "SBIKE_PARKING_CNT", "SBIKE_RACK_CNT")}
                       for p in d.get("SBIKE_STTS") or [] if isinstance(p, dict)],
        "WEATHER_STTS": {k: v for k, v in clean(weather).items() if k not in ("FCST24HOURS", "NEWS_LIST")},
        "ACDNT_CNT": len(d.get("ACDNT_CNTRL_STTS") or []), "EVENT_CNT": len(d.get("EVENT_STTS") or []),
    }


def seoul(key, fetch=get):
    names = PLACES if key else [SAMPLE]

    def one(name):
        text = fetch(f"{SEOUL}/{key or 'sample'}/json/citydata/1/5/{urllib.parse.quote(name)}")
        resp = parse(text)
        if isinstance(resp.get("CITYDATA"), dict):
            return seoul_row(resp["CITYDATA"])
        code = find(resp, "RESULT.CODE") or find(resp, "CODE")
        raise RuntimeError(f"서울 API {code}")

    def safe(name):
        try:
            return one(name)
        except (RuntimeError, ValueError, ET.ParseError) as err:
            return f"{name}: {err}"
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(safe, names))
    rows = [r for r in got if isinstance(r, dict)]
    errors = [r for r in got if isinstance(r, str)]
    if not rows:
        raise RuntimeError(errors[0] if errors else "받은 곳이 없음")
    return rows, errors


def seoul_parking(key, fetch=get):
    """서울시 공영주차장 122곳이 한 번에 온다. 요금과 운영 시간은 거의 안 바뀌어 버리고 지금 값만 남긴다."""
    resp = parse(fetch(f"{SEOUL}/{key}/json/GetParkingInfo/1/1000/"))
    rows = find(resp, "row") or []
    if not rows:
        raise RuntimeError(f"서울 API {find(resp, 'RESULT.CODE') or find(resp, 'CODE')}")
    return [{k: r.get(k) for k in ("PKLT_CD", "PKLT_NM", "ADDR", "PRK_STTS_YN", "TPKCT", "NOW_PRK_VHCL_CNT", "NOW_PRK_VHCL_UPDT_TM")} for r in rows], []


# ── 공공데이터포털 ────────────────────────────────────────────────

BIKE_CITIES = ["1100000000", "2671000000", "2900000000", "3000000000", "3611000000", "4415000000",
               "4613000000", "4615000000", "4713000000", "4812000000", "4888000000"]


def bikes(key, fetch=get):
    rows, errors = [], []
    for city in BIKE_CITIES:
        try:
            got = pages("B551982/pbdo_v3/inf_101_00010002_v3", {"type": "JSON", "lcgvmnInstCd": city}, key, fetch=fetch)
        except NotApproved:
            raise
        except (RuntimeError, ValueError, ET.ParseError) as err:
            errors.append(f"{city}: {err}")
            continue
        rows += got
    if not rows:
        raise RuntimeError(errors[0] if errors else "0줄")
    return rows, errors


def parking(key, memo=None, fetch=get, size=250, patience=240):
    """이 서버는 2026-12-30 낮부터 느려져 1,000줄은 모두 끊기고, 250줄은 셋 중 하나쯤이 10~45초 만에 온다. 작게 나누어 patience(초) 동안 끊긴 쪽만 다시 묻는다.
    그래도 못 받은 쪽이 있으면 받은 쪽만 쌓고 몇 쪽이 빠졌는지 적는다(지난 값은 다시 받을 수 없다). 지금 값을 낼 때는 spare.py가 앞 회차로 빈 곳을 채운다.
    memo에는 쪽마다 마지막으로 받은 때를 적어 다음 회차에 물려주고, 오래된 쪽부터 묻는다. 그래야 몇 회차 만에 전국이 모인다."""
    memo = {} if memo is None else memo
    end, got, why = time.monotonic() + patience, {}, "?"

    def one(page):
        nonlocal end, why
        if time.monotonic() >= end:
            return
        try:
            got[page] = page_of("B553881/Parking_v1/PrkRealtimeInfo_v1", {"format": 2}, key, page, size, fetch, 50, 1)
            memo[str(page)] = int(time.time())
        except NotApproved:
            raise
        except (RuntimeError, ValueError, ET.ParseError) as err:  # 끊지 않고 JSON이 아닌 글(「result_code:'-999'」)을 주기도 한다
            why = str(err) if isinstance(err, RuntimeError) else "JSON이 아닌 답"
            if re.search(r"API 오류|HTTP 4|닿지 않는", why):  # 다시 물어도 같은 것
                end = 0

    left = list(range(1, 21))
    while left and time.monotonic() < end:
        left.sort(key=lambda p: memo.get(str(p), 0))
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one, left))
        total = max((int(find(r, "totalCount") or 0) for r in got.values()), default=20 * size)
        left = [p for p in range(1, -(-total // size) + 1) if p not in got]
        if left and time.monotonic() < end:
            time.sleep(2)
    rows = [r for p in sorted(got) for r in rows_of(got[p])]
    if not rows:
        raise RuntimeError(why)
    return rows, [f"{len(left)}쪽을 못 받음({why})"] if left else []


def bank_queue(key, fetch=get):
    """전 영업점이 한 번에 온다. 창구 목록이 영업점 안에 들어 있어 영업점 하나를 한 줄로 둔다."""
    resp = parse(fetch(f"{PORTAL}B190021/totBrStateInq/gettotBrStateInq?{urllib.parse.urlencode({'serviceKey': key})}"))
    rows = find(resp, "brcdList")
    if not rows and str(find(resp, "tncd")) != "404":  # 404는 「운영 시간이 아닙니다」
        raise RuntimeError(f"IBK 응답 {find(resp, 'tncd')} {find(resp, 'tncdCon')}")
    return ([rows] if isinstance(rows, dict) else rows or []), []


def departure(key, fetch=get):
    """인천공항은 터미널마다 활용신청이 따로다. 한쪽만 되면 되는 쪽을 받는다."""
    rows, errors = [], []
    for terminal, path in (("T1", "statusOfDepartureCongestion/getDepartureCongestion"),
                           ("T2", "statusOfDepartureCongestionT2/getDepartureCongestionT2")):
        try:
            rows += [{"terminal": terminal, **r} for r in pages(f"B551177/{path}", {"type": "json"}, key, 100, fetch)]
        except (RuntimeError, ValueError, ET.ParseError) as err:
            errors.append(err)
    if len(errors) == 2:
        raise errors[0]
    return rows, [str(e) for e in errors]


def daejeon(key, fetch=get):
    """대전시 주차장 756곳 가운데 자리 수를 적은 곳은 열 곳뿐이라(2027-01-02) 그것만 남긴다. 구를 빼고 적은 주소는 같은 동의 다른 주차장을 보고 「구」를 적어 둔다.
    한 쪽에 50곳이 한도라 열여섯 번 묻는데 가끔 끊긴다. 곳마다 따로 쓰는 값이라 끊긴 쪽은 두고 받은 쪽만 쌓는다."""
    path, size, rows, where, errors = "6300000/pis/parkinglotIF", 50, [], {}, []
    first = page_of(path, {}, key, 1, size, fetch, 30, 4)

    def one(page):
        try:
            return rows_of(page_of(path, {}, key, page, size, fetch, 30, 3))
        except (RuntimeError, ValueError, ET.ParseError) as err:
            errors.append(f"{page}쪽: {err}")
            return []
    with ThreadPoolExecutor(2) as pool:
        for got in [rows_of(first), *pool.map(one, range(2, -(-int(find(first, "totalCount")) // size) + 1))]:
            rows += got
    for r in rows:
        if m := re.search(r"([가-힣]+구)\s*([가-힣\d]+동)", str(r.get("address"))):
            where[m[2]] = m[1]
    out = [r for r in rows if str(r.get("totalQty") or "0") != "0"]
    for r in out:
        if (m := re.match(r"(?:대전(?:광역)?시?\s*)?([가-힣\d]+동)", str(r.get("address")).strip())) and m[1] in where:
            r["구"] = where[m[1]]
    return out, errors


def simple(path, params, size=1000, **kw):
    return lambda key, fetch=get: (pages(path, params, key, size, fetch, **kw), [])


@dataclass
class Source:
    name: str
    title: str
    provider: str
    license: str
    page: str
    gap: int  # 분. 앞서 받은 지 이만큼 지나야 다시 받는다
    fetch: Callable = field(repr=False)
    key: str = "DATA_GO_KR_KEY"
    key_optional: bool = False
    eager: bool = False  # 일부만 받았으면 gap을 기다리지 않고 다음 회차에 다시 받는다. fetch에 이어 쓸 기록(memo)도 준다
    born: str = ""  # 받기 시작한 날. 그날까지의 하루 묶음은 없거나 반쪽이어도 문제로 보지 않는다
    may_be_empty: bool = False  # 밤 · 휴일에 0줄이 정상인 자료. 0줄이면 파일 없이 받은 것으로만 친다


D = "https://www.data.go.kr/data/%s/openapi.do"
SOURCES = [
    Source("seoul_city", "서울 주요 장소 실시간 인구 · 소비 · 이동", "서울특별시(통신 · 카드사 자료 가공)", SEOUL_TERMS,
           "https://data.seoul.go.kr/dataList/OA-21285/A/1/datasetView.do", 28, seoul, "SEOUL_KEY", True),
    # 바뀐 지 10분 안의 충전기만 준다(period 최대 10). 실행 간격이 12분쯤이라 약간은 빠진다.
    # 10분 창이 계속 움직여 쪽 사이에 행이 바뀐다(16,635줄 중 16,442줄이 온 적 있음)
    Source("ev_status", "전국 전기차 충전기 상태 변화", "한국환경공단", KOGL1 + " · 제3자 권리(저작권 표시)", D % 15076352, 9,
           simple("B552584/EvCharger/getChargerStatus", {"period": 10, "dataType": "JSON"}, 9999, short=0.05)),
    Source("bike", "전국 공영자전거 대여소별 남은 자전거", "행정안전부 · 한국지역정보개발원", FREE, D % 15126639, 28, bikes),
    # v2(김해 · 청주 · 대구)는 v1과 같은 행을 돌려줘 v1만 받는다(2026-12-26)
    Source("airport_crowd", "공항 혼잡도", "한국공항공사", FREE, D % 15159598, 18,
           simple("B551178/airport-congestion/v1", {"type": "JSON"}, 100)),
    Source("airport_parking", "전국 공항 주차장 실시간", "한국공항공사", FREE, D % 15158681, 18,
           simple("B551178/parking-realtime-status/info", {"type": "JSON"}, 100)),
    # 영업 시간이 아니면 404와 빈 목록을 준다. 영업 중에는 568곳(2026-12-28 월요일 오전)
    Source("bank_queue", "기업은행 전 영업점 창구별 대기 손님", "중소기업은행", FREE, D % 15125567, 9, bank_queue, may_be_empty=True),
    # 아래 셋은 지자체 코드 없이 부르면 전국이 온다. 값을 보내지 않게 된 곳은 옛 줄이 남으니 totDt를 볼 것
    Source("office_queue", "전국 민원실 창구별 대기", "행정안전부 · 한국지역정보개발원", FREE, D % 15156872, 9,
           simple("B551982/cso_v2/cso_realtime_v2", {"type": "JSON"}), may_be_empty=True),
    Source("departure_queue", "인천공항 출국장별 대기 인원 · 시간", "인천국제공항공사", FREE, D % 15148225, 9, departure,
           may_be_empty=True),
    Source("library_seat", "전국 공공도서관 열람실 좌석", "행정안전부 · 한국지역정보개발원", FREE, D % 15142580, 28,
           simple("B551982/plr_v3/rlt_rdrm_info_v3", {"type": "JSON"}), may_be_empty=True),
    Source("locker", "역 · 관광지 공영 물품보관함 빈 칸", "행정안전부 · 한국지역정보개발원", FREE, D % 15142469, 28,
           simple("B551982/psl_v3/locker_realtime_use_v3", {"type": "JSON"}), may_be_empty=True),
    Source("seoul_parking", "서울 공영주차장 실시간", "서울특별시", FREE, "https://data.seoul.go.kr/dataList/OA-21709/A/1/datasetView.do", 18, seoul_parking, "SEOUL_KEY", born="2027-01-02"),
    # 아래 다섯은 parking과 같은 것을 지자체와 공항이 따로 준다(parking_more.py). 전국 서버가 멈춰도 이곳들은 실제 값으로 답한다 [우준이 활용신청, 2027-01-02]
    Source("incheon_parking", "인천공항 주차장 실시간", "인천국제공항공사", FREE, D % 15095047, 18,
           simple("B551177/StatusOfParking/getTrackingParking", {"type": "json"}, 100), born="2027-01-02"),
    Source("suseong_parking", "대구 수성구 주차장 실시간", "대구광역시 수성구", FREE, D % 15141850, 18,
           simple("3460000/ParkingLotInfoService/parkingLotRtSttus", {}), born="2027-01-02"),
    Source("yeosu_parking", "여수 공공주차장 실시간", "전남광주통합특별시 여수시", FREE, D % 15179066, 18,
           simple("5785000/ParkingService/Parking", {}), born="2027-01-02"),
    Source("gangneung_parking", "강릉 주차장 실시간", "강원특별자치도 강릉시", FREE, D % 15140011, 18,
           simple("4201000/GNitsTrafficInfoService_1.0/getParkRltm", {}), born="2027-01-02"),
    Source("daejeon_parking", "대전 주차장 실시간", "대전광역시", FREE, D % 15083717, 28, daejeon, born="2027-01-02"),
    # 느릴 때는 5분까지 걸려, 다른 자료가 기다리지 않게 뒤에 둔다. 다음 회차(12분)는 막지 않는다
    Source("parking", "전국 주차장 실시간 빈자리", "한국교통안전공단", FREE, D % 15099883, 28, parking, eager=True),
    # 53만 대 · 54쪽 · 쪽마다 12초쯤(2026-12-26). 오래 걸리므로 맨 뒤에 둔다
    Source("ev_charger", "전국 전기차 충전기 목록", "한국환경공단", KOGL1 + " · 제3자 권리(저작권 표시)", D % 15076352, 7 * 1440 - 30,
           simple("B552584/EvCharger/getChargerInfo", {"dataType": "JSON"}, 9999, workers=4, timeout=90)),
]
