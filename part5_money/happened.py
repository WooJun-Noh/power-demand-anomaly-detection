"""회사 기사의 제목을 Claude가 읽고 무슨 일인지 나눈 뒤, 같은 일을 다룬 기사끼리 묶어 회사마다 최근 30일에 있었던 일을 센다. .github/workflows/firm-news.yml이 부른다.

    python -m part5_money.happened --fresh fresh.json --old events.json --news firm_news.json --out firm_events.json

두 번 읽는다. 처음에는 제목마다 사건의 종류를 나누고(part6_ahead/news_read.py와 같은 물음), 다음에는 한 회사의 같은 종류끼리 모아 정말 그 회사에 있었던 일인지 가려 같은 일에 같은 번호를 붙인다.
회사가 겪거나 한 일이 뚜렷한 열 가지만 센다. 실적은 회사 화면에 따로 있고, 신제품 · 인사 · 홍보 · 시세 · 증권사의 평가는 넣지 않는다. 좋은 일인지 나쁜 일인지도 적지 않는다.
2026년 12월의 기사 6,889개로 돌려 보니 회사 377곳의 632건이 나왔다. 그 가운데 100건을 뽑아 Claude가 제목을 읽어 보니 틀린 것이 3건(회사가 아닌 동네 이름, 다른 종류), 애매한 것이 7건이었다. 묶음을 고친 뒤 새로 뽑은 표본이다.
주가의 까닭처럼 읽히는 제목(급등, 특징주)은 처음부터 뺀다. 못 읽은 제목은 「기다림」에 두고 다음 차례에 다시 읽는다.
내는 것: firm_events.json {"회사": {이름: [[종류, 일의 번호, 날, 언론사, 제목, 주소], …]}}. firm_news.json에는 {"일": {이름: {종류: 몇 건}}}을 더한다.
"""

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from analyst.sources.base import now_kst
from part6_ahead import news_read

DAYS, MOST, TRIES = 30, 40, 12  # 남기는 날, 한 회사의 한 종류에서 묶어 볼 가장 많은 제목 수, 못 읽은 제목을 다시 읽어 볼 횟수
PRICED = re.compile(r"목표\s*(?:가|주가)|특징주|주가(?!치)|증시|급등|급락|상한가|하한가|최고가|신고가|매수(?=세|\s*의견)|매도(?=세|\s*의견)|종목|관련주|소재株|장\s*(?:초반|중|마감)")  # 주가를 두고 하는 말
PRICE = (.1, .5)     # 바로 물을 때 백만 토큰에 몇 달러(넣는 것, 나오는 것)
KIND = {  # 첫 번째 읽기의 글자: [화면에 적는 이름, 두 번째 읽기에서 「그 일」로 치는 것]
    "B": ["수주", "이 회사가 일감이나 공급 · 수출 · 납품 계약을 따냈거나 맺음. 다른 회사가 이 회사에 물건이나 서비스를 대기로 한 것은 그 다른 회사의 수주이므로 0"],
    "K": ["투자", "이 회사가 공장 · 설비 · 건물 · 연구소를 짓거나 늘리거나, 돈을 들이기로 정했거나 시작함. 다른 회사나 그 지분을 사는 것, 남의 공사를 맡은 것(재건축 · 재개발), 새 사업 구상, 사업 확대 소개, 제품 개발, 행사 참가는 0"],
    "E": ["인수와 매각", "회사나 사업, 지분을 사고팔거나 합치거나 나누기로 했거나, 그 일이 미뤄지거나 깨짐. 임원 개인이 주식을 조금 판 것은 0"],
    "I": ["허가와 특허", "정부 · 규제 기관의 승인, 임상시험의 승인이나 결과, 특허 등록, 기술 수출. 상, 기록, 논문, 선정, 평가 등급은 0"],
    "C": ["자금 마련", "이 회사가 주식이나 사채를 찍거나 빌려 돈을 마련함, 신용등급이 바뀜, 빚을 갚지 못함, 회생을 신청함"],
    "D": ["배당과 자사주", "주주에게 줄 배당, 자사주 사기나 없애기, 무상증자, 액면분할을 정함. 임직원에게 주는 주식, 배당을 받는 법 안내는 0"],
    "G": ["소송과 제재", "이 회사나 그 경영진이 소송 · 고소 · 수사 · 압수수색 · 과징금 · 제재의 당사자가 됨, 그 판결이나 처분이 나옴. 회사 사람이 피해자이거나, 이혼 · 상속 · 사망처럼 개인의 일이면 0"],
    "H": ["사고와 파업", "최근에 이 회사에서 사고, 화재, 리콜, 결함, 정보 유출, 파업, 노사 갈등이 일어남. 몇 달이나 몇 해 전 사고를 되새기는 기사는 0"],
    "F": ["경영권", "이 회사의 경영권 다툼, 대주주가 바뀜, 주주와의 갈등, 승계. 노사 갈등, 회장 개인의 이혼이나 사생활은 0"],
    "O": ["상장", "이 회사가 상장하거나, 상장을 신청하거나, 거래가 멈추거나, 상장폐지를 다툼"]}
