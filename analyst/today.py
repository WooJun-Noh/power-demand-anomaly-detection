"""첫 화면(index.html)이 읽는 오늘 요약: 지금 수요 · 오늘 예측 · 오늘과 내일 가격 · 걸린 문제를 JSON 한 장으로 낸다.

오늘 남은 시간은 지금까지의 실제 값으로 고친 예측(part4_forecast/update_today.py)을 함께 싣는다. 고친 예측이 정말 나은지
날마다 재려고, 정오 무렵 것 하나를 data 브랜치 forecast/update/<날짜>.csv에 남기고 그날이 지나면 채점한다.

    python -m analyst.today --collected data --out data/dashboard

대시보드 요약(summary.json)을 먼저 만든 뒤에 돌린다. 「오늘」 「내일」 같은 말은 화면이 보는 때의 날짜로 붙이므로
여기에는 날짜만 적는다.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from . import ahead, alert, cards, glance, store
from .ask import data as ask_data, past, price_week, spots, town
from .dashboard import _num, forecast
from .sources.base import now_kst
from part4_forecast import outlook, spots_ahead, spots_sky, update_today, week_top

HISTORY = Path(__file__).with_name("history") / "weather_2025.csv"
NOON = (11, 13)  # 마지막 값이 이 시각일 때 처음 고친 예측을 채점용으로 남긴다


def demand_now(x):
    """마지막 시간 값과 지난주 같은 시각 값. 자료가 없으면 None."""
    x = x.dropna()
    if x.empty:
        return None
    t = x.index[-1]
    return {"시각": f"{t:%Y-%m-%dT%H}", "값": _num(x.iloc[-1]), "지난주": _num(x.get(t - pd.Timedelta(days=7)))}


def day_price(p):
    return {"날짜": f"{p.index[0]:%Y-%m-%d}", "값": [_num(v, 2) for v in p]}


def prices(root, smp):
    """24시간이 다 찬 가장 최근 날의 실제 가격, 그 뒤 날의 예측, 가장 최근 채점. 없는 것은 None."""
    out = {"실제": None, "예측": None, "채점": None}
    smp = smp.dropna()
    days = [] if smp.empty else [g for _, g in smp.groupby(smp.index.normalize()) if len(g) == 24]
    if days:
        out["실제"] = day_price(days[-1])
    folder = Path(root) / "price_forecast"
    files = sorted(folder.glob("20*.csv"))
    if files and (not days or files[-1].stem > out["실제"]["날짜"]):
        out["예측"] = day_price(pd.read_csv(files[-1], index_col="시각", parse_dates=True)["모델"])
    if (folder / "scores.csv").exists():
        s = pd.read_csv(folder / "scores.csv")
        if len(s):
            out["채점"] = {"날짜": s["날짜"].iloc[-1], "오차": _num(s["모델"].iloc[-1], 1)}
    if (path := Path(root) / price_week.SHEET).exists():
        out["며칠"] = price_days(json.loads(path.read_text(encoding="utf-8")), (out["예측"] or out["실제"] or {}).get("날짜", ""))
    return out


def price_days(w, known):
    """이미 낸 내일 예측(known) 뒤의 날마다 [날, 평균, 아래, 위, 가장 비쌀 때, 그 값, 가장 쌀 때, 그 값]. 이틀 넘게 멈춘 예측은 빈 목록."""
    if not known or w["만든 시각"][:10] < f"{pd.Timestamp(known) - pd.Timedelta(days=2):%Y-%m-%d}":
        return []
    ends = lambda v: [x for f in (max, min) for h in [f(range(24), key=v.__getitem__)] for x in (h, v[h])]  # noqa: E731
    return [[k, v["평균"], v["아래"], v["위"], *ends(v["시각"])] for k, v in sorted(w["날"].items()) if k > known and "아래" in v]


def yesterday(root):
    """대시보드 요약에서 24시간이 다 찬 가장 최근 날의 판정."""
    path = Path(root) / "dashboard" / "summary.json"
    if not path.exists():
        return None
    full = [d for d in json.loads(path.read_text(encoding="utf-8"))["날"] if d["자료"] == 24]
    return {k: full[-1][k] for k in ("날짜", "최대", "최대시", "이상", "판정불가")} if full else None


def updated(root, demand):
    """가장 최근 예측을 그날 실제 값으로 고친 남은 시간들(예측 · 범위). 고칠 것이 없으면 빈 표."""
    files = sorted((Path(root) / "forecast").glob("20*.csv"))
    if not files:
        return pd.DataFrame()
    read = lambda f: pd.read_csv(f, index_col="시각", parse_dates=True)["모델"].astype(float)  # noqa: E731
    guess = read(files[-1])
    yesterday = files[-1].with_name(f"{guess.index[0] - pd.Timedelta(days=1):%Y-%m-%d}.csv")
    return update_today.update(guess, demand, update_today.load(), read(yesterday) if yesterday.exists() else None)


def keep_noon(root, new):
    """정오 무렵의 고친 예측을 하루 하나 남긴다. 한 번 남긴 것은 고치지 않는다."""
    if len(new) and NOON[0] < new.index[0].hour <= NOON[1] + 1:
        path = Path(root) / "forecast" / "update" / f"{new.index[0]:%Y-%m-%d}.csv"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            new.round(0).astype(int).to_csv(path, index_label="시각", encoding="utf-8-sig")


def score_noon(root, demand):
    """남긴 것 가운데 하루가 다 지난 날마다, 남은 시간의 평균 절대 오차(MW): 자정 예측 그대로와 고친 것."""
    rows = []
    folder = Path(root) / "forecast"
    for path in sorted((folder / "update").glob("20*.csv")):
        new = pd.read_csv(path, index_col="시각", parse_dates=True)
        real = demand.reindex(new.index)
        if real.isna().any():
            continue
        old = pd.read_csv(folder / path.name, index_col="시각", parse_dates=True)["모델"].reindex(new.index)
        rows.append({"날짜": path.stem, "고친 때": f"{new.index[0].hour}시", "그대로": round((old - real).abs().mean()),
                     "고침": round((new["예측"] - real).abs().mean()), "고침 오차율(%)": round(((new["예측"] - real).abs() / real).mean() * 100, 2),
                     "범위 안(%)": round(real.between(new["범위 아래"], new["범위 위"]).mean() * 100)})
    s = pd.DataFrame(rows)
    if rows:
        s.to_csv(folder / "update" / "scores.csv", index=False, encoding="utf-8-sig")
    return s


def week(root, now):
    """내일부터의 [날짜, 최대, 그 시각, 범위 아래, 위]. 지난 날은 뺀다."""
    w = week_top.latest(root)
    if w.empty:
        return []
    top = week_top.top_days(w)
    return [[f"{d:%Y-%m-%d}", _num(r["최대"]), int(r["시"]), _num(r["아래"]), _num(r["위"])] for d, r in top.iterrows() if d.date() > now.date()]


def money(root):
    """part5_money가 낸 요약에서 첫 화면에 실을 값만: 시도마다의 집값(구 · 많이 오른 동)과 코스피 · 코스닥. 없는 것은 None.
    인천을 먼저 보이고 나머지 시도는 「다른 곳」에 둔다. 흐름은 최근 스물네 점(집값은 분기마다, 주가는 달마다)."""
    folder = Path(root) / "dashboard"
    read = lambda name: json.loads((folder / name).read_text(encoding="utf-8")) if (folder / name).exists() else {}  # noqa: E731
    nation, index = read("nation.json"), read("market.json").get("지수")
    trend = lambda s: [s[m] for m in sorted(s or {})[-24:]]  # noqa: E731
    top = lambda rows: sorted((r for r in rows or [] if r["1년(%)"] is not None), key=lambda r: -r["1년(%)"])  # noqa: E731
    keys = ("마지막 거래", "3달(%)", "1년(%)", "5년(%)", "전세 1년(%)", "84㎡(만원)", "전세 84㎡(만원)")
    home = lambda h: {k: h.get(k) for k in keys} | {  # noqa: E731
        "흐름": trend(h.get("지수")),
        "구": [[g["구"], g["1년(%)"], g["전세 1년(%)"], g["전세가율(%)"]] for g in top(h.get("구"))],
        "동": [[f"{r['구']} {r['동']}", r["1년(%)"], r["거래"]] for r in top(h.get("동"))[:5]]}
    return {"집값": home(nation["인천"]) | {"다른 곳": {k: home(h) for k, h in nation.items() if k != "인천"}} if "인천" in nation else None,
            "주가": index and {n: {k: index[n].get(k) for k in ("날", "종가", "하루(%)", "1달(%)", "3달(%)", "1년(%)", "1년 최고", "최고에서(%)")}
                             | {"흐름": trend(index[n].get("달마다"))} for n in ("코스피", "코스닥") if n in index}}


def towns(root):
    """동네 표에서 첫 화면에 실을 줄 세우기 넷. 표가 없으면 None. 저마다 [이름, 값] 여덟씩."""
    t = ask_data.load_town(root)
    if not t:
        return None
    whole = frozenset(t.t.index)
    top = lambda got: sorted(([k, int(v)] for k, v in got if v is not None), key=lambda r: -r[1])[:8]  # noqa: E731
    gu, city = town.groups(t, whole, "시군구"), town.groups(t, whole, "도시")
    grew = [(k, t.grew(c[1])) for k, c in city.items()]
    return {"달": t.month, "인구": int(t.t["인구"].sum()), "변화": t.grew(whole),
            "도시": top((k, t.total(c[1], ["인구"])) for k, c in city.items()), "늘어난": top(grew),
            "가게": top((k, t.total(c[1], ["가게"])) for k, c in gu.items()), "일자리": top((k, t.total(c[1], ["일자리"])) for k, c in gu.items())}


def weather(root):
    """하루치가 온전한 최근 두 주의 [날짜, 평균기온, 일조시간]과, 마지막 날의 한 해 전 기온(없으면 None)."""
    w = store.load_weather(root).dropna(subset=["기온"])
    if w.empty:
        return None
    w = w[w.index > w.index[-1] - pd.Timedelta(days=14)]
    old = past.load(root)["기온"].groupby(level=0).mean()  # 질문 화면의 「작년 같은 날」과 같은 값을 쓴다
    old = old if len(old) else pd.read_csv(HISTORY, index_col=0, parse_dates=True)["기온"]
    t = outlook.latest(root)
    near, wide = spots_ahead.latest(root)
    sky = spots_sky.latest(root)
    ahead = [[f"{d:%Y-%m-%d}", int((r["비"] >= 50).sum()), len(r), {c: [_num(v, 1) for v in r.loc[c, [k for k in ("최저", "최고", "비", *spots_sky.PARTS, spots_sky.MORNING, "21시") if k in r]]] for c in spots.CITIES if c in r.index}]
             for d, r in ((d, r.droplevel(0)) for d, r in sky.groupby(level=0))] if len(sky) else []
    return {"하늘": ahead,  # [날짜, 비 올 확률이 절반을 넘는 지점 수, 지점 수, {도시: [최저, 최고, 비 확률, 새벽 · 오전 · 오후 · 밤 확률, 아침 최저와 21시 기온(있으면)]}]
            "지역": [[f"{d:%Y-%m-%d}", {c: [_num(near.at[d, c], 1), _num(wide.at[d, c], 1)] for c in spots.CITIES}] for d in near.index[:3]],
            "예상": [[f"{d:%Y-%m-%d}", _num(r["기온"], 1), _num(r["폭"], 1)] for d, r in t.iterrows()],
            "날": [[f"{t:%Y-%m-%d}", _num(r["기온"], 1), _num(r["일조"], 1)] for t, r in w.iterrows()],
            "작년": _num(old.get(w.index[-1] - pd.DateOffset(years=1)), 1)}


def build(root, now):
    demand, smp = store.load_demand(root), store.load_smp(root)
    new = updated(root, demand)
    s = score_noon(root, demand)
    out = {"갱신": now.isoformat(timespec="minutes"),
           "문제": [{"제목": t, "설명": d} for t, d in alert.check(root, pd.Timestamp(now).tz_localize(None)).items()],
           "수요": demand_now(demand), "예측": forecast(root, demand, smp["예측수요"], n=1),
           "고친 예측": [[t.hour, *(_num(v) for v in r)] for t, r in zip(new.index, new.to_numpy())],
           "고친 예측 채점": s.iloc[-1].to_dict() if len(s) else None,
           "앞으로": week(root, now),
           "어제": yesterday(root), "가격": prices(root, smp["SMP"]), "날씨": weather(root), "동네": towns(root), **money(root), **cards.build(root, now)}
    try:
        out["앞날"] = ahead.build(root, now, out)
    except Exception as err:  # noqa: BLE001
        print(f"::warning::갈래마다의 앞날을 만들지 못함 ({type(err).__name__}: {err})")
    out["한눈"] = glance.build(root, now, out)  # 앞날의 줄을 쓰므로 맨 뒤에
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="첫 화면 요약 JSON")
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    demand = store.load_demand(a.collected)
    keep_noon(a.collected, updated(a.collected, demand))
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / "today.json"
    path.write_text(json.dumps(build(a.collected, now_kst()), ensure_ascii=False, default=int, separators=(",", ":")), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
