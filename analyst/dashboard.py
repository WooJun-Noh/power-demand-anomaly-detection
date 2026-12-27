"""대시보드용 요약 — 최근 30일 시간별 수요 · 기준선 · 판정과 날마다의 요약을 JSON 한 장으로 낸다.

    python -m analyst.dashboard --collected data --history analyst/history/kpx_202[5-9].csv --out data/dashboard

화면(site/dashboard.html)은 이 파일만 읽는다. 판정은 보고서와 같다.
- 오늘(마지막 자료 날)로부터 28일이 지나지 않은 날: 그날까지의 자료만 본 「잠정」(앞 4주).
- 28일이 지난 날: 앞뒤 4주가 다 찬 「확정」.
"""

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from . import store
from .analyses import anomaly
from .sources.base import now_kst
from part4_forecast import learn

DAYS = 30


def _num(v, nd=0):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return round(float(v), nd) if nd else int(round(float(v)))


def _segments(d, status):
    out = []
    for _, r in anomaly.segments(d).iterrows():
        out.append({"시작": f"{r['시작']:%Y-%m-%dT%H}", "끝": f"{r['끝']:%Y-%m-%dT%H}",
                    "시간 수": int(r["시간 수"]), "분류": r["분류"], "방향": r["방향"],
                    "최대z": _num(r["최대 |z|"], 2), "이유": r["이유"], "판정": status})
    return out


def build(collected, history=None, weather=None, days=DAYS, reports=()):
    """collected: 쌓인 시간별 수요, history: 앞에 이을 연간 수요(z의 분모용).

    「마지막 자료」는 값이 있는 마지막 시각이다. 화면은 「갱신」(이 파일을 만든 때)과 견줘, 수집이 멈췄는데도
    옛 자료가 최신처럼 보이지 않게 한다.
    """
    if collected.dropna().empty:
        return {"갱신": now_kst().isoformat(timespec="minutes"), "마지막 자료": None, "시간": [], "날": [], "구간": [],
                "시각별만 구간": [], "보고서": sorted(reports)}
    x = store.with_history(collected, history)
    last = collected.dropna().index.max().normalize()
    first = max(collected.dropna().index.min().normalize(), last - pd.Timedelta(days=days - 1))
    full = fullh = None  # 확정 판정용(앞뒤 4주), 필요할 때만 한 번 계산
    hours, day_rows, segs, hseg = [], [], [], []
    for day in pd.date_range(first, last, freq="D"):
        if (last - day).days >= anomaly.CONFIRM_DAYS:
            if full is None:
                full = anomaly.detect.classify(x[:last + pd.Timedelta(hours=23)])
                if weather is not None:
                    full = anomaly.detect.add_weather(full, day=weather)
                fullh = anomaly.detect.classify(x[:last + pd.Timedelta(hours=23)], scale="hour")
            d, status = full.loc[day:day + pd.Timedelta(hours=23)], "확정"
            h = fullh.loc[day:day + pd.Timedelta(hours=23)]
        else:
            d, status = anomaly.judge_day(x, day, weather), "잠정"
            h = anomaly.judge_day(x, day, None, scale="hour")
        v = d["값"]
        h = h.reindex(d.index)
        for t, r in d.iterrows():
            # 끝의 둘은 비교용 시각별 표준편차 판정(z · 분류)
            hours.append([f"{t:%Y-%m-%dT%H}", _num(r["값"]), _num(r["기준선"]), _num(r["z"], 2), r["분류"],
                          _num(h.at[t, "z"], 2), h.at[t, "분류"]])
        ho = anomaly.only_hour(d, h)
        if len(ho):
            ho = ho.assign(분류="이상")
            hseg += _segments(ho, status)
        n = int(v.notna().sum())
        day_rows.append({
            "날짜": f"{day:%Y-%m-%d}", "판정": status, "자료": n,
            "최대": _num(v.max()) if n else None, "최대시": int(v.idxmax().hour) if n else None,
            "최소": _num(v.min()) if n else None, "평균": _num(v.mean()) if n else None,
            "이상": int((d["분류"] == "이상").sum()), "공휴일": d["공휴일"].iloc[0] or "",
            "판정불가": int((d["분류"] == "판정 불가").sum()),
            "시각별만": int(len(ho)),
        })
        segs += _segments(d, status)
    return {"갱신": now_kst().isoformat(timespec="minutes"),
            "마지막 자료": f"{collected.dropna().index.max():%Y-%m-%dT%H}",
            "시간": hours, "날": day_rows, "구간": segs, "시각별만 구간": hseg, "보고서": sorted(reports)}


def sources(root):
    """원천마다 가장 최근 파일의 날짜 — 어느 원천이 멈췄는지 화면에서 보이게."""
    out = {}
    for d in sorted((Path(root) / "raw").glob("*")):
        files = sorted(f.stem for f in d.glob("*.json*"))
        if files:
            out[d.name] = files[-1]
    return out


def answers(root, n=20):
    """answers/ 의 질문 답 보고서 — 최근 n개의 파일 이름과 질문."""
    out = []
    for f in sorted((Path(root) / "answers").glob("*.md"), reverse=True)[:n]:
        first = f.read_text(encoding="utf-8").split("\n", 1)[0]
        out.append({"파일": f.name, "질문": first.removeprefix("# 질문: ")})
    return out


def forecast(root, demand, official, n=14):
    """매일 예측(part4_forecast/live.py가 남긴 forecast/)의 가장 최근 날과 채점 최근 n일. 없으면 None."""
    files = sorted((Path(root) / "forecast").glob("20*.csv"))
    if not files:
        return None
    p = pd.read_csv(files[-1], index_col="시각", parse_dates=True)
    real, kpx = demand.reindex(p.index), official.reindex(p.index)
    out = {"날짜": files[-1].stem, "만든 시각": str(p["만든 시각"].iloc[0]),
           "시간": [[t.hour, _num(p.at[t, "모델"]), _num(real[t]), _num(kpx[t])]
                    + ([_num(p.at[t, "범위 아래"]), _num(p.at[t, "범위 위"])] if "범위 아래" in p else []) for t in p.index],
           "채점": []}
    scores = files[0].with_name("scores.csv")
    if scores.exists():
        for _, r in pd.read_csv(scores).tail(n).iterrows():
            out["채점"].append({"날짜": r["날짜"], "모델": _num(r["모델"]), "지난주": _num(r["지난주 같은 시각"]),
                              "전력거래소": _num(r["전력거래소 예측"]), "오차율": _num(r["모델 오차율(%)"], 2),
                              "범위 안": _num(r.get("범위 안(%)"))})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="대시보드 요약 JSON")
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--history", type=Path, nargs="*")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--collect-status", choices=["success", "failure", "cancelled", "skipped"],
                   help="이번 실행의 수집 단계 결과(워크플로가 넘김). 실패면 화면에 알림")
    a = p.parse_args(argv)
    hist = store.load_history(a.history)
    weather = store.load_weather(a.collected)
    reports = [f.stem for f in (a.collected / "reports").glob("*.md")]
    demand = store.load_demand(a.collected)
    data = build(demand, hist, None if weather.empty else weather, reports=reports)
    data["답"] = answers(a.collected)
    data["예측"] = forecast(a.collected, demand, store.load_smp(a.collected)["예측수요"])
    data["원천"] = sources(a.collected)
    data["배우기"] = learn.summary(a.collected, now_kst().strftime("%Y-%m-%d"))
    if a.collect_status:
        data["수집"] = a.collect_status
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / "summary.json"
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"저장: {path} ({len(data['날'])}일, 구간 {len(data['구간'])}개)")


if __name__ == "__main__":
    main()
