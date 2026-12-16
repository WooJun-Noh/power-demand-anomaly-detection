"""Claude API 호출 한 곳. 키(ANTHROPIC_API_KEY)가 없으면 None을 돌려주고, 부르는 쪽이 대역을 쓴다.

모델은 ANALYST_MODEL로 바꾼다(기본 claude-opus-5-5).
단가(USD/100만 토큰)는 https://platform.claude.com/docs/en/about-claude/pricing (2026-12-16 확인) 값이다.
"""

import json
import os

MODEL = os.environ.get("ANALYST_MODEL", "claude-opus-5-5")
PRICE = {  # 입력, 출력
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),  # 입력 10만 토큰 이하일 때
}


class Usage:
    def __init__(self):
        self.calls, self.inp, self.out = 0, 0, 0

    def add(self, u):
        self.calls += 1
        self.inp += u.input_tokens + (getattr(u, "cache_read_input_tokens", 0) or 0) \
            + (getattr(u, "cache_creation_input_tokens", 0) or 0)
        self.out += u.output_tokens

    def dollars(self, model=MODEL):
        p = PRICE.get(model)
        return None if p is None else (self.inp * p[0] + self.out * p[1]) / 1e6

    def text(self, model=MODEL):
        if not self.calls:
            return "Claude API를 부르지 않음(키 없음 → 대역 계획기 · 정해진 문장)"
        d = self.dollars(model)
        cost = f" · 약 ${d:.4f}" if d is not None else ""
        return f"{model} {self.calls}회 · 입력 {self.inp:,} · 출력 {self.out:,} 토큰{cost}"


def client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic  # 키가 있을 때만 필요
    return anthropic.Anthropic()


def ask_json(cl, usage, system, user, schema, effort="low", max_tokens=4000):
    """구조화 출력(json_schema)으로 한 번 묻고 dict를 돌려준다. 거절되면 RuntimeError."""
    r = cl.beta.messages.create(
        model=MODEL, max_tokens=max_tokens,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        system=system, messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    usage.add(r.usage)
    if r.stop_reason == "refusal":
        raise RuntimeError("Claude가 이 요청을 거절했습니다")
    if r.stop_reason == "max_tokens":
        raise RuntimeError("응답이 max_tokens에서 잘렸습니다")
    return json.loads(next(b.text for b in r.content if b.type == "text"))
