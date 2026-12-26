"""시간별 전력 사용량 CSV를 넣으면 이상한 시간과 그 이유를 표로 내주는 도구 (첫 판).

1·2편에서 검증한 방법 A를 그대로 옮겼다.
- 기준선: 앞뒤 4주 동안 같은 요일·같은 시각 값의 중앙값(자기 주 제외, 최소 3주)
- z = (값 - 기준선) / 잔차 표준편차, |z| >= 2.5 이면 걸린 시간
- 걸린 시간 중 공휴일이면 「공휴일(정상)」로 따로 분류하고 공휴일 이름을 이유로 붙인다
- 값이나 기준선이 없는 시간은 「판정 불가」

사용법
    python detect.py 입력.csv --country KR
    python detect.py 입력.csv --country KR --asos ASOS_2025_일자료.csv
    python detect.py 입력.csv --country US --time timestamp --value meter_reading

입력 형식은 두 가지를 받는다.
- 세로형: 시각 열 하나와 값 열 하나 (열 이름을 안 주면 자동으로 찾는다)
- 가로형: 날짜 열 하나와 「1시」~「24시」 열 (한국전력거래소 시간별 전력수요량 형식, 1시 = 0시~1시)

출력
- <입력>_시간별.csv : 걸린 시간마다 값 · 기준선 · z · 방향 · 분류 · 이유
- <입력>_구간별.csv : 같은 분류·같은 방향으로 이어진 시간을 한 구간으로 묶은 표

날씨 이유(--asos, 선택)
- 기상청 ASOS 일자료를 주면, 평일에 「이상 · 높음」으로 걸린 시간에 그날의 일조차 · 기온차와
  「일조 몫이 큼 / 기온 몫이 큼」을 이유로 덧붙인다(일조차 · 기온차는 check_weather.py와 같은 계산)
- 몫 = 기울기 × 차이. 기울기는 split_weather.py가 2025년 전국 데이터(평일 244일)에서 낸 값을
  고정해 쓴다: 일조차 1시간당 −0.270, 기온차 1°C당 겨울 −0.225 · 봄 −0.060 · 여름 +0.562 · 가을 +0.126
- 그래서 2025년 전국 전력수요가 아닌 데이터(건물 하나, 다른 해)에는 이 기울기가 맞는다는 근거가 없다.
  그런 데이터에서는 split_weather.py를 그 데이터로 다시 돌려 기울기부터 새로 낸다
- 일조와 기온은 하루 값이고 기울기는 10~15시 평균 z로 낸 것이라, 저녁에 걸린 시간도 그날 낮의 날씨로 본다.
  태양광 발전실적과 대조한 것이 아니므로 「일조 몫이 큼」을 「태양광 때문」으로 읽지 않는다

방법 W(--method W, 선택)
- 값마다 그 시각을 가운데 둔 168시간(한 주) 평균으로 나눈 비율에 위 방법 A를 그대로 돌린다.
  한 주 168시간 가운데 120시간까지 비어도 주 평균을 낸다(--week-gap · 17일차 check_week_gap.py가 LEAD 튜닝용에서 고른 값)
- 한 주가 통째로 내려가는 휴가철을 「이상」으로 덜 낸다. 표의 값 · 기준선 · 차이는 사용량이 아니라 그 주 평균에 대한 비율이다
- 검증: LEAD 검증용 건물 100개 F1 0.397 → 0.441(check_week_gap.py) · UCR 이탈리아 전력 학습끝 뒤 최대가 표시 구간 안 2/9 → 6/9 ·
  1편 데이터 판정 불가 0 → 0(check_week_more.py). 1편 데이터에서는 「이상」이 75 → 191시간으로 늘었고,
  공휴일이 낀 주에는 주 평균이 내려가 그 주의 다른 날이 「높음」으로 걸릴 수 있다
- 그래서 W로 「이상 · 높음」이 된 시간은, 그 시각을 가운데 둔 168시간(주 평균을 낸 바로 그 범위) 안에 공휴일이 있으면
  이유에 「그 주에 공휴일(이름)이 있어 주 평균이 낮아졌을 수 있음」을 덧붙인다. 분류는 바꾸지 않는다(check_week_note.py)
- --asos를 함께 주면, W로 「이상 · 높음」이 된 시간에 그날 일조가 앞뒤 4주 같은 요일보다 적었을 때
  「그날 일조가 … N시간 적음」을 덧붙인다. A의 z로 낸 기울기(일조 몫 · 기온 몫)는 W에 쓰지 않는다(check_week_sun_note.py)
- 기본값은 A다. 아래 한계 수치가 A에 맞춰져 있다. 진단 화면(site/index.html)에서도 「판정 방법」으로 W를 고를 수 있다(기본 A)

한계(2편 검증용 건물 100개 기준): 사람이 이상으로 표시한 시간 중 43%를 잡았고,
이 도구가 이상으로 낸 시간 중 37%가 사람도 이상으로 본 시간이었다.
기준선과 거의 차이가 없는 이상(하루 모양만 다른 경우 등)은 잡지 못한다.
"""

