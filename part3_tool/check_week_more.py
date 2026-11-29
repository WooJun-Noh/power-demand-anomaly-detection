"""17일차에 고른 방법 W(G 120)를 빈 값이 없는 두 전력 데이터에 다시 돌려 A와 견준다.

17일차(check_week_gap.py)에 LEAD 튜닝용에서 고른 G 120(한 주 168시간 중 120시간까지 비어도 주 평균을 냄)은
LEAD 검증용 F1을 0.397에서 0.441로 올렸다. 건물 데이터 한 곳에서 나아진 것이라,
도구에 넣기 전에 UCR 이탈리아 전력(15 · 16일차)과 1편 데이터(한국전력거래소 2025 전국)에서도 나빠지지 않는지 본다.

미리 정한 판정(결과를 보기 전에 정함)
- UCR(정답 표시 있음) — W(G 120)가 두 가지를 모두 지키면 「나빠지지 않음」
  1. 학습끝 뒤 가장 큰 |z| 한 시각이 표시 구간 안인 파일 수가 A(이탈리아 달력 2/9) 이상
  2. 표시 구간 밖 「이상」 시간(잡음 없는 다섯 평균)이 A 이하
- 1편 데이터(정답 표시 없음) — 맞혔는지는 셀 수 없으므로 판정은 하나만 둔다
  3. 「판정 불가」 시간이 A보다 늘지 않음
  나머지(「이상」 시간 · A의 「이상」 구간 21개 가운데 W도 건 구간 · 평일 높음 18일)는 견주어 적기만 한다
- 1 · 2 · 3을 모두 지키면 detect.py에 W를 선택 옵션(--method W)으로 넣는다(이 판에서 넣었고, 아래 계산은 그 detect.weekly_ratio를 쓴다). 기본값은 A 그대로 둔다
  (진단 화면과 2편 한계 수치가 A에 맞춰져 있다)
- G 0(16일차 W)도 함께 내 16일차 값이 재현되는지 본다

    python check_week_more.py data_ucr kpx2025.csv     # 데이터는 저장소에 넣지 않는다(check_ucr.py · 1편 README 참고)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import check_ucr
import detect

G = 120  # 17일차에 LEAD 튜닝용에서 고른 값


def ratio(x: pd.Series, gap) -> pd.Series:
    return x if gap is None else detect.weekly_ratio(x, gap)


METHODS = (("A", None), ("W · G 0", 0), (f"W · G {G}", G))


def ucr(folder: Path) -> dict:
    files = check_ucr.load(folder)
    n = len(files[check_ucr.CLEAN[0]]["v"])
    base = np.median(np.vstack([files[k]["v"] for k in check_ucr.CLEAN]), axis=0)
    idx = check_ucr.as_series(base).index
    md = idx.month * 100 + idx.day
    season = ((md >= 808) & (md <= 824)) | (md >= 1224) | (md <= 106)
    print("===== UCR 이탈리아 전력 수요(이탈리아 공휴일 · 날짜는 check_ucr.py와 같은 추정) =====")
    out = {}
    for name, gap in METHODS:
        d0 = detect.classify(ratio(check_ucr.as_series(base), gap), "IT")
        hit0 = (d0["분류"] == "이상").values
        rows = []
        for k in check_ucr.CLEAN + check_ucr.NOISY:
            f = files[k]
            d = detect.classify(ratio(check_ucr.as_series(f["v"]), gap), "IT")
            z = d["z"].abs().values
            hit = (d["분류"] == "이상").values
            lab = check_ucr.label_mask(n, f["s"], f["e"])
            ok = (np.arange(n) >= f["train"]) & ~np.isnan(z) & (d["분류"] != "공휴일(정상)").values
            top = int(np.argmax(np.where(ok, z, -1)))
            rows.append(dict(no=k, top=bool(lab[top]), inside=int((hit & lab).sum()), outside=int((hit & ~lab).sum()),
                             na=int((d["분류"] == "판정 불가").sum())))
        r = pd.DataFrame(rows)
        clean = r[r["no"].isin(check_ucr.CLEAN)]
        out[name] = dict(top=int(r["top"].sum()), out_mean=clean["outside"].mean())
        print(f"[{name}] 바탕 「이상」 {int(hit0.sum()):,} · 그중 8/8~8/24 · 12/24~1/6 "
              f"{(hit0 & season).sum() / max(hit0.sum(), 1):.1%} | 학습끝 뒤 최대가 구간 안 {int(r['top'].sum())}/9 "
              f"(못 고른 것 {' · '.join(r.loc[~r['top'], 'no'])}) | 구간 안 「이상」(잡음 없는 다섯 합) {int(clean['inside'].sum())} · "
              f"구간 밖(평균) {clean['outside'].mean():,.0f} | 판정 불가(파일당 최대) {int(r['na'].max())}")
    return out


def kpx(path: Path) -> dict:
    x = detect.to_series(detect.read_any(path))
    print(f"\n===== 1편 데이터 {path.name} · {x.index.min():%Y-%m-%d} ~ {x.index.max():%Y-%m-%d} · "
          f"빈 값 {int(x.isna().sum())} =====")
    res = {name: detect.classify(ratio(x, gap), "KR") for name, gap in METHODS}
    seg_a = detect.segments(res["A"])
    seg_a = seg_a[seg_a["분류"] == "이상"]
    weekday_high = sorted({s.normalize() for s, dr in zip(seg_a["시작"], seg_a["방향"])
                           if dr == "높음" and s.dayofweek <= 4})
    out = {}
    for name, d in res.items():
        c = d["분류"].value_counts()
        hit = d["분류"] == "이상"
        both = sum(bool(hit.loc[s:e].any()) for s, e in zip(seg_a["시작"], seg_a["끝"]))
        days = sum(bool((hit & (d.index.normalize() == dd)).any()) for dd in weekday_high)
        out[name] = dict(na=int(c.get("판정 불가", 0)))
        print(f"[{name}] " + " · ".join(f"{k} {int(c.get(k, 0)):,}" for k in ("이상", "공휴일(정상)", "판정 불가", "정상"))
              + f" | A의 「이상」 구간 {len(seg_a)}개 중 W도 한 시간이라도 건 것 {both} · "
              f"A의 평일 높음 {len(weekday_high)}일 중 그날 「이상」 {days}일")
    for name in (f"W · G {G}",):
        d = res[name]
        seg = detect.segments(d)
        seg = seg[seg["분류"] == "이상"].sort_values("최대 |z|", ascending=False)
        a_hit = res["A"]["분류"] == "이상"
        new = [r for _, r in seg.iterrows() if not a_hit.loc[r["시작"]:r["끝"]].any()]
        print(f"   {name}에서만 난 「이상」 구간 {len(new)}개 — " + " · ".join(
            f"{r['시작']:%m-%d %H시}({r['시간 수']}시간 · {r['방향']} · {r['최대 |z|']})" for r in new[:12]))
    return out


def main() -> None:
    u = ucr(Path(sys.argv[1]))
    k = kpx(Path(sys.argv[2]))
    w = f"W · G {G}"
    ok1 = u[w]["top"] >= u["A"]["top"]
    ok2 = u[w]["out_mean"] <= u["A"]["out_mean"]
    ok3 = k[w]["na"] <= k["A"]["na"]
    print(f"\n판정 — 1 학습끝 뒤 최대 {u['A']['top']} → {u[w]['top']} {'지킴' if ok1 else '못 지킴'} · "
          f"2 구간 밖 평균 {u['A']['out_mean']:,.0f} → {u[w]['out_mean']:,.0f} {'지킴' if ok2 else '못 지킴'} · "
          f"3 1편 판정 불가 {k['A']['na']} → {k[w]['na']} {'지킴' if ok3 else '못 지킴'}")
    print("→ detect.py에 --method W를 넣는다" if ok1 and ok2 and ok3 else "→ detect.py는 그대로 둔다")


if __name__ == "__main__":
    main()
