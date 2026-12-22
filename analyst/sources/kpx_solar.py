"""한국전력거래소 지역별 시간별 태양광 발전량(공공데이터포털 15103243) — 하루치를 날짜(tradeYmd)로 받는다.

자료가 몇 주 늦게 올라온다: 2026-12-22에 날짜 없이 부른 응답의 마지막 날이 2026-11-02였고, 11-01은 432줄
(18개 지역 × 24시간)이 왔지만 11-15 · 12-15~21은 0건이었다. 그래서 매일 「어제」 대신, LOOKBACK일 전부터
아직 값이 없는 날을 차례로 묻고 처음 0건이 나오는 날에서 멈춘다(그 뒤 날짜도 아직 안 올라온 것).
0건인 날은 저장하지 않는다. 하루 요청은 보통 1~2번, 처음 한 번만 밀린 날 수만큼.
"""

from datetime import timedelta

from .base import fetch_all_pages, http_get_json, now_kst, save_raw, saved_rows

NAME = "kpx_solar"
SCHEDULE = "daily"  # collect.py가 이 값으로 hourly/daily에 넣는다
URL = "https://apis.data.go.kr/B552115/PvAmountByLocHr/getPvAmountByLocHr"
LOOKBACK = 70  # 일


def _total(pages):
    try:
        return int(pages[0]["response"]["body"]["totalCount"])
    except (KeyError, IndexError, TypeError, ValueError):
        return -1


def done(root, day):
    """그날(가장 최근 날)까지 값을 받았으면 끝 — 그 앞 날은 이미 차례로 받았다."""
    return saved_rows(root, NAME, day.isoformat())


def collect(root, key, day, get=http_get_json):
    """day까지 중 값이 아직 없는 날을 오래된 것부터 받고, 0건이 나오면 멈춘다."""
    saved, last_empty = [], None
    for i in range(LOOKBACK, -1, -1):
        d = day - timedelta(days=i)
        if saved_rows(root, NAME, d.isoformat()):
            continue
        ymd = d.strftime("%Y%m%d")
        pages = fetch_all_pages(URL, {"serviceKey": key, "dataType": "json", "tradeYmd": ymd}, rows=500, get=get)
        if _total(pages) <= 0:
            last_empty = d
            break
        rec = {"fetched_at": now_kst().isoformat(timespec="seconds"), "date": ymd, "pages": pages}
        save_raw(root, NAME, d.isoformat(), rec)
        saved.append(d.isoformat())
    got = f"{saved[0]}~{saved[-1]} {len(saved)}일 저장" if saved else "새로 저장한 날 없음"
    wait = f", {last_empty}부터는 아직 안 올라옴" if last_empty else ""
    return f"{NAME}: {got}{wait}"