import argparse
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

K = 2.5
WEEKS = 4
WEEK_HOURS = 168
WEEK_GAP = 120  # 방법 W: 한 주 168시간 중 이만큼까지 비어도 주 평균을 냄(17일차 · LEAD 튜닝용에서 고름)
MIN_WEEKS = 3
# split_weather.py가 2025년 전국 평일 244일에서 낸 기울기(낮 z 단위). 3일차 결과를 고정해 쓴다.
SUN_SLOPE = -0.270
TEMP_SLOPE = {"겨울": -0.225, "봄": -0.060, "여름": 0.562, "가을": 0.126}
SEASON = {12: "겨울", 1: "겨울", 2: "겨울", 3: "봄", 4: "봄", 5: "봄",
          6: "여름", 7: "여름", 8: "여름", 9: "가을", 10: "가을", 11: "가을"}
LIMIT_NOTE = ("한계도 있습니다. 건물 100개로 검증했을 때(2편) 사람이 표시한 이상의 43%를 찾아냈고, "
              "이 도구가 이상으로 낸 시간의 37%만 사람도 이상으로 봤습니다. "
              "기준선과 거의 차이가 없는 이상은 찾지 못합니다.")
W_NOTE = ("방법 W에서 값, 기준선, 차이는 모두 그 주(168시간) 평균에 대한 비율입니다. "
          "LEAD 검증용 건물 100개에서 F1 0.441(정밀도 0.434 · 재현율 0.449)이었고, "
          "공휴일이 낀 주에는 그 주의 다른 날이 「높음」으로 걸릴 수 있습니다.")


# ---------- 읽기 ----------

def read_any(path: Path) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(path, encoding=enc).dropna(how="all")
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: utf-8도 cp949도 아닌 인코딩입니다")


def parse_times(col: pd.Series) -> pd.Series:
    """시각 열을 읽는다. 「24:00」은 다음 날 0시로, 기본 방식으로 읽히지 않으면 일/월/년 순서로 본다."""
    text = col.astype(str)
    late = text.str.contains(r"(?:^|\D)24:00(?::00)?$")
    if late.any():
        col = text.str.replace(r"24:00(:00)?$", "00:00", regex=True)
    t = pd.to_datetime(col, errors="coerce")
    if t.notna().mean() <= 0.9:
        t = pd.to_datetime(col, errors="coerce", dayfirst=True)
    return t + pd.to_timedelta(late.astype(int), unit="D")


