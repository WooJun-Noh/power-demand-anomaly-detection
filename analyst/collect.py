"""수집 입구. GitHub Actions가 예약 실행으로 부른다.

    python -m analyst.collect hourly --out data          # 매시간: 현재 수요 · 오늘 5분 값
    python -m analyst.collect daily  --out data          # 매일: 어제(KST)의 태양광 · ASOS
    python -m analyst.collect daily  --out data --date 2026-12-15
    python -m analyst.collect check                      # 포털에 닿는지만 확인(안 닿으면 종료 코드 1)

인증키(DATA_GO_KR_KEY)가 없으면 아무것도 받지 않고 정상 종료한다.
키를 넣기 전에 예약 실행이 매번 실패로 뜨지 않게 하려는 것이다.

원천은 analyst/sources/ 안에서 NAME · SCHEDULE("hourly" 또는 "daily") · collect()를 가진 모듈을 저절로 찾는다.
새 원천은 파일 하나를 더하면 되고 이 파일은 고치지 않는다(설계도 5단계 완성 기준).
hourly 원천은 collect(root, key), daily 원천은 collect(root, key, day)를 갖는다.
"""

import argparse
import importlib
import pkgutil
import sys
from datetime import date, timedelta

from . import sources
from .sources.base import KEY_ENV, now_kst, reachable, saved, service_key


def plugins(schedule):
    """SCHEDULE이 schedule인 원천 모듈을 이름 순으로."""
    out = []
    for info in pkgutil.iter_modules(sources.__path__):
        mod = importlib.import_module(f"{sources.__name__}.{info.name}")
        if getattr(mod, "SCHEDULE", None) == schedule and hasattr(mod, "collect"):
            out.append(mod)
    return sorted(out, key=lambda m: m.NAME)


def main(argv=None):
    p = argparse.ArgumentParser(description="공공데이터 수집")
    p.add_argument("mode", choices=["hourly", "daily", "check"])
    p.add_argument("--out", default="data", help="저장할 폴더")
    p.add_argument("--date", help="daily에서 받을 날짜(YYYY-MM-DD, KST). 기본은 어제")
    a = p.parse_args(argv)

    key = service_key()
    if key is None:
        print(f"건너뜀 — {KEY_ENV} 가 비어 있음")
        return 0
    if a.mode == "check":
        return 0 if reachable() else 1

    failed = []
    if a.mode == "hourly":
        jobs = [lambda m=m: m.collect(a.out, key) for m in plugins("hourly")]
    else:
        day = date.fromisoformat(a.date) if a.date else now_kst().date() - timedelta(days=1)
        jobs = []
        for m in plugins("daily"):
            # 하루에 몇 번 돌아도 이미 받은 원천은 건너뛴다(서버가 응답하지 않은 회차를 뒤 회차가 메움)
            done = m.done(a.out, day) if hasattr(m, "done") else saved(a.out, m.NAME, day.isoformat())
            if done:
                print(f"{m.NAME}: {day} 이미 받음 — 건너뜀")
            else:
                jobs.append(lambda m=m: m.collect(a.out, key, day))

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
