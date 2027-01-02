"""첫 화면의 「한눈에」: 지금 값이 내일(또는 석 달 뒤) 오를지 내릴지를 한 장에 모은다.

예측은 여기서 만들지 않는다. 이미 나온 것(전력, 도매가격, 기온, 먼지, part6_ahead/lines.py)을 모으고, 저마다 오를지 내릴지를 얼마나 맞혀 왔는지를 세어 함께 싣는다.
휘발유와 경유만 예외로, 지난 이레의 흐름을 하루 더 이은 값을 여기서 낸다(oil()).

- 방향을 말하지 않는 때: 내일이 오늘과 다른 만큼이 평소 빗나가는 만큼의 넷에 하나보다 작으면 「비슷」(말 0)이다. 맞힌 비율도 방향을 말한 날만으로 센다
- 믿음: 「또렷」은 늘 오른다거나 늘 내린다고만 할 때보다 10%p 넘게 더 맞혀 온 것, 「조금」은 그보다 덜 나은 것, 「모름」은 낫지 않은 것.
  화면은 「또렷」에만 오름과 내림의 색을 칠한다. 환율처럼 지금 값을 거의 그대로 내놓는 모델의 예상이 방향을 아는 것처럼 보이지 않게 하려는 것이다
- 하루 앞의 예상이 없는 것(주가, 환율, 금, 금리, 집값)은 「내일」에 넣지 않고 석 달 뒤의 것으로 따로 둔다
"""

import json
from pathlib import Path

import pandas as pd

from . import stage, store
from .ask import past, spots

SURE = 10  # %p
HUSH = 4  # 반으로 두면 말하지 않는 날만 늘고 맞힌 비율은 거의 같았다(2026-09~12)
BAND = 2.06  # 열에 아홉이 드는 폭의 반 ÷ 평균 빗나감(정규분포)
WEEK = 7  # 그림에 실을 지난 날 수
LATER = [("경제/주가지수", "코스피"), ("경제/주가지수", "코스닥"), ("경제/미국 증시", "나스닥 100"), ("경제/미국 증시", "S&P 500"), ("경제/환율", "1달러"), ("경제/금", "금 한 돈"), ("경제/금리", "은행 대출 금리"), ("집값/매매", "서울 아파트값")]
PART4 = Path(__file__).parent.parent / "part4_forecast"


def tally(new, old, real):
    """낸 값(new)이 그 전날(old)보다 오르고 내린다고 한 것이 실제(real)와 맞은 비율. 모두 같은 때끼리 놓인 시리즈. 쓸 만큼 없으면 None."""
    t = pd.DataFrame({"말": new - old, "답": real - old}).dropna()
    if len(t) < 30:
        return None
    miss = float((t["말"] - t["답"]).abs().mean())
    t = t[t["답"] != 0]
    told = t[t["말"].abs() >= miss / HUSH]
    if len(told) < 20:
        return None
    return {"맞힘": round(100 * float((told["말"] * told["답"] > 0).mean())), "오른 몫": round(100 * float((told["답"] > 0).mean())), "말한 몫": round(100 * len(told) / len(t)), "날": len(t), "빗나감": miss}


def trust(hit, up):
    """맞힌 비율과 실제로 오른 비율 → 「또렷」 「조금」 「모름」."""
    gain = hit - max(up, 100 - up)
    return "또렷" if gain >= SURE else "조금" if gain > 0 else "모름"


def before(s):
    """날마다의 값 → 그 전날의 값."""
    return s.shift(1, freq="D")


def learned(root, field):
    """날마다 미리 낸 값(learn/<분야>/<날>.csv)에서 지금 쓰는 방법의 것만. 그 방법이 아직 없던 날은 첫째 방법의 것. 날 → 표의 첫 칸과 값."""
    folder = Path(root) / "learn" / field
    way = json.loads((folder / "state.json").read_text(encoding="utf-8"))["지금"]
    out = {}
    for f in sorted(folder.glob("20*.csv")):
        t = pd.read_csv(f, index_col=0)
        out[pd.Timestamp(f.stem)] = t[way if way in t else t.columns[0]]
    return out


def whole(s, how):
    """시간마다의 값 → 24시간이 다 찬 날마다의 값."""
    g = s.dropna().groupby(s.dropna().index.normalize())
    return getattr(g, how)()[g.size() == 24]


def num(v, dd):
    return None if v is None or pd.isna(v) else round(float(v), dd)


def one(now, was, today, then, width, miss, dd):
    """한 곳의 그림: 지난 이레, 오늘, 내일, 빗나갈 폭(위아래), 오를지 내릴지(1, -1, 0)."""
    gap = then - today
    old = [num(was.get(now - pd.Timedelta(days=k)), dd) for k in range(WEEK, 0, -1)]
    return {"지난": old, "오늘": num(today, dd), "내일": num(then, dd), "폭": num(width, dd), "말": 0 if abs(gap) < miss / HUSH else 1 if gap > 0 else -1}


