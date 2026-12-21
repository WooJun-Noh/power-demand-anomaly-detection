"""한국전력거래소 지역별 시간별 태양광 발전량(공공데이터포털 15103243) — 하루치를 날짜로 받는다."""

from .base import fetch_all_pages, http_get_json, now_kst, save_raw, saved_rows

NAME = "kpx_solar"
SCHEDULE = "daily"  # collect.py가 이 값으로 hourly/daily에 넣는다
URL = "https://apis.data.go.kr/B552115/PvAmountByLocHr/getPvAmountByLocHr"


def done(root, day):
    """행이 든 응답을 받았으면 끝. 0건으로 온 날은 뒤 회차가 다시 받는다(그때마다 줄이 하나 더 붙음)."""
    return saved_rows(root, NAME, day.isoformat())


def _total(pages):
    try:
        return int(pages[0]["response"]["body"]["totalCount"])
    except (KeyError, IndexError, TypeError, ValueError):
        return -1


def collect(root, key, day, get=http_get_json):
    """day: datetime.date (KST 기준 그날)."""
    ymd = day.strftime("%Y%m%d")
    pages = fetch_all_pages(URL, {"serviceKey": key, "dataType": "json", "tradeYmd": ymd}, rows=500, get=get)
    rec = {"fetched_at": now_kst().isoformat(timespec="seconds"), "date": ymd, "pages": pages}
    if _total(pages) == 0:
        # 날짜를 주면 12/15~19 · 12/10 모두 0건이었다(2026-12-20 확인). 날짜 없이 부르면 무엇을 주는지 함께 남긴다
        # 첫 쪽(100줄)만 — 모든 쪽을 받다가 하루 요청 한도를 넘겼다(2026-12-21, HTTP 429)
        rec["latest"] = [get(URL, {"serviceKey": key, "dataType": "json", "pageNo": 1, "numOfRows": 100})]
    path = save_raw(root, NAME, day.isoformat(), rec)
    return f"{NAME}: 저장 {path}"