GROUP = """한국 상장회사의 기사 제목들을 읽고, 그 회사에 실제로 있었던 일을 세려고 합니다. 회사 이름과 사건의 종류, 날짜가 붙은 제목들을 드립니다.

제목마다 「제목 번호:일의 번호」로 답하십시오.
- 같은 일을 다룬 제목에는 같은 일의 번호를 붙입니다. 언론사가 달라 말이 달라도, 뒤이은 소식이어도 한 가지 일이면 같은 번호입니다. 일의 번호는 1부터 차례로 붙입니다.
- 회사 이름이 그룹 이름과 같으면(LG, 한화처럼), 제목에 이름이 적힌 다른 계열사의 일은 0입니다.
- 다음은 일의 번호를 0으로 합니다: 그 회사가 아닌 다른 회사나 기관의 일, 회사 이름과 같은 다른 낱말, 사건의 종류 설명에 맞지 않는 것, 업계 이야기, 아직 정해지지 않은 전망과 바람과 소문, 지난 일을 돌아보는 해설과 인터뷰와 홍보.
- 0이 아닌 번호를 붙이기 전에, 제목에 적힌 일의 주체가 이 회사인지와 사건의 종류 설명에 맞는지를 하나씩 확인하십시오. 제목만 보고 확신할 수 없으면 0입니다.

보기: 제목이 셋이고 1번과 3번이 같은 계약, 2번이 업계 전망이면 ["1:1", "2:0", "3:1"]입니다."""


def groups(text, n):
    """「제목 번호:일의 번호」들 → n개의 일의 번호. 빠진 제목은 세지 않는다(0). 다섯에 하나 넘게 빠졌거나 번호가 겹치면 답을 버린다(None)."""
    at = {}
    for g in text:
        m = re.fullmatch(r"\D*(\d+)\s*:\s*(\d+)\D*", g)
        if not m or int(m[1]) in at or not 1 <= int(m[1]) <= n:
            return None
        at[int(m[1])] = int(m[2])
    return [at.get(i, 0) for i in range(1, n + 1)] if len(at) >= n * .8 else None