def row(name, path, unit, dd, score, body, note, kind="모델"):
    return {"이름": name, "길": path, "단위": unit, "자리": dd, "근거": kind, "믿음": trust(score["맞힘"], score["오른 몫"]), "기록": {k: score[k] for k in ("맞힘", "오른 몫", "말한 몫", "날")}, "셈": note} | body


def heat(root, d, now):
    """여덟 도시의 낮 최고기온. 방향은 97개 지점의 하루 평균기온으로 센다."""
    sky = {r[0]: r[3] for r in (d.get("날씨") or {}).get("하늘") or []}
    a, b = (sky.get(f"{t:%Y-%m-%d}") for t in (now, now + pd.Timedelta(days=1)))
    if not a or not b:
        return None
    new = store.load_spots(root)
    seen = pd.concat([past.load(root), new])
    seen = seen[~seen.index.duplicated(keep="last")]
    names = stations()
    guess = pd.concat({k: v.rename(index=names) for k, v in learned(root, "기온").items()})
    real = seen["기온"]
    was = real.copy()
    was.index = pd.MultiIndex.from_arrays([real.index.get_level_values(0) + pd.Timedelta(days=1), real.index.get_level_values(1)])
    score = tally(guess, was.reindex(guess.index), real.reindex(guess.index))
    if not score:
        return None
    score["날"] = guess.index.get_level_values(0).nunique()
    table = pd.read_csv(PART4 / "mix_score.csv", index_col="며칠 뒤").loc[1]
    top = new["최고"].unstack()
    place = {c: one(now, top[names[c]] if names[c] in top else {}, a[c][1], b[c][1], table["최고 폭"], table["최고 평균 차이"], 1) | {"비": b[c][2]} for c in spots.CITIES if c in a and c in b and None not in (a[c][1], b[c][1])}
    return place and row("낮 기온", "날씨/예보", "°C", 1, score, {"곳": place}, "전국 97개 지점의 하루 평균기온으로 셌습니다.")


def stations():
    """지점 이름 → 번호."""
    t = pd.read_csv(Path(__file__).parent / "sources" / "asos_stations.csv", dtype=str)
    return dict(zip(t["stnNm"], t["stnId"]))


def dust(root, d, now):
    """시도마다의 초미세먼지. 방향을 맞힌 비율은 part4_forecast/dust.py --ways가 2025년으로 한 번 센 것이다."""
    days = (d.get("먼지 예상") or {}).get("날") or {}
    a, b = (days.get(f"{t:%Y-%m-%d}") for t in (now, now + pd.Timedelta(days=1)))
    if not a or not b:
        return None
    score = json.loads((PART4 / "dust_way.json").read_text(encoding="utf-8"))
    v = json.loads((Path(root) / "ask/dust_days.json").read_text(encoding="utf-8"))["전국"]
    at = pd.date_range(v["시작"], periods=len(next(iter(v["곳"].values()))[0]))
    place = {c: one(now, dict(zip(at, v["곳"][c][0])) if c in v["곳"] else {}, a[c][0], b[c][0], (b[c][2] - b[c][1]) / 2, score["빗나감"], 0) for c in b if c in a}
    return row("초미세먼지", "날씨/미세먼지", "µg/m³", 0, score, {"곳": place}, "2025년 한 해를 시도마다 셌습니다.")


def power(root, d, now):
    """하루의 최대 전력. 오늘은 지금까지의 값과 남은 시간의 예측 가운데 가장 높은 것."""
    then = next((r for r in d.get("앞으로") or [] if r[0] == f"{now + pd.Timedelta(days=1):%Y-%m-%d}"), None)
    if not then:
        return None
    used = stage.used(root)
    so_far = used[used.index.normalize() == now].dropna()
    f = d.get("예측") or {}
    left = [r[1] for r in d.get("고친 예측") or []] or ([r[1] for r in f.get("시간") or [] if r[1] is not None] if f.get("날짜") == f"{now:%Y-%m-%d}" else [])
    if not left and len(so_far) < 24:
        return None
    day = whole(used, "max")
    guess = pd.Series({k: v.max() for k, v in learned(root, "수요").items()}, dtype=float)
    score = tally(guess, before(day).reindex(guess.index), day.reindex(guess.index))
    wide = (then[4] - then[3]) / 2  # 채점은 그날 0시에 낸 것이라 하루 앞보다 덜 빗나간다. 내일을 말할 때는 내일의 폭으로 거른다(171MW 차이에 「오름」이라 하던 것)
    return score and row("전력 사용", "전기/사용량", "MW", 0, score, one(now, day, max([*so_far, *left]), then[1], wide, max(score["빗나감"], wide / BAND), 0), "하루의 최대를 그날 0시에 낸 예상으로 셌습니다.")


