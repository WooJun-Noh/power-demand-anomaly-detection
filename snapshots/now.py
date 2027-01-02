"""「지금 붐벼?」 「빈 충전기 있어?」의 답에 쓸 지금 값만 골라, 이 공개 저장소의 now 브랜치에 낸다. snapshots.yml이 부른다.

    python -m snapshots.now --root live --out now

내보내는 것은 서울 121곳의 인구 · 혼잡도(서울시가 함께 주는 몇 시간 뒤까지의 예상 포함)와 전국 전기차 충전기 상태의
주차장 빈자리 · 도서관 열람실 남은 자리 · 민원실 대기 인원 · 인천공항 출국장 대기 시간 · 공영자전거 남은 대수(spare.py)의 **지금 값**뿐이다 [우준 결정 2026-12-27].
전국 측정소의 미세먼지와 예보(air.py)도 낸다 [우준 결정 2026-12-29]. 누구나 보는 기상청의 특보와 지수(alert.py)도 낸다.
카드 소비 같은 다른 순간 자료와 지난 값은 넣지 않는다. 더 내려면 먼저 묻는다.
now 브랜치는 커밋 하나로 새로 써서 지난 값이 남지 않는다.

충전기는 전체 목록(53만 대, 54번 요청)을 네 시간에 한 번 받고, 그 사이에는 ev_status가 받아 둔 바뀐 것만 얹는다.
포털의 하루 요청 한도가 1,000번이라 매번 전체를 받을 수 없다. 전체를 받을 때마다 그때까지의 값과 비교해 얼마나 맞았는지 적는다.
"""

import argparse
import gzip
import json
import math
import os
import re
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import air, alert, spare, store
from .sources import PLACES, SEOUL, SOURCES, find, get, parse

KST = timezone(timedelta(hours=9))
FULL_GAP = timedelta(hours=4)
RETRY = timedelta(minutes=30)  # 전체 목록을 받다 실패했을 때 요청 한도를 아끼려고 쉬는 시간
SILENT = timedelta(days=60)  # 「사용 가능」인 채로 이보다 오래 소식이 없으면 확인 안 됨으로 본다
# 이용 제한 표시가 없는데 글로는 외부인이 못 쓴다고 적은 곳
SHUT = re.compile(r"외부인|거주[자민]|입주[자민]|관계자|이용자\s*외|방문객\s*외|(?:주민|직원|임직원|버스|택시|택배사)\s*전용|비공[개용]|운수업|차고지|이용\s*불가$")
DONG = re.compile(r"(?:^|[\s(,])([가-힣]{1,6}\d*(?:동|읍|면)|[가-힣]{1,5}\d*[동로]\d+가)(?=[\s,)\d]|$)")
OPEN = {".git", "README.md", "seoul.json", "ev", air.FILE, air.MEMO, alert.FILE, spare.MEMO, *spare.FILES.values()}  # now 브랜치에 둘 수 있는 것. 미리 셈한 답(ready.json)은 이 다음에 analyst.ask.ready가 새로 넣는다
FULL = next(s for s in SOURCES if s.name == "ev_charger")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.write_bytes(gzip.compress(text.encode(), 9, mtime=0)) if path.suffix == ".gz" else path.write_text(text, encoding="utf-8")


def load(path):
    if not path.exists():
        return None
    return json.loads(gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_text(encoding="utf-8"))


def recent(root, name, after):
    """after 뒤에 받은 회차 파일들을 [(받은 때, 행들)]로, 오래된 것부터."""
    out = []
    for f in sorted((Path(root) / "live" / name).glob("*/*.jsonl.gz"))[-60:]:
        at = datetime.strptime(f.parent.name + f.name[:6], "%Y-%m-%d%H%M%S").replace(tzinfo=KST)
        if at > after:
            out.append((at, [r for _, r in store.read(f)]))
    return out


# ── 서울 121곳 ──────────────────────────────────────────────────

