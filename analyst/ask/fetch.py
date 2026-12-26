"""② 알아서 수집 — 계획이 고른 기간에 저장소에 없는 날을 그 자리에서 받아 data 브랜치 raw/에 더한다.

받을 수 있는 것만 받는다.
- SMP · 하루 전 예측수요(kpx_smp): 날짜로 받는 API라 지난 날도 받는다. 한 번에 MAX_SMP_DAYS일까지.
- 발전원별 발전량(kpx_gen): 날짜로 받는 API. 하루 288줄(5분)이라 한 번에 MAX_GEN_DAYS일까지.
- 날씨(kma_asos): 날마다 97개 지점을 따로 불러야 해서(하루 97번) 수요가 있는 날 중 빠진 날만, MAX_ASOS_DAYS일까지.
- 시간별 전력수요는 날짜로 받는 API가 없어(현재값만 줌) 받지 못한다. 2021~2025년 연간 파일과 매시간 쌓은 자료만 쓴다.

원천이 그날 값을 0건으로 주면 저장하지 않는다 — 다음 질문 때 다시 시도한다.

답을 기다리는 실행이므로 수집보다 짧게 기다린다: 요청 하나 TIMEOUT초 · RETRIES번,
STOP_AFTER번 잇달아 실패하면 포털이 응답하지 않는 것으로 보고 나머지는 건너뛴다(있는 자료로 답함).
"""

from datetime import date, timedelta

import pandas as pd

from ..sources import kma_asos, kpx_gen, kpx_smp
from ..sources.base import http_get_json, saved, saved_rows

MAX_SMP_DAYS = 62
MAX_ASOS_DAYS = 7
MAX_GEN_DAYS = 31
SMP_KINDS = ("가격", "예측")
WEATHER_KINDS = ("날씨관계", "이상")
TIMEOUT, RETRIES, STOP_AFTER = 15, 2, 3


def quick_get(url, params):
    return http_get_json(url, params, timeout=TIMEOUT, retries=RETRIES)


def _days(a, b):
    a, b = date.fromisoformat(str(a)), date.fromisoformat(str(b))
    if a > b:
        a, b = b, a
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def wanted(plan, data, root, today):
    """계획에서 받아야 할 (원천, 날짜) 목록과 못 받는 까닭 메모."""
    smp, asos, gen, notes = [], [], [], []
    have_demand = set(data.demand.dropna().index.normalize().date)
    have_smp = set(data.smp["SMP"].dropna().index.normalize().date) if len(data.smp) else set()  # 연간 가격 파일에 있는 날은 받지 않음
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
                        and (d not in have_smp if st["종류"] == "가격" else d in have_demand)
                        and not saved_rows(root, kpx_smp.NAME, d.isoformat())]
            if st["종류"] == "발전원":
                gen += [d for d in days if d < today and not saved_rows(root, kpx_gen.NAME, d.isoformat())]
            if st["종류"] in WEATHER_KINDS:
                asos += [d for d in days if d in have_demand and d not in have_weather and d < today
                         and not saved(root, kma_asos.NAME, d.isoformat())]
    smp, asos, gen = sorted(set(smp)), sorted(set(asos)), sorted(set(gen))
    if len(gen) > MAX_GEN_DAYS:
        notes.append(f"발전원별 발전량은 한 번에 {MAX_GEN_DAYS}일까지만 받아 {len(gen) - MAX_GEN_DAYS}일은 다음 질문 때 받습니다.")
        gen = gen[-MAX_GEN_DAYS:]
    if len(smp) > MAX_SMP_DAYS:
        notes.append(f"SMP는 한 번에 {MAX_SMP_DAYS}일까지만 받아 {len(smp) - MAX_SMP_DAYS}일은 다음 질문 때 받습니다.")
        smp = smp[-MAX_SMP_DAYS:]
    if len(asos) > MAX_ASOS_DAYS:
        notes.append(f"날씨는 한 번에 {MAX_ASOS_DAYS}일까지만 받아 {len(asos) - MAX_ASOS_DAYS}일은 다음 질문 때 받습니다.")
        asos = asos[-MAX_ASOS_DAYS:]
    return ([("kpx_smp", d) for d in smp] + [("kpx_gen", d) for d in gen]
            + [("kma_asos", d) for d in asos]), notes


NAMES = {"kpx_smp": "SMP", "kpx_gen": "발전원별 발전량", "kma_asos": "날씨"}


def fill(plan, data, root, key, today, smp_get=None, asos_get=None, gen_get=None):
    """빠진 날을 받는다. 돌려주는 것: 무언가 새로 저장했는지, 메모 목록."""
    jobs, notes = wanted(plan, data, root, today)
    if not jobs:
        return False, notes
    if key is None:
        return False, notes + [f"빠진 날 {len(jobs)}일을 받으려 했지만 공공데이터 인증키가 없어 받지 않았습니다."]
    got, empty, failed, streak, skipped = dict.fromkeys(NAMES, 0), [], [], 0, 0
    for i, (src, d) in enumerate(jobs):
        if streak >= STOP_AFTER:
            skipped = len(jobs) - i
            break
        try:
            if src in ("kpx_smp", "kpx_gen"):
                mod, g = (kpx_smp, smp_get) if src == "kpx_smp" else (kpx_gen, gen_get)
                path = mod.fetch_day(root, key, d, get=g or quick_get, keep_empty=False)
                if path is None:
                    empty.append((src, d))
                    streak = 0
                    continue
            else:
                kma_asos.collect(root, key, d, get=asos_get or quick_get)
            got[src] += 1
            streak = 0
        except Exception as err:  # noqa: BLE001 — 한 날이 실패해도 나머지는 받는다
            failed.append(f"{src} {d}({' '.join(str(err).split())[:160]})")
            streak += 1
    for src, n in got.items():
        if n:
            notes.append(f"질문 기간에 없던 {NAMES[src]} {n}일을 방금 받아 저장했습니다.")
    for src in NAMES:
        e = [d for s_, d in empty if s_ == src]
        if e:
            notes.append(f"{NAMES[src]} API가 {len(e)}일({e[0]}~{e[-1]})은 0건으로 답해 받지 못했습니다.")
    if failed:
        notes.append("받기 실패: " + " / ".join(failed[:3]) + (" …" if len(failed) > 3 else ""))
    if skipped:
        notes.append(f"공공데이터포털이 {STOP_AFTER}번 잇달아 응답하지 않아 나머지 {skipped}일은 받지 않고 있는 자료로 답했습니다.")
    return any(got.values()), notes
