"""data 브랜치에 쌓인 원본(raw)을 분석기가 쓰는 표로 바꾼다.

- 수요: raw/kpx_today/<날짜>.json 의 5분 값(currPwrTot, MW)을 시간마다 평균한다.
  h시 값 = h:00 ~ h:55 의 12개 평균. 9개 미만이면 그 시간은 비워 둔다(23시는 자정 전 마지막 실행에 9개가 최대인 날이 있음).
  2025년 연간 파일(analyst/history/kpx_2025.csv)의 「1시」(= 0시)와 같은 날 같은 시각을 견주면
  모양과 크기가 거의 같았다(2026-12-16 확인, 정의가 같은지는 2026년 연간 파일이 나오면 다시 본다).
- 날씨: raw/kma_asos/<날짜>.jsonl 의 지점별 시간 값(items, 예전 파일은 pages)을 하루로 모은다.
  지점마다 일조(ss)는 합, 기온(ta)은 평균을 낸 뒤 지점끼리 단순 평균한다(1편 · check_weather와 같은 방식).
- SMP · 수요예측: raw/kpx_smp/<날짜>.jsonl 의 육지 줄. hour 「01」은 연간 파일의 「1시」처럼 0시 칸에 둔다.
  slfd(= 육지 mlfd + 제주 jlfd)를 전국 예측수요로 본다[추론 — 응답에서 slfd가 두 값의 합인 것만 확인].
- 발전원별 발전량: raw/kpx_gen/<날짜>.jsonl 의 5분 값(fuelPwr1~9)을 시간마다 평균한다. 시각 칸 이름은 응답을
  보기 전이라 _when()이 흔한 이름과 숫자 꼴(YYYYMMDDHHMM[SS])로 찾는다.
"""

import json
from pathlib import Path

import pandas as pd

from .sources.base import find_key

MIN_SAMPLES = 9


def _items(page):
    item = find_key(page, "item")
    if item is None:
        return []
    return item if isinstance(item, list) else [item]


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def load_demand(root):
    """시각(KST, 시간 단위) → 수요 MW. 자료가 없으면 빈 시리즈."""
    rows = []
    # 현재값(kpx_now)도 같은 5분 값이다. 오늘수급(kpx_today)은 몇 분 늦게 올라와 23시 칸이 자정 전 마지막 실행에서
    # 9개만 차곤 했다(2026-12-20). 자정 직후 실행의 현재값(23:50 · 23:55)이 그 칸을 채운다.
    recs = []
    for path in sorted((Path(root) / "raw" / "kpx_now").glob("*.jsonl")):
        recs += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for path in sorted((Path(root) / "raw" / "kpx_today").glob("*.json")):
        recs.append(json.loads(path.read_text(encoding="utf-8")))
    for rec in recs:
        for page in rec.get("pages", []):
            for it in _items(page):
                t = pd.to_datetime(str(it.get("baseDatetime", "")), format="%Y%m%d%H%M%S", errors="coerce")
                v = _num(it.get("currPwrTot"))
                # 시각을 읽을 수 없거나 값이 0 이하 · 비어 있는 줄은 버린다(한 줄 때문에 전체 읽기가 멈추거나
                # 0이 시간 평균을 끌어내려 「이상 · 낮음」으로 보이지 않게). 같은 시각이 여러 번 오면 나중 줄을 쓴다
                if pd.isna(t) or not v > 0:
                    continue
                rows.append((t, v))
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series(dict(rows)).sort_index()
    g = s.groupby(s.index.floor("h"))
    hourly = g.mean()
    hourly[g.count() < MIN_SAMPLES] = float("nan")
    # 수요 API는 하루 100번 한도 · 연결 실패로 저녁이 비는 날이 있고 지난 날은 다시 주지 않는다. 다음 날 받는 발전량의
    # 합계(fuelPwrTot)가 같은 값이라 빈 시간을 메운다. 2026-12-16~23의 겹치는 158시간은 평균 차이 0.01%, 2023~2025년
    # 연간 파일과는 스무여 날을 골라 견줘 하루 평균 0.5% 안이었다. 수요를 하나도 못 받은 날은 메우지 않는다.
    total = load_gen_total(root)
    total = total[total.index.normalize().isin(hourly.dropna().index.normalize())]
    return hourly.dropna().combine_first(total).combine_first(hourly).sort_index()


