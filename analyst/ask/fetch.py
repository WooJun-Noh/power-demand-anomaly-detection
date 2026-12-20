"""② 알아서 수집 — 계획이 고른 기간에 저장소에 없는 날을 그 자리에서 받아 data 브랜치 raw/에 더한다.

받을 수 있는 것만 받는다.
- SMP · 하루 전 예측수요(kpx_smp): 날짜로 받는 API라 지난 날도 받는다. 한 번에 MAX_SMP_DAYS일까지.
- 날씨(kma_asos): 날마다 97개 지점을 따로 불러야 해서(하루 97번) 수요가 있는 날 중 빠진 날만, MAX_ASOS_DAYS일까지.
- 시간별 전력수요는 날짜로 받는 API가 없어(현재값만 줌) 받지 못한다. 2025년 연간 파일과 매시간 쌓은 자료만 쓴다.

원천이 그날 값을 0건으로 주면 저장하지 않는다 — 다음 질문 때 다시 시도한다.
"""

from datetime import date, timedelta

import pandas as pd

from ..sources import kma_asos, kpx_smp
from ..sources.base import saved

MAX_SMP_DAYS = 62
MAX_ASOS_DAYS = 7
SMP_KINDS = ("가격", "예측")
WEATHER_KINDS = ("날씨관계", "이상")


def _days(a, b):
    a, b = date.fromisoformat(str(a)), date.fromisoformat(str(b))
    if a > b:
        a, b = b, a
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def wanted(plan, data, root, today):
    """계획에서 받아야 할 (원천, 날짜) 목록과 못 받는 까닭 메모."""
    smp, asos, notes = [], [], []
    have_demand = set(data.demand.dropna().index.normalize().date)
    have_weather = set(pd.DatetimeIndex(data.weather["기온"].dropna().index).date)
    for st in plan.get("분석", []):
        spans = [(st.get("시작"), st.get("끝")), (st.get("비교_시작"), st.get("비교_끝"))]
        for a, b in spans:
            if not (a and b):
                continue
            try:
                days = _days(a, b)
            except ValueError:
                continue
            if st["종류"] in SMP_KINDS:
                # 다음 날 값은 전날 23시경에 올라오므로 내일까지가 끝
                # 예측은 실제 수요와 견줄 수 있는 날만 받는다
                smp += [d for d in days if d <= today + timedelta(days=1)
                        and (st["종류"] == "가격" or d in have_demand)
                        and not saved(root, kpx_smp.NAME, d.isoformat())]
            if st["종류"] in WEATHER_KINDS:
                asos += [d for d in days if d in have_demand and d not in have_weather and d < today
                         and not saved(root, kma_asos.NAME, d.isoformat())]
    smp, asos = sorted(set(smp)), sorted(set(asos))
    if len(smp) > MAX_SMP_DAYS:
        notes.append(f"SMP는 한 번에 {MAX_SMP_DAYS}일까지만 받아 {len(smp) - MAX_SMP_DAYS}일은 다음 질문 때 받습니다.")
        smp = smp[-MAX_SMP_DAYS:]
    if len(asos) > MAX_ASOS_DAYS:
        notes.append(f"날씨는 한 번에 {MAX_ASOS_DAYS}일까지만 받아 {len(asos) - MAX_ASOS_DAYS}일은 다음 질문 때 받습니다.")
        asos = asos[-MAX_ASOS_DAYS:]
    return [("kpx_smp", d) for d in smp] + [("kma_asos", d) for d in asos], notes


def fill(plan, data, root, key, today, smp_get=None, asos_get=None):
    """빠진 날을 받는다. 돌려주는 것: 무언가 새로 저장했는지, 메모 목록."""
    jobs, notes = wanted(plan, data, root, today)
    if not jobs:
        return False, notes
    if key is None:
        return False, notes + [f"빠진 날 {len(jobs)}일을 받으려 했지만 공공데이터 인증키가 없어 받지 않았습니다."]
    got, empty, failed = {"kpx_smp": 0, "kma_asos": 0}, [], []
    for src, d in jobs:
        try:
            if src == "kpx_smp":
                kw = {"get": smp_get} if smp_get else {}
                path = kpx_smp.fetch_day(root, key, d, keep_empty=False, **kw)
                if path is None:
                    empty.append(d)
                    continue
            else:
                kw = {"get": asos_get} if asos_get else {}
                kma_asos.collect(root, key, d, **kw)
            got[src] += 1
        except Exception as err:  # noqa: BLE001 — 한 날이 실패해도 나머지는 받는다
            failed.append(f"{src} {d}({type(err).__name__})")
    if got["kpx_smp"]:
        notes.append(f"질문 기간에 없던 SMP {got['kpx_smp']}일을 방금 받아 저장했습니다.")
    if got["kma_asos"]:
        notes.append(f"질문 기간에 없던 날씨 {got['kma_asos']}일을 방금 받아 저장했습니다.")
    if empty:
        notes.append(f"SMP API가 {len(empty)}일({empty[0]}~{empty[-1]})은 0건으로 답해 받지 못했습니다.")
    if failed:
        notes.append("받기 실패: " + ", ".join(failed[:5]) + (" …" if len(failed) > 5 else ""))
    return bool(got["kpx_smp"] or got["kma_asos"]), notes
