"""물가 · 금리 · 고용 · 무역 · 집 · 주가지수 같은 달마다의 지표를, 지금 모델이 못 맞힌 나머지와 기사의 흐름을 견줘 기사가 더 알려 주는 것이 있는지 본다.

    python -m part6_ahead.flows_lines --store data --flows flows --brent brent.csv --gold gold.csv

지표마다 볼 흐름과 그 방향은 결과를 보기 전(2027-01-02)에 적어 두었다(SIDES). 달마다의 값이 쉰 번 남짓이라 지표마다 흐름을 고르면 우연을 고르게 되기 때문이다.
묻는 것은 둘이다. 지표들을 통틀어 기사가 도움이 되는가. 모든 기사, 사실만, 혼자 다뤄진 것만, 같은 일을 한 번으로 센 것 가운데 무엇이 나은가.
우연의 크기는 기사의 달을 통째로 돌려 어긋나게 맞춘 것으로 잰다.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .flows import NAMES

BEGIN, END, PARTS = "2020-07", "2024-12", ("", "사실", "드문", "일")
SIDES = {
    "은행 대출 금리": {"한국 금리": 1, "미국 금리": 1}, "주택담보대출 금리": {"한국 금리": 1, "미국 금리": 1}, "신용대출 금리": {"한국 금리": 1}, "은행 정기예금 금리": {"한국 금리": 1}, "저축은행 정기예금 금리": {"한국 금리": 1, "은행과 빚의 위험": 1},
    "국고채 3년 금리": {"한국 금리": 1, "미국 금리": 1, "물가": 1}, "실업률": {"경기와 성장": -1, "일자리와 임금": -1}, "청년 실업률": {"경기와 성장": -1, "일자리와 임금": -1}, "고용률": {"경기와 성장": 1, "일자리와 임금": 1, "전염병": -1}, "취업자": {"경기와 성장": 1, "일자리와 임금": 1, "전염병": -1},
    "소비자물가": {"물가": 1, "국제 유가": 1, "전기요금과 전력 정책": 1, "가축병과 밥상": 1}, "휘발유값": {"국제 유가": 1, "중동 정세": 1}, "경유값": {"국제 유가": 1, "중동 정세": 1},
    "전국 땅값": {"상가 · 오피스텔 · 땅": 1, "집을 사려는 마음": 1, "한국 금리": -1}, "전국 미분양 주택": {"미분양": 1, "부동산 PF와 건설 위기": 1}, "아파트 전세가율": {"전세와 월세": 1, "집을 사려는 마음": -1},
    "1달러": {"환율": 1, "미국 금리": 1, "나라 신용과 외국 돈": -1}, "100엔": {"엔화와 일본 금리": 1, "환율": 1}, "1유로": {"유럽 경기와 정치": 1, "환율": 1}, "1위안": {"중국 경기와 부양책": 1, "환율": 1}, "금 한 돈": {"금과 은": 1, "환율": 1},
    "코스피": {"증시로 드는 돈": 1, "경기와 성장": 1, "메모리 값": 1}, "코스닥": {"증시로 드는 돈": 1, "경기와 성장": 1}, "수출": {"메모리 값": 1, "자동차 판매": 1, "배 주문": 1, "경기와 성장": 1, "미국 관세와 무역 협상": -1}, "수입": {"국제 유가": 1, "경기와 성장": 1},
    "혼인": {"출산과 육아 정책": 1, "집을 사려는 마음": -1}, "장바구니": {"가축병과 밥상": 1, "곡물과 식품 원료": 1, "더위와 추위": 1},
}


def monthly(folder, lang="ko"):
    """{기사의 갈래: 달 × 흐름}. 그달의 강한 쪽에서 약한 쪽을 뺀 기사가 모든 기사에서 차지하는 몫을 지난 한 해의 평균과 견준 것."""
    d = pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob(f"days_{lang}_*.parquet"))], ignore_index=True)
    d["달"] = pd.to_datetime(d["날"]).dt.to_period("M")
    whole, out = d[d["흐름"] == "전체"].groupby("달")["수"].sum(), {}
    for p in PARTS:
        v = d.assign(v=d[f"{p}강"] - d[f"{p}약"]).pivot_table(index="달", columns="흐름", values="v", aggfunc="sum").reindex(index=whole.index, columns=NAMES).fillna(0).div(whole, axis=0)
        v = v - v.rolling(12, min_periods=6).mean().shift(1)
        out[p or "모두"] = v / v.expanding(8).std()
    return out


def guesses(store, brent, gold, name=SIDES, since="2018-01"):
    """{지표: 지금 쓰는 모델(또는 규칙)이 그때까지의 자료로 낸 것 (t, h, 답, 낸 값)}. 답이 아직 없는 줄이 앞날의 예측이다."""
    from . import lines as L
    got, *_ = L.load(store, brent)
    pool, out = L.rivals(got, brent, gold), {}
    for it, s, more in got:
        if it["이름"] in name:
            d = pool.get(it["이름"])
            d = d if d is not None and len(d) else L.walk(s, it, more, since=pd.Period(since, "M"))
            if len(d):
                out[it["이름"]] = d[d["h"].isin([1, 3])][["t", "h", "답", "낸 값"]].astype({"답": float, "낸 값": float})
    return out


def rest(store, brent, gold):
    """{지표: {h: 달마다의 나머지}}. 낸 값과 실제의 차이."""
    return left_of(guesses(store, brent, gold))


def left_of(d):
    return {k: {h: (q["답"] - q["낸 값"]).set_axis(q["t"]).dropna() for h, q in g.groupby("h")} for k, g in d.items()}


def match(news, left, turn=0):
    """→ 표(지표, h, 기사, 차례 상관). turn이면 기사의 달을 그만큼 돌려 맞춘다."""
    rows, span = [], pd.period_range(BEGIN, END, freq="M")
    for part, v in news.items():
        v = v.reindex(span)
        if turn:
            v = pd.DataFrame(np.roll(v.to_numpy(), turn, 0), v.index, v.columns)
        for k, by in left.items():
            s = sum(sign * v[f].clip(-3, 3).fillna(0) for f, sign in SIDES[k].items())
            for h, e in by.items():
                t = pd.DataFrame({"s": s, "e": e.reindex(span)}).dropna()
                if len(t) >= 30:
                    rows.append((k, h, part, t["s"].corr(t["e"], method="spearman")))
    return pd.DataFrame(rows, columns=["지표", "h", "기사", "상관"])


OWN, ALL = 24, 60  # 지표마다의 무게는 모든 지표가 함께 배운 무게 쪽으로(달 수만큼), 함께 배운 무게는 0 쪽으로 줄인다


CALM = 1.  # 흐름이 평소 흔들리는 만큼만 움직인 때에는 고치지 않는다. 기사는 2020~2022년처럼 크게 바뀌던 때에만 도움이 됐다


def signal(v, k, calm=0.):
    s = sum(sign * v[f].clip(-3, 3).fillna(0) for f, sign in SIDES[k].items()) / np.sqrt(len(SIDES[k]))
    return np.sign(s) * (s.abs() - calm).clip(lower=0)


def mend(v, left, begin, end, late=2):
    """기사로 지금 모델의 값을 고쳐 본 것: (지표, h, 달, 나머지, 고친 뒤의 나머지). 무게는 그달까지 답이 나온 것(발표가 late달 늦음)으로만 배운다."""
    rows = {h: [] for h in (1, 3)}
    for k, by in left.items():
        for h, e in by.items():
            t = pd.DataFrame({"s": signal(v, k), "e": e}).dropna()
            t["sd"] = t["e"].abs().expanding(12).mean().shift(h + late)  # 그때까지 보통 빗나간 크기
            rows[h].append(t.dropna().assign(지표=k, h=h).rename_axis("달").reset_index())
    out = []
    for h, g in rows.items():
        g = pd.concat(g, ignore_index=True)
        g["z"] = (g["e"] / g["sd"]).clip(-4, 4)
        for m in pd.period_range(begin, end, freq="M"):
            old, new = g[g["달"] <= m - h - late], g[g["달"] == m]
            if len(old) < 100 or new.empty:
                continue
            n = old["지표"].nunique()
            b = max((old["s"] * old["z"]).sum() / ((old["s"] ** 2).sum() + ALL * n), 0)
            sums = old.assign(a=old["s"] * old["z"], c=old["s"] ** 2).groupby("지표")[["a", "c"]].sum().reindex(new["지표"]).fillna(0)
            w = ((sums["a"] + OWN * b) / (sums["c"] + OWN)).clip(lower=0).to_numpy()
            out.append(new.assign(고친=new["e"] - w * new["s"] * new["sd"], 무게=w))
    return pd.concat(out, ignore_index=True)


LEAN = .2  # 신호가 보통 크기(1)일 때 보통 빗나가는 크기의 몇 배를 옮기나. 지표마다 배우지 않고 모두 같게 둔다


def mixed(folder, langs=("ko", "en", "cb")):
    """우리말 기사, 영어 기사, 중앙은행 글의 흐름을 같은 몫으로 더한 것. 흩어짐이 한 갈래와 같도록 나눈다."""
    each = [monthly(folder, q) for q in langs]
    return {k: sum(e[k].reindex(each[0][k].index).fillna(0) for e in each) / np.sqrt(len(each)) for k in each[0]}


def lean(v, left, begin, end, w=LEAN, late=2):
    """mend와 같지만 무게를 배우지 않고 w로 둔다. 쉰 달로 배우면 무게 자체가 크게 흔들린다."""
    out = []
    for k, by in left.items():
        for h, e in by.items():
            t = pd.DataFrame({"s": signal(v, k, CALM), "e": e, "sd": e.abs().expanding(12).mean().shift(h + late)}).dropna()[begin:end]
            out.append(t.assign(고친=t["e"] - w * t["s"] * t["sd"], 지표=k, h=h).rename_axis("달").reset_index())
    return pd.concat(out, ignore_index=True)


WATCH = ["낸 날", "지표", "때", "h", "낸 값", "고친 값"]


def watch(v, d, path):
    """기사로 고친 값을 미리 적어 두고(한 번 적은 줄은 고치지 않는다), 답이 나온 것은 고치지 않은 값과 견준다. 예측에는 쓰지 않는다. 고르는 기간에는 나았지만 시험 기간에는 낫지 않아, 앞으로의 것으로 다시 보려는 것이다."""
    old = pd.read_csv(path, dtype={"때": str}) if path.exists() else pd.DataFrame(columns=WATCH)
    seen, new, left = set(zip(old["지표"], old["때"], old["h"], strict=True)), [], left_of(d)
    for k, g in d.items():
        for r in g[g["답"].isna()].itertuples(index=False):
            t, h = r[0], int(r[1])
            if (k, str(t), h) in seen or t not in v.index or pd.isna(s := signal(v, k, CALM).get(t)):
                continue
            new.append([f"{pd.Timestamp.now(tz='Asia/Seoul'):%Y-%m-%d}", k, str(t), h, r[3], r[3] + LEAN * s * left[k][h].abs().mean()])
    out = pd.concat([x for x in (old, pd.DataFrame(new, columns=WATCH)) if len(x)], ignore_index=True) if len(old) or new else old
    out.to_csv(path, index=False, encoding="utf-8")
    real = {(k, str(r[0]), int(r[1])): r[2] for k, g in d.items() for r in g.itertuples(index=False)}
    y = np.array([real.get(x, np.nan) for x in zip(out["지표"], out["때"], out["h"], strict=True)], float)
    a, b = np.abs(y - out["낸 값"].to_numpy(float)), np.abs(y - out["고친 값"].to_numpy(float))
    q = np.isfinite(y) & (a != b)
    print(f"기사로 고쳐 적어 둔 것 {len(out)}개(새로 {len(new)}개), 답이 나온 것 {int(np.isfinite(y).sum())}개, 그 가운데 고친 것 {int(q.sum())}개 · 나아진 것 {int((b < a)[q].sum())}개")
    return out


def better(t):
    """지표와 h마다 오차가 몇 배가 됐나, 그리고 모든 지표의 가운데."""
    r = t.assign(a=t["e"].abs(), b=t["고친"].abs()).groupby(["지표", "h"])[["a", "b"]].mean()
    return (r["b"] / r["a"]).unstack("h")


def main(argv=None):
    p = argparse.ArgumentParser()
    for k in ("store", "flows", "brent", "gold"):
        p.add_argument(f"--{k}", type=Path, required=k in ("store", "flows"))
    p.add_argument("--mend", nargs=2, help="기사로 고쳐 볼 기간(처음과 끝 달)")
    p.add_argument("--watch", type=Path, help="기사로 고친 값을 적어 둘 파일")
    p.add_argument("--langs", nargs="*", default=["ko", "en", "cb"], help="ko · en 기사, pr 정부 보도자료, cb 중앙은행 글")
    a = p.parse_args(argv)
    if a.watch:
        watch(mixed(a.flows, [q for q in ("ko", "cb") if list(a.flows.glob(f"days_{q}_*.parquet"))])["사실"], guesses(a.store, a.brent, a.gold), a.watch)
        return
    news, left = mixed(a.flows, a.langs), rest(a.store, a.brent, a.gold)
    if a.mend:
        t = {k: better(lean(v, left, *a.mend)) for k, v in news.items()}
        print("오차의 비(1보다 작으면 나아짐), 지표들의 평균\n", pd.DataFrame({k: v.mean() for k, v in t.items()}).round(4).to_string(), "\n나아진 지표의 수\n", pd.DataFrame({k: (v < 1).sum() for k, v in t.items()}).to_string())
        print(pd.concat(t, axis=1).round(3).to_string())
        return
    got, luck = match(news, left), pd.concat([match(news, left, k).assign(돌림=k) for k in range(6, 49, 3)])
    mean = got.groupby(["h", "기사"])["상관"].mean().unstack("h")
    by = luck.groupby(["h", "기사", "돌림"])["상관"].mean().groupby(["h", "기사"]).agg(["mean", "std"]).unstack("h")
    print("지표", got["지표"].nunique(), "\n상관의 평균\n", mean.round(3).to_string(), "\n어긋나게 맞추면(평균, 흔들림)\n", by.round(3).to_string())
    print(got.pivot_table(index="지표", columns=["h", "기사"], values="상관").round(2).to_string())


if __name__ == "__main__":
    main()
