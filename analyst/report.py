"""어제 보고서 — 그날의 수요 · 이상 구간 · 날씨로 본 이유를 마크다운 한 장으로 낸다.

    python -m analyst.report --demand 수요.csv --asos ASOS_일자료.csv --date 2025-05-04 --out reports
    python -m analyst.report --collected data --history analyst/history/kpx_2025.csv --out data/reports

--date를 비우면 어제(KST)다. 숫자는 모두 detect.py가 낸 값이고 문장은 정해진 틀로 만든다.
"""

import argparse
from datetime import timedelta
from pathlib import Path

import pandas as pd

from . import store
from .analyses import anomaly
from .sources.base import now_kst

WEEKDAY = "월화수목금토일"


def mw(v):
    return f"{v:,.0f}MW"


def judgement(d):
    """판정 표 하나를 마크다운 줄 목록으로."""
    seg = anomaly.segments(d)
    n_na = int((d["분류"] == "판정 불가").sum())
    if n_na == len(d):
        return ["비교할 같은 요일 자료가 3주 미만이라 판정하지 못했습니다."]
    if seg.empty:
        out = ["평소와 2.5표준편차 넘게 다른 시간이 없었습니다."]
    else:
        out = ["| 시간 | 분류 | 방향 | 최대 z(절댓값) | 이유 |", "| --- | --- | --- | --- | --- |"]
        for _, r in seg.iterrows():
            span = f"{r['시작']:%H}~{r['끝']:%H}시" if r["시간 수"] > 1 else f"{r['시작']:%H}시"
            out.append(f"| {span} | {r['분류']} | {r['방향']} | {r['최대 |z|']:.2f} | {r['이유']} |")
    if n_na:
        out.append(f"\n판정 불가 {n_na}시간(값이 없거나 비교할 같은 요일이 3주 미만).")
    return out


COLLECT_FAILED = ("> 이 보고서를 낸 실행에서 수집이 일부 실패했습니다. 날씨 이유나 일부 시간이 빠졌을 수 있고, "
                  "같은 날 뒤 회차(13:40 · 18:40 KST)가 받으면 이 보고서를 다시 씁니다.")


def compare_lines(base, hour):
    """비교용 — 시각별 표준편차 판정과 다른 시간만 짧게."""
    if (base["분류"] == "판정 불가").all():
        return []
    ho, go = anomaly.only_hour(base, hour), anomaly.only_global(base, hour)
    out = ["", "비교용 — z의 분모를 시각마다 따로 낸 판정(기본 판정은 위 표, check_scale.py):"]
    if ho.empty and go.empty:
        none = not (base["분류"] == "이상").any()
        return out + ["- 두 방식 모두 「이상」이 없었습니다." if none else "- 두 방식의 「이상」 시간이 같았습니다."]
    for name, t in (("시각별 방식에서만 「이상」", ho), ("전체 방식에서만 「이상」", go)):
        if len(t):
            out.append(f"- {name}: " + " · ".join(f"{i:%H}시({r['방향']}, z {r['z']:+.2f})" for i, r in t.iterrows()))
    return out


def build(x, day, weather=None, collect_failed=False):
    """마크다운 문자열을 돌려준다. collect_failed면 맨 위에 수집 일부 실패를 알린다."""
    day = pd.Timestamp(day).normalize()
    title = f"# {day:%Y-%m-%d}({WEEKDAY[day.dayofweek]}) 전력수요 보고서"
    if collect_failed:
        title += "\n\n" + COLLECT_FAILED
    if x[day:day + pd.Timedelta(hours=23)].notna().sum() == 0:
        return f"{title}\n\n그날 수요 자료가 없습니다.\n"
    d = anomaly.judge_day(x, day, weather)
    v = d["값"]

    lines = [title, ""]
    if d["공휴일"].iloc[0]:
        lines.append(f"공휴일: {d['공휴일'].iloc[0]}\n")
    lines += [
        "## 하루 요약", "",
        f"- 최대 {mw(v.max())} ({v.idxmax():%H}시) · 최소 {mw(v.min())} ({v.idxmin():%H}시) · 평균 {mw(v.mean())}",
        f"- 자료 {int(v.notna().sum())}/24시간",
    ]
    base = d["기준선"]
    if base.notna().any():
        gap = (v - base).mean()
        lines.append(f"- 앞 4주 같은 요일보다 하루 평균 {gap:+,.0f}MW")
    lines.append("")

    lines += ["## 어제 판정(잠정)", "", "앞 4주 같은 요일·같은 시각과 견줬습니다. 계절이 바뀌는 때(2025년 7월·9월)는 "
              "앞쪽만 보는 기준선이 늦게 따라와 이상이 많이 잡히므로, 4주 뒤 앞뒤 4주로 다시 판정합니다.", ""]
    lines += judgement(d)
    lines += compare_lines(d, anomaly.judge_day(x, day, None, scale="hour"))
    cday, c = anomaly.judge_confirmed(x, day, weather)
    lines += ["", f"## {cday:%Y-%m-%d}({WEEKDAY[cday.dayofweek]}) 확정 판정", "",
              "4주 전 날을 앞뒤 4주 같은 요일·같은 시각과 견줬습니다(detect.py 1년 전체 실행과 같은 기준선).", ""]
    if c["값"].notna().any():
        lines += judgement(c)
        lines += compare_lines(c, anomaly.judge_confirmed(x, day, None, scale="hour")[1])
    else:
        lines += ["그날 수요 자료가 없습니다."]
    lines += ["", "## 한계", "", anomaly.LIMIT_NOTE.removeprefix("한계: "),
              "z의 분모(차이의 표준편차)는 그날까지 쌓인 전체 자료로 냅니다. 자료가 1년보다 짧으면 "
              "1년 전체로 낸 값과 달라 판정이 달라질 수 있습니다.", ""]
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="어제 전력수요 보고서")
    p.add_argument("--demand", type=Path, help="한국전력거래소 시간별 수요 CSV")
    p.add_argument("--collected", type=Path, help="수집된 자료 폴더(data 브랜치). 수요 · 날씨를 여기서 읽음")
    p.add_argument("--history", type=Path, help="쌓인 자료 앞에 이을 연간 수요 CSV(z의 분모를 안정시킴)")
    p.add_argument("--asos", type=Path, help="기상청 ASOS 일자료 CSV(날씨 이유)")
    p.add_argument("--date", help="YYYY-MM-DD. 기본은 어제(KST)")
    p.add_argument("--out", type=Path, default=Path("reports"))
    p.add_argument("--collect-status", choices=["success", "failure", "cancelled", "skipped"],
                   help="이번 실행의 수집 단계 결과(워크플로가 넘김). 실패면 보고서 맨 위에 알림")
    a = p.parse_args(argv)

    day = a.date or (now_kst().date() - timedelta(days=1)).isoformat()
    if a.collected:
        hist = anomaly.load_year_csv(a.history) if a.history else None
        x = store.with_history(store.load_demand(a.collected), hist)
        weather = store.load_weather(a.collected)
        weather = None if weather.empty else weather
    elif a.demand:
        x = anomaly.load_year_csv(a.demand)
        weather = anomaly.load_weather(a.asos) if a.asos else None
    else:
        p.error("--demand 또는 --collected 가 필요합니다")
    text = build(x, day, weather, collect_failed=a.collect_status in ("failure", "cancelled"))
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{day}.md"
    path.write_text(text, encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
