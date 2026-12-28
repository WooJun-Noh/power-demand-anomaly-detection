"""행정안전부 인허가 조회 서비스(공공데이터포털). 가게마다 인허가일 · 폐업일이 있어 진짜 개업과 폐업을 안다.

모두 「이용허락범위 제한 없음」 · 업종마다 활용신청 필요 · 한 번에 100줄까지 · 업종마다 하루 호출 수가 정해져 있다.
"""

import datetime as dt
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from snapshots.sources import PORTAL, find, get, parse, rows_of

WAITS = (3, 10, 30, 60, 120)  # 초. 포털은 답 없이 끊는 때가 몇 분씩 있어 점점 오래 기다렸다 다시 부른다
SIZE = 100  # 포털이 알린 한 번의 최대 줄 수
REGION = "cond[OPN_ATMY_GRP_CD::EQ]"
UPDATED = "cond[DAT_UPDT_PNT::GTE]"

# 이름: (주소, 업종, 포털 번호, 하루 호출 한도)
KINDS = {
    "restaurant": ("general_restaurants_v2/info_v2", "일반음식점", "15154916", 3000),
    "cafe": ("rest_cafes_v2/info_v2", "휴게음식점", "15154921", 1000),
    "bakery": ("bakeries/info", "제과점영업", "15155252", 500),
    "beauty": ("beauty_salons_v2/info_v2", "미용업", "15154918", 1000),
    "fitness": ("fitness_centers/info", "체력단련장업", "15155077", 500),
    "lodging": ("lodgings/info", "숙박업", "15155124", 500),
    "clinic": ("clinics_v2/info_v2", "의원", "15154874", 1000),
    "pharmacy": ("pharmacies/info", "약국", "15154822", 500),
    "vet": ("animal_hospitals/info", "동물병원", "15154952", 500),
    "online": ("ecommerce_businesses_v2/info_v2", "통신판매업", "15154963", 4000),
}


class Spent(RuntimeError):
    """오늘 부를 수 있는 수를 다 씀."""


class Budget:
    """업종 하나의 하루 호출 수. 한도의 90%에서 멈춰 다른 쓰임에 조금 남긴다."""

    def __init__(self, used, limit):
        self.used, self.limit, self.lock = used, int(limit * 0.9), threading.Lock()

    def take(self):
        with self.lock:
            if self.used >= self.limit:
                raise Spent
            self.used += 1

    @property
    def left(self):
        return self.limit - self.used


def page(kind, key, budget, number, params):
    def fetch(url):  # 다시 부르는 것도 한도에 들어가므로 여기서 센다
        last = None
        for wait in (*WAITS, 0):
            budget.take()
            try:
                resp = parse(get(url, timeout=60, retries=1))
                if find(resp, "resultCode") is None:  # 200으로 오지만 알맹이가 없는 응답
                    raise RuntimeError("결과 코드가 없는 응답")
                return resp
            except (RuntimeError, ValueError, ET.ParseError) as err:
                last = err if isinstance(err, RuntimeError) else RuntimeError(f"읽을 수 없는 응답 {type(err).__name__}")
                if "LIMITED" in str(err) or "초과" in str(err):
                    raise Spent from None
                time.sleep(wait)
        raise last

    q = urllib.parse.urlencode({"serviceKey": key, "pageNo": number, "numOfRows": SIZE, "returnType": "json", **params})
    resp = fetch(f"{PORTAL}1741000/{KINDS[kind][0]}?{q}")
    code = str(find(resp, "resultCode"))
    if code not in ("0", "00", "000"):
        if code == "22":
            raise Spent
        raise RuntimeError(f"API 오류 {code} {find(resp, 'resultMsg')}")
    return int(find(resp, "totalCount")), list(rows_of(resp))


def fetch_all(kind, key, budget, params, workers=2):
    """조건에 맞는 모든 행. 관리번호로 겹친 것을 덜고, 알려 준 수와 다르면 버린다(반쪽을 온전한 것으로 남기지 않는다)."""
    total, rows = page(kind, key, budget, 1, params)
    more = -(-total // SIZE) - 1
    if more > budget.left:
        raise Spent
    with ThreadPoolExecutor(workers) as pool:
        for n, got in pool.map(lambda i: page(kind, key, budget, i, params), range(2, more + 2)):
            rows += got
    unique = {(r["OPN_ATMY_GRP_CD"], r["MNG_NO"]): r for r in rows}
    if len(unique) < total * 0.999:
        raise RuntimeError(f"{total}줄 중 {len(unique)}줄만 옴")
    return list(unique.values())


def today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
