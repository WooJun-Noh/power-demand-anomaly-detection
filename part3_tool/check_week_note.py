"""방법 W의 「이상 · 높음」 이유에 그 주 공휴일을 덧붙여도(note_week_holiday) 판정이 그대로인지 보고, 몇 곳에 붙는지 센다.

18일차(check_week_more.py)에 사후로 본 것 — 1편 데이터에서 W에서만 난 「이상」 구간 29개 중 14개가
그 시각을 가운데 둔 168시간 안에 공휴일이 있었다. 공휴일이 낀 주는 주 평균이 내려가 그 주의 다른 날이
「높음」으로 보일 수 있다. 그래서 판정은 그대로 두고 이유 칸에만 그 사실을 적는다.

미리 정한 판정(결과를 보기 전에 적음)
1. 1편 데이터 W: 이유를 뺀 모든 칸(값 · 기준선 · 차이 · z · 방향 · 분류 · 공휴일)이 덧붙이기 전과 같고,
   이유는 덧붙이기 전 문장으로 시작한다
2. LEAD 검증용 100개 W(G 120): 덧붙인 뒤에도 정탐 · 오탐 · 미탐이 같다 — F1 0.4411
3. 둘 중 하나라도 어긋나면 detect.py와 진단 화면에 넣지 않는다
방법 A 출력이 바이트 단위로 같은지와 화면이 명령줄과 같은지는 check_site.py와 명령줄 비교로 따로 본다.

    python check_week_note.py kpx2025.csv   # 1편 데이터(저장소에 넣지 않음) · LEAD는 part2_building/data/에
"""

import sys
from pathlib import Path

import pandas as pd

import check_lead
import check_week_gap
import detect

SUFFIX = " · 그 주에 공휴일("


def kpx(path: Path) -> bool:
    x = detect.to_series(detect.read_any(path))
    a = detect.classify(x, "KR")
    before = detect.classify(detect.weekly_ratio(x), "KR")
    after = detect.note_week_holiday(before)
    cols = [c for c in before.columns if c != "이유"]
    same_cols = before[cols].equals(after[cols])
    same_head = all(n.startswith(o) for o, n in zip(before["이유"], after["이유"]))
    changed = after["이유"] != before["이유"]

    hi = (after["분류"] == "이상") & (after["방향"] == "높음")
    seg = detect.segments(after)
    seg_hi = seg[(seg["분류"] == "이상") & (seg["방향"] == "높음")]
    seg_note = seg_hi["이유"].str.contains(SUFFIX, regex=False)
    # 구간이 A의 「이상」과 한 시간도 겹치지 않으면 W에서만 난 구간
    a_hit = a["분류"] == "이상"
    w_only = [not a_hit.loc[r["시작"]:r["끝"]].any() for _, r in seg_hi.iterrows()]
    w_only = pd.Series(w_only, index=seg_hi.index)

    print("===== 1편 데이터(W) =====")
    print(f"분류 {after['분류'].value_counts().reindex(['이상', '공휴일(정상)', '판정 불가', '정상']).fillna(0).astype(int).to_dict()}")
    print(f"① 이유 밖 칸 같음 {same_cols} · 이유가 앞 문장으로 시작 {same_head} · 바뀐 시간이 모두 이상·높음 {bool((~changed | hi).all())}")
    print(f"「이상 · 높음」 {int(hi.sum())}시간 중 문구가 붙은 시간 {int(changed.sum())}")
    print(f"「이상 · 높음」 구간 {len(seg_hi)}개 중 문구가 붙은 구간 {int(seg_note.sum())} "
          f"(W에서만 난 구간 {int(w_only.sum())}개 중 {int((seg_note & w_only).sum())} · "
          f"A에도 걸린 구간 {int((~w_only).sum())}개 중 {int((seg_note & ~w_only).sum())})")
    names = after.loc[changed, "이유"].str.extract(r"공휴일\((.*?)\)이 있어")[0].value_counts()
    print("붙은 공휴일(시간 수):", " · ".join(f"{k} {v}" for k, v in names.items()))
    return same_cols and same_head


def lead() -> bool:
    d, tz, _, test = check_week_gap.load()
    tp = fp = fn = 0
    same = True
    for b in test:
        g = d[d["building_id"] == b].set_index("timestamp").reindex(check_lead.HOURS)
        c, sub = check_lead.country_of(tz[b])
        r0 = detect.classify(detect.weekly_ratio(g["meter_reading"]), c, sub)
        r = detect.note_week_holiday(r0)
        same &= r0["분류"].equals(r["분류"])
        det = r["분류"] == "이상"
        lab = g["anomaly"].fillna(0).astype(int).eq(1)
        tp += int((det & lab).sum())
        fp += int((det & ~lab).sum())
        fn += int((~det & lab).sum())
    p, rc = tp / (tp + fp), tp / (tp + fn)
    f1 = 2 * p * rc / (p + rc)
    print("\n===== LEAD 검증용 100개(W · G 120) =====")
    print(f"정탐 {tp:,} · 오탐 {fp:,} · 미탐 {fn:,} · 정밀도 {p:.3f} · 재현율 {rc:.3f} · F1 {f1:.4f}")
    print(f"② 건물마다 분류 같음 {same} · F1 0.4411과 같음 {round(f1, 4) == 0.4411}")
    return same and round(f1, 4) == 0.4411


def main() -> None:
    ok = kpx(Path(sys.argv[1]))
    ok &= lead()
    print("\n판정 지킴" if ok else "\n판정 어긋남 — 넣지 않는다")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