def place(d):
    """한 곳의 지금 값. [이름, 단계, 최소, 최대, 언제 값, [[시각, 단계, 최소, 최대], …]]. 그 밖의 칸(나이 · 성별 등)은 내지 않는다."""
    ahead = [[f["FCST_TIME"], f["FCST_CONGEST_LVL"], int(f["FCST_PPLTN_MIN"]), int(f["FCST_PPLTN_MAX"])] for f in d.get("FCST_PPLTN") or []]
    return [d["AREA_NM"], d["AREA_CONGEST_LVL"], int(d["AREA_PPLTN_MIN"]), int(d["AREA_PPLTN_MAX"]), d["PPLTN_TIME"], ahead]


def seoul(root, key, now, fetch=get):
    """쌓는 자료는 30분마다라 늦으므로 인구만 새로 받는다. 못 받은 곳은 쌓아 둔 가장 최근 값(두 시간 안)으로 채운다."""
    def one(code):
        try:
            return code, place(find(parse(fetch(f"{SEOUL}/{key}/json/citydata_ppltn/1/5/{code}")), "SeoulRtd.citydata_ppltn")[0])
        except Exception:  # noqa: BLE001 — 까닭에 주소(인증키)가 섞일 수 있어 적지 않는다
            return code, None
    got = {}
    if key:
        with ThreadPoolExecutor(4) as pool:
            got = {c: p for c, p in pool.map(one, PLACES) if p}
    if len(got) < len(PLACES):
        for _, rows in recent(root, "seoul_city", now - timedelta(hours=2))[-1:]:
            for r in rows:
                if r.get("AREA_CD") not in got and (r.get("LIVE_PPLTN_STTS") or {}).get("PPLTN_TIME"):
                    got[r["AREA_CD"]] = place(r["LIVE_PPLTN_STTS"])
    old = f"{now - timedelta(hours=2):%Y-%m-%d %H:%M}"
    return [got[c] for c in PLACES if c in got and got[c][4] >= old]


def kept(places, old, now):
    """두 시간 넘게 새 값이 없는 곳은 지난번에 낸 값을 열두 시간까지 둔다. 함께 온 서울시의 예상으로 지금을 어림하려는 것이다(analyst/ask/live.py)."""
    names, since = {p[0] for p in places}, f"{now - timedelta(hours=12):%Y-%m-%d %H:%M}"
    return places + [p for p in (old or {}).get("곳", []) if p[0] not in names and p[4] >= since and p[5]]


# ── 전국 충전기 ─────────────────────────────────────────────────

def usable(r):
    """누구나 가서 쓸 수 있다고 볼 수 있는 충전기인가. 아파트 안과 주민 · 직원 전용, 버스 전용은 뺀다."""
    said = [str(r.get(k) or "").strip() for k in ("limitDetail", "note", "useTime")]
    return r.get("limitYn") != "Y" and r.get("delYn") != "Y" and r.get("kind") != "H0" and r.get("chgerType") != "11" and not any(SHUT.search(x) for x in said) and not re.search(r"차고지|운수\b|여객", str(r.get("statNm")))


def dong(r):
    """주소에 적힌 동 · 읍 · 면. 도로명만 있으면 빈 글자."""
    words = str(r.get("addr") or "").split()
    m = DONG.search(" " + " ".join(words[2:] if len(words) > 2 else words))
    return m[1] if m else ""


def ward(r):
    """「수원시 영통구」의 구. 코드는 시까지만 있어 주소에서 읽는다. 구가 없는 곳은 빈 글자."""
    w = str(r.get("addr") or "").split()
    return w[2] if len(w) > 2 and w[1][-1] == "시" and re.fullmatch(r"[가-힣]{1,4}구", w[2]) else ""