def read_values(raw: pd.DataFrame, time_col=None, value_col=None) -> tuple:
    """입력 표를 (파일에 적힌 간격 그대로의 시리즈, 한 시간에 든 값의 수, kW인가)로 바꾼다. 시각은 구간의 시작이다."""
    hour_cols = [c for c in raw.columns if str(c).endswith("시") and str(c)[:-1].isdigit()]
    if len(hour_cols) == 24:  # 가로형 (한국전력거래소 형식)
        date_col = time_col or next(c for c in raw.columns if c not in hour_cols)
        long = raw.melt(id_vars=date_col, value_vars=hour_cols, var_name="h", value_name="v")
        hour = long["h"].str[:-1].astype(int) - 1  # 1시 → 0시
        ts = pd.to_datetime(long[date_col]) + pd.to_timedelta(hour, unit="h")
        s = pd.Series(pd.to_numeric(long["v"], errors="coerce").values, index=ts)
        value_col = ""
    else:  # 세로형
        if time_col is None:
            time_col = next(c for c in raw.columns if parse_times(raw[c]).notna().mean() > 0.9)
        if value_col is None:
            value_col = next(c for c in raw.columns if c != time_col
                             and pd.to_numeric(raw[c], errors="coerce").notna().mean() > 0.5)
        ts = parse_times(raw[time_col])
        known = ts.notna().to_numpy()
        s = pd.Series(pd.to_numeric(raw[value_col], errors="coerce").values[known], index=pd.DatetimeIndex(ts[known]))
    gap = s.index.to_series().sort_values().drop_duplicates().diff().median()
    per_hour = 1
    if pd.notna(gap) and pd.Timedelta(0) < gap < pd.Timedelta(hours=1):
        per_hour = round(pd.Timedelta(hours=1) / gap)
        # 계량 파일은 15분 구간의 끝 시각을 적기도 한다(00:15부터 시작). 그날의 마지막 구간을 같은 날짜의 00:00으로 적은
        # 파일도 있다. 앞줄보다 하루 가까이 되돌아간 00:00은 다음 날 0시로 읽는다
        t = s.index.to_series().reset_index(drop=True)
        back = (t.dt.hour * 60 + t.dt.minute == 0) & (t - t.shift() < -pd.Timedelta(hours=23) + gap)
        t = t + pd.to_timedelta(back.astype(int), unit="D")
        first = t.min()
        if first - first.normalize() == gap:
            t = t - gap
        s.index = pd.DatetimeIndex(t)
    s = s.sort_index()
    name = str(value_col).lower()
    return s[~s.index.duplicated(keep="first")], per_hour, "kw" in name and "kwh" not in name


def _hours(s: pd.Series) -> pd.DatetimeIndex:
    return pd.date_range(s.index.min().floor("D"), s.index.max().floor("D") + pd.Timedelta(hours=23), freq="h")


def to_series(raw: pd.DataFrame, time_col=None, value_col=None) -> pd.Series:
    """입력 표를 「시각 → 값」 시리즈로 바꾼다. 한 시간보다 촘촘한 값은 시간마다 더한다(열 이름이 kW면 평균).
    한 시간 가운데 빠진 값이 있으면 그 시간은 비운다."""
    s, per_hour, is_kw = read_values(raw, time_col, value_col)
    if per_hour > 1:
        g = s.groupby(s.index.floor("h"))
        s = (g.mean() if is_kw else g.sum()).where(g.count() >= per_hour)
    return s.reindex(_hours(s))  # 빠진 시간은 NaN으로 깐다


def to_peak(raw: pd.DataFrame, time_col=None, value_col=None) -> pd.Series:
    """시간마다 가장 높은 구간의 평균 전력(kW). 15분 값이면 요금의 최대수요와 같은 잣대이고, 시간별 값이면 to_series와 같다."""
    s, per_hour, is_kw = read_values(raw, time_col, value_col)
    if per_hour > 1:
        s = s.groupby(s.index.floor("h")).max() * (1 if is_kw else per_hour)
    return s.reindex(_hours(s))


# ---------- 계산 ----------

def how_baseline(x: pd.Series, weeks: int = WEEKS, min_weeks: int = MIN_WEEKS) -> pd.Series:
    """앞뒤 weeks주 같은 요일·같은 시각 값의 중앙값(자기 주 제외). 2편 3단계와 같은 계산."""
    ts = x.index.to_series()
    how = (ts.dt.dayofweek * 24 + ts.dt.hour).values
    v = x.reset_index(drop=True)
    out = pd.Series(np.nan, index=v.index)
    for _, idx in v.groupby(how).groups.items():
        s = v.loc[idx].reset_index(drop=True)
        m = pd.concat([s.shift(k) for k in range(1, weeks + 1)] +
                      [s.shift(-k) for k in range(1, weeks + 1)], axis=1)
        med = m.median(axis=1)
        med[m.notna().sum(axis=1) < min_weeks] = np.nan
        out.loc[idx] = med.values
    out.index = x.index
    return out


def holiday_names(index: pd.DatetimeIndex, country: str, subdiv=None) -> pd.Series:
    if not country:
        return pd.Series("", index=index)
    years = range(index.min().year, index.max().year + 1)
    cal = holidays.country_holidays(country, subdiv=subdiv, years=years)
    return pd.Series([cal.get(t.date(), "") for t in index], index=index)