def load_margin(root):
    """전력 여유: 마지막 5분 값 [시각, 공급능력, 수요]와, 날마다 예비율이 가장 낮았던 때 [시각, 예비율(%), 예비력, 공급능력, 수요](MW). 없으면 빈 dict.

    예비율 = (공급능력 - 수요) ÷ 수요. 응답의 suppReserveRate와 같다(2026-12-30 확인). 가장 낮은 때는 아침 · 저녁에 오므로 그 시간이 빈 날은 뺀다."""
    got = {}
    folder = Path(root) / "raw"
    recs = [json.loads(line) for p in sorted((folder / "kpx_now").glob("*.jsonl")) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    for rec in recs + [json.loads(p.read_text(encoding="utf-8")) for p in sorted((folder / "kpx_today").glob("*.json"))]:
        for page in rec.get("pages", []):
            for it in _items(page):
                t = pd.to_datetime(str(it.get("baseDatetime", "")), format="%Y%m%d%H%M%S", errors="coerce")
                able, used = _num(it.get("suppAbility")), _num(it.get("currPwrTot"))
                if not pd.isna(t) and used > 0 and able > used:
                    got[t] = (able, used)
    if not got:
        return {}
    d = pd.DataFrame(got, index=["공급", "수요"]).T.sort_index()
    d["율"] = (d["공급"] - d["수요"]) / d["수요"] * 100
    days, last = {}, d.index[-1]
    for day, g in d.groupby(d.index.normalize()):
        n = g.groupby(g.index.hour).size()
        if all(n.get(h, 0) >= 3 for h in (8, 9, 17, 18) if day.normalize() < last.normalize() or h < last.hour) and (day < last.normalize() or last.hour >= 10):
            t = g["율"].idxmin()
            days[f"{day:%Y-%m-%d}"] = [f"{t:%Y-%m-%dT%H:%M}", round(float(g.at[t, "율"]), 1), round(float(g.at[t, "공급"] - g.at[t, "수요"])), round(float(g.at[t, "공급"])), round(float(g.at[t, "수요"]))]
    return {"지금": [f"{last:%Y-%m-%dT%H:%M}", round(float(d["공급"].iloc[-1])), round(float(d["수요"].iloc[-1]))], "날": days} if days else {}


WEATHER = ["일조", "기온", "최저", "최고", "강수", "비온곳", "눈쌓인곳", "곳"]


SPOT = ["일조", "기온", "최저", "최고", "강수", "눈"]


def load_spots(root):
    """(날짜, 지점 번호) → 그 지점의 하루 일조(시간) · 평균 · 최저 · 최고기온(°C) · 강수(mm) · 쌓인 눈(cm, 눈이 없으면 빈 값). 23시까지 다 있는 날만."""
    rows = []
    for path in sorted((Path(root) / "raw" / "kma_asos").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            for st in rec["stations"]:
                # 2026-12-16까지는 응답 쪽(pages)을 통째로, 그 뒤로는 줄인 줄(items)을 저장했다
                items = st["items"] if "items" in st else [i for pg in st["pages"] for i in _items(pg)]
                for it in items:
                    rows.append({"stn": str(it.get("stnId", st["stnId"])),
                                     "tm": it["tm"],
                                     "ss": _num(it.get("ss")), "ta": _num(it.get("ta")),
                                     "rn": _num(it.get("rn")), "dsnw": _num(it.get("dsnw"))})
    if not rows:
        return pd.DataFrame(columns=SPOT, dtype=float, index=pd.MultiIndex.from_arrays([pd.DatetimeIndex([]), []], names=["일시", "stn"]))
    a = pd.DataFrame(rows).drop_duplicates(["stn", "tm"], keep="last")
    a["tm"] = pd.to_datetime(a["tm"])
    a["일시"] = a["tm"].dt.normalize()
    per = a.groupby(["일시", "stn"]).agg(일조=("ss", lambda v: v.sum(min_count=1)), 기온=("ta", "mean"), 끝=("tm", "max"),
                                         최저=("ta", "min"), 최고=("ta", "max"), 강수=("rn", "sum"), 눈=("dsnw", "max"))  # 비가 없는 시간은 빈 칸으로 온다
    return per.loc[per["끝"].dt.hour == 23, SPOT]  # 새벽에 받아 09시까지만 있는 날로 하루 평균을 내면 틀린다


def load_weather(root, per=None):
    """날짜 → 전국 평균 일조(시간) · 기온(°C). check_weather.read_asos와 같은 모양에, 지점마다의 하루 최저 · 최고기온을 평균한 것과
    강수(mm, 지점 평균) · 비나 눈이 기록된 지점 수(비온곳) · 눈이 쌓여 있던 지점 수(눈쌓인곳) · 지점 수(곳)를 더한다.
    per는 이미 읽어 둔 load_spots()의 결과."""
    per = load_spots(root) if per is None else per
    if per.empty:
        return pd.DataFrame(columns=WEATHER)
    per = per.assign(비온곳=per["강수"] > 0, 눈쌓인곳=per["눈"] > 0, 곳=1)
    day = per.groupby("일시")
    return day[["일조", "기온", "최저", "최고", "강수"]].mean().join(day[["비온곳", "눈쌓인곳", "곳"]].sum())[WEATHER]


def load_smp(root):
    """시각 → SMP(육지, 원/kWh) · 예측수요(MW). 자료가 없으면 빈 표."""
    rows = {}
    for path in sorted((Path(root) / "raw" / "kpx_smp").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            for page in rec.get("pages", []):
                for it in _items(page):
                    if it.get("areaName") != "육지":
                        continue
                    t = pd.Timestamp(str(it["date"])) + pd.Timedelta(hours=int(it["hour"]) - 1)
                    rows[t] = (_num(it.get("smp")), _num(it.get("slfd")))  # 같은 시각은 나중 줄
    if not rows:
        return pd.DataFrame(columns=["SMP", "예측수요"], dtype=float)
    return pd.DataFrame.from_dict(rows, orient="index", columns=["SMP", "예측수요"]).sort_index()


TIME_KEYS = ("baseDatetime", "tradeDatetime", "baseDtm", "datetime", "dateTime", "baseTime", "time")


def _when(it, day):
    """응답 줄의 시각. 이름 있는 칸 → 12·14자리 숫자 칸 → 그날 + HHMM(4자리) 순으로 찾는다."""
    vals = [str(it[k]) for k in TIME_KEYS if it.get(k) not in (None, "")]
    vals += [str(v) for k, v in it.items() if k not in TIME_KEYS and not str(k).startswith("fuelPwr")]
    for v in vals:
        d = "".join(c for c in v if c.isdigit())
        if len(d) in (12, 14) and d.startswith("20"):
            return pd.to_datetime(d[:12], format="%Y%m%d%H%M")
    for v in vals:
        d = "".join(c for c in v if c.isdigit())
        if len(d) == 4 and int(d[:2]) <= 24 and int(d[2:]) < 60:
            return pd.Timestamp(day) + pd.Timedelta(hours=int(d[:2]), minutes=int(d[2:]))
    return None


def load_gen_total(root):
    """시각(시간 단위) → 발전량 합계(fuelPwrTot, MW). 5분 값이 모자란 시간은 뺀다. 발전원 9개를 더한 값은 쓰지 않는다:
    2025-12-19 16시~12-30 05시에는 신재생에 겹친 몫이 들어 합계보다 1,400MW쯤 컸고, 수요와 맞은 것은 합계였다."""
    x = _gen_rows(root, ["fuelPwrTot"])
    if x.empty:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    s = x["fuelPwrTot"][lambda v: v > 0]
    g = s.groupby(s.index.floor("h"))
    return g.mean()[g.count() >= MIN_SAMPLES]


def load_gen(root):
    """시각(시간 단위) → 발전원별 평균 출력(MW 가정). 자료가 없으면 빈 표."""
    from .sources.kpx_gen import FUELS
    g = _gen_rows(root, list(FUELS)).rename(columns=FUELS)
    return g if g.empty else g.groupby(g.index.floor("h")).mean()


def _gen_rows(root, cols):
    """raw/kpx_gen의 5분 줄에서 cols 칸만 읽은 표."""
    rows = {}
    for path in sorted((Path(root) / "raw" / "kpx_gen").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            day = pd.Timestamp(str(rec.get("date", path.stem.replace("-", ""))))
            for page in rec.get("pages", []):
                for it in _items(page):
                    t = _when(it, day)
                    if t is not None:
                        rows[t] = [_num(it.get(k)) for k in cols]
    if not rows:
        return pd.DataFrame(columns=cols, dtype=float)
    return pd.DataFrame.from_dict(rows, orient="index", columns=cols).sort_index()


def load_history(paths):
    """연간 수요 파일들을 이은 시리즈. 없으면 None."""
    from .analyses import anomaly
    return pd.concat([anomaly.load_year_csv(p) for p in sorted(paths)]).sort_index() if paths else None


def with_history(collected, history):
    """연간 파일(과거)과 쌓인 자료를 한 시간축으로 잇는다. 겹치면 쌓인 자료를 쓴다."""
    if history is None or history.empty:
        return collected
    if collected.empty:
        return history
    s = collected.combine_first(history)  # 쌓인 자료의 빈 시간도 연간 파일에 있으면 채운다
    full = pd.date_range(s.index.min().floor("D"), s.index.max().floor("D") + pd.Timedelta(hours=23), freq="h")
    return s.reindex(full)