def near(points, known, reach=.7):
    """동이 적히지 않은 곳에, 가장 가까운 「동이 적힌 충전소」의 동을 붙인다. reach(km)보다 멀면 비운다. 둘 다 [(위도, 경도, …)]."""
    grid = defaultdict(list)
    cell = lambda lat, lng: (int(lat * 100), int(lng * 100))  # 가로 0.9km, 세로 1.1km쯤  # noqa: E731
    for lat, lng, d in known:
        grid[cell(lat, lng)].append((lat, lng, d))
    out = []
    for lat, lng in points:
        i, j = cell(lat, lng)
        wide = 111.32 * math.cos(math.radians(lat))
        best = min((math.hypot((a - lat) * 110.95, (b - lng) * wide), d) for x in (i - 1, i, i + 1) for y in (j - 1, j, j + 1) for a, b, d in grid.get((x, y), [(0, 0, "")]))
        out.append(best[1] if best[0] <= reach else "")
    return out


def spot(r):
    try:
        lat, lng = float(r["lat"]), float(r["lng"])
    except (TypeError, ValueError, KeyError):
        return None
    return (lat, lng) if 33 < lat < 39 and 124 < lng < 132 else None


def power(r):
    """충전기의 출력(kW). 급속이면 양수, 완속이면 음수. 출력이 비면 갈래의 흔한 값."""
    slow = r.get("chgerType") in ("02", "08")
    try:
        kw = int(float(r.get("output") or 0))
    except ValueError:
        kw = 0
    kw = kw or (7 if slow else 50)
    return -kw if slow or kw < 40 else kw


def state(r, now):
    """한 글자. 2 비어 있음 · 3 충전 중 · 0 고장이거나 확인되지 않음."""
    s = str(r.get("stat"))
    if s == "2" and str(r.get("statUpdDt") or "") < f"{now - SILENT:%Y%m%d%H%M%S}":
        return "0"
    return s if s in "23" else "0"


def tidy(text):
    text = " ".join(str(text or "").split())
    return "" if text in ("~", "-", ".", "null") else text


def lists(rows, now):
    """전체 목록 → ({시군구 코드: 충전소들}, {시군구 코드: [충전기 열쇠]}, {시군구 코드: 상태 글자들}, 곳 이름표)."""
    labels, inner = defaultdict(list), defaultdict(list)
    for r in {r["statId"]: r for r in rows}.values():
        if spot(r):
            labels[r["zscode"]] += [(*spot(r), dong(r))] if dong(r) else []
            inner[r["zscode"]] += [(*spot(r), ward(r))] if ward(r) else []
    stations = defaultdict(dict)
    for r in rows:
        if usable(r) and r.get("zscode"):
            stations[r["zscode"]].setdefault(r["statId"], []).append(r)
    spots, ids, states, names = {}, {}, {}, {}
    for zs, at in stations.items():
        todo = [k for k, v in at.items() if not dong(v[0]) and spot(v[0])]
        guess = dict(zip(todo, near([spot(at[k][0]) for k in todo], labels[zs])))
        todo = [k for k, v in at.items() if inner[zs] and not ward(v[0]) and spot(v[0])]  # 구가 새로 생긴 시(화성)는 옛 주소가 섞여 있다
        guess_ward = dict(zip(todo, near([spot(at[k][0]) for k in todo], inner[zs])))
        spots[zs], ids[zs], states[zs] = [], [], ""
        for k, v in sorted(at.items()):
            v.sort(key=lambda r: str(r["chgerId"]))
            r = v[0]
            spots[zs].append([tidy(r["statNm"]), tidy(r["addr"]), dong(r) or guess.get(k, ""), tidy(r["busiNm"]), tidy(r["useTime"]), [power(x) for x in v], ward(r) or guess_ward.get(k, "")])
            ids[zs] += [f"{x['statId']}{x['chgerId']}" for x in v]
            states[zs] += "".join(state(x, now) for x in v)
        count = defaultdict(int)
        for s in spots[zs]:
            count[s[2]] += 1
        first = [s[1].split() for s in spots[zs]]
        city = [w[1] for w in first if len(w) > 1]
        wards = [s[6] for s in spots[zs]]
        gu = sorted(g for g in set(wards) if g and wards.count(g) > 2)  # 한두 곳뿐인 이름은 주소를 잘못 적은 것(「홍덕구」)
        names[zs] = ["세종시" if zs[:2] == "36" else max(sorted(set(city)), key=city.count), {d: n for d, n in sorted(count.items()) if d}, gu]
    return spots, ids, states, names


