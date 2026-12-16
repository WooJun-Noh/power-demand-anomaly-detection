"""수집 입구. GitHub Actions가 예약 실행으로 부른다.

    python -m analyst.collect hourly --out data          # 매시간: 현재 수요 · 오늘 5분 값
    python -m analyst.collect daily  --out data          # 매일: 어제(KST)의 태양광 · ASOS
    python -m analyst.collect daily  --out data --date 2026-12-15

인증키(DATA_GO_KR_KEY)가 없으면 아무것도 받지 않고 정상 종료한다.
키를 넣기 전에 예약 실행이 매번 실패로 뜨지 않게 하려는 것이다.
"""

import argparse
import sys
from datetime import date, timedelta

from .sources import kma_asos, kpx_now, kpx_solar, kpx_today
from .sources.base import KEY_ENV, now_kst, service_key


def main(argv=None):
    p = argparse.ArgumentParser(description="공공데이터 수집")
    p.add_argument("mode", choices=["hourly", "daily"])
    p.add_argument("--out", default="data", help="저장할 폴더")
    p.add_argument("--date", help="daily에서 받을 날짜(YYYY-MM-DD, KST). 기본은 어제")
    a = p.parse_args(argv)

    key = service_key()
    if key is None:
        print(f"건너뜀 — {KEY_ENV} 가 비어 있음")
        return 0

    failed = []
    if a.mode == "hourly":
        jobs = [lambda: kpx_now.collect(a.out, key), lambda: kpx_today.collect(a.out, key)]
    else:
        day = date.fromisoformat(a.date) if a.date else now_kst().date() - timedelta(days=1)
        jobs = [lambda: kpx_solar.collect(a.out, key, day),
                lambda: kma_asos.collect(a.out, key, day)]

    for job in jobs:  # 한 원천이 실패해도 나머지는 받는다
        try:
            print(job())
        except Exception as err:  # noqa: BLE001 — 원천마다 오류 종류가 다름
            # 휴대폰 로그 화면은 긴 줄을 자르므로 공백을 줄이고 60자씩 나눠 찍는다
            text = " ".join(str(err).replace("\\n", " ").split())
            print("실패:", file=sys.stderr)
            for i in range(0, len(text), 60):
                print("  " + text[i:i + 60], file=sys.stderr)
            failed.append(err)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
