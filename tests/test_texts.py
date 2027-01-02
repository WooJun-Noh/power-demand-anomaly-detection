"""본문까지 읽어도 되는 글을 모으는 코드(part6_ahead/texts.py)."""

from part6_ahead import texts

ONE = """<li><a href="/briefing/pressReleaseView.do?newsId={}&amp;pageIndex=1"><span class="text"><strong>{}</strong>
<span class="lead"> 문성혁 장관은 &ldquo;점검&rdquo;한다. </span> <span class="source"> <span>2020.02.03</span> <span>해양수산부</span> </span></span></a></li>"""


def test_items():
    got = texts.items(ONE.format(1, "가") + ONE.format(2, "나 &amp; 다"))
    assert got == [("1", "2020-02-03", "해양수산부", "가", "문성혁 장관은 “점검”한다."), ("2", "2020-02-03", "해양수산부", "나 & 다", "문성혁 장관은 “점검”한다.")]


def test_day_stops(monkeypatch):
    """마지막 쪽에서 멈추고, 같은 쪽이 되풀이돼도 끝난다."""
    asked = []

    def get(url):
        asked.append(url)
        page = int(url.split("pageIndex=")[1].split("&")[0])
        return "".join(ONE.format(min(page, 2) * 100 + n, "가") for n in range(20))
    monkeypatch.setattr(texts, "get", get)
    monkeypatch.setattr(texts.time, "sleep", lambda s: None)
    assert len(texts.day("2020-02-03")) == 40 and len(asked) == 3
