"""「내 아침」(site/morning.html)이 읽는 한 장의 재료를 dashboard/morning.json에 낸다.

    python -m analyst.morning --collected store --out store/dashboard

동네마다 파일을 나누지 않는다. 어느 파일을 받는지로 보는 사람의 동네가 드러나, 화면에 적은 약속(고른 동네를 보내지 않는다)이 깨지기 때문이다.
그래서 전국의 값을 한 파일에 담고(압축하면 30KB쯤), 화면이 기기 안에서 내 동네의 것만 고른다(site/morning.js).

날씨는 관측 지점마다의 값과, 시군구마다 어느 지점을 얼마나 섞을지(「섞기」)를 담는다. 섞는 법은 첫 화면 지도(site/view.js의 spread)와 같아야 두 화면의 값이 같다.
지금 값(측정소의 미세먼지, 특보)은 자주 바뀌어 화면이 now 브랜치에서 따로 받는다.
"""

import argparse
import csv
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from part4_forecast import spots_sky

from . import store
from .ask import apply, facts, oil, sun, visit
from .sources.base import now_kst
from .stage import OFF

ROOT = Path(__file__).resolve().parents[1]
HOURS = [f"{h}시" for h in range(0, 24, 3)]
PARTS = spots_sky.PARTS  # 새벽, 오전, 오후, 밤
CITY = {"서울": "서울 중구", "인천": "인천 미추홀구", "대전": "대전 서구", "대구": "대구 중구", "광주": "전남광주 서구", "울산": "울산 남구", "부산": "부산 연제구", "제주": "제주 제주시", "강릉": "강원 강릉시"}  # site/view.js의 CITY와 같다


def bare(name):
    return re.sub(r"[시군]$", "", name.split()[-1]).replace("울릉도", "울릉")


def mixes(points, land):
    """시군구마다 [[지점 번호, 몫(%)], …]. 그 시군의 지점이 있으면 그것만, 없으면 사람이 사는 가운데에서 가까운 셋을 거리의 제곱에 반비례하게 섞는다(view.js의 spread)."""
    (a, b, c), (d, e, f) = land["식"]
    at = [(a * x + b * y + c, d * x + e * y + f) for _, x, y in points]
    own = {CITY.get(n) or bare(n): i for i, (n, *_) in enumerate(points)}
    out = []
    for name, (x, y) in zip(land["시군구"], land["사람"]):
        i = own.get(name, own.get(bare(name)) if name != "경기 광주시" else None)
        if i is not None:
            out.append([[i, 100]])
            continue
        near = sorted((((p - x) ** 2 + (q - y) ** 2) ** .5 + 4, i) for i, (p, q) in enumerate(at))[:3]
        whole = sum(1 / r ** 2 for r, _ in near)
        out.append([[i, round(100 / r ** 2 / whole, 1)] for r, i in near])
    return out


def _list(s, d=0):
    return [None if pd.isna(v) else round(float(v), d) if d else int(round(v)) for v in s]


def guess(root, made, day, names):
    """made에 낸 예상 가운데 day의 것. 지점마다의 값을 names의 차례로. 없으면 None."""
    def read(folder):
        path = Path(root) / "forecast" / folder / f"{made}.csv"
        if not path.exists():
            return None
        d = pd.read_csv(path, dtype={"날짜": str})
        d = d[d["날짜"] == str(day)].set_index("지점").reindex(names)
        return None if d.isna().all(axis=None) else d
    sky = read("sky")
    if sky is None:
        return None
    out = {"최저": _list(sky["최저"], 1), "최고": _list(sky["최고"], 1), "비": [_list(sky[p]) for p in PARTS]}
    if all(h in sky for h in HOURS):
        out["기온"] = [_list(sky[h], 1) for h in HOURS]
        out["아침"] = _list(sky["아침"], 1)
    if "많게" in sky:
        out["양"] = [_list(sky["적게"], 1), _list(sky["많게"], 1)]
    for folder, cols in (("wind", {"최대 바람": "바람", "최저 체감": "최저 체감", "최고 체감": "최고 체감"}), ("snow", {"쌓임": "쌓임"}), ("clear", {"맑음": "맑음", "흐림": "흐림"}), ("fog", {"안개": "안개"})):
        d = read(folder)
        for c, k in cols.items():
            if d is not None and c in d and d[c].notna().any():
                out[k] = _list(d[c], 1 if folder == "wind" else 0)
    return out