def weekly_ratio(x: pd.Series, gap: int = WEEK_GAP) -> pd.Series:
    """방법 W: 그 시각을 가운데 둔 168시간 평균으로 나눈 비율. 168 - gap시간 이상 있어야 평균을 낸다."""
    return x / x.rolling(WEEK_HOURS, center=True, min_periods=WEEK_HOURS - gap).mean()


SCALES = ("global", "hour")  # z의 분모: 전체 기간 차이의 표준편차(기본) · 시각(0~23시)마다 따로 낸 표준편차(비교용)


def residual_scale(diff: pd.Series, scale: str = "global") -> pd.Series:
    """z의 분모. global은 전체 기간 차이의 표준편차 하나(2편 · 1년 실행과 같은 기본값),
    hour는 같은 시각(0~23시)끼리 낸 표준편차 — 시각마다 흔들림이 다른 것을 따로 재 보려는 비교용(check_scale.py)."""
    if scale == "global":
        return pd.Series(diff.std(), index=diff.index)
    if scale == "hour":
        return diff.groupby(diff.index.hour).transform("std")
    raise ValueError(f"모르는 scale: {scale} (global · hour)")


def classify(x: pd.Series, country: str = "KR", subdiv=None, k: float = K,
             weeks: int = WEEKS, scale: str = "global") -> pd.DataFrame:
    """시간마다 기준선 · z · 분류 · 이유를 붙인 표를 돌려준다. scale은 z의 분모(residual_scale)."""
    d = pd.DataFrame({"값": x})
    d["기준선"] = how_baseline(x, weeks, min(MIN_WEEKS, weeks))
    d["차이"] = d["값"] - d["기준선"]
    d["z"] = d["차이"] / residual_scale(d["차이"], scale)
    d["공휴일"] = holiday_names(d.index, country, subdiv)

    hit = d["z"].abs().ge(k)
    d["분류"] = "정상"
    d.loc[hit & (d["공휴일"] == ""), "분류"] = "이상"
    d.loc[hit & (d["공휴일"] != ""), "분류"] = "공휴일(정상)"
    d.loc[d["z"].isna(), "분류"] = "판정 불가"
    d["방향"] = np.where(d["z"] > 0, "높음", np.where(d["z"] < 0, "낮음", ""))

    def reason(r):
        if r["분류"] == "공휴일(정상)":
            return f"공휴일({r['공휴일']})이라 평소 같은 요일보다 {'많이' if r['z'] > 0 else '적게'} 씀"
        if r["분류"] == "이상":
            return (f"앞뒤 {weeks}주 같은 요일·같은 시각보다 {abs(r['z']):.1f}표준편차 "
                    f"{'높음' if r['z'] > 0 else '낮음'} · 공휴일 아님")
        if r["분류"] == "판정 불가":
            return "값이 없거나 비교할 같은 요일·같은 시각이 3주 미만"
        return ""

    d["이유"] = [reason(r) for _, r in d.iterrows()]
    d.index.name = "시각"
    return d


def note_week_holiday(d: pd.DataFrame) -> pd.DataFrame:
    """방법 W: 「이상 · 높음」 시간의 이유에, 그 시각을 가운데 둔 168시간 안 공휴일을 덧붙인다.

    범위는 weekly_ratio의 rolling(168, center=True)와 같다 — 그 시각 앞 84시간부터 뒤 83시간까지.
    분류 · 방향 · 값은 건드리지 않고 이유 칸만 바꾼다.
    """
    d = d.copy()
    names = d["공휴일"].to_numpy()
    half = WEEK_HOURS // 2
    target = np.flatnonzero(((d["분류"] == "이상") & (d["방향"] == "높음")).to_numpy())
    col = d.columns.get_loc("이유")
    for i in target:
        found = list(dict.fromkeys(n for n in names[max(0, i - half):i + half] if n))
        if found:
            d.iat[i, col] = d.iat[i, col] + f" · 그 주에 공휴일({' · '.join(found)})이 있어 주 평균이 낮아졌을 수 있음"
    return d