def apply(ids, states, rows):
    """바뀐 상태를 얹는다. 목록에 없는 충전기(아파트 등)는 넘어간다."""
    at = {k: (zs, i) for zs, ks in ids.items() for i, k in enumerate(ks)}
    out = {zs: list(s) for zs, s in states.items()}
    for r in rows:
        hit = at.get(f"{r.get('statId')}{r.get('chgerId')}")
        if hit:
            s = str(r.get("stat"))
            out[hit[0]][hit[1]] = s if s in "23" else "0"
    return {zs: "".join(s) for zs, s in out.items()}


def agree(ids, states, ids2, states2):
    """바뀐 것만 얹어 온 상태가 새로 받은 전체와 얼마나 같았나(%)."""
    old = {k: c for zs, ks in ids.items() for k, c in zip(ks, states[zs])}
    pairs = [(old[k], c) for zs, ks in ids2.items() for k, c in zip(ks, states2[zs]) if k in old]
    return round(sum(a == b for a, b in pairs) / len(pairs) * 100, 1) if pairs else None


def chargers(root, out, key, now, fetch=None):
    """ev/state.json(지금 상태) · ev/places.json(곳 이름) · ev/list/<판>/<시군구>.json(충전소) · ev/ids.json.gz(다음 실행용)."""
    ev = Path(out) / "ev"
    st, ids = load(ev / "state.json"), load(ev / "ids.json.gz")
    memo = load(ev / "memo.json") or {}
    since = lambda t: now - datetime.fromisoformat(t) if t else timedelta(days=99)  # noqa: E731
    if key and (not st or not ids or since(st["전체"]) > FULL_GAP) and since(memo.get("실패")) > RETRY:
        start = datetime.now(KST) if fetch is None else now
        try:
            rows, _ = (fetch or FULL.fetch)(key)
            spots, ids2, states, names = lists(rows, now)
            if len(ids2) < 200 and fetch is None:
                raise RuntimeError(f"시군구가 {len(ids2)}곳뿐")
        except Exception as err:  # noqa: BLE001 — 전체를 못 받아도 바뀐 것은 계속 얹는다
            memo["실패"] = now.isoformat(timespec="seconds")
            write(ev / "memo.json", memo)
            print(f"::warning::충전기 전체 목록: {type(err).__name__}: {err}"[:200])
        else:
            same = agree(ids, apply(ids, st["상태"], [r for t, rs in recent(root, "ev_status", datetime.fromisoformat(st["때"])) for r in rs]), ids2, states) if st and ids else None
            edition = f"{start:%m%d%H%M}"
            for zs, s in spots.items():
                write(ev / "list" / edition / f"{zs}.json", s)
            # 화면이 앞 판의 상태를 잠깐 더 볼 수 있어(파일이 5분쯤 늦게 퍼진다) 바로 앞 판까지 남긴다
            for d in (ev / "list").iterdir():
                if d.name not in (edition, (st or {}).get("판")):
                    shutil.rmtree(d)
            write(ev / "places.json", names)
            write(ev / "ids.json.gz", ids2)
            write(ev / "memo.json", {"맞음(%)": same})
            st, ids = {"판": edition, "전체": start.isoformat(timespec="seconds"), "때": start.isoformat(timespec="seconds"), "상태": states}, ids2
            print(f"충전기 전체: {len(rows):,}대 중 누구나 쓸 수 있는 {sum(map(len, ids.values())):,}대" + (f" · 바뀐 것만 얹어 온 상태가 맞은 비율 {same}%" if same is not None else ""))
    if not st or not ids:
        return None
    news = recent(root, "ev_status", datetime.fromisoformat(st["때"]))
    if news:
        st["상태"] = apply(ids, st["상태"], [r for _, rows in news for r in rows])
        st["때"] = news[-1][0].isoformat(timespec="seconds")
    write(ev / "state.json", st)
    return st