def measured(root, day, names):
    """day에 잰 시각마다의 기온을 guess와 같은 모양으로. 하루가 다 모이지 않았으면 None."""
    path = Path(root) / "raw" / "kma_asos" / f"{day}.jsonl"
    if not path.exists():
        return None
    called = pd.read_csv(spots_sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    got = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        for s in json.loads(line)["stations"]:
            for r in s.get("items") or []:
                if r.get("ta") not in (None, ""):
                    got[(int(r["tm"][11:13]), called.get(str(s["stnId"])))] = float(r["ta"])
    t = pd.Series(got).unstack() if got else pd.DataFrame()
    if t.shape[0] < 24:
        return None
    t = t.reindex(columns=names)
    t.loc[:, t.count() < 24] = float("nan")
    if t.notna().any().mean() < .9:
        return None
    return {"기온": [_list(t.loc[h], 1) for h in range(0, 24, 3)], "아침": _list(t.loc[3:9].min(), 1), "최저": _list(t.min(), 1), "최고": _list(t.max(), 1), "잼": True}


def weather(root, today, points):
    """어제(잰 값, 아직이면 그날 낸 예상) · 오늘 · 내일의 날씨."""
    names = [p[0] for p in points]
    files = sorted(f.stem for f in (Path(root) / "forecast" / "sky").glob("20*.csv") if f.stem <= str(today))
    if not files or files[-1] < str(today - timedelta(days=1)):
        raise ValueError("새 예상이 없음")
    ago = today - timedelta(days=1)
    out = {str(ago): measured(root, ago, names) or guess(root, str(ago), ago, names)}
    new = f"{today + timedelta(days=1)}"  # 저녁에는 내일부터의 새 예상이 나와 있다
    new = new if (Path(root) / "forecast" / "sky" / f"{new}.csv").exists() else files[-1]
    for n in range(3):  # 자정에 새 예상이 늦어도 빈 날이 없게 하루 더 둔다
        out[str(today + timedelta(days=n))] = guess(root, new if n else files[-1], today + timedelta(days=n), names)
    return {k: v for k, v in out.items() if v}


def suns(points, today):
    """지점마다 해가 뜨고 지는 때(자정부터 몇 분). 날마다 [[뜸…], [짐…]]."""
    out = {}
    for n in range(3):
        d = today + timedelta(days=n)
        out[str(d)] = [list(v) for v in zip(*([round(t) for t in sun.times(d, y, x)] for _, x, y in points))]
    return out


def fuel(sheet, names, old):
    """시군구마다의 휘발유값과 가장 싼 주유소. 오피넷은 지난날의 시군구 값을 주지 않아, 앞 회차의 파일(old)에 있던 다른 날의 값을 「앞」으로 넘겨 둔다."""
    whole = lambda n: "세종 세종시" if n == "세종" else re.sub(r"(\S+시) \S+구$", r"\1", n)  # noqa: E731
    price = lambda n: ((sheet["시군구"].get(whole(n)) or {}).get("값") or [None])[0]  # noqa: E731
    day = max(v["날"] for v in sheet["시군구"].values())

    def cheap(n):
        s = sheet["휘발유"].get(whole(n))
        rows = [r for r in (s or {}).get("곳", []) if not oil.on_highway(r[1], r[2])]
        return [rows[0][0], rows[0][1], rows[0][3]] if rows and s["날"] == day else None
    out = {"날": day, "값": [None if (v := price(n)) is None else round(v) for n in names], "싼 곳": [cheap(n) for n in names]}
    before = old if old and old["날"] != day else (old or {}).get("앞")
    if before and before["날"] == str(date.fromisoformat(day) - timedelta(days=1)):
        out["앞"] = {"날": before["날"], "값": before["값"]}
    return out


def near(name):
    """「경기 수원시 영통구」 → 「경기 수원시」. 장날 · 축제 · 청약은 시까지만 적혀 있다."""
    return " ".join(name.split()[:2])


def around(names, seen, homes, days):
    """날마다 동네에서 있는 일: {날: {「시도 시군구」: {"장날": [이름], "축제": [[이름, 끝나는 날, 그날 시작하는지]], "청약": [[이름, 접수 끝, 그날 시작하는지]]}}}."""
    known, out = {near(n) for n in names}, {}

    def put(day, at, kind, value):
        if near(at) in known:
            out.setdefault(str(day), {}).setdefault(near(at), {}).setdefault(kind, []).append(value)
    for d in days:
        for r in sorted((seen or {}).get("시장") or [], key=lambda r: -r[4]):
            if r[3] and d.day != 31 and str(d.day % 10) in r[3]:  # 31일에도 서는지는 시장마다 달라 적지 않는다(visit.next_fair)
                put(d, r[1], "장날", r[0])
        for r in (seen or {}).get("축제") or []:
            if r[1] <= str(d) <= r[2]:
                put(d, r[3], "축제", [r[0], r[2], r[1] == str(d)])
        for h in homes or []:
            if h["접수"][0] and h["접수"][0] <= str(d) <= h["접수"][1]:
                put(d, h["곳"], "청약", [h["이름"], h["접수"][1], h["접수"][0] == str(d)])
    return out


def money(root):
    """나라 안 누구에게나 같은 것: 마지막 거래일의 코스피와 환율. [이름, 값, 바로 앞보다, 날]."""
    out = []
    index = json.loads((Path(root) / "dashboard" / "market.json").read_text(encoding="utf-8"))["지수"]["코스피"]
    out.append(["코스피", index["종가"], index["하루(%)"], index["날"]])
    won = json.loads((Path(root) / "ask" / "open.json").read_text(encoding="utf-8"))["환율"]["날"]
    a, b = sorted(won, reverse=True)[:2]
    out.append(["달러", won[a]["달러"], round(won[a]["달러"] - won[b]["달러"], 1), a])
    return out


def build(root, now, old=None):
    root, today = Path(root), now.date()

    def safe(name, f):
        try:
            return f()
        except Exception as err:  # noqa: BLE001 — 하나가 없거나 깨져도 나머지는 낸다
            print(f"::warning::「내 아침」의 재료를 만들지 못함: {name} ({type(err).__name__}: {err})")
            return None

    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))
    land = json.loads((ROOT / "site" / "map.json").read_text(encoding="utf-8"))
    names = land["시군구"]
    points = safe("지점", lambda: read("dashboard/stage.json")["날씨"]["지점"])
    days = [today + timedelta(days=n) for n in range(3)]
    with open(Path(__file__).with_name("history") / "towns.csv", encoding="utf-8") as f:
        code = {r["시군구"]: [r["코드"], r["구"]] for r in csv.DictReader(f)}
    return {"만든 때": f"{now:%Y-%m-%dT%H:%M}+09:00", "시군구": names, "코드": [code.get(n) for n in names],
            "지점": points and [p[0] for p in points], "섞기": points and safe("섞기", lambda: mixes(points, land)),
            "날씨": points and safe("날씨", lambda: weather(root, today, points)), "해": points and safe("해", lambda: suns(points, today)),
            "먼지 예상": safe("먼지 예상", lambda: {d: {k: v[0] for k, v in r.items()} for d, r in read("ask/dust.json")["날"].items()}),
            "기름": safe("기름", lambda: fuel(read(oil.SHEET), names, (old or {}).get("기름"))),
            "동네": safe("동네", lambda: around(names, read(visit.SHEET), read(apply.SHEET)["공고"], days)),
            "돈": safe("돈", lambda: money(root)), "쉬는 날": {str(d): OFF[d] for d in days if d in OFF}}


def main(argv=None):
    p = argparse.ArgumentParser(description="「내 아침」의 재료")
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    path = a.out / "morning.json"
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = None
    got = build(a.collected, now_kst(), old)
    if not got["날씨"]:  # 앞의 것을 남긴다. 화면은 날짜를 보고 쓸지 정한다
        raise SystemExit("날씨가 없어 새로 내지 않음")
    path.write_text(json.dumps(got, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
