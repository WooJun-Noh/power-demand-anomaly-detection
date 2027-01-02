"""석 달 뒤 환율을 나라 사이의 힘(금리 차, 물가, 주가, 외환보유액, 수출입, 외국인의 돈)과 기사의 흐름으로 내다볼 수 있는지 시험한다.

    python -m part6_ahead.won --world world_months.parquet            # 고르는 기간만
    python -m part6_ahead.won --world world_months.parquet --flows flows

원화 하나로는 석 달이 겹치지 않는 때가 스무 해에 여든 번뿐이라 우연과 가르기 어렵다. 그래서 달러에 견준 여러 나라의 돈을 함께 배운다.
한 나라의 금리가 미국보다 높을 때 그 돈이 어떻게 되었는지는 나라가 달라도 닮았기 때문이다. 원화에만 있는 자료(교역조건, 외국인 순매수)는 따로 더해 본다.
고르는 기간은 2022년까지다. 2023년부터는 lines.py가 이미 두 번 보았으므로 고르는 데 쓰지 않는다.
한국은행이 달마다 내는 값은 그달이 끝난 뒤에 나오므로 늦게 나오는 만큼 미뤄 쓴다(LATE).
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

H, BEGIN, END, CALM = 3, "2005-01", "2022-12", 5.
LATE = {"교역조건": 2, "국제수지": 2, "외환보유": 1, "물가": 1}


MONEY = {  # 나라: (환율의 이름, 정책금리의 이름, 금리의 이름, 주가의 이름, 외환보유액의 이름)
    "한국": ("원/달러(종가 15:30)", *["한국"] * 4), "일본": ("일본엔/달러", *["일본"] * 4), "유로": ("달러/유로", "유로 지역", "독일", "독일", "독일"), "영국": ("달러/영국파운드", *["영국"] * 4),
    "스위스": ("스위스프랑/달러", *["스위스"] * 4), "캐나다": ("캐나다달러/달러", *["캐나다"] * 4), "호주": ("달러/호주달러", "호주", "오스트레일리아", "오스트레일리아", "호주"), "뉴질랜드": ("달러/뉴질랜드달러", *["뉴질랜드"] * 4),
    "스웨덴": ("스웨덴크로나/달러", *["스웨덴"] * 4), "노르웨이": ("노르웨이크로네/달러", *["노르웨이"] * 4), "덴마크": ("덴마크크로네/달러", *["덴마크"] * 4), "인도": ("인도루피/달러", *["인도"] * 4), "인도네시아": ("인도네시아루피아/달러", *["인도네시아"] * 4),
    "태국": ("태국바트/달러", *[None] * 4), "싱가포르": ("싱가폴달러/달러", None, None, None, "싱가포르"), "말레이시아": ("말레이지아링기트/달러", None, None, None, "말레이시아"), "대만": ("대만달러/달러", None, None, None, "대만"),
    "멕시코": ("멕시코 페소/달러", *["멕시코"] * 4), "브라질": ("브라질헤알/달러", *["브라질"] * 4), "남아공": ("남아프리카공화국랜드/달러", "남아프리카공화국", "남아프리카 공화국", "남아프리카 공화국", "남아프리카공화국"), "폴란드": ("폴란트즈워티/달러", "폴란드", None, None, "폴란드"), "체코": ("체코코루나/달러", "체코", None, None, "체코"), "헝가리": ("헝가리포린트/달러", "헝가리", None, None, "헝가리"),
}


def load(path, kind="말일자료"):
    """→ (달러 하나의 값(로그, 달 × 나라), {나라마다의 재료}, 원화에만 있는 재료)"""
    d = pd.read_parquet(path)
    d["달"] = pd.PeriodIndex(d["달"], freq="M")
    sheet = {k: g.pivot_table(index="달", columns=["항목", "기준"], values="값") for k, g in d.groupby("표")}
    take = lambda t, a, b="": sheet[t][(a, b)] if (a, b) in sheet[t] else pd.Series(dtype=float)
    month = pd.period_range(d["달"].min(), d["달"].max(), freq="M")
    line = lambda v: v.reindex(month)
    fx, other = {}, {k: {} for k in ("정책금리", "단기금리", "장기금리", "주가", "외환보유")}
    for c, (name, p, r, e, w) in MONEY.items():
        v = line(take("원화 값" if c == "한국" else "달러에 견준 값", name, kind))
        fx[c] = np.log(1 / v if name.startswith("달러/") else v)
        other["정책금리"][c] = line(take("정책금리", p)) - line(take("정책금리", "미국"))
        for t in ("단기금리", "장기금리"):
            other[t][c] = line(take("국제금리", t, r)) - line(take("국제금리", t, "미국"))
        other["주가"][c] = np.log(line(take("나라마다 주가", e))) - np.log(line(take("나라마다 주가", "미국")))
        other["외환보유"][c] = np.log(line(take("나라마다 외환보유액", w))).shift(LATE["외환보유"])
    o, x = {k: pd.DataFrame(v, index=month) for k, v in other.items()}, {}
    for t in ("정책금리", "단기금리", "장기금리"):
        x |= {t: o[t], f"{t} 석 달": o[t] - o[t].shift(3), f"{t} 한 해": o[t] - o[t].shift(12)}
    for t in ("주가", "외환보유"):
        x |= {f"{t} 석 달": o[t] - o[t].shift(3), f"{t} 한 해": o[t] - o[t].shift(12)}
    gone = lambda v, k: np.log(v) - np.log(v.shift(k))
    terms, now, buy = line(take("교역조건", "순상품교역조건지수")), line(take("경상수지", "경상수지")), line(take("주식 산 사람", "외국인(순매수) 3)", "거래대금"))
    deal = line(take("주식 산 사람", "매수 1)", "거래대금"))
    oil, copper = line(take("원자재", "원유- Brent")), line(take("원자재", "구리"))
    alone = pd.DataFrame({"교역조건 한 해": gone(terms, 12).shift(LATE["교역조건"]), "경상수지 석 달": now.rolling(3).mean().shift(LATE["국제수지"]) / now.abs().rolling(60, min_periods=24).mean().shift(LATE["국제수지"]),
                          "외국인 순매수": buy.rolling(3).sum() / deal.rolling(3).sum(), "유가 석 달": gone(oil, 3), "구리 석 달": gone(copper, 3), "회사채와 국고채": line(take("시장금리", "회사채(3년, AA-)")) - line(take("시장금리", "국고채(3년)"))})
    return pd.DataFrame(fx, index=month), x, alone


def ridge(X, y, x1, a):
    """열마다 크기를 맞춘 릿지. 빈 칸은 0(평균)으로 둔다."""
    gone = np.isnan(X).all(0)
    X, x1 = np.where(gone, 0, X), np.where(gone, 0, x1)
    m, s = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-9
    Z, z1 = np.nan_to_num((X - m) / s), np.nan_to_num((x1 - m) / s)
    b = np.linalg.solve(Z.T @ Z + a * len(Z) / 100 * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return z1.clip(-4, 4) @ b + y.mean()


def table(fx, other, alone=None):
    """달 × 나라의 긴 표. fx: 달러 하나의 값(로그), other: {이름: 달 × 나라}, alone: 원화에만 붙일 달 × 이름.

    흔들리는 크기가 나라마다 달라 한 달 흔들림으로 나눈다. 답은 석 달 뒤까지 움직인 만큼이고, 고치는 환율이 아니라 시장에서 정해지는 환율만 남긴다."""
    one = fx.diff()
    sd = one.rolling(60, min_periods=24).std()
    x = {f"제 값 {k}": (fx - fx.shift(k)) / sd for k in (1, 3, 12)} | {"다섯 해 평균에서": (fx - fx.rolling(60, min_periods=36).mean()) / sd}
    broad = one.median(axis=1)
    x |= {f"달러의 세기 {k}": pd.DataFrame({c: broad.rolling(k).sum() for c in fx}) / sd for k in (1, 3, 12)} | other
    d = pd.DataFrame({k: v.reindex(index=fx.index, columns=fx.columns).stack(future_stack=True) for k, v in x.items()})
    d["답"], d["sd"] = (fx.shift(-H) - fx).stack(future_stack=True), sd.stack(future_stack=True)
    d.index.names = ["달", "나라"]
    d = d[d["sd"] > .004].reset_index()
    if alone is not None:
        mine = alone.reindex(d["달"]).to_numpy() * (d["나라"] == "한국").to_numpy()[:, None]
        d[list(alone.columns)] = np.where(np.isnan(mine), 0, mine)
    return d


def walk(d, cols, who="한국", first=BEGIN, last=END, calm=CALM, pool=True, part=1.):
    """달마다 그때까지 답이 나온 것만으로 다시 배워 who의 석 달 뒤를 낸다. → (달, 답, 낸 값)"""
    d = d[np.isfinite(d["sd"])]
    out = []
    for r in d[(d["나라"] == who) & (d["달"] >= first) & (d["달"] <= last) & d["답"].notna()].itertuples():
        old = d[(d["달"] <= r.달 - H) & d["답"].notna() & (pool | (d["나라"] == who))]
        if len(old) < 60:
            continue
        v = ridge(old[cols].to_numpy(float), (old["답"] / old["sd"]).clip(-8, 8).to_numpy(), d.loc[[r.Index], cols].to_numpy(float), calm)[0]
        out.append((r.달, r.답, v * r.sd * part))
    return pd.DataFrame(out, columns=["달", "답", "낸 값"])


def marks(g):
    """그대로에 견준 오차(1보다 작으면 나음), 나아진 것의 t(겹치는 석 달만큼 흔들림을 키움), 방향."""
    a, b = g["답"].abs(), (g["답"] - g["낸 값"]).abs()
    e = (a - b).to_numpy()
    n, c = len(e), e - e.mean()
    v = c @ c / n + 2 * sum((1 - k / H) * (c[k:] @ c[:-k]) / n for k in range(1, H))
    return {"번": n, "비": round(float(b.mean() / a.mean()), 4), "t": round(float(e.mean() / np.sqrt(max(v, 1e-12) / n)), 2), "방향": round(float(((g["답"] > 0) == (g["낸 값"] > 0)).mean()), 3), "늘 오른다": round(float((g["답"] > 0).mean()), 3)}


OWN = ["제 값 1", "제 값 3", "제 값 12", "다섯 해 평균에서", "달러의 세기 1", "달러의 세기 3", "달러의 세기 12"]


def trials(fx, other, alone):
    """{이름: (열, 여러 나라를 함께 배우는가)}"""
    rate = [k for k in other if "금리" in k]
    return {"제 값만(원화만)": (OWN, False), "제 값만(함께)": (OWN, True), "금리 차(함께)": (rate, True), "제 값과 금리 차(함께)": (OWN + rate, True), "모두(함께)": (OWN + list(other), True), "모두와 원화만의 것(함께)": (OWN + [*other, *alone], True), "원화만의 것(원화만)": (list(alone), False), "모두(원화만)": (OWN + [*other, *alone], False)}


def alone_marks(d, cols, first=BEGIN, last=END):
    """재료 하나하나와 석 달 뒤의 차례 상관: (원화, 나머지 나라의 가운데, 원화의 앞 절반, 뒤 절반)"""
    d = d[(d["달"] >= first) & (d["달"] <= last) & d["답"].notna()]
    half = d["달"].min() + (d["달"].max() - d["달"].min()).n // 2
    c = lambda g, k: g[k].corr(g["답"] / g["sd"], method="spearman") if g[k].notna().sum() > 50 else np.nan
    won = d[d["나라"] == "한국"]
    return pd.DataFrame({k: [c(won, k), np.nanmedian([c(g, k) for n, g in d.groupby("나라") if n != "한국"] or [np.nan]), c(won[won["달"] <= half], k), c(won[won["달"] > half], k)] for k in cols}, index=["원화", "다른 나라", "앞", "뒤"]).T


# ── 기사의 흐름 ──────────────────────────────
# 원화 값을 떨어뜨리는 쪽(+)과 올리는 쪽(-). 결과를 보기 전(2027-01-02)에 흐름의 「이렇게 되면」을 읽고 정했다. 어느 쪽인지 갈리는 것은 넣지 않는다.
PUSH = {"환율": 1, "미국 금리": 1, "한국 금리": -1, "미국 관세와 무역 협상": 1, "미국과 중국의 다툼": 1, "중동 정세": 1, "남북 관계": 1, "선거와 정국": 1, "국제 유가": 1, "은행과 빚의 위험": 1, "부동산 PF와 건설 위기": 1,
        "나라 신용과 외국 돈": -1, "증시로 드는 돈": -1, "중국 경기와 부양책": -1, "경기와 성장": -1, "메모리 값": -1, "배 주문": -1, "자동차 판매": -1}
NEWS_BEGIN, NEWS_END = "2020-07-01", "2024-12-31"
DAYS = 63  # 거래일로 석 달


def news(flows, outside):
    """날마다의 환율과, 위의 흐름을 부호대로 더한 값 하나. 흐름 하나하나를 고르지 않는다: 석 달이 겹치지 않는 때가 열여덟 번뿐이라 고르면 우연을 고르게 된다."""
    from part6_ahead.flows_check import strength
    o = pd.read_parquet(outside)
    won = np.log(o["달러"].dropna())
    won = won[won.index >= "2019-10-01"]
    y, out = won.shift(-DAYS) - won, []
    when = (won.index >= NEWS_BEGIN) & (won.index <= NEWS_END) & y.notna().to_numpy()
    for lang in ("ko", "en", "pr", "cb"):
        if not list(Path(flows).glob(f"days_{lang}_*.parquet")):
            continue
        for part in ("", "사실", "드문", "일"):
            for name, v in strength(flows, lang, won.index, part).items():
                one = sum(sign * v[k] for k, sign in PUSH.items()) / np.sqrt(len(PUSH))
                s, a = pd.Series(one.to_numpy(), won.index), pd.DataFrame({"s": one.to_numpy(), "y": y.to_numpy()}, won.index)[when][::5]
                r = a["s"].corr(a["y"], method="spearman")
                turn = [pd.Series(np.roll(a["s"].to_numpy(), k), a.index).corr(a["y"], method="spearman") for k in range(13, len(a) - 13)]  # 때를 돌려 맞춘 것과 견준다
                half = len(a) // 2
                out.append({"말": lang, "기사": part or "모두", "신호": name, "상관": r, "우연보다 큰 비율": float(np.mean(np.array(turn) < r)), "앞": a[:half].corr("spearman").iat[0, 1], "뒤": a[half:].corr("spearman").iat[0, 1], "지금": float(s.iloc[-1])})
    return pd.DataFrame(out)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--world", type=Path)
    p.add_argument("--flows", type=Path)
    p.add_argument("--outside", type=Path, help="business-data stocks 브랜치의 outside.parquet")
    a = p.parse_args(argv)
    if a.flows:
        print(news(a.flows, a.outside).round(3).to_string(index=False))
    if not a.world:
        return
    fx, other, alone = load(a.world)
    d = table(fx, other, alone)
    print("나라", d["나라"].nunique(), "줄", len(d))
    print(alone_marks(d, OWN + [*other, *alone]).round(2).to_string())
    for name, (cols, pool) in trials(fx, other, alone).items():
        for calm in (50., 1000.):
            print(name, calm, marks(walk(d, cols, calm=calm, pool=pool, last="2022-09")), flush=True)


if __name__ == "__main__":
    main()
