"""수집기 플러그인의 공통 틀.

공공데이터포털(apis.data.go.kr) API는 응답 모양이 서비스마다 조금씩 다르다.
그래서 1단계에서는 응답을 해석하지 않고 원본 그대로 저장한다(raw).
해석은 실제 응답을 본 뒤 2단계에서 붙인다.
"""

import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
KEY_ENV = "DATA_GO_KR_KEY"
HOST = "apis.data.go.kr"


def now_kst():
    return datetime.now(KST)


def service_key():
    """공공데이터포털 일반 인증키(Decoding). 없으면 None."""
    key = os.environ.get(KEY_ENV, "").strip()
    return key or None


def reachable(host=HOST, tries=3, timeout=10):
    """포털과 연결(TLS까지)이 맺어지면 True. 요청은 보내지 않아 하루 한도를 쓰지 않는다."""
    for _ in range(tries):
        conn = http.client.HTTPSConnection(host, timeout=timeout)
        try:
            conn.connect()
            return True
        except OSError as err:  # 시간 초과 · 연결 거부 · TLS 오류 모두 OSError
            print(f"연결 안 됨: {host} ({type(err).__name__}: {err})")
        finally:
            conn.close()
    return False


def http_get_json(url, params, timeout=60, retries=4):
    """GET 요청 뒤 JSON으로 읽는다. 실패하면 몇 번 다시 시도한다."""
    query = urllib.parse.urlencode(params)
    full = f"{url}?{query}"
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(full, timeout=timeout) as res:
                body = res.read().decode("utf-8", errors="replace")
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                # 인증키 오류 등은 JSON이 아니라 XML이나 글로 온다. 다시 시도해도 같다.
                raise RuntimeError(f"JSON이 아닌 응답: {url} — {body[:300]!r}") from None
        except urllib.error.HTTPError as err:
            text = err.read().decode("utf-8", errors="replace")[:300]
            last = f"HTTP {err.code} — {text!r}"
            if err.code < 500:
                break  # 4xx는 다시 시도해도 같다
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as err:
            # 시간 초과 · 연결 끊김(RemoteDisconnected · ConnectionReset)은 잠시 뒤 다시 시도한다
            last = f"{type(err).__name__}: {err}"
        if attempt < retries - 1:
            time.sleep(5 * 2 ** attempt)  # 5 · 10 · 20초
    raise RuntimeError(f"요청 실패: {url} ({last})")


def find_key(obj, name):
    """중첩된 응답 안에서 name 키의 값을 처음 찾은 것으로 돌려준다."""
    if isinstance(obj, dict):
        if name in obj:
            return obj[name]
        for v in obj.values():
            found = find_key(v, name)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_key(v, name)
            if found is not None:
                return found
    return None


def check_result(resp):
    """resultCode가 정상(00 또는 0)이 아니면 오류로 멈춘다."""
    code = find_key(resp, "resultCode")
    if code is not None and str(code) not in ("00", "0"):
        msg = find_key(resp, "resultMsg")
        raise RuntimeError(f"API 오류 resultCode={code} resultMsg={msg}")


def fetch_all_pages(url, params, rows=1000, get=http_get_json):
    """totalCount를 보고 모든 페이지를 받아 응답 원본의 목록으로 돌려준다."""
    pages = []
    page = 1
    while True:
        resp = get(url, {**params, "pageNo": page, "numOfRows": rows})
        check_result(resp)
        pages.append(resp)
        total = find_key(resp, "totalCount")
        try:
            total = int(total)
        except (TypeError, ValueError):
            break  # totalCount가 없으면 한 페이지로 본다
        if page * rows >= total:
            break
        page += 1
    return pages


def saved(root, source, day):
    """그날 파일이 이미 있으면 True — 매일 원천을 다시 돌 때 받은 것은 건너뛴다."""
    return (Path(root) / "raw" / source / f"{day}.jsonl").exists()


def saved_rows(root, source, day):
    """그날 파일에 행이 하나라도 든 응답이 있으면 True.

    0건 응답만 저장된 날은 False — 그날 뒤 회차(13:40 · 18:40)가 다시 받게 한다.
    파일만 보고 건너뛰면 아침에 0건으로 온 날을 그날 다시 시도하지 못한다.
    """
    path = Path(root) / "raw" / source / f"{day}.jsonl"
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        for page in rec.get("pages", []):
            try:
                if int(find_key(page, "totalCount") or 0) > 0:
                    return True
            except (TypeError, ValueError):
                pass
    return False


def save_raw(root, source, day, record):
    """data/raw/<원천>/<YYYY-MM-DD>.jsonl 에 한 줄을 덧붙인다."""
    path = Path(root) / "raw" / source / f"{day}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path
