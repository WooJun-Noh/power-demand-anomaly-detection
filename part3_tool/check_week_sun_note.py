"""방법 W의 「이상 · 높음」 이유에 그날 일조가 평소보다 적었다는 것을 덧붙여도(note_week_sun) 판정이 그대로인지 보고, 몇 곳에 붙는지 센다.

24일차(check_week_sun.py)에 1편 데이터 W에서만 높게 걸리고 하루 모양 몫이 컸던 16개 구간의 날은 16일 모두
앞뒤 4주 같은 요일보다 일조가 적었다(대조군 39.5%). 태양광은 계량기 뒤에서 낮 수요를 깎으므로 흐린 날이면 낮
시간이 높게 보일 수 있다. 그래서 판정은 그대로 두고, 20일차의 공휴일 문구처럼 이유 칸에만 그 사실을 적는다.

덧붙이는 것(detect.note_week_sun)
- 대상: 방법 W로 「이상 · 높음」이 된 시간(요일 · 공휴일을 가리지 않음 — 24일차 대상에 주말과 5/1이 섞여 있었음)
- 그날의 일조차 = 그날 일조 − 앞뒤 4주 같은 요일 날들의 평균 일조(check_weather.compare를 그대로 씀)
- 일조차 < 0 이면(check_weather · check_week_sun과 같은 문턱) 이유 끝에
  「 · 그날 일조가 앞뒤 4주 같은 요일보다 N시간 적음(흐린 날 낮 수요가 높게 보였을 수 있음)」을 붙인다
- 날씨 자료에 그날이 없거나 비교 날이 3개 미만이면 붙이지 않는다
- 명령줄에서는 detect.py --method W --asos 로 부른다. 지금까지 --method W와 --asos를 함께 주면 막았는데,
  --asos의 기울기(일조 몫 · 기온 몫)는 A의 z로 낸 값이라서였다. 이 문구는 기울기를 쓰지 않으므로 W에서는 이것만 붙인다

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-08)
1. 1편 데이터 W: 이유를 뺀 모든 칸(값 · 기준선 · 차이 · z · 방향 · 분류 · 공휴일)이 덧붙이기 전과 같고,
   이유는 덧붙이기 전 문장으로 시작하며, 이유가 바뀐 시간은 모두 「이상 · 높음」이다
2. 명령줄 출력(구간별 · 시간별 CSV)이 고치기 전(26daae5)과 바이트 단위로 같다 — 방법 A, 방법 A --asos, 방법 W(--asos 없이)
   (이 셋은 명령줄을 돌려 cmp로 따로 본다)
3. 1 · 2 중 하나라도 어긋나면 detect.py에 넣지 않는다
- 셈(판정에 쓰지 않음): 「이상 · 높음」 구간 37개 중 문구가 붙은 구간 수와 날짜 · 공휴일 문구와 겹친 수 ·
  24일차 16일이 모두 붙는지
- LEAD에는 날씨 자료가 없어 이 문구가 붙지 않으므로 F1은 보지 않는다. 진단 화면은 날씨 자료를 받지 않으므로 바꾸지 않는다

한계: 일조시간은 하루 합계라 그 시각에 흐렸는지는 모른다. 전국 단순 평균이다. 발전실적과 대조한 것이 아니므로
이 문구를 「태양광 때문」으로 읽지 않는다.

    python check_week_sun_note.py kpx2025.csv ASOS_2025_일자료.csv   # 둘 다 저장소에 넣지 않음
"""

import sys
from pathlib import Path

import pandas as pd

import check_weather
import check_week_shape
import detect

SUFFIX = " · 그날 일조가 앞뒤 4주 같은 요일보다 "


def main(power: Path, asos: Path) -> None:
    x = detect.to_series(detect.read_any(power))
    before = detect.note_week_holiday(detect.classify(detect.weekly_ratio(x), "KR"))
    day, n_st = check_weather.read_asos(asos)
    after = detect.note_week_sun(before, day)

    cols = [c for c in before.columns if c != "이유"]
    same_cols = before[cols].equals(after[cols])
    same_head = all(n.startswith(o) for o, n in zip(before["이유"], after["이유"]))
    changed = after["이유"] != before["이유"]
    hi = (after["분류"] == "이상") & (after["방향"] == "높음")
    only_hi = bool((~changed | hi).all())
    ok = same_cols and same_head and only_hi

    seg = detect.segments(after)
    seg_b = detect.segments(before)
    seg_same = seg.drop(columns="이유").equals(seg_b.drop(columns="이유"))
    s = seg[(seg["분류"] == "이상") & (seg["방향"] == "높음")].copy()
    s["일조"] = s["이유"].str.contains(SUFFIX, regex=False)
    s["공휴일"] = s["이유"].str.contains(" · 그 주에 공휴일(", regex=False)

    # 구간 이유는 최대 |z| 시각의 이유라, 구간 안 다른 시각에만 붙었는지도 본다
    hit_hours = after.index[changed]
    s["안에 붙은 시간"] = [int(((hit_hours >= a) & (hit_hours <= b)).sum()) for a, b in zip(s["시작"], s["끝"])]

    a = detect.classify(x, "KR")
    d24 = {g["시작"].normalize() for _, g in check_week_shape.targets(x, a).iterrows()}
    got = {t.normalize() for t in hit_hours}

    pd.set_option("display.width", 220)
    pd.set_option("display.max_colwidth", 60)
    print(f"기상: {n_st}개 지점 평균")
    print(f"판정 1 — 이유 밖 칸 같음 {same_cols} · 이유가 옛 문장으로 시작 {same_head} · "
          f"바뀐 시간은 모두 이상 · 높음 {only_hi} → {'지킴' if ok else '어긋남'}")
    print(f"  (구간표도 이유 밖 칸 같음 {seg_same})")
    print(f"\n「이상 · 높음」 {int(hi.sum())}시간 중 {int(changed.sum())}시간 · "
          f"구간 {len(s)}개 중 {int(s['일조'].sum())}개에 문구 "
          f"(구간 안 어느 시간에라도 붙은 구간 {int((s['안에 붙은 시간'] > 0).sum())}개)")
    print(f"  공휴일 문구와 겹침 {int((s['일조'] & s['공휴일']).sum())}개 · 일조만 {int((s['일조'] & ~s['공휴일']).sum())}개 · "
          f"공휴일만 {int((~s['일조'] & s['공휴일']).sum())}개 · 둘 다 없음 {int((~s['일조'] & ~s['공휴일']).sum())}개")
    print(f"  24일차 16일 중 붙은 날 {len(d24 & got)}/{len(d24)}")
    print()
    out = s.assign(날짜=s["시작"].dt.date, 시각=[f"{p.hour}~{q.hour}시" for p, q in zip(s["시작"], s["끝"])],
                   요일=["월화수목금토일"[t.weekday()] for t in s["시작"]])
    print(out[["날짜", "요일", "시각", "시간 수", "최대 |z|", "일조", "공휴일", "안에 붙은 시간"]].to_string(index=False))
    print("\n예:", after.loc[changed, "이유"].iloc[0] if changed.any() else "없음")
    print(f"\n판정: {'detect.py에 넣음' if ok and seg_same else '넣지 않음'} (판정 2는 명령줄 cmp로 따로 봄)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
