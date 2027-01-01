"""질문을 「사이트의 규칙이 아는 질문」으로 모델이 바꿔 쓰게 한다. 숫자는 모델이 만들지 않고, 바꾼 질문을 지금 있는 계산에 넣는다(say_all.py).

    python tests/ai_try/translate.py <go.json>

GitHub Actions에서만 돈다(ai-try.yml). 기록에는 셈한 숫자만 찍고 질문과 열쇠는 찍지 않는다.
모델끼리 견주는 시험이라, 거절했을 때 다른 모델로 넘기는 기능(fallbacks)은 켜지 않고 거절을 그대로 센다.
"""

import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

HERE = Path(__file__).parent
PRICE = {"claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125), "claude-sonnet-5-6": (2.0, 10.0, 0.10, 2.50)}  # 입력 · 출력 · 캐시 읽기 · 캐시 쓰기, 100만 토큰에 달러(2027-01-01 공식 문서)

SYSTEM = """당신은 한국어 질문을 데이터 분석 프로그램이 알아듣는 질문으로 바꿔 쓰는 번역기입니다. 질문에 직접 답하지 않습니다. 숫자와 사실은 프로그램이 공공데이터로 계산합니다.

프로그램은 정해진 규칙으로 짧은 질문만 읽습니다. 모르는 말이 섞이면 엉뚱한 답을 내거나 거절합니다. 그래서 사람이 적은 질문의 뜻을 그대로 지키면서, 아래 「아는 질문」과 같은 꼴로 바꿔 주어야 합니다. 지역, 회사, 날짜, 금액 같은 것은 물은 것으로 바꿔 넣습니다.

## 아는 질문 (갈래: 보기)
{menu}

## 쓰는 법
- 한 질문에는 한 가지만 묻습니다. 여러 가지를 물었으면 둘이나 셋으로 나눕니다. 세 개를 넘기지 않습니다.
- 때는 「오늘, 내일, 모레, 이번 주말, 다음 주, 어제, 지난달, 작년, 2025년 8월, 내일 아침」처럼 적습니다.
- 지역은 시도, 시군구, 동의 이름으로 적습니다. 날씨는 지역 이름을 넣습니다. 묻는 사람이 지역을 말하지 않았으면 지어 넣지 않습니다.
- 두 곳이나 두 때, 두 회사의 비교는 「부평이랑 계양 중에 …」 「작년과 올해 1월 …」처럼 한 질문으로 물을 수 있습니다.
- 동네 찾기는 조건을 이어 붙일 수 있습니다. 쓸 수 있는 조건은 인구, 나이대의 비율, 혼자 사는 집, 집값, 전세, 월세, 카페와 편의점 같은 가게의 수, 일하는 사람 수, 지하철역과 학교, 공원, 소아과까지의 거리입니다.
- 묻는 말이 이미 짧고 아는 질문의 꼴이면 그대로 둡니다.

## 프로그램에 없는 것
- 전기 사용량과 도매가격은 전국을 합친 값뿐입니다. 지역이나 업종, 기기마다 나눈 값은 없습니다.
- 가게 매출과 임대료, 지나다니는 사람 수(서울의 붐비는 곳은 예외), 땅이나 건물의 개발 계획, 가상화폐는 없습니다.
- 날씨 예보는 두 주 뒤까지, 집값 예상은 석 달 뒤까지입니다. 지금 이 시각의 기온은 없고 오늘의 예상이 있습니다.
- 어떤 종목을 사라거나 팔라고 하지 않습니다.
- 까닭이나 원리, 일반 상식을 글로 설명하지 못합니다. 위의 보기에 있는 것만 답합니다.

## 지킬 것
- 물은 지역, 때, 대상, 숫자, 비교, 「가장」 같은 조건을 하나도 말없이 빼거나 바꾸지 않습니다. 프로그램으로 옮길 수 없는 조건은 「빠진 조건」에 적습니다.
- 바꾼 질문의 답이 물은 것의 답이 되지 않으면 「번역」이라고 하지 않습니다. 비슷한 주제의 다른 질문으로 바꾸지 않습니다.
- 앞에서 나눈 질문이 있으면 이어지는 질문을 혼자서도 뜻이 통하게 풀어 씁니다. 앞의 지역과 대상, 조건을 이어받습니다.

## 내놓는 것
- 할 일: 「번역」은 아는 질문으로 바꿀 수 있을 때, 「자료 없음」은 필요한 자료나 분석이 프로그램에 없을 때, 「설명 질문」은 원리나 상식, 간단한 산수를 물어 자료로 답할 것이 아닐 때, 「되묻기」는 꼭 필요한 것이 빠져 어느 쪽인지 정할 수 없을 때입니다.
- 조건: 질문에서 뽑은 조건들입니다. 질문에 적힌 말을 그대로 적습니다.
- 질문들: 프로그램에 넣을 질문입니다. 「번역」이 아니면 빈 목록입니다.
- 빠진 조건: 질문들에 담지 못한 조건입니다. 없으면 빈 목록입니다.
- 알릴 말: 빠진 조건이 있거나 「번역」이 아닐 때 사용자에게 보일 한 문장입니다. 무엇을 답하지 못하는지 존댓말로 적습니다. 숫자나 사실을 지어내지 않습니다. 필요 없으면 빈 글입니다."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["할 일", "조건", "질문들", "빠진 조건", "알릴 말"], "properties": {
    "할 일": {"type": "string", "enum": ["번역", "자료 없음", "설명 질문", "되묻기"]},
    "조건": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["갈래", "말"], "properties": {
        "갈래": {"type": "string", "enum": ["지역", "때", "대상", "숫자", "비교", "순위", "그 밖"]}, "말": {"type": "string"}}}},
    "질문들": {"type": "array", "items": {"type": "string"}},
    "빠진 조건": {"type": "array", "items": {"type": "string"}},
    "알릴 말": {"type": "string"}}}


class Run:
    def __init__(self, model, effort, day, cap):
        self.cl, self.model, self.effort, self.day, self.cap, self.spent = anthropic.Anthropic(timeout=90), model, effort, day, cap, 0.0
        self.system = [{"type": "text", "text": SYSTEM.replace("{menu}", (HERE / "menu.txt").read_text(encoding="utf-8").strip()), "cache_control": {"type": "ephemeral"}}]

    def one(self, job):
        no, n, before, q = job
        row = {"번호": no, "차례": n, "나온 것": None}
        if self.spent >= self.cap:
            return row | {"멈춤": "비용 상한"}
        user = f"오늘은 {self.day}입니다.\n" + (f"앞에서 나눈 질문: {' / '.join(before)}\n" if before else "") + f"질문: {q}"
        t = time.perf_counter()
        try:
            r = self.cl.messages.create(model=self.model, max_tokens=8000, system=self.system, messages=[{"role": "user", "content": user}],
                                        output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": SCHEMA}})
        except anthropic.APIStatusError as err:
            msg = err.body.get("error", {}).get("message", "") if isinstance(err.body, dict) else ""
            print("오류", err.status_code, type(err).__name__, msg[:200])
            return row | {"멈춤": f"{err.status_code} {type(err).__name__}", "초": round(time.perf_counter() - t, 2)}
        except anthropic.APIConnectionError as err:
            return row | {"멈춤": type(err).__name__, "초": round(time.perf_counter() - t, 2)}
        u = r.usage
        tok = (u.input_tokens, u.output_tokens, u.cache_read_input_tokens or 0, u.cache_creation_input_tokens or 0)
        cost = sum(a * b for a, b in zip(tok, PRICE[self.model])) / 1e6
        self.spent += cost
        row |= {"초": round(time.perf_counter() - t, 2), "토큰": tok, "달러": cost}
        if r.stop_reason != "end_turn":
            return row | {"멈춤": r.stop_reason}
        try:
            return row | {"나온 것": json.loads([b.text for b in r.content if b.type == "text"][-1])}
        except (json.JSONDecodeError, IndexError):
            return row | {"멈춤": "JSON이 아님"}


def main(go):
    items = json.loads((HERE / go["문항"]).read_text(encoding="utf-8"))["문항"]
    jobs = [(it["번호"], n, it["질문"][:n], q) for it in items for n, q in enumerate(it["질문"])]
    for model in go["모델"]:
        run = Run(model, go["생각"], go["오늘"], go["상한 달러"])
        first = run.one(jobs[0])  # 앞글을 캐시에 넣고 나서 나머지를 함께 보낸다
        with ThreadPoolExecutor(4) as pool:
            rows = [first, *pool.map(run.one, jobs[1:])]
        sec = [r["초"] for r in rows if r["나온 것"]]
        tok = [sum(r["토큰"][i] for r in rows if "토큰" in r) for i in range(4)]
        out = {"모델": model, "생각": go["생각"], "달러": round(run.spent, 5), "토큰": dict(zip(("입력", "출력", "캐시 읽기", "캐시 쓰기"), tok)), "번역": rows}
        (HERE / "out").mkdir(exist_ok=True)
        (HERE / "out" / f"{go['이름']}-{model}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(model, "물음", len(jobs), "됨", len(sec), "멈춤", sorted({r["멈춤"] for r in rows if "멈춤" in r}), f"달러 {run.spent:.5f}", "토큰", tok,
              "초 가운데", statistics.median(sec) if sec else None, "느린 것", sorted(sec)[int(len(sec) * .95)] if sec else None)


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