def clean(out):
    """정해 둔 파일만 남긴다. 다른 것이 섞여 들어와도 공개 브랜치에 나가지 않게."""
    for f in out.iterdir():
        if f.name not in OPEN:
            shutil.rmtree(f) if f.is_dir() else f.unlink()


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="live")
    p.add_argument("--out", default="now")
    a = p.parse_args(argv)
    now, out = datetime.now(KST), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    clean(out)
    places = kept(seoul(a.root, (os.environ.get("SEOUL_KEY") or "").strip(), now), load(out / "seoul.json"), now)
    if places:
        write(out / "seoul.json", {"곳": places})
    else:  # 열두 시간 넘게 못 받았으면 지난 값을 남겨 두지 않는다
        (out / "seoul.json").unlink(missing_ok=True)
    print(f"서울 {len(places)}곳 · {max((x[4] for x in places), default='없음')}")
    st = chargers(a.root, out, (os.environ.get("DATA_GO_KR_KEY") or "").strip(), now)
    print(f"충전기 {st['때'][:16]}" if st else "충전기 없음")
    try:
        n = spare.build(a.root, out, now, load(out / "ev" / "places.json"), recent, write, load, dong, near, spot)
        print(f"주차장 {n['parking']}곳 · 열람실 {n['library_seat']}실 · 민원실 창구 {n['office_queue']}개 · 출국장 줄 {n['departure_queue']}개 · 자전거 대여소 {n['bike']}곳")
    except Exception as err:  # noqa: BLE001 — 여기서 틀려도 서울과 충전기 값은 낸다. 기록은 누구나 보므로 자료가 섞일 수 있는 까닭은 적지 않는다
        for f in spare.FILES.values():
            (out / f).unlink(missing_ok=True)
        print(f"::warning::주차장 · 도서관 · 민원실 · 출국장 · 자전거 값을 내지 못함: {type(err).__name__}")
    try:
        n, days = air.build(out, (os.environ.get("DATA_GO_KR_KEY") or "").strip(), now, load(out / "ev" / "places.json"), load, write, spare.region, dong)
        print(f"미세먼지 측정소 {n}곳 · 예보 {days}일치")
    except Exception as err:  # noqa: BLE001
        (out / air.FILE).unlink(missing_ok=True)
        print(f"::warning::미세먼지 값을 내지 못함: {type(err).__name__}")
    try:
        print("특보와 지수:", " · ".join(alert.build(out, (os.environ.get("DATA_GO_KR_KEY") or "").strip(), now, load, write)) or "없음")
    except Exception as err:  # noqa: BLE001
        (out / alert.FILE).unlink(missing_ok=True)
        print(f"::warning::특보와 지수를 내지 못함: {type(err).__name__}")
    (out / "README.md").write_text("지금 값만 담는 브랜치. 실행마다 커밋 하나로 새로 쓰므로 직접 커밋하지 말 것. 만드는 코드는 main의 snapshots/now.py\n\n"
                                   "- seoul.json: 서울시 주요 장소 실시간 인구. 출처: 서울특별시(서울 열린데이터광장), SKT · KT\n"
                                   "- ev/: 전국 전기차 충전기 상태. 출처: 한국환경공단(공공누리 제1유형)\n"
                                   "- parking.json: 빈자리 수가 실제로 바뀌는 주차장만. 출처: 한국교통안전공단\n"
                                   "- library.json: 공공도서관 열람실의 남은 자리. office.json: 시청 · 구청 민원실에서 기다리는 사람. 출처: 행정안전부 · 한국지역정보개발원\n"
                                   "- airport.json: 인천공항 출국장마다 기다리는 시간. 출처: 인천국제공항공사\n"
                                   "- bike.json: 공영자전거 대여소에 남은 자전거. 출처: 행정안전부 · 한국지역정보개발원\n"
                                   "- air.json: 측정소마다의 미세먼지와 예보. 출처: 한국환경공단 에어코리아(공공누리 제3유형, 변경금지)\n"
                                   "- alert.json: 지금 내려진 기상특보, 태풍, 자외선지수, 꽃가루 위험지수. 출처: 기상청(공공누리 제1유형)\n", encoding="utf-8")


if __name__ == "__main__":
    main()
