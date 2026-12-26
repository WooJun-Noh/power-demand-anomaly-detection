"""공공데이터포털의 파일데이터를 이름 목록에서 골라 내려받는다. 로그인이 필요 없는 자료만 쓴다.

포털은 한꺼번에 많이 받으면 보안문자를 띄운다. 받기 전에 그 여부를 묻고, 띄우면 그만둔다(풀지 않는다).
"""

import http.client
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SITE = "https://www.data.go.kr"
TRIES = 8


class Limited(RuntimeError):
    """포털이 보안문자를 요구함. 오늘은 더 받지 않는다."""


def reachable():
    """이 기계에서 포털까지 연결이 되는가. GitHub 실행 기계 가운데 일부는 아예 닿지 않는다."""
    for _ in range(3):
        try:
            socket.create_connection(("www.data.go.kr", 443), timeout=20).close()
            return True
        except OSError:
            time.sleep(5)
    return False


def _open(url, data=None, timeout=30, use=lambda r: r):
    """포털은 답 없이 끊는 일이 잦아 여러 번 다시 청한다. use가 답을 읽다 끊긴 것도 다시 청한다."""
    body = urllib.parse.urlencode(data).encode() if data else None
    last = None
    for attempt in range(TRIES):
        try:
            return use(urllib.request.urlopen(url, body, timeout=timeout))
        except urllib.error.HTTPError as err:
            if err.code == 403:
                raise Limited("HTTP 403") from None
            last = err
        except (OSError, http.client.HTTPException) as err:
            last = err
        time.sleep(min(5 * 2 ** attempt, 60))
    raise RuntimeError(f"요청 실패: {url} ({type(last).__name__})")


def _text(url, data=None):
    def read(r):
        with r:
            return r.read().decode("utf-8", "replace")
    return _open(url, data, use=read)


def versions(pk):
    """[(파일 이름, 파일의 고유 번호)] 를 최근 것부터. 현재 파일이 맨 앞이다."""
    page = _text(f"{SITE}/data/{pk}/fileData.do")
    now = re.search(r"fn_fileDataDown\('%s', *'(uddi:[^']+)'" % pk, page)
    name = re.search(r"<title>\s*(.+?)\s*\|", page, re.S)
    if not now or not name:
        raise RuntimeError(f"{pk}: 현재 파일을 찾지 못함(화면이 바뀜)")
    past = _text(f"{SITE}/tcs/dss/selectHistAndCsvData.do", {"publicDataPk": pk, "publicDataDetailPk": now[1]})
    rows = re.findall(r'data-public-pk="([^"]+)"\s+data-public-detail-sn="\d+"\s*>\s*([^<]+?)\s*</a>', past)
    return [(name[1], now[1])] + [(n, u) for u, n in rows]


def download(pk, uddi, path):
    """받은 크기가 알려 준 크기와 같을 때만 path에 둔다."""
    info = json.loads(_text(f"{SITE}/tcs/dss/selectFileDataDownload.do", {
        "publicDataPk": pk, "publicDataDetailPk": uddi, "atchFileId": "", "fileDetailSn": 1, "publicDataTyCode": "PR0051"}))
    if info.get("status") is not True:
        raise RuntimeError(f"{pk}: {info.get('error') or '받을 수 없음'}")
    ids = {"atchFileId": info["atchFileId"], "fileDetailSn": info["fileDetailSn"]}
    if json.loads(_text(f"{SITE}/cmm/cmm/check-limit.json", ids)).get("needCaptcha"):
        raise Limited("보안문자 요구")
    tmp = Path(f"{path}.part")
    for attempt in range(3):
        try:
            with _open(f"{SITE}/cmm/cmm/fileDownload.do?{urllib.parse.urlencode(ids)}", timeout=120) as r, tmp.open("wb") as f:
                if "html" in (r.headers.get("Content-Type") or ""):
                    raise Limited("파일 대신 화면이 옴")
                want = int(r.headers.get("Content-Length") or 0)
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            if want and tmp.stat().st_size != want:
                raise OSError("덜 받음")
            tmp.rename(path)
            return path
        except (OSError, http.client.HTTPException) as err:
            last = err
            time.sleep(20)
    raise RuntimeError(f"{pk}: 내려받기 실패 ({type(last).__name__})")