class Reader:
    """Claude에게 묻고 쓴 돈을 센다. 정한 금액을 넘으면 더 묻지 않는다."""

    def __init__(self, client, dollars):
        self.client, self.dollars, self.paid = client, dollars, 0.

    def ask(self, **body):
        if self.paid >= self.dollars:
            return None
        m = self.client.messages.create(**body)
        self.paid += (m.usage.input_tokens * PRICE[0] + m.usage.output_tokens * PRICE[1]) / 1e6
        return m

    def kinds(self, rows):
        """제목들의 사건 글자. 못 읽은 것은 None."""
        out = [None] * len(rows)
        for size in (news_read.SIZE, news_read.SIZE // 3, 3):
            left = [i for i, v in enumerate(out) if v is None]
            parts = [left[i:i + size] for i in range(0, len(left), size)]

            def one(part):
                d = pd.DataFrame([[rows[i][0], rows[i][3]] for i in part], columns=["회사", "제목"])
                m = self.ask(**news_read.body(d))
                return m and news_read.read(m, len(d))
            with ThreadPoolExecutor(8) as ex:
                for part, v in zip(parts, ex.map(quiet(one), parts), strict=True):
                    for i, x in zip(part, v or [], strict=False):
                        out[i] = x and x[0]
        return out

    def same(self, name, kind, rows):
        """한 회사의 같은 종류의 제목들 → 일의 번호. 0은 그 회사의 일이 아닌 것. 못 읽으면 None."""
        label, what = KIND[kind]
        text = f"회사: {name}\n사건의 종류: {label}\n이 종류로 치는 것: {what}\n\n" + "\n".join(f"{i}. {r[2]} {' '.join(r[4].split())}" for i, r in enumerate(rows, 1))
        for _ in range(2):
            m = self.ask(model=news_read.MODEL, max_tokens=4000, system=GROUP, messages=[{"role": "user", "content": text}], output_config={"effort": "medium", "format": news_read.SHAPE})
            if m is None:
                return None
            try:
                v = groups(json.loads(next(b.text for b in m.content if b.type == "text"))["답"], len(rows)) if m.stop_reason == "end_turn" else None
            except (ValueError, KeyError, StopIteration):
                v = None
            if v:
                return v
            print(f"묶지 못함: 제목 {len(rows)}개, {m.stop_reason}", flush=True)
        return None


def quiet(f):
    """하나가 실패해도 나머지는 잇는다. 열쇠가 찍히지 않게 오류의 이름만 적는다."""
    def g(x):
        try:
            return f(x)
        except Exception as e:  # noqa: BLE001
            print("::warning::기사 읽기:", type(e).__name__, flush=True)
            return None
    return g


def update(old, fresh, reader, since):
    """쌓아 둔 것에 새 기사를 더한다 → (회사마다의 일, 아직 못 읽은 기사)."""
    have = {n: [r for r in v if r[2] >= since] for n, v in old.get("회사", {}).items()}
    seen = {(n, r[5]) for n, v in have.items() for r in v}
    todo = list({(r[0], r[4]): r for r in [*old.get("기다림", []), *fresh] if r[1] >= since and (r[0], r[4]) not in seen and not PRICED.search(r[3])}.values())
    wait, new = [], {}
    kinds = reader.kinds(todo)
    print(f"읽을 제목 {len(todo)}개 가운데 못 나눈 것 {kinds.count(None)}개", flush=True)
    for r, k in zip(todo, kinds, strict=True):
        if k is None:
            wait.append(r)
        elif k in KIND:
            new.setdefault((r[0], k), []).append([k, 0, *r[1:5]])

    def one(item):
        (name, kind), rows = item
        rows = sorted([r for r in have.get(name, []) if r[0] == kind] + rows, key=lambda r: r[2], reverse=True)[:MOST]
        v = reader.same(name, kind, rows)
        return v and [[*r[:1], g, *r[2:]] for r, g in zip(rows, v, strict=True) if g]
    with ThreadPoolExecutor(8) as ex:
        for ((name, kind), rows), v in zip(new.items(), ex.map(quiet(one), new.items()), strict=True):
            if v is None:
                wait += [[name, *r[2:]] for r in rows]
            else:
                have[name] = [r for r in have.get(name, []) if r[0] != kind] + v
    full = reader.paid >= reader.dollars  # 금액이 차서 못 읽은 것은 횟수로 치지 않는다
    tried = {(r[0], r[4]): r[5] if len(r) > 5 else 0 for r in todo}
    wait = [[*r[:5], tried[r[0], r[4]] + (not full)] for r in wait]
    return {n: sorted(v, key=lambda r: r[2], reverse=True) for n, v in have.items() if v}, [r for r in wait if r[5] < TRIES]


def count(rows):
    """종류마다 몇 건. 많은 것부터."""
    got = {}
    for k, g, *_ in rows:
        got.setdefault(k, set()).add(g)
    return {KIND[k][0]: len(v) for k, v in sorted(got.items(), key=lambda x: (-len(x[1]), list(KIND).index(x[0])))}


def main(argv=None):
    p = argparse.ArgumentParser()
    for k in ("fresh", "old", "news", "out"):
        p.add_argument(f"--{k}", type=Path, required=True)
    p.add_argument("--dollars", type=float, default=1., help="한 번에 이만큼 쓰면 멈춘다. 평소에는 1센트가 안 되고, 30일을 새로 읽으면 0.4달러쯤이다")
    a = p.parse_args(argv)
    load = lambda f: json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}  # noqa: E731
    old, news, fresh = load(a.old), load(a.news), load(a.fresh) or []
    old["회사"] = {n: [[next(k for k, v in KIND.items() if v[0] == r[0]), *r[1:]] for r in v] for n, v in old.get("회사", {}).items()}
    import anthropic
    reader, now = Reader(anthropic.Anthropic(max_retries=4), a.dollars), now_kst()
    firms, wait = update(old, fresh, reader, str((now - pd.Timedelta(days=DAYS)).date()))
    out = {"만든 때": now.isoformat(timespec="minutes"), "출처": news.get("출처", ""), "회사": {n: [[KIND[r[0]][0], *r[1:]] for r in v] for n, v in firms.items()}, "기다림": wait}
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    a.news.write_text(json.dumps(news | {"일": {n: count(v) for n, v in firms.items()}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"새 기사 {len(fresh)}개, 일이 있는 회사 {len(firms)}곳, 일 {sum(sum(count(v).values()) for v in firms.values())}건, 기다리는 제목 {len(wait)}개, 쓴 돈 {reader.paid:.3f}달러, {a.out.stat().st_size:,}바이트")
    return 0


if __name__ == "__main__":
    sys.exit(main())
