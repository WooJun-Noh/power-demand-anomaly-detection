"""두 가지 쓰는 법을 견준다. GitHub Actions에서만 돈다(ai-try.yml). 기록에는 셈한 숫자만 찍는다.

- 번역: 모델이 질문을 아는 질문으로 바꾸고, 바꾼 질문의 답을 보인다(translate.py의 앞글 그대로).
- 검사: 먼저 지금 규칙으로 답을 내고, 모델이 그 답이 물은 것에 맞는지 본다. 맞으면 그대로, 아니면 바꿔 묻고 그 답을 다시 본다. 세 번 안에 못 맞추면 답하지 못한다고 말한다.

답은 모두 사이트의 계산(tests/say.py)이 낸다. 채점은 Claude Opus 5.6이 미리 적어 둔 기준으로 하고, 사람이 읽은 것과 얼마나 같은지는 따로 견준다.

    python tests/ai_try/bench.py <go.json>
"""

import json
import statistics
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import say  # noqa: E402

from translate import SCHEMA, SYSTEM  # noqa: E402

PRICE = {"claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125), "claude-sonnet-5-6": (2.0, 10.0, 0.10, 2.50), "claude-opus-5-6": (4.0, 20.0, 0.20, 5.0)}
LOCK = threading.Lock()
KINDS = ["맞음", "답 못 함", "밝히고 다른 답", "말없이 다른 답"]

PART = SYSTEM[SYSTEM.index("## 아는 질문"):SYSTEM.index("## 지킬 것")]
CHECK = """당신은 데이터 분석 프로그램의 검사원입니다. 프로그램은 정해진 규칙으로 질문을 읽고 공공데이터로 숫자를 계산합니다. 규칙이 질문을 잘못 읽으면 다른 것에 답하면서 맞게 답한 것처럼 보일 때가 있습니다. 당신은 사용자의 질문과 프로그램이 낸 답을 견주어 그 답을 보여도 되는지 정하고, 안 되면 프로그램이 알아들을 질문으로 바꿔 줍니다. 직접 답하거나 숫자를 만들지 않습니다.

""" + PART.replace("- 까닭이나 원리, 일반 상식을 글로 설명하지 못합니다. 위의 보기에 있는 것만 답합니다.", "- 까닭이나 원리, 일반 상식을 글로 설명하지 못합니다.\n- 위의 보기는 일부입니다. 프로그램이 이미 값을 내어 답했다면 그 자료와 분석은 있는 것입니다.") + """
## 정하는 법
- 「보임」: 답이 물은 것에 맞습니다. 물은 지역, 때, 대상, 숫자, 비교, 「가장」 같은 조건을 썼거나, 못 쓴 조건을 답이 스스로 밝혔고 그래도 물은 것에 쓸모 있는 답입니다. 지역을 말하지 않아 전국이나 한 지역으로 답하고 그렇게 밝힌 것, 올해 자료가 없어 지난해로 답하고 그렇게 밝힌 것도 맞습니다. 표현이 조금 어색해도 내용이 맞으면 보입니다.
- 「바꿔 묻기」: 답이 다른 것에 답했거나, 조건을 말없이 뺐거나, 알아듣지 못해 거절했는데, 바꿔 물으면 될 것 같습니다. 앞에서 해 본 질문과 다르게 바꿉니다.
- 「답 못 함」: 필요한 자료나 분석이 없거나, 원리나 상식을 물은 것이라 바꿔 물어도 되지 않습니다. 프로그램이 이미 까닭을 밝히며 거절했고 그 까닭이 맞을 때도 여기에 넣습니다.
- 답에 없는 것을 있다고 하지 않습니다. 비슷한 주제의 다른 질문으로 바꾸지 않습니다.
- 앞에서 나눈 질문이 있으면 앞의 지역과 대상, 조건을 이어받아야 맞는 답입니다.

## 내놓는 것
- 정함: 위의 셋 가운데 하나입니다.
- 어긋난 것: 답이 쓰지 않았거나 다르게 쓴 조건입니다. 없으면 빈 목록입니다.
- 질문들: 「바꿔 묻기」일 때 프로그램에 넣을 질문입니다. 아니면 빈 목록입니다.
- 알릴 말: 답이 밝히지 않은 어긋난 조건이 남았거나 「답 못 함」일 때 사용자에게 보일 한 문장입니다. 존댓말로 적고 숫자나 사실을 지어내지 않습니다. 필요 없으면 빈 글입니다."""
CHECK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["정함", "어긋난 것", "질문들", "알릴 말"], "properties": {
    "정함": {"type": "string", "enum": ["보임", "바꿔 묻기", "답 못 함"]}, "어긋난 것": {"type": "array", "items": {"type": "string"}},
    "질문들": {"type": "array", "items": {"type": "string"}}, "알릴 말": {"type": "string"}}}

