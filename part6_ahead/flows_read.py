"""기사 제목이 어느 흐름(flows.py)의 이야기이고 그 흐름이 강해진다는 말인지 약해진다는 말인지 나눈다. 회사마다 어느 흐름에 영향받는지도 읽는다.

제목 천만 개를 모두 AI에게 읽히면 돈이 많이 든다. 그래서 flows.py의 낱말로 후보를 넓게 잡고, 흐름마다 후보 몇백 개만 Claude에게 읽혀 「정말 그 흐름의 이야기인가, 어느 쪽인가」를 묻는다(teach). 그 답으로 작은 분류기를 배워(learn) 나머지와 앞으로 나올 기사를 돈 들이지 않고 나눈다(sort).
한 번에 한 흐름만 묻는다. 흐름 133가지를 늘어놓고 번호로 고르게 했더니 엉뚱한 번호를 자주 적었다(2027-01-02, 8천 개로 시험).
흐름을 더하면 새 흐름의 후보만 더 읽히고 다시 배우면 된다. 이미 읽힌 것은 다시 읽히지 않는다. 목록에 없는 흐름은 hunt가 찾는다.

    python -m part6_ahead.flows_read teach --titles 폴더 --out 폴더 --each 200 --dollars 6     # lessons.parquet. 돈이 든다
    python -m part6_ahead.flows_read hunt --titles 폴더 --out 폴더 --plain 20000 --dollars .3   # missing.parquet: 목록에 없는 흐름의 이름. 돈이 든다
    python -m part6_ahead.flows_read grow --titles 폴더 --out 폴더 --more more.json --dollars .5   # hunt가 찾은 이름에서 새 흐름을 정해 목록에 더한다. 돈이 든다
    python -m part6_ahead.flows_read links --about 폴더 --out 폴더 --dollars 3                # ties.parquet: 회사 × 흐름. 돈이 든다
    python -m part6_ahead.flows_read learn --out 폴더                                        # sorter.joblib
    python -m part6_ahead.flows_read sort --titles 폴더 --out 폴더                            # flow_말_연월.parquet(제목마다), days_말_연월.parquet(날 × 흐름), towns_ko_연월.parquet(날 × 시군구 × 흐름)

주가나 집값이 어떻게 될지는 묻지 않는다. 지난 기사라면 모델이 그 뒤를 이미 알 수 있어 시험이 거짓으로 좋아진다. 제목과 글에 적힌 것만 나누게 한다.
"""

import argparse
import json
import re
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from .flows import HOME, NAMES, F, near

MODELS = {"haiku": ("claude-haiku-5-5", (.05, .25)), "think": ("claude-haiku-5-5", (.05, .25)), "sonnet": ("claude-sonnet-5-6", (1., 5.))}  # think는 Haiku가 생각하고 답하게 한 것. 묶음으로 보낼 때 백만 토큰에 몇 달러(넣는 것, 나오는 것)
SIZE, MOST = 50, 4
TABLE = "\n".join(f"- {k}: {v[1]} (영향받는 곳: {v[2]})" for k, v in F.items())
SIGNS = {"+": 1, "-": -1, "=": 0, "x": 9}  # 9는 그 흐름의 이야기가 아니라는 뜻


def about(k):
    """한 흐름만 묻는 글."""
    _, means, who = F[k][:3]
    return f"""기사 제목마다 「{k}」라는 흐름의 이야기인지, 그렇다면 그 흐름이 어느 쪽으로 움직인다고 전하는지 나누십시오.

- 흐름: {k}
- 이 흐름이 「강해진다」는 것의 뜻: {means}
- 이 흐름에 영향받는 곳: {who}

제목마다 번호 뒤에 기호 하나를 붙여 답하십시오.
+ 강해지는 쪽의 소식(「{means}」 쪽으로 움직였거나 그렇게 될 일이 생김)
- 약해지는 쪽의 소식(그 반대로 움직였거나 그렇게 될 일이 생김)
= 이 흐름의 이야기이지만 어느 쪽인지 갈리거나 제목만으로 알 수 없음
x 낱말만 같고 이 흐름의 이야기가 아님(사람 · 연예 · 운동 경기, 한 회사의 홍보, 다른 뜻의 낱말)

뒤에 어떻게 됐는지 아는 것은 쓰지 말고 제목에 적힌 것만 보십시오. 기사가 좋은 소식인지 나쁜 소식인지가 아니라 흐름의 쪽을 적습니다.
번호를 빠뜨리지 말고 제목 하나에 답 하나씩 적으십시오. 보기: ["1+", "2x", "3-", "4="]"""


