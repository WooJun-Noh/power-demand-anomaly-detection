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
import json
import pkgutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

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


# 포털은 현재 · 오늘 수요를 서비스마다 하루 100번까지만 준다. 2026-12-22에 12분마다 100번 받은 뒤 19:48부터
# 자정까지 HTTP 429로 막혔다. 20분 안에 받은 원천은 건너뛰어 12분 주기 실행에서 24분마다(하루 60번쯤) 받는다.
# 실패하면 받은 기록이 없으므로 다음 실행이 바로 다시 받는다.
MIN_GAP = timedelta(minutes=20)
DAY_END = (23, 40)  # 이 시각부터는 그날 마지막 값을 놓치지 않게 늘 받는다


def fetched_recently(root, name, now):
    """오늘 파일의 마지막 fetched_at이 MIN_GAP 안이면 True."""
    if (now.hour, now.minute) >= DAY_END:
        return False
    for path in (Path(root) / "raw" / name).glob(f"{now:%Y-%m-%d}.json*"):
        try:
            last = json.loads(path.read_text(encoding="utf-8").strip().splitlines()[-1])
            if timedelta(0) <= now - datetime.fromisoformat(last["fetched_at"]) < MIN_GAP:
                return True
        except (ValueError, KeyError, IndexError, TypeError):
            continue  # 읽지 못하면 받는다
    return False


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
        jobs = []
        for m in plugins("hourly"):
            if fetched_recently(a.out, m.NAME, now_kst()):
                print(f"{m.NAME}: {MIN_GAP.seconds // 60}분 안에 받음 — 건너뜀(하루 요청 한도)")
            else:
                jobs.append(lambda m=m: m.collect(a.out, key))
    else:
        day = date.fromisoformat(a.date) if a.date else now_kst().date() - timedelta(days=1)
        jobs, late = [], []
        for m in plugins("daily"):
            # 하루에 몇 번 돌아도 이미 받은 원천은 건너뛴다(서버가 응답하지 않은 회차를 뒤 회차가 메움)
            done = m.done(a.out, day) if hasattr(m, "done") else saved(a.out, m.NAME, day.isoformat())
            if done:
                print(f"{m.NAME}: {day} 이미 받음 — 건너뜀")
            else:
                jobs.append(lambda m=m: m.collect(a.out, key, day))
            if not a.date and hasattr(m, "unfinished"):  # 받다 만 지난 날은 어제 것을 모두 받은 뒤에 채운다
                late += [lambda m=m, d=d: m.collect(a.out, key, d) for d in m.unfinished(a.out, day)]
        jobs += late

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
