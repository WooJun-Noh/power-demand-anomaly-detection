"""기름값을 하루 한 번 받아 작은 표로 줄인다.

    python -m oil.build --old old.json --out oil.json [--limit 285]

자료: 한국석유공사 오피넷(https://www.opinet.co.kr). 열쇠 하나로 하루 300번까지 부를 수 있어, 한 번 돌 때 부르는 수를 막아 둔다.
시군구 230곳의 휘발유가 싼 주유소에만 230번이 들어, 경유가 싼 주유소는 시도마다 스무 곳만 받는다. 남는 횟수로 전국의 지난 값을 2021년까지 거슬러 채운다.
못 받은 곳은 지난번 값이 받은 날과 함께 남고, 다음 날 오래된 곳부터 다시 받는다.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

URL = "https://www.opinet.co.kr/api/"
KINDS = {"B027": "휘발유", "D047": "경유", "C004": "등유", "K015": "LPG", "B034": "고급휘발유"}  # 값은 늘 이 순서로 둔다
FIRST = date(2021, 1, 1)  # 전기 사용량 자료가 시작하는 해
SOON = 9  # 달마다 비교하는 데 쓰는 최근 주. 옛 주보다 먼저 받는다
KEEP = 400  # 시도의 날마다 값을 두는 날 수. 오피넷이 시도의 지난 값은 주지 않아 받은 날부터 쌓는다


class Spent(Exception):
    """이번에 부를 수를 다 썼다."""


class Opinet:
    def __init__(self, key, limit, get=None, rest=.3):
        self.key, self.left, self.used, self.rest = key, limit, 0, rest
        self.get = get or self._get

    def _get(self, path, ask):
        with urllib.request.urlopen(f"{URL}{path}.do?" + urllib.parse.urlencode({"out": "json", "code": self.key, **ask}), timeout=30) as r:
            return r.read().decode("utf-8", "replace")

    def rows(self, path, tries=2, **ask):
        """응답의 줄들. 닿지 않거나 읽을 수 없으면 None, 자료가 없으면 빈 목록. 다시 부르는 것도 횟수에 든다."""
        for n in range(tries):
            if self.left <= 0:
                raise Spent
            self.left, self.used = self.left - 1, self.used + 1
            try:
                got = json.loads(self.get(path, ask), strict=False)["RESULT"]["OIL"]
                time.sleep(self.rest)
                return got
            except (OSError, ValueError, KeyError, TypeError) as err:
                print(f"{path} {ask}: {type(err).__name__}")  # 주소에 열쇠가 들어 있어 오류 글은 찍지 않는다
                time.sleep(self.rest * 10 * (n + 1))
        return None


def five(rows, by=None):
    """제품마다 한 줄인 응답을 {곳이나 날: [휘발유, 경유, 등유, LPG, 고급휘발유]}로."""
    out = {}
    for r in rows:
        if r.get("PRODCD") in KINDS and float(r["PRICE"]) > 0:
            out.setdefault(by(r), [None] * len(KINDS))[list(KINDS).index(r["PRODCD"])] = round(float(r["PRICE"]), 1)
    return out


def day(text):
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}"


def station(r, gu):
    """[값, 상호, 도로명 주소, 동]. 주소에서 시도와 시군구 이름은 뺀다."""
    short = lambda a: " ".join(w for i, w in enumerate((a or "").split()) if not (i < 1 or i == 1 and w == gu))  # noqa: E731
    road, lot = short(r.get("NEW_ADR")), short(r.get("VAN_ADR"))
    dong = next((w for w in lot.split() if w[-1] in "동읍면가리" and not w[0].isdigit()), "")
    if not dong and (m := re.search(r"\(([가-힣\d]+동)\b", road)):  # 지번 주소가 없는 곳
        dong = m[1]
    return [int(float(r["PRICE"])), " ".join(r["OS_NM"].split()), road or lot, dong]


def town_of(r, side):
    """주소의 시군구."""
    w = (r.get("VAN_ADR") or r.get("NEW_ADR") or "").split()
    return "세종시" if side == "세종" else w[1] if len(w) > 1 else ""


def full(name):
    """오피넷은 세종만 시도 없이 「세종시」로 준다. 다른 곳처럼 「세종 세종시」로 맞춘다."""
    return name if " " in name else f"세종 {name}"


def weeks(have, empty, today):
    """받을 주의 마지막 날들. 최근 아홉 주와 한 해 전을 먼저, 그다음 가까운 주부터."""
    out, end = [], today - timedelta(days=1)
    while end >= FIRST:
        out.append(end)
        end -= timedelta(days=7)
    year = [e for e in out if 358 <= (today - e).days <= 372]
    order = out[:SOON] + year + [e for e in out[SOON:] if e not in year]
    missing = lambda e: any(str(e - timedelta(days=i)) not in have for i in range(7) if e - timedelta(days=i) >= FIRST)  # noqa: E731
    return [e for e in order if missing(e) and str(e) not in empty]


def build(api, old, today):
    """(낼 표, 잘못된 것이 있으면 그 말)."""
    now = str(today)
    out = {k: dict(old.get(k) or {}) for k in ("나라", "시도", "시군구", "휘발유", "경유")}
    out["빈 주"] = list(old.get("빈 주") or [])
    try:
        got = api.rows("avgSidoPrice") or []
        side = {r["SIDOCD"]: r["SIDONM"] for r in got}
        if len(side) < 17:  # 전국과 시도 열여섯
            return out, f"시도 평균이 덜 옴: {len(side)}곳. 열쇠나 하루 한도를 볼 것"
        price = five(got, lambda r: r["SIDONM"])
        out["나라"][now] = price.pop("전국")
        out["시도"][now] = price
        side.pop("00")

        def past(end):
            got = five(api.rows("dateAvgRecentPrice", date=f"{end:%Y%m%d}") or [], lambda r: day(r["DATE"]))
            out["나라"].update(got)
            if not got:
                out["빈 주"].append(str(end))
            return got

        todo = weeks(out["나라"], out["빈 주"], today)
        soon = [e for e in todo if (today - e).days <= 7 * SOON or 358 <= (today - e).days <= 372]
        for end in soon:
            past(end)
        area = {}
        for code, name in side.items():
            got = api.rows("avgSigunPrice", sido=code) or []
            area |= {r["SIGUNCD"]: full(r["SIGUNNM"]) for r in got}
            out["시군구"] |= {k: {"날": now, "값": v} for k, v in five(got, lambda r: full(r["SIGUNNM"])).items()}
        out["시군구"].pop("세종시", None)
        for code, name in side.items():
            if got := api.rows("lowTop10", prodcd="D047", area=code, cnt=20):
                out["경유"][name] = {"날": now, "곳": [[*station(r, gu := town_of(r, name)), gu] for r in got]}
        miss = 0
        for code, name in sorted(area.items(), key=lambda a: out["휘발유"].get(a[1], {}).get("날", "")):
            if out["휘발유"].get(name, {}).get("날") == now:
                continue
            got = api.rows("lowTop10", prodcd="B027", area=code, cnt=20)
            miss = 0 if got else miss + 1
            if miss >= 8:
                return out, "싼 주유소가 잇달아 비어 옴. 하루 한도를 넘긴 것일 수 있음"
            if got:
                out["휘발유"][name] = {"날": now, "곳": [station(r, name.split(" ", 1)[1]) for r in got]}
        empty = 0
        for end in todo:
            if end not in soon:
                empty = 0 if past(end) else empty + 1
                if empty >= 3:
                    break
    except Spent:
        print("이번에 부를 수를 다 씀")
    except Exception as err:  # noqa: BLE001 — 여기서 멈추면 받은 것도 「부른 날」도 남지 않아, 12분마다 다시 돌며 하루 한도를 다 쓴다(2026-12-29)
        return out, f"받다가 멈춤: {type(err).__name__}"
    finally:
        out["나라"] = dict(sorted(out["나라"].items()))
        out["시도"] = {k: v for k, v in sorted(out["시도"].items()) if (today - date.fromisoformat(k)).days <= KEEP}
    return out, ""


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit", type=int, default=285)
    a = p.parse_args(argv)
    key = os.environ.get("OPINET_KEY", "").strip()
    if not key:
        print("건너뜀 — 오피넷 열쇠 없음")
        return 0
    now = datetime.now(timezone(timedelta(hours=9)))
    old = json.loads(a.old.read_text(encoding="utf-8")) if a.old and a.old.exists() else {}
    api = Opinet(key, a.limit)
    out, wrong = build(api, old, now.date())
    if wrong:  # 받은 데까지는 내고, 오늘 불렀다는 것도 적어 같은 날 되풀이하지 않게 한다. 실행은 실패로 끝나 알림이 간다
        print(f"::error::{wrong}")
    out = {"만든 때": now.isoformat(timespec="minutes"), "부른 날": str(now.date()), "출처": "한국석유공사 오피넷"} | {k: v for k, v in out.items() if k not in ("만든 때", "부른 날", "출처")}
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    today = str(now.date())
    print(f"부른 수 {api.used} · 전국 {len(out.get('나라', {}))}날 · 시군구 평균 {len(out.get('시군구', {}))} · 싼 주유소 {sum(v['날'] == today for v in out.get('휘발유', {}).values())}/{len(out.get('휘발유', {}))} · {a.out.stat().st_size:,}바이트")
    return int(bool(wrong))


if __name__ == "__main__":
    sys.exit(main())