HUNT = f"""기사 제목들을 읽고, 여러 회사의 주가나 집값에 영향을 줄 만한 세상의 변화인데 아래 목록의 어느 것에도 들지 않는 것을 찾으십시오.

이미 있는 흐름: {" · ".join(F)}

- 그런 제목만 「번호:흐름 이름」으로 답합니다. 이름은 그 기사 하나가 아니라 같은 종류의 기사를 모두 묶을 수 있게 짧게 짓습니다.
- 있는 흐름에 조금이라도 들어가면 적지 않습니다. 사람 · 사건 · 연예 · 운동 경기, 한 회사나 한 기관만의 소식, 지역 행사도 적지 않습니다.
- 대부분의 묶음에는 하나도 없습니다. 없으면 빈 목록으로 답하십시오.

보기: 「결혼식장 부족에 예식 비용 급등」이 3번이면 ["3:결혼과 예식 비용"]"""
KINDS = ["사실", "전망", "주장", "자극", "그 밖"]
KIND = """기사 제목마다 그 제목이 무엇을 전하는지 다섯 가지로 나누십시오. 맞는 말인지가 아니라 어떤 꼴의 글인지를 봅니다.

1 사실: 이미 일어난 일, 정부 · 기관 · 회사가 정했거나 발표한 것, 잰 수치를 전함. 말투가 밋밋하지 않아도 무슨 일이 일어났는지 또렷하면 사실입니다.
2 전망: 앞으로 어떻게 될지에 대한 예상, 가능성, 분석, 목표주가, 「~할 듯」 「~하나」 「~올까」.
3 주장: 정치인 · 단체 · 업계 · 글쓴이가 요구하거나 비판하거나 편드는 말. 사설과 칼럼, 누가 그렇게 말했다는 것이 전부인 제목.
4 자극: 무슨 일인지 알려 주지 않고 겁 · 욕심 · 화 · 궁금증을 부추기거나, 한 사람의 일이나 작은 일을 세상이 다 그런 것처럼 부풀린 것. 「충격」 「난리 났다」 「지금 안 사면」 같은 것.
5 그 밖: 홍보, 행사, 사람 소식, 생활 정보, 운동 경기, 연예.

둘에 걸치면 제목에서 더 큰 몫을 차지하는 쪽으로 답합니다. 일어난 일을 자극적인 말로 전한 것은, 일이 또렷하면 1이고 일이 가려져 있으면 4입니다.
번호를 빠뜨리지 말고 제목 하나에 「번호:답」 하나씩 적으십시오. 보기: ["1:1", "2:3", "3:5"]"""
LINK = f"""상장회사가 사업보고서에 적은 사업 내용을 읽고, 아래 흐름 가운데 그 회사의 벌이를 실제로 움직일 만한 것을 고르십시오. 이름 뒤의 말은 그 흐름이 「강해진다」는 것의 뜻입니다.

{TABLE}

답마다 근거 · 흐름 · 세기를 적으십시오.
- 근거: 그렇게 본 까닭이 되는 낱말이나 구절을 글에서 그대로 옮깁니다(5~30자). 글에 없는 말을 지어내지 않습니다. 근거를 먼저 찾고, 그것에 맞는 흐름을 고릅니다.
- 흐름: 위 목록의 이름.
- 세기: 그 흐름이 강해질 때 이 회사의 벌이가 좋아지면 양수, 나빠지면 음수. 회사의 매출 대부분이 달렸으면 3, 꽤 달렸으면 2, 조금이면 1.
- 센 것부터, 많아야 여덟 개. 근거가 뚜렷한 것이 두셋뿐이면 두셋만 적습니다. 그 흐름의 이야기와 상관없는 회사라는 뜻으로 적지 마십시오.
- 모든 회사에 해당하는 말(경기, 증시)은 유난히 크게 달린 회사에만 적습니다.
- 파는 것, 손님의 업종, 쓰는 원료와 전기, 수출하는 나라, 빚, 정부 규제를 차례로 따져 봅니다.
- 글이 적힌 뒤에 그 회사에 생긴 일은 쓰지 마십시오.

보기: 글에 「반도체 메모리 검사장비를 제조」라고 있으면 근거 「메모리 검사장비」, 흐름 「메모리 값」, 세기 3"""
SHAPE = {"type": "json_schema", "schema": {"type": "object", "properties": {"답": {"type": "array", "items": {"type": "string"}}}, "required": ["답"], "additionalProperties": False}}

LINKED = {"type": "json_schema", "schema": {"type": "object", "properties": {"답": {"type": "array", "items": {"type": "object", "properties": {"근거": {"type": "string"}, "흐름": {"type": "string", "enum": list(F)}, "세기": {"type": "integer", "enum": [-3, -2, -1, 1, 2, 3]}}, "required": ["근거", "흐름", "세기"], "additionalProperties": False}}}, "required": ["답"], "additionalProperties": False}}


def params(system, text, room, shape=SHAPE, who="haiku"):
    system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]  # 묶음마다 같은 말이라 한 번만 제값을 낸다
    calm = {"thinking": {"type": "disabled"}} if who == "haiku" else {}  # Sonnet 5.6은 생각하기를 끌 수 없다
    return {"model": MODELS[who][0], "max_tokens": room if calm else room + 6000, "system": system, **calm, "messages": [{"role": "user", "content": text}], "output_config": {"effort": "medium" if who == "think" else "low", "format": shape}}