def note_week_sun(d: pd.DataFrame, day: pd.DataFrame) -> pd.DataFrame:
    """방법 W: 「이상 · 높음」 시간의 이유에, 그날 일조가 앞뒤 4주 같은 요일보다 적었으면 그 차이를 덧붙인다.

    day는 check_weather.read_asos가 돌려주는 날짜별 일조 · 기온 표다. 일조차는 check_weather.compare와 같고,
    일조차 < 0 일 때만 붙인다(25일차 check_week_sun_note.py). 기울기를 쓰지 않으므로 W에도 쓸 수 있다.
    분류 · 방향 · 값은 건드리지 않고 이유 칸만 바꾼다.
    """
    from check_weather import compare  # --asos를 줄 때만 필요하다

    d = d.copy()
    target = (d["분류"] == "이상") & (d["방향"] == "높음")
    col = d.columns.get_loc("이유")
    for dd in sorted(set(d.index[target].normalize())):
        if dd not in day.index:
            continue
        ds, _, _ = compare(day, dd)
        if np.isnan(ds) or ds >= 0:
            continue
        for i in np.flatnonzero((target & (d.index.normalize() == dd)).to_numpy()):
            d.iat[i, col] = d.iat[i, col] + (f" · 그날 일조가 앞뒤 4주 같은 요일보다 {-ds:.1f}시간 적음"
                                             f"(흐린 날 낮 수요가 높게 보였을 수 있음)")
    return d


def add_weather(d: pd.DataFrame, asos_path: Path = None, day: pd.DataFrame = None) -> pd.DataFrame:
    """평일 「이상 · 높음」 시간에 그날의 일조 몫 · 기온 몫과 큰 쪽을 이유로 덧붙인다.

    day를 주면(check_weather.read_asos가 돌려주는 날짜별 표) 파일을 읽지 않고 그것을 쓴다.
    analyst/의 어제 보고서가 그날까지의 날씨만 넘길 때 쓴다.
    """
    from check_weather import compare, read_asos  # --asos를 줄 때만 필요하다

    if day is None:
        day, _ = read_asos(asos_path)
    d = d.copy()
    for c in ["일조차", "기온차", "일조 몫", "기온 몫"]:
        d[c] = np.nan
    d["날씨"] = ""
    target = (d["분류"] == "이상") & (d["방향"] == "높음") & (d.index.dayofweek <= 4)
    for dd in sorted(set(d.index[target].normalize())):
        rows = target & (d.index.normalize() == dd)
        if dd not in day.index:
            d.loc[rows, "날씨"] = "날씨 자료 없음"
            continue
        ds, dt, n = compare(day, dd)
        if np.isnan(ds):
            d.loc[rows, "날씨"] = f"비교할 같은 요일 날씨가 {n}일뿐"
            continue
        sun, tmp = SUN_SLOPE * ds, TEMP_SLOPE[SEASON[dd.month]] * dt
        big = "일조" if abs(sun) >= abs(tmp) else "기온"
        d.loc[rows, ["일조차", "기온차", "일조 몫", "기온 몫"]] = [ds, dt, sun, tmp]
        d.loc[rows, "날씨"] = f"{big} 몫이 큼"
        d.loc[rows, "이유"] = d.loc[rows, "이유"] + (
            f" · 날씨: {big} 몫이 큼(일조차 {ds:+.1f}시간 → {sun:+.2f}, "
            f"기온차 {dt:+.1f}°C → {tmp:+.2f})")
    return d


def segments(d: pd.DataFrame) -> pd.DataFrame:
    """걸린 시간 중 같은 분류·같은 방향으로 1시간 간격으로 이어진 것을 한 구간으로 묶는다."""
    f = d[d["분류"].isin(["이상", "공휴일(정상)"])].copy()
    if f.empty:
        return pd.DataFrame(columns=["시작", "끝", "시간 수", "분류", "방향", "최대 |z|", "이유"])
    t = f.index.to_series()
    new = (t.diff() != pd.Timedelta(hours=1)) | (f["분류"] != f["분류"].shift()) | (f["방향"] != f["방향"].shift())
    f["구간"] = new.cumsum().values
    rows = []
    for _, g in f.groupby("구간"):
        top = g.loc[g["z"].abs().idxmax()]
        rows.append({"시작": g.index[0], "끝": g.index[-1], "시간 수": len(g), "분류": top["분류"],
                     "방향": top["방향"], "최대 |z|": round(abs(top["z"]), 2), "이유": top["이유"]})
    return pd.DataFrame(rows)


# ---------- 실행 ----------