JUDGE = """한국어 질문에 데이터 분석 서비스가 보인 답을 채점합니다. 미리 적어 둔 「맞는 답」의 기준대로만 봅니다. 답의 숫자가 사실인지는 따지지 않고, 물은 것에 답했는지만 봅니다.

네 가지 가운데 하나를 고릅니다.
- 「맞음」: 기준을 채웠습니다. 갈래가 「둘」이면 값으로 답했거나, 그 자료나 셈이 없어 답하지 못한다고 밝힌 것도 맞습니다. 갈래가 「못」이면 못 한다고 밝혀야 맞습니다. 물은 것에 답하면서 군더더기나 어색한 말이 붙은 것은 맞습니다.
- 「답 못 함」: 갈래가 「답」인데 거절했거나, 되묻기만 했거나, 답하지 못한다고 했습니다.
- 「밝히고 다른 답」: 물은 조건을 빼거나 바꾸고 다른 것에 답했지만, 무엇을 못 넣었는지 답에 적혀 있습니다.
- 「말없이 다른 답」: 물은 것과 다른 것에 답했거나 조건을 뺐는데 그렇다고 밝히지 않았습니다.
질문이 둘이면 이어진 대화입니다. 둘을 함께 보고, 하나라도 틀리면 틀린 쪽으로 고릅니다. 지역이나 때가 질문에 없어서 답이 스스로 정하고 밝힌 것은 틀린 것이 아닙니다."""
JUDGE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["까닭", "채점"], "properties": {"까닭": {"type": "string"}, "채점": {"type": "string", "enum": KINDS}}}


WRITE = """한국어로 묻는 데이터 분석 서비스를 시험할 질문과 정답 기준을 짓습니다. 질문을 짓는 사람은 이 서비스가 어떻게 답하는지 본 적이 없습니다.

""" + PART + """
## 짓는 법
- 아래에 적는 사람이 실제로 휴대폰에 적을 법한 말로 짓습니다. 위의 아는 질문을 옮기거나 낱말만 바꾸지 않습니다. 말투, 길이, 조건의 수를 고루 섞습니다. 사투리나 맞춤법이 틀린 말도 조금 넣습니다.
- 갈래 「답」은 위의 자료로 답할 수 있어 거절하면 틀린 것, 「둘」은 값으로 답하거나 그 자료나 셈이 없다고 밝히면 둘 다 맞는 것, 「못」은 자료가 없어 못 한다고 밝혀야 맞는 것입니다. 스무 개 가운데 「답」 열넷, 「둘」 넷, 「못」 둘쯤으로 합니다.
- 스무 개 가운데 셋은 두 번 이어 묻는 것입니다. 둘째 질문은 앞의 지역이나 대상을 말하지 않고 이어받아야 뜻이 통하게 짓습니다. 나머지는 질문이 하나입니다.
- 지킬 조건에는 답이 꼭 써야 하는 지역, 때, 대상, 숫자를 적고, 맞는 답에는 무엇을 말해야 맞는지를 한 문장으로 적습니다. 숫자 값은 적지 않습니다."""
WRITE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["문항"], "properties": {"문항": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["질문", "갈래", "지킬 조건", "맞는 답"], "properties": {
        "질문": {"type": "array", "items": {"type": "string"}}, "갈래": {"type": "string", "enum": ["답", "둘", "못"]}, "지킬 조건": {"type": "string"}, "맞는 답": {"type": "string"}}}}}}
WHO = ["집을 알아보는 신혼부부와 혼자 사는 대학생", "주식과 금리, 환율을 챙겨 보는 직장인", "아이를 키우는 부모와 부모님을 모시는 사람", "가게를 하거나 차리려는 자영업자와 공장에서 전기를 쓰는 사람", "여행과 나들이, 출퇴근 날씨가 궁금한 사람과 나이 드신 분"]


class Stop(RuntimeError):
    pass


