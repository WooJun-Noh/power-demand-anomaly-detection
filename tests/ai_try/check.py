"""열쇠와 크레딧이 되는지 아주 작은 호출로만 본다. 열쇠와 답의 글은 찍지 않는다."""

import sys

import anthropic

cl = anthropic.Anthropic(max_retries=1, timeout=60)
bad = 0
for model in ("claude-haiku-5-5", "claude-sonnet-5-6"):
    try:
        r = cl.messages.create(model=model, max_tokens=300, output_config={"effort": "low"},
                               messages=[{"role": "user", "content": "1+1은? 숫자만."}])
        print(model, "됨", r.stop_reason, "입력", r.usage.input_tokens, "출력", r.usage.output_tokens)
    except anthropic.APIStatusError as e:
        bad = 1
        print(model, "안 됨", e.status_code, type(e).__name__, str((e.body or {}).get("error", {}).get("message", ""))[:200] if isinstance(e.body, dict) else "")
    except anthropic.APIConnectionError as e:
        bad = 1
        print(model, "안 됨", type(e).__name__)
sys.exit(bad)