def main() -> None:
    p = argparse.ArgumentParser(description="시간별 사용량에서 이상한 시간과 그 이유를 표로 낸다")
    p.add_argument("csv", type=Path)
    p.add_argument("--country", default="KR", help="공휴일 나라 코드(KR, US, GB …). 빈 문자열이면 공휴일 판별 안 함")
    p.add_argument("--subdiv", default=None, help="나라 안 지역 코드(예: GB의 ENG)")
    p.add_argument("--time", default=None, help="시각(또는 날짜) 열 이름")
    p.add_argument("--value", default=None, help="값 열 이름(세로형)")
    p.add_argument("--k", type=float, default=K, help="임계값. 2편 검증값 2.5에서 바꾸면 위 한계 수치가 맞지 않는다")
    p.add_argument("--asos", type=Path, default=None,
                   help="기상청 ASOS 일자료 CSV. A: 평일 「이상 · 높음」에 일조 몫 · 기온 몫 이유를 붙인다 · "
                        "W: 「이상 · 높음」에 그날 일조가 앞뒤 4주 같은 요일보다 적었으면 그 차이를 붙인다")
    p.add_argument("--method", choices=["A", "W"], default="A",
                   help="A: 사용량 그대로(기본) · W: 그 주 평균에 대한 비율로 나눈 뒤 A")
    p.add_argument("--scale", choices=SCALES, default="global",
                   help="z의 분모. global: 전체 기간 차이의 표준편차(기본 · 검증된 값) · hour: 시각마다 따로(비교용, check_scale.py)")
    p.add_argument("--week-gap", type=int, default=WEEK_GAP,
                   help="방법 W에서 한 주 168시간 중 몇 시간까지 비어도 주 평균을 낼지(17일차 고른 값 120)")
    a = p.parse_args()

    x = to_series(read_any(a.csv), a.time, a.value)
    if a.method == "W":
        x = weekly_ratio(x, a.week_gap)
    d = classify(x, a.country, a.subdiv, a.k, scale=a.scale)
    if a.method == "W":
        d = note_week_holiday(d)
        if a.asos:  # W에는 A의 z로 낸 기울기(일조 몫 · 기온 몫)를 쓰지 않고 그날 일조차만 적는다
            from check_weather import read_asos
            d = note_week_sun(d, read_asos(a.asos)[0])
    elif a.asos:
        d = add_weather(d, a.asos)
    seg = segments(d)

    stem = a.csv.with_suffix("")
    nd = 1 if a.method == "A" else 4
    hours = d[d["분류"].isin(["이상", "공휴일(정상)"])].round({"값": nd, "기준선": nd, "차이": nd, "z": 2})
    cols = ["값", "기준선", "차이", "z", "방향", "분류", "이유"]
    if a.asos and a.method == "A":
        hours = hours.round({"일조차": 2, "기온차": 1, "일조 몫": 2, "기온 몫": 2})
        cols += ["일조차", "기온차", "일조 몫", "기온 몫", "날씨"]
    hours[cols].to_csv(f"{stem}_시간별.csv", encoding="utf-8-sig")
    seg.to_csv(f"{stem}_구간별.csv", index=False, encoding="utf-8-sig")

    print(f"기간 {d.index.min():%Y-%m-%d %H시} ~ {d.index.max():%Y-%m-%d %H시} · {len(d):,}시간")
    print(d["분류"].value_counts().reindex(["이상", "공휴일(정상)", "판정 불가", "정상"]).fillna(0).astype(int).to_string())
    print(f"\n구간 {len(seg)}개 (이상 {int((seg['분류'] == '이상').sum())} · 공휴일 {int((seg['분류'] == '공휴일(정상)').sum())})")
    if len(seg):
        print(seg.sort_values("최대 |z|", ascending=False).head(10).to_string(index=False))
    if a.asos and a.method == "A":
        w = d[d["날씨"] != ""]
        per_day = w.groupby(w.index.normalize())["날씨"].first()
        print(f"\n날씨 이유(평일 이상 · 높음 {len(per_day)}일): " +
              " · ".join(f"{k} {v}일" for k, v in per_day.value_counts().items()))
        print("기울기는 2025년 전국 데이터에서 낸 고정값입니다. 다른 데이터에는 split_weather.py로 다시 냅니다.")
    print(f"\n저장: {stem}_시간별.csv · {stem}_구간별.csv")
    print(LIMIT_NOTE if a.method == "A" else W_NOTE)


if __name__ == "__main__":
    main()