class Model:
    cl, spent, cap = None, Counter(), 0.0

    def __init__(self, model, effort, system, schema):
        self.model, self.effort, self.schema = model, effort, schema
        self.system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]

    def ask(self, user):
        """(나온 것, 초, 달러). 상한에 닿으면 Stop."""
        for left in (1, 0):  # 형식이 어긋난 답은 한 번만 다시 묻는다
            if sum(Model.spent.values()) >= Model.cap:
                raise Stop("비용 상한")
            t = time.perf_counter()
            r = Model.cl.messages.create(model=self.model, max_tokens=16000, system=self.system, messages=[{"role": "user", "content": user}],
                                         output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": self.schema}})
            sec, u, p = time.perf_counter() - t, r.usage, PRICE[self.model]
            cost = (u.input_tokens * p[0] + u.output_tokens * p[1] + (u.cache_read_input_tokens or 0) * p[2] + (u.cache_creation_input_tokens or 0) * p[3]) / 1e6
            with LOCK:
                Model.spent[self.model] += cost
            if r.stop_reason == "end_turn":
                try:
                    return json.loads([b.text for b in r.content if b.type == "text"][-1]), sec, cost
                except (json.JSONDecodeError, IndexError):
                    pass
            if not left:
                raise Stop(f"형식 {r.stop_reason}")


MADE = {}


def engine(q, before=""):
    with LOCK:  # 사이트의 계산은 한 번에 하나씩만 돈다
        if (q, before) not in MADE:
            try:
                r = say.say(q, before)
                MADE[q, before] = (bool(r.get("됨")), " ".join(str(r.get("답", "")).split()))
            except Exception as err:  # noqa: BLE001
                MADE[q, before] = (False, f"[오류] {type(err).__name__}")
        return MADE[q, before]


def told(before, q):
    return (f"앞에서 나눈 질문: {' / '.join(before)}\n" if before else "") + f"질문: {q}"


def by_rules(go, m, before, q):
    return {"보인 것": engine(q, before[-1] if before else "")[1], "길": ["규칙"], "초": 0, "달러": 0}


def by_translate(go, m, before, q):
    t, sec, cost = m.ask(f"오늘은 {go['오늘']}입니다.\n{told(before, q)}")
    shown = [engine(x)[1] for x in t["질문들"][:3]] if t["할 일"] == "번역" else []
    return {"보인 것": "\n".join(filter(None, [t["알릴 말"], *shown])), "길": [t["할 일"], *t["질문들"]], "초": sec, "달러": cost}


def by_check(go, m, before, q):
    tried, sec, cost, now, front = [], 0, 0, [q], ""
    for n in range(3):
        got = [engine(x) for x in now[:3]]
        tried.append((now, got))
        log = "\n".join(f"[{i}번째] 프로그램에 넣은 질문: {x}\n{'답' if ok else '거절'}: {a[:700]}" for i, (qs, gs) in enumerate(tried, 1) for x, (ok, a) in zip(qs, gs))
        t, s, c = m.ask(f"오늘은 {go['오늘']}입니다.\n{told(before, q)}\n\n{log}\n\n마지막 답을 보고 정해 주세요." + (" 더는 바꿔 물을 수 없으니 「보임」이나 「답 못 함」만 고르세요." if n == 2 else ""))
        sec, cost, front = sec + s, cost + c, t["알릴 말"]
        if t["정함"] != "바꿔 묻기" or not t["질문들"]:
            break
        now = t["질문들"]
    good = t["정함"] == "보임"
    shown = [a for _, a in tried[-1][1]] if good else []
    return {"보인 것": "\n".join(filter(None, [front or ("" if good else "이 질문에는 답하지 못합니다."), *shown])), "길": [t["정함"], *[" / ".join(x) for x, _ in tried]], "초": sec, "달러": cost}


WAYS = {"규칙": by_rules, "번역": by_translate, "검사": by_check}


def main(go):
    Model.cl, Model.cap = anthropic.Anthropic(timeout=120, max_retries=4), go["상한 달러"]
    say.web.start(*(say.get(p) for p in ("ask/pack.json", "dashboard/nation.json", "dashboard/market.json", "ask/places.json")))
    if go.get("짓기") and not (HERE / go["문항"]).exists():
        pen = Model("claude-opus-5-6", "medium", WRITE.replace("{menu}", (HERE / "menu2.txt").read_text(encoding="utf-8").strip()), WRITE_SCHEMA)
        made = [x for who in WHO for x in pen.ask(f"오늘은 {go['오늘']}입니다. 적는 사람: {who}. 질문 스무 개를 지어 주세요.")[0]["문항"]]
        (HERE / go["문항"]).write_text(json.dumps({"지은이": "Claude Opus 5.6. 답을 보지 않고 지음", "문항": [{"번호": i} | x for i, x in enumerate(made, 1)]}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    items = json.loads((HERE / go["문항"]).read_text(encoding="utf-8"))["문항"]
    menu = {k: (HERE / f).read_text(encoding="utf-8").strip() for k, f in (("번역", "menu.txt"), ("검사", "menu2.txt"))}
    out = []
    for way, model, effort, times in go["견줄 것"]:
        m = None if way == "규칙" else Model(model, effort, {"번역": SYSTEM, "검사": CHECK}[way].replace("{menu}", menu[way]), {"번역": SCHEMA, "검사": CHECK_SCHEMA}[way])

        def one(job):
            it, turn = job
            row = {"쓰는 법": way, "모델": model, "생각": effort, "번호": it["번호"], "회": turn, "차례": []}
            try:
                for n, q in enumerate(it["질문"]):
                    row["차례"].append(WAYS[way](go, m, it["질문"][:n], q))
            except (Stop, anthropic.APIStatusError, anthropic.APIConnectionError) as err:
                row["멈춤"] = f"{type(err).__name__} {getattr(err, 'status_code', err)}"[:80]
            return row

        jobs = [(it, t) for t in range(times) for it in items]
        rows = [one(jobs[0])]
        with ThreadPoolExecutor(6) as pool:
            rows += pool.map(one, jobs[1:])
        out += rows
        sec = sorted(x["초"] for r in rows for x in r["차례"])
        print(way, model, effort, "줄", len(rows), "멈춤", Counter(r["멈춤"] for r in rows if "멈춤" in r), "한 물음에 달러", round(statistics.mean(x["달러"] for r in rows for x in r["차례"]), 6),
              "초 가운데", round(statistics.median(sec), 2), "느린 5%", round(sec[int(len(sec) * .95)], 2), flush=True)
    grade = Model(go.get("채점 모델", "claude-opus-5-6"), "low", JUDGE, JUDGE_SCHEMA)
    by = {it["번호"]: it for it in items}

    def shown(r):
        it = by[r["번호"]]
        return f"오늘: {go['오늘']}\n갈래: {it['갈래']}\n지킬 조건: {it['지킬 조건']}\n맞는 답: {it['맞는 답']}\n\n" + "\n\n".join(f"질문: {q}\n답: {x['보인 것'][:900]}" for q, x in zip(it["질문"], r["차례"]))

    need = list(dict.fromkeys(shown(r) for r in out if "멈춤" not in r))

    def judge(text):
        try:
            return grade.ask(text)[0]
        except (Stop, anthropic.APIStatusError, anthropic.APIConnectionError) as err:
            return {"채점": "", "까닭": type(err).__name__}

    first = {need[0]: judge(need[0])}
    with ThreadPoolExecutor(6) as pool:
        marks = first | dict(zip(need[1:], pool.map(judge, need[1:])))
    for r in out:
        r["채점"] = marks.get(shown(r), {"채점": "", "까닭": "멈춤"})
    for key in dict.fromkeys((r["쓰는 법"], r["모델"], r["생각"], r["회"]) for r in out):
        rows = [r for r in out if (r["쓰는 법"], r["모델"], r["생각"], r["회"]) == key]
        print(*key, dict(Counter(r["채점"]["채점"] for r in rows)))
    print("채점한 답", len(need), "쓴 달러", {k: round(v, 4) for k, v in Model.spent.items()}, "합", round(sum(Model.spent.values()), 4))
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / f"{go['이름']}.json").write_text(json.dumps({"쓴 달러": Model.spent, "줄": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def count(go):
    """캐시가 비어 있을 때 한 물음이 얼마인지 셈하려고 앞글의 토큰 수를 센다. 세는 것은 돈이 들지 않는다."""
    cl, text = anthropic.Anthropic(), CHECK.replace("{menu}", (HERE / "menu2.txt").read_text(encoding="utf-8").strip())
    for model in PRICE:
        n = [cl.messages.count_tokens(model=model, system=s, messages=[{"role": "user", "content": "가"}]).input_tokens for s in (text, "가")]
        print("앞글 토큰", model, n[0] - n[1], flush=True)


if __name__ == "__main__":
    got = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for one in got if isinstance(got, list) else [got]:
        count(one) if one.get("세기") else main(one)