def price(root, d, now):
    """하루 평균 전기 도매가격. 오늘 값은 어제 이미 정해져 나온다."""
    p = d.get("가격") or {}
    a, b = p.get("실제") or {}, p.get("예측") or {}
    tomorrow = f"{now + pd.Timedelta(days=1):%Y-%m-%d}"
    then = sum(b["값"]) / 24 if b.get("날짜") == tomorrow else next((r[1] for r in p.get("며칠") or [] if r[0] == tomorrow), None)  # 내일의 예측은 아침 9시에 나온다. 그 전에는 어제 낸 며칠 뒤까지의 것
    if a.get("날짜") != f"{now:%Y-%m-%d}" or then is None:
        return None
    day = whole(store.load_smp(root)["SMP"], "mean")
    guess = pd.Series({k: v.mean() for k, v in learned(root, "가격").items()}, dtype=float)
    score = tally(guess, before(day).reindex(guess.index), day.reindex(guess.index))
    if not score:
        return None
    wide = (guess - day).abs().quantile(.8)
    return row("전기 도매가격", "전기/도매가격", "원", 1, score, one(now, day, sum(a["값"]) / 24, then, wide, score["빗나감"], 1), "하루 평균을 하루 앞서 낸 예상으로 셌습니다.")


def tomorrow_oil(s):
    """날마다의 전국 평균값 → 그 전날까지만 보고 냈을 값(마지막 줄은 아직 오지 않은 내일). 주유소 값은 며칠에 걸쳐 같은 쪽으로 움직여서, 어제 움직인 만큼과 지난 이레에 움직인 만큼의 가운데를 잇는다."""
    move = s.diff()
    step = (move + move.rolling(7).mean()) / 2
    return (s + step).shift(1, freq="D")


def oil(root, now):
    path = Path(root) / "ask/oil.json"
    v = json.loads(path.read_text(encoding="utf-8"))["나라"]
    out = []
    for i, name in enumerate(("휘발유", "경유")):
        s = pd.Series({pd.Timestamp(k): r[i] for k, r in v.items()}, dtype=float).sort_index().asfreq("D")
        guess = tomorrow_oil(s)
        score = tally(guess, before(s).reindex(guess.index), s.reindex(guess.index))
        wide = (guess - s).abs().quantile(.8)
        if s.index[-1] == now - pd.Timedelta(days=1):  # 오늘 값은 아침 9시에 들어온다. 그 전에는 오늘도 같은 방법으로 낸다
            s = pd.concat([s, guess.iloc[-1:]])
            guess = tomorrow_oil(s)
        then = guess.iloc[-1]
        if score and s.index[-1] == now and not pd.isna(then):
            out.append(row(f"{name}값", "경제/기름값", "원", 1, score, one(now, s, s[now], then, wide, score["빗나감"], 1), "지난 이레의 흐름을 하루 더 이은 값으로 셌습니다.", "흐름"))
    return out


def later(d, root):
    """석 달 뒤. 앞날(ahead.py)의 줄을 그대로 쓰고, 오를지 내릴지를 말해도 되는지만 여기서 정한다."""
    out = []
    path = Path(root) / "ask/lines_ahead.json"
    score = {r["이름"]: r["잰"] for r in json.loads(path.read_text(encoding="utf-8"))["지표"]} if path.exists() else {}
    for path, name in LATER:
        x = next((x for x in ((d.get("앞날") or {}).get(path) or {"줄": []})["줄"] if x["이름"] == name and x.get("그림")), None)
        if not x:
            continue
        g, z = x["그림"], score.get(name, {})
        until = g["앞"][:g.get("짚음", len(g["앞"]) - 1) + 1]
        gap = until[-1][0] - g["지난"][-1]
        hit = z.get("방향")
        sure = "조금" if not hit else "모름" if x.get("못함") else trust(*hit)
        out.append({"이름": name, "길": path, "단위": g["단위"], "자리": g["자리"], "근거": x["근거"], "믿음": sure, "말": 1 if gap > 0 else -1, "지금": x["지금"], "앞": x["앞"], "끝": x["끝"], "폭": x.get("폭"), **({"지금때": x["지금때"]} if x.get("지금때") else {}),
                    "그림": {"지난": g["지난"][-(5 if g.get("걸음") else 13):], "앞": until}, **({"기록": {"맞힘": hit[0], "오른 몫": hit[1], "달": z["번"]}} if hit else {})})
    return sorted(out, key=lambda r: ["또렷", "조금", "모름"].index(r["믿음"]))  # 말할 수 있는 것부터


def build(root, now, d):
    day = pd.Timestamp(now.date())
    near = []
    for name, make in (("기온", lambda: heat(root, d, day)), ("먼지", lambda: dust(root, d, day)), ("기름값", lambda: oil(root, day)), ("전력", lambda: power(root, d, day)), ("가격", lambda: price(root, d, day))):
        try:
            got = make()
            near += got if isinstance(got, list) else [got] if got else []
        except Exception as err:  # noqa: BLE001 — 하나를 못 만들어도 나머지는 보인다
            print(f"::warning::한눈에 볼 것 가운데 빠진 것: {name} ({type(err).__name__}: {err})")
    return {"오늘": f"{day:%Y-%m-%d}", "내일": near, "뒤": later(d, root)}