def ask(todo, dollars, out_tokens, wait=150):
    """{이름: params} → {이름: 답의 목록}. 들 돈을 먼저 어림해 dollars를 넘으면 보내지 않는다."""
    import anthropic
    client, PRICE = anthropic.Anthropic(), dict(MODELS.values())[next(iter(todo.values()))["model"]]
    some = list(todo.values())[:: max(len(todo) // 5, 1)][:5]
    tokens = np.mean([client.messages.count_tokens(**{k: v for k, v in p.items() if k != "max_tokens"}).input_tokens for p in some])
    guess = len(todo) * (tokens * PRICE[0] + out_tokens * PRICE[1]) / 1e6
    print(f"묶음 {len(todo)}개, 하나에 {tokens:.0f}토큰, 들 돈 {guess:.2f}달러쯤", flush=True)
    if guess > dollars:
        raise SystemExit("정한 금액을 넘어 보내지 않음")
    batch = client.messages.batches.create(requests=[{"custom_id": k, "params": p} for k, p in todo.items()])
    print("묶음 번호", batch.id, flush=True)
    until = time.time() + wait * 60
    while batch.processing_status != "ended":
        if time.time() > until:
            client.messages.batches.cancel(batch.id)
            raise SystemExit("기다리는 시간을 넘어 멈춤")
        time.sleep(20)
        batch = client.messages.batches.retrieve(batch.id)
    got, paid, lost = {}, 0, 0
    for r in client.messages.batches.results(batch.id):
        if r.result.type != "succeeded":
            lost += 1
            continue
        m = r.result.message
        u = m.usage
        paid += ((u.input_tokens + 2 * (u.cache_creation_input_tokens or 0) + .1 * (u.cache_read_input_tokens or 0)) * PRICE[0] + u.output_tokens * PRICE[1]) / 1e6
        try:
            got[r.custom_id] = json.loads(next(b.text for b in m.content if b.type == "text"))["답"] if m.stop_reason == "end_turn" else None
        except (ValueError, KeyError, StopIteration):
            lost += 1
    print(f"받은 묶음 {len(got)}개, 못 쓴 묶음 {lost}개, 쓴 돈 {paid:.2f}달러", flush=True)
    return got


# ── 본보기 뽑기와 읽히기 ─────────────────────────────

def sample(folder, lang, each, plain, old, seed=0):
    """(흐름마다 each개씩의 후보, 아무 흐름에도 안 걸린 plain개). 달마다 고르게 뽑고, 그 흐름으로 이미 읽힌 제목은 뺀다."""
    files, r, got, none = sorted(Path(folder).glob(f"{lang}_*.parquet")), np.random.default_rng(seed), [], []
    had = old[old["말"] == lang]
    done, seen = had["흐름"].value_counts(), set(had["제목"] + "|" + had["흐름"])
    want = {k: max(each - int(done.get(k, 0)), 0) for k in NAMES}
    for f in files if any(want.values()) or plain else []:
        d = pd.read_parquet(f, columns=["때", "제목"]).drop_duplicates("제목")
        d = d.sample(min(len(d), 40000), random_state=seed).reset_index(drop=True)
        d["흐름"] = [near(t, lang) for t in d["제목"]]
        no = d[d["흐름"].str.len() == 0]
        none.append(no.sample(min(len(no), plain // len(files) + 1), random_state=seed)[["때", "제목"]])
        x = d.explode("흐름").dropna(subset=["흐름"])
        x = x[~(x["제목"] + "|" + x["흐름"]).isin(seen)]
        for k, g in x.groupby("흐름"):
            n = want[k] / len(files) * 1.2
            n = int(n) + (r.random() < n % 1)
            if n:
                got.append(g.sample(min(len(g), n), random_state=seed))
    empty = pd.DataFrame(columns=["때", "제목", "흐름"])
    return (pd.concat(got, ignore_index=True) if got else empty).assign(말=lang), (pd.concat(none, ignore_index=True) if none else empty[["때", "제목"]])


def parse(answers, n):
    """「3+」 꼴의 답 n개 → 부호들. 못 읽은 것은 None. 많이 빠뜨린 답은 번호가 밀렸을 수 있어 모두 버린다."""
    at = {int(m[1]): SIGNS[m[2].lower()] for a in answers or [] if (m := re.fullmatch(r"\s*(\d+)\s*[:.]?\s*([+\-=xX])\s*", a))}
    return [at.get(i) for i in range(1, n + 1)] if len(at) >= n * .9 and max(at, default=0) <= n else [None] * n


def listed(titles):
    return f"제목 {len(titles)}개입니다.\n\n" + "\n".join(f"{n}. {' '.join(t.split())}" for n, t in enumerate(titles, 1))


def again(out, dollars, who, flows=()):
    """이미 읽힌 제목을 다른 모델에게 다시 읽혀 얼마나 같은지 본다. Haiku가 생각 없이 답하면 「금리가 내린다」를 「강해진다」로 적는 일이 잦고(287개 가운데 Sonnet과 부호까지 같은 것 60%, 거꾸로 9%), 생각하고 답하면(think) 77%, 3%다. 어느 쪽이 맞는지는 again_모델.parquet를 눈으로 읽고 정한다."""
    d = pd.read_parquet(Path(out) / "lessons.parquet")
    d = d[d["흐름"].isin(flows)] if flows else d
    parts = {f"a{NAMES.index(k)}-{n}": g.iloc[n:n + SIZE] for k, g in d.groupby("흐름") for n in range(0, len(g), SIZE)}
    got = ask({c: params(about(g["흐름"].iat[0]), listed(g["제목"]), 900, who=who) for c, g in parts.items()}, dollars, SIZE * 8)
    new = pd.concat([g.assign(다시=parse(got.get(c), len(g))) for c, g in parts.items()], ignore_index=True).dropna(subset=["다시"]).astype({"다시": "int8"})
    new.to_parquet(Path(out) / f"again_{who}.parquet", compression="zstd", index=False)
    a, b = new["부호"], new["다시"]
    print("다시 읽은 제목", len(new), "흐름이 맞는지가 같은 비율", round(float(((a == 9) == (b == 9)).mean()), 3), "부호까지 같은 비율", round(float((a == b).mean()), 3))


def teach(titles, out, each, dollars, who="sonnet", langs=("ko", "en")):
    """lessons.parquet: (때, 제목, 말, 흐름, 부호). 부호 9는 아니라는 답이다."""
    f = Path(out) / "lessons.parquet"
    old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["때", "제목", "말", "흐름", "부호"])
    d = pd.concat([sample(titles, q, each if q == "ko" else each // 2, 0, old)[0] for q in langs], ignore_index=True)
    d = d.sample(frac=1, random_state=0)
    parts = {f"t{NAMES.index(k)}-{lang}-{n}": g.iloc[n:n + SIZE] for (k, lang), g in d.groupby(["흐름", "말"]) for n in range(0, len(g), SIZE)}
    got = ask({c: params(about(g["흐름"].iat[0]), listed(g["제목"]), 900, who=who) for c, g in parts.items()}, dollars, SIZE * (5 if who == "haiku" else 8))
    new = pd.concat([g.assign(부호=parse(got.get(c), len(g))) for c, g in parts.items()], ignore_index=True).dropna(subset=["부호"])
    new = pd.concat([old, new], ignore_index=True)[["때", "제목", "말", "흐름", "부호"]].astype({"부호": "int8"})
    new.to_parquet(f, compression="zstd", index=False)
    print("본보기", len(new), "그 흐름이 맞는 것", int((new["부호"] != 9).sum()))


def kinds(titles, out, n, dollars, who="think", langs=("ko", "en")):
    """kinds.parquet: (때, 제목, 말, 종류). 제목이 일어난 일을 전하는지, 전망 · 주장 · 자극인지 가르는 본보기. 반은 흐름에 걸린 제목, 반은 아무 제목."""
    f = Path(out) / "kinds.parquet"
    old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["때", "제목", "말", "종류"])
    got_ = []
    for lang, want in ((q, n if q == "ko" else n // 3) for q in langs):
        files = sorted(Path(titles).glob(f"{lang}_*.parquet"))
        for g in files:
            d = pd.read_parquet(g, columns=["때", "제목"]).drop_duplicates("제목")
            d = d[~d["제목"].isin(old["제목"])].sample(frac=1, random_state=len(old))
            each = want // len(files) // 2 + 1
            some = d.head(each * 12)
            got_ += [x.assign(말=lang) for x in (some[[bool(near(t, lang)) for t in some["제목"]]].head(each), d.tail(each))]
    d = pd.concat(got_, ignore_index=True).drop_duplicates("제목").sample(frac=1, random_state=0)
    parts = {f"k-{lang}-{i}": g.iloc[i:i + SIZE] for lang, g in d.groupby("말") for i in range(0, len(g), SIZE)}
    got = ask({c: params(KIND, listed(g["제목"]), 900, who=who) for c, g in parts.items()}, dollars, SIZE * 8)
    rows = []
    for c, g in parts.items():
        at = {int(m[1]): int(m[2]) - 1 for a in got.get(c) or [] if (m := re.fullmatch(r"\s*(\d+)\s*[:.]\s*([1-5])\s*", a))}
        if len(at) >= len(g) * .9 and max(at) <= len(g):
            rows.append(g.assign(종류=[at.get(i) for i in range(1, len(g) + 1)]))
    new = pd.concat([old, *rows], ignore_index=True).dropna(subset=["종류"]).astype({"종류": "int8"})
    new.to_parquet(f, compression="zstd", index=False)
    print("종류를 읽은 제목", len(new), {KINDS[k]: round(v, 3) for k, v in new["종류"].value_counts(normalize=True).items()})


def learn_kinds(out):
    """종류를 가르는 분류기. 다섯에 하나를 떼어 두고 잰다."""
    import joblib
    taught, made = pd.read_parquet(Path(out) / "kinds.parquet"), {}
    for lang, d in taught.groupby("말"):
        X, y, part = letters(d["제목"]), d["종류"].to_numpy(), pd.util.hash_pandas_object(d["제목"], index=False).to_numpy() % 5
        m = logit(X[part > 0], y[part > 0], 4)
        p, true = m.predict_proba(X[part == 0]), y[part == 0]
        g, fact = m.classes_[p.argmax(1)], p[:, list(m.classes_).index(0)] >= FACT
        note = {"본보기": len(d), "다섯을 맞힌 비율": round(float((g == true).mean()), 3), "사실이라고 한 것 가운데 사실": round(float((true[fact] == 0).mean()), 3), "사실 가운데 찾은 것": round(float(fact[true == 0].mean()), 3), "자극인데 사실이라고 한 것": round(float(fact[true == 3].mean()), 3)}
        print(lang, json.dumps(note, ensure_ascii=False), flush=True)
        made[lang] = {"분류기": logit(X, y, 4), "잰 값": note}
    joblib.dump(made, Path(out) / "kinds.joblib", compress=3)


def kind_of(titles, model):
    """(종류 번호, 사실일 확률)."""
    m, kind, fact = model["분류기"], [], []
    for n in range(0, len(titles), 20000):
        p = m.predict_proba(letters(titles[n:n + 20000]))
        kind.append(m.classes_[p.argmax(1)])
        fact.append(p[:, list(m.classes_).index(0)])
    return np.concatenate(kind).astype("int8"), np.concatenate(fact).astype("float32")


def hunt(titles, out, plain, dollars, size=80):
    """missing.parquet: (때, 제목, 이름). 아무 흐름에도 안 걸린 제목 가운데 세상의 변화로 보이는 것."""
    f = Path(out) / "missing.parquet"
    old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["때", "제목", "이름"])
    nothing = pd.DataFrame(columns=["제목", "말", "흐름"])
    d = pd.concat([sample(titles, lang, 0, n, nothing, seed=len(old))[1] for lang, n in (("ko", plain), ("en", plain // 4))], ignore_index=True)
    parts = {f"h{n}": d.iloc[n:n + size] for n in range(0, len(d), size)}
    got, rows = ask({c: params(HUNT, listed(g["제목"]), 900) for c, g in parts.items()}, dollars, 60), []
    for c, g in parts.items():
        for a in got.get(c) or []:
            if (m := re.match(r"\s*(\d+)\s*:\s*(.{2,40})$", a)) and 0 < int(m[1]) <= len(g) and m[2].strip() not in F and not re.search(r"없음|해당|아님|연예|정치|정당|재판|선거|골프|야구|축구", m[2]):
                rows.append((g["때"].iat[int(m[1]) - 1], g["제목"].iat[int(m[1]) - 1], m[2].strip()))
    new = pd.concat([old, pd.DataFrame(rows, columns=old.columns)], ignore_index=True).drop_duplicates("제목")
    new.to_parquet(f, compression="zstd", index=False)
    print("읽은 제목", len(d), "목록에 없다는 것", len(rows), "이름", len({r[2] for r in rows}))


NEW = {"이름": "string", "갈래": "string", "뜻": "string", "누가": "string", "우리말": "string", "영어": "string", "집값": "boolean"}
GROW = """세상의 흐름이 주가와 집값에 미치는 영향을 기사로 재고 있습니다. 지금 목록에 없는 흐름을 찾으려고, 어느 흐름에도 안 걸린 기사에서 다른 모델이 지은 이름들을 모았습니다. 이것을 읽고 목록에 새로 더할 흐름을 정하십시오.

더하는 기준
- 여러 회사의 주가나 여러 동네의 집값을 실제로 움직일 만하고, 몇 해 동안 기사가 되풀이해 나올 것.
- 지금 있는 흐름과 겹치지 않을 것. 겹치면 더하지 않습니다.
- 한 회사, 한 사건, 사람, 연예, 운동 경기는 더하지 않습니다.
- 더할 것이 없으면 빈 목록으로 답합니다. 많아도 여덟 가지까지.

흐름마다 적을 것
- 이름: 짧은 우리말. 갈래: 지금 있는 갈래 가운데 하나.
- 뜻: 그 흐름이 「강해진다」는 것이 무슨 뜻인지 한 줄. 누가: 영향받는 회사나 동네를 한 줄. 회사 이름은 적지 않습니다.
- 우리말 · 영어: 그 흐름의 기사 제목을 넓게 잡는 파이썬 정규식. 다른 뜻으로 흔히 쓰이는 낱말은 앞뒤 말과 함께 적습니다.
- 집값: 집값에도 영향을 주면 true."""


def grow(titles, out, more, dollars, model="claude-opus-5-6", price=(4, 20)):
    """hunt가 모은 이름을 읽고 새 흐름을 정해 more(FLOWS_MORE의 파일)에 더한다. 낱말이 너무 넓거나 좁거나 있는 흐름과 겹치는 것은 버린다."""
    import anthropic
    d = pd.read_parquet(Path(out) / "missing.parquet")
    text = "지금 목록\n" + "\n".join(f"- [{v[0]}] {k}: {v[1]}" for k, v in F.items()) + "\n\n안 걸린 기사에서 나온 이름과 제목\n" + "\n".join(f"- {r.이름} | {' '.join(r.제목.split())[:90]}" for r in d.tail(1500).itertuples())
    shape = {"type": "json_schema", "schema": {"type": "object", "properties": {"답": {"type": "array", "items": {"type": "object", "properties": {k: {"type": v} for k, v in NEW.items()}, "required": list(NEW), "additionalProperties": False}}}, "required": ["답"], "additionalProperties": False}}
    client = anthropic.Anthropic()
    ask_ = {"model": model, "system": GROW, "messages": [{"role": "user", "content": text}]}
    guess = (client.messages.count_tokens(**ask_).input_tokens * price[0] + 8000 * price[1]) / 1e6
    print(f"들 돈 {guess:.2f}달러쯤", flush=True)
    if guess > dollars:
        raise SystemExit("정한 금액을 넘어 보내지 않음")
    m = client.messages.create(**ask_, max_tokens=16000, output_config={"format": shape, "effort": "medium"})
    print(f"쓴 돈 {(m.usage.input_tokens * price[0] + m.usage.output_tokens * price[1]) / 1e6:.2f}달러", flush=True)
    if m.stop_reason != "end_turn":
        raise SystemExit(f"답이 온전하지 않음({m.stop_reason}). 다음에 다시")
    found = json.loads(next(b.text for b in m.content if b.type == "text"))["답"]
    some = pd.concat([pd.read_parquet(f, columns=["제목"]).sample(frac=.1, random_state=0) for f in sorted(Path(titles).glob("ko_*.parquet"))[-12:]])["제목"]
    old = json.loads(Path(more).read_text(encoding="utf-8")) if Path(more).exists() else []
    keep = fits(found, some.tolist())
    Path(more).write_text(json.dumps(old + keep, ensure_ascii=False, indent=1), encoding="utf-8")
    print("더한 흐름", [x["이름"] for x in keep], "버린 것", [x["이름"] for x in found if x not in keep])


def fits(found, titles):
    """새 흐름 가운데 쓸 수 있는 것: 정규식이 되고, 제목 만 개에 두 개는 걸리고 2%는 넘지 않고, 걸린 것의 절반 넘게가 이미 있는 흐름에 걸리지 않는 것."""
    keep = []
    for x in found:
        try:
            r, _ = re.compile(x["우리말"], re.IGNORECASE), re.compile(x["영어"], re.IGNORECASE)
        except re.error:
            continue
        hit = [t for t in titles if r.search(t)]
        known = sum(bool(near(t)) for t in hit[:300]) / max(len(hit[:300]), 1)
        if x["이름"] not in F and x["갈래"] in {v[0] for v in F.values()} and len(titles) * 2e-4 <= len(hit) <= len(titles) * .02 and known < .5 and x["영어"].strip():
            keep.append(x | {"수치": "기사"})
    return keep


def tied(answers, text):
    """답 가운데 근거가 정말 그 글에 있는 것만 [(흐름, 세기)]. 글에 없는 말을 댄 것은 지어낸 것으로 보고 버린다."""
    flat, got = re.sub(r"\W", "", text), {}
    for a in (answers or [])[:8]:
        why = re.sub(r"\W", "", a["근거"])
        bits = {why[n:n + 3] for n in range(max(len(why) - 2, 1))}
        if len(why) >= 2 and sum(b in flat for b in bits) >= .7 * len(bits):  # 옮기며 조사나 낱말 하나쯤 달라진 것은 봐준다
            got.setdefault(a["흐름"], a["세기"])
    return list(got.items())


def links(about, out, dollars, few=0, room=5000, who="think"):
    """사업보고서의 글마다 → ties.parquet: (코드, 해, 흐름, 세기에 부호를 붙인 값). few를 주면 그만큼만 고르게 뽑아 시험한다. 이은 것이 없는 회사는 흐름을 비워 두어 다시 읽히지 않는다."""
    d = pd.concat([pd.read_parquet(f).assign(해=int(f.stem.split("_")[1])) for f in sorted(Path(about).glob("about_*.parquet"))], ignore_index=True)
    d = d[d["글"].str.len() > 300].reset_index(drop=True)
    f = Path(out) / "ties.parquet"
    old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["코드", "해", "흐름", "세기"])
    d = d[~(d["코드"] + d["해"].astype(str)).isin(set(old["코드"] + old["해"].astype(str)))]
    d = d.sample(min(few, len(d)), random_state=0) if few else d
    got, rows, said_ = ask({f"c{r.코드}-{r.해}": params(LINK, r.글[:room], 1200, LINKED, who) for r in d.itertuples()}, dollars, 220), [], 0
    for r in d.itertuples():
        v = got.get(f"c{r.코드}-{r.해}")
        if v is not None:
            said_ += len(v)
            rows += [(r.코드, r.해, k, n) for k, n in tied(v, r.글[:room]) or [("", 0)]]
    new = pd.concat([old, pd.DataFrame(rows, columns=old.columns)], ignore_index=True).astype({"해": "int16", "세기": "int8"})
    new.to_parquet(f, compression="zstd", index=False)
    print("회사와 해", new.groupby(["코드", "해"]).ngroups, "이은 것", int((new["흐름"] != "").sum()), f"이번 답 {said_}개 가운데 근거가 글에 있는 것 {sum(r[2] != '' for r in rows)}개")


# ── 배운 분류기 ─────────────────────────────

BITS = 2 ** 18
NUMBER = {k: n for n, k in enumerate(NAMES)}
MIX = 2654435761  # 글자 조각 번호에 흐름 번호를 섞는 홀수


def letters(titles):
    """제목 → 글자 조각이 있는지를 담은 큰 표. 숫자는 0으로 바꿔 값이 아니라 꼴을 본다."""
    from sklearn.feature_extraction.text import HashingVectorizer
    ko = HashingVectorizer(analyzer="char_wb", ngram_range=(2, 4), n_features=BITS, alternate_sign=False, binary=True, norm="l2", dtype=np.float32)
    return ko.transform([re.sub(r"\d", "0", " ".join(str(t).lower().split())) for t in titles])


def crossed(X, flow):
    """글자 조각과, 글자 조각에 그 줄의 흐름을 섞은 것을 나란히. 「상승」이 흐름마다 다른 뜻일 수 있어서다."""
    from scipy import sparse
    k = np.repeat(np.asarray(flow, np.int64) + 1, np.diff(X.indptr))
    mixed = sparse.csr_matrix((X.data, ((X.indices.astype(np.int64) + k * 1000003) * MIX >> 8) % BITS, X.indptr), X.shape)
    return sparse.hstack([X, mixed], format="csr", dtype=np.float32)


def logit(X, y, C):
    from sklearn.linear_model import LogisticRegression
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return LogisticRegression(C=C, max_iter=300).fit(X, y)


LEAST = 40  # 흐름마다 본보기가 이만큼은 있어야 그 흐름만의 분류기를 둔다


def fit_yes(X, flow, yes, jobs=-1):
    """{흐름 번호: (무게, 치우침)}. 낱말에 걸린 후보 가운데 정말 그 흐름의 이야기인 것을 가린다. 모두 맞거나 모두 아니면 그 비율만 둔다."""
    from joblib import Parallel, delayed

    def one(k):
        q = flow == k
        y = yes[q]
        few = min(y.sum(), len(y) - y.sum())
        if len(y) < LEAST or few < 5:
            p = (y.sum() + 1) / (len(y) + 2)
            return k, None, float(np.log(p / (1 - p)))
        m = logit(X[q], y, 8)
        return k, m.coef_[0].astype(np.float32), float(m.intercept_[0])
    return {k: (w, b) for k, w, b in Parallel(jobs)(delayed(one)(k) for k in np.unique(flow))}


def yes_of(X, flow, made):
    """후보의 줄마다 정말 그 흐름일 확률."""
    p = np.zeros(len(flow), np.float32)
    for k in np.unique(flow):
        q = np.flatnonzero(flow == k)
        w, b = made.get(int(k), (None, 0.))
        p[q] = 1 / (1 + np.exp(-((X[q] @ w if w is not None else 0) + b)))
    return p


def learn(out):
    """말마다 「그 흐름이 맞는가」와 「어느 쪽인가」를 배운다. 다섯에 하나를 떼어 두고 재고, 모두로 다시 배운다."""
    import joblib
    taught = pd.read_parquet(Path(out) / "lessons.parquet")
    made, notes = {}, {}
    for lang, d in taught.groupby("말"):
        d = d.reset_index(drop=True)
        X, flow, sign = letters(d["제목"]), d["흐름"].map(NAMES.index).to_numpy(), d["부호"].to_numpy(int)
        yes, part = sign != 9, pd.util.hash_pandas_object(d["제목"], index=False).to_numpy() % 5
        a, b = part > 0, part == 0
        p = yes_of(X[b], flow[b], fit_yes(X[a], flow[a], yes[a]))
        guess, true = p >= .5, yes[b]
        q = b & yes
        m = logit(crossed(X[a & yes], flow[a & yes]), sign[a & yes], 6)
        s = m.predict(crossed(X[q], flow[q]))
        sure = (s != 0) & (sign[q] != 0)
        notes[lang] = {"본보기": len(d), "후보 가운데 맞는 비율": round(float(yes.mean()), 3), "맞는지를 맞힌 비율": round(float((guess == true).mean()), 3), "맞다고 한 것 가운데 맞은 비율": round(float((guess & true).sum() / max(guess.sum(), 1)), 3),
                       "있는 것 가운데 찾은 비율": round(float((guess & true).sum() / max(true.sum(), 1)), 3), "부호 셋을 맞힌 비율": round(float((s == sign[q]).mean()), 3), "강하다 · 약하다 가운데 거꾸로인 비율": round(float((s != sign[q])[sure].mean()), 3)}
        print(lang, json.dumps(notes[lang], ensure_ascii=False), flush=True)
        each = pd.DataFrame({"흐름": flow[b], "맞힘": guess == true, "맞는 것": true}).groupby("흐름").agg(["mean", "size"])
        each.index = [NAMES[k] for k in each.index]
        print(each["맞힘"].join(each["맞는 것"]["mean"].rename("맞는 비율")).sort_values("mean").head(15).round(2).to_string(), flush=True)
        made[lang] = {"흐름": fit_yes(X, flow, yes), "부호": logit(crossed(X[yes], flow[yes]), sign[yes], 6)}
    joblib.dump({"말": made, "잰 값": notes, "이름": NAMES}, Path(out) / "sorter.joblib", compress=3)


def split(titles, lang, sorter, size=20000):
    """제목들 → (줄, 흐름 번호, 확률, 부호 -1~1). 부호는 「강해진다」일 확률에서 「약해진다」일 확률을 뺀 것. 한 제목에 MOST가지까지."""
    m, out = sorter["말"][lang], []
    for n in range(0, len(titles), size):
        some = titles[n:n + size]
        pairs = [(i, NUMBER[k]) for i, t in enumerate(some) for k in near(t, lang)]
        if not pairs:
            continue
        row, flow = np.array(pairs).T
        used, at = np.unique(row, return_inverse=True)
        X = letters([some[i] for i in used])
        d = pd.DataFrame({"줄": row + n, "흐름": flow.astype("int16"), "확률": yes_of(X[at], flow, m["흐름"]), "at": at})
        d = d[d["확률"] >= .5]
        d = d[d.groupby("줄")["확률"].rank(ascending=False, method="first") <= MOST]
        if len(d):
            q, c = m["부호"].predict_proba(crossed(X[d["at"].to_numpy()], d["흐름"].to_numpy())), list(m["부호"].classes_)
            out.append(d.drop(columns="at").assign(부호=(q[:, c.index(1)] - q[:, c.index(-1)]).astype("float32")))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["줄", "흐름", "확률", "부호"])


def spread(titles, when, least=.3, soon=3):
    """제목마다 (같은 날 비슷한 제목이 몇 개 더 있나, 그 가운데 앞뒤 soon시간 안에 난 것). 비슷하다는 것은 글자 조각이 least 넘게 겹치는 것.
    0이면 혼자 다뤄진 기사, 여럿이면 여러 곳이 함께 다룬 일이다. 제목 하나를 1/(1+비슷한 것)로 세면 같은 일을 여럿이 다뤄도 한 번이 된다."""
    t = pd.to_datetime(pd.Series(list(when)))
    hour, out = (t - t.dt.normalize()).dt.total_seconds().to_numpy() / 3600, np.zeros((len(titles), 2), "int16")
    for at in t.groupby(t.dt.date).indices.values():
        X, r, c = letters([titles[i] for i in at]), [], []
        T = X.T.tocsr()
        for n in range(0, len(at), 500):  # 영어는 하루에 만 개가 넘어 통째로 곱하면 메모리가 모자란다
            S = (X[n:n + 500] @ T).tocoo()
            q = (S.data >= least) & (S.row + n != S.col)
            r.append(S.row[q] + n)
            c.append(S.col[q])
        r, c = np.concatenate(r), np.concatenate(c)
        out[at, 0] = np.bincount(r, minlength=len(at))
        out[at, 1] = np.bincount(r[np.abs(hour[at][r] - hour[at][c]) <= soon], minlength=len(at))
    return out


FACT = .65  # 사실이라고 볼 확률. .5로 두면 사실이라고 한 것 넷에 하나가 다른 것이었다
PARTS = [f"{a}{b}" for a in ("일", "드문", "사실") for b in ("수", "강", "약")] + ["빨리"]


def daily(d, x):
    """날 × 흐름의 표. 일은 여럿이 함께 다룬 일을 한 번으로 센 것, 빨리는 세 시간 안에 함께 다룬 기사의 수를 일마다 더한 것이다. 드문 것은 그날 비슷한 기사가 없던 것만, 사실은 일어난 일을 전하는 꼴의 제목만(자극 · 주장 · 전망을 뺀 것) 센 값이다(종류 분류기가 없으면 0). 오후 세 시 반이 지난 기사는 다음 날의 것으로 센다(그날 종가로 예측할 때 알 수 있던 것만 남게)."""
    day = (pd.to_datetime(d["때"]) + pd.Timedelta(hours=8, minutes=30)).dt.normalize()
    x = x.assign(날=day.to_numpy()[x["줄"]], 번=d["번"].to_numpy()[x["줄"]], 말투=d["말투"].to_numpy()[x["줄"]], 강=x["부호"].clip(lower=0), 약=-x["부호"].clip(upper=0))
    once_ = 1 / (1 + x["겹침"])
    x["빨리"] = x["바로"] * once_
    for name, q in (("일", once_), ("드문", x["겹침"] == 0), ("사실", x["사실"] * once_)):
        x = x.assign(**{f"{name}수": q, f"{name}강": x["강"] * q, f"{name}약": x["약"] * q})
    out = x.groupby(["날", "흐름"]).agg(수=("줄", "size"), 번=("번", "sum"), 강=("강", "sum"), 약=("약", "sum"), 말투=("말투", "mean"), **{c: (c, "sum") for c in PARTS}).reset_index()
    whole = pd.DataFrame({"날": day, "번": d["번"], "말투": d["말투"]}).groupby("날").agg(수=("번", "size"), 번=("번", "sum"), 말투=("말투", "mean")).reset_index()
    out["흐름"] = [NAMES[k] for k in out["흐름"]]
    return pd.concat([out, whole.assign(흐름="전체", 강=0., 약=0., **dict.fromkeys(PARTS, 0.))], ignore_index=True)[["날", "흐름", "수", "번", "강", "약", "말투", *PARTS]]


def towns(d, x):
    """집에 관한 흐름의 기사를 시군구와 이은 표: 날, 시군구 코드, 흐름, 부호, 번, 사실, 겹침. 제목에 동네가 나온 것만."""
    from .flows_place import where
    x = x[x["흐름"].isin([NAMES.index(k) for k in HOME])]
    at = pd.Series({n: where(d["제목"].iat[n]) for n in x["줄"].unique()}, dtype=object)
    day = (pd.to_datetime(d["때"]) + pd.Timedelta(hours=8, minutes=30)).dt.normalize()
    x = x.assign(시군구=x["줄"].map(at), 날=day.to_numpy()[x["줄"]], 번=d["번"].to_numpy()[x["줄"]])
    x = x[x["시군구"].str.len().between(1, 12)].explode("시군구")
    return x.assign(흐름=[NAMES[k] for k in x["흐름"]])[["날", "시군구", "흐름", "부호", "번", "사실", "겹침"]].reset_index(drop=True)


SAME = {"pr": "ko", "cb": "en"}  # 본문을 문장으로 가른 것(texts.py lines)은 그 말의 기사로 배운 분류기로 나눈다


def one(f, out, sorter):
    """한 달의 제목을 나눠 표로 둔다. 종류(kind_)는 흐름에 안 걸린 것까지 모든 제목에 단다."""
    d = pd.read_parquet(f).reset_index(drop=True)
    lang = SAME.get(f.name[:2], f.name[:2])
    x = split(d["제목"].tolist(), lang, sorter)
    line = np.unique(x["줄"])
    if "글" in d:  # 한 글의 여러 문장이 같은 흐름을 말해도 한 번으로 센다
        x["겹침"], x["바로"] = x.groupby([d["글"].to_numpy()[x["줄"]], "흐름"])["줄"].transform("size") - 1, 0
    else:
        x[["겹침", "바로"]] = pd.DataFrame(spread(d["제목"].iloc[line].tolist(), d["때"].iloc[line]), index=line).reindex(x["줄"]).to_numpy()
    x["종류"], x["사실"] = np.int8(-1), False
    if model := (sorter.get("종류") or {}).get(lang):
        kind, fact = kind_of(d["제목"].tolist(), model)
        d[["때", "제목"]].assign(종류=kind, 사실=fact).to_parquet(out / f"kind_{f.name}", compression="zstd", compression_level=12, index=False)
        x["종류"], x["사실"] = kind[x["줄"]], fact[x["줄"]] >= FACT
    x.join(d[["때", "제목"]], on="줄").drop(columns="줄").to_parquet(out / f"flow_{f.name}", compression="zstd", compression_level=12, index=False)
    if lang == "ko":
        towns(d, x).to_parquet(out / f"towns_{f.name}", compression="zstd", index=False)
    daily(d, x).to_parquet(out / f"days_{f.name}", compression="zstd", index=False)
    return f"{f.stem}: 제목 {len(d):,}개 가운데 흐름이 있는 것 {x['줄'].nunique():,}개"


def sort(titles, out, again=False, jobs=4):
    import joblib
    out = Path(out)
    sorter = joblib.load(out / "sorter.joblib")
    if (out / "kinds.joblib").exists():
        sorter["종류"] = joblib.load(out / "kinds.joblib")
    files = [f for f in sorted(Path(titles).glob("??_*.parquet")) if SAME.get(f.name[:2], f.name[:2]) in sorter["말"] and (again or not (out / f"flow_{f.name}").exists())]
    for s in joblib.Parallel(jobs, return_as="generator")(joblib.delayed(one)(f, out, sorter) for f in files):
        print(s, flush=True)


def firm(f, g, sorter, names):
    """한 달의 회사 기사."""
    d = pd.read_parquet(f, columns=["때", "제목", "회사"]).reset_index(drop=True)
    d["코드"] = d["회사"].map(names[min(max(int(f.stem[5:9]), min(names)), max(names))])
    x = split(d["제목"].tolist(), "ko", sorter)
    day = (pd.to_datetime(d["때"]) + pd.Timedelta(hours=8, minutes=30)).dt.normalize()
    x = x.assign(날=day.to_numpy()[x["줄"]], 코드=d["코드"].to_numpy()[x["줄"]]).dropna(subset=["코드"])
    x[["날", "코드", "흐름", "부호"]].to_parquet(g, compression="zstd", index=False)


def firms(stocks, out, again=False, jobs=4):
    """회사 이름이 나온 기사(news_raw.py)를 같은 분류기로 나눈 표: 날, 코드, 흐름 번호, 부호. 그 회사가 요즘 어떤 흐름과 함께 이야기되는지 본다."""
    import joblib
    sorter = joblib.load(Path(out) / "sorter.joblib")
    names = {int(f.stem[6:]): pd.read_parquet(f, columns=["코드", "이름"]).drop_duplicates(["이름", "코드"]).drop_duplicates("이름").set_index("이름")["코드"] for f in Path(stocks).glob("price_*.parquet")}
    todo = [(f, Path(out) / f"firm_{f.stem[5:]}.parquet") for f in sorted(Path(stocks).glob("news_*.parquet"))]
    joblib.Parallel(jobs)(joblib.delayed(firm)(f, g, sorter, names) for f, g in todo if again or not g.exists())
    print("회사 기사의 달", len(list(Path(out).glob("firm_*.parquet"))), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["teach", "kinds", "again", "hunt", "grow", "links", "learn", "sort", "firms"])
    p.add_argument("--stocks", type=Path)
    p.add_argument("--titles", type=Path)
    p.add_argument("--about", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--each", type=int, default=300)
    p.add_argument("--plain", type=int, default=12000)
    p.add_argument("--more", type=Path, help="grow가 더한 흐름을 쌓는 파일(FLOWS_MORE)")
    p.add_argument("--who", choices=list(MODELS), default="sonnet", help="읽힐 모델")
    p.add_argument("--flows", nargs="*", default=(), help="again에서 다시 읽힐 흐름")
    p.add_argument("--langs", nargs="*", default=("ko", "en"), help="teach와 kinds에서 읽힐 말")
    p.add_argument("--few", type=int, default=0)
    p.add_argument("--dollars", type=float, default=0)
    p.add_argument("--again", action="store_true", help="이미 나눈 달도 새 분류기로 다시 나눈다")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "teach":
        teach(a.titles, a.out, a.each, a.dollars, a.who, a.langs)
    elif a.what == "again":
        again(a.out, a.dollars, a.who, a.flows)
    elif a.what == "kinds":
        if a.plain:
            kinds(a.titles, a.out, a.plain, a.dollars, langs=a.langs)
        learn_kinds(a.out)
    elif a.what == "hunt":
        hunt(a.titles, a.out, a.plain, a.dollars)
    elif a.what == "grow":
        grow(a.titles, a.out, a.more, a.dollars)
    elif a.what == "links":
        links(a.about, a.out, a.dollars, a.few, who=a.who)
    elif a.what == "learn":
        learn(a.out)
    elif a.what == "firms":
        firms(a.stocks, a.out, a.again)
    else:
        sort(a.titles, a.out, a.again)


if __name__ == "__main__":
    main()
