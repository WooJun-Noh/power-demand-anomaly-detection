"""한 줄의 어느 때 값이 「오랜만에 가장 높거나 낮은」 값인지 가린다. 그때까지의 자료만 본다.

우연히 튄 값을 발견이라고 하지 않으려고 셋을 요구한다.
1. 여유: 지난 값을 간신히 넘은 것은 넘지 않은 것으로 본다. 여유는 그 줄이 한 번에 움직이는 보통 크기와, 표본에서 오는 흔들림(noise의 세 배) 가운데 큰 쪽이다
2. 이어짐: 바로 앞의 값도 이미 그 기간의 위쪽(또는 아래쪽) 열에 하나에 들어 있어야 한다. 한 번만 튄 값은 다음 값을 기다린다.
   앞 값에서 보통 움직임의 열 배 넘게 뛴 것도 다음 값을 기다린다(단위가 바뀌었거나 잘못 들어온 값일 수 있다).
   하루로 끝나는 일(추위, 하루 발전량)은 그 자체가 사실이므로 요구하지 않는다(steady=False)
3. 길이: far만큼은 거슬러 올라가야 한다
기준을 고른 근거는 README.md(python -m analyst.finds.check).
"""

from dataclasses import dataclass

import numpy as np

LEAP = 10
STEP = 60  # 보통 움직임을 재는 데 쓰는 앞의 값 수


@dataclass
class Find:
    up: bool          # 가장 높은 쪽인지
    at: int           # 줄에서 몇째 값인지
    back: int         # 몇 칸 만인지
    first: bool       # 기록이 있는 동안 처음인지
    then: int | None  # 마지막으로 이만했던 때(처음이면 None)


def usual(v, i):
    """i째 값 앞에서 한 번에 움직이던 보통 크기."""
    d = np.abs(np.diff(v[max(0, i - STEP - 1):i]))
    return 1.48 * float(np.median(d)) if len(d) else 0.0


def slack(v, i, noise=None):
    """i째 값이 지난 값을 이만큼은 넘어야 넘은 것으로 본다."""
    return max(usual(v, i), 3 * float(noise[i]) if noise is not None else 0.0)


def look(v, i, need, far, noise=None, steady=True, skip=1):
    """i째 값이 발견이면 Find, 아니면 None. skip은 함께 움직이는 것으로 볼 바로 앞 값의 수(겹치는 기간을 견준 줄은 더 크다)."""
    if i < need or i < far:
        return None
    room = slack(v, i, noise)
    if steady and (u := usual(v, i)) and abs(v[i] - v[i - 1]) > LEAP * u:
        return None
    for up in (True, False):
        s = v if up else -v
        past = np.where(s[:i] >= s[i] - room)[0]
        past = past[past < i - skip]
        back = i - int(past[-1]) if len(past) else i
        if back < far or (s[:i] >= s[i]).any() and np.where(s[:i] >= s[i])[0][-1] >= i - skip:  # 바로 앞이 더 높았으면 이미 지나간 것이다
            continue
        if steady:
            span = s[i - back + 1:i - skip] if len(past) else s[:i - skip]
            if len(span) < 10 or s[i - 1] < np.quantile(span, .9):
                continue
        return Find(up, i, back, not len(past), int(past[-1]) if len(past) else None)
    return None
