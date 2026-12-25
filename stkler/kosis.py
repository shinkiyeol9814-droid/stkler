"""
업황(세부 업종) — 국가데이터처 KOSIS '시도/산업별 광공업생산지수'(DT_1F02001)의 전국 값. 키 KOSIS_API_KEY.

ECOS에는 생산·출하·재고가 두 자리 업종까지만 있어(반도체·전자부품이 한 묶음) 세 자리 업종을 여기서 받는다.
두 자리 값은 ECOS와 같은 통계다(2026.10 C26 출하 129.7로 대조). 한 번에 4만 칸까지라 3년씩 나눠 부른다.
깃허브에서 KOSIS로 가는 연결이 가끔 안 돼 짧게 여러 번 다시 해 본다.
"""
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from .ecos import label

URL = "https://kosis.kr/openapi/Param/statisticsParameterData.do"
KIND = {"T20": "prod", "T21": "ship", "T22": "inv", "T10": "prod0", "T11": "ship0", "T12": "inv0"}      # 계절조정 / 0 = 원지수
SPAN = 3
TRY = 6


def key():
    return os.environ.get("KOSIS_API_KEY", "").strip().lstrip("\ufeff")


def _get(a, b):
    err = ""
    for n in range(TRY):
        try:
            j = requests.get(URL, timeout=(8, 60), params={
                "method": "getList", "apiKey": key(), "format": "json", "jsonVD": "Y", "orgId": "101", "tblId": "DT_1F02001",
                "objL1": "00", "objL2": "ALL", "itmId": "ALL", "prdSe": "M", "startPrdDe": a, "endPrdDe": b}).json()
        except (requests.RequestException, ValueError) as e:      # 예외 글에는 키가 든 주소가 있다 — 종류만 남긴다(로그가 공개다)
            err = type(e).__name__
        else:
            if isinstance(j, list):
                return j
            err = f"오류 {j.get('err')}"
        time.sleep(2 * (n + 1))
    raise RuntimeError(f"KOSIS {a}~{b} {err}")


def fetch(y0, y1):
    with ThreadPoolExecutor(3) as ex:
        parts = list(ex.map(lambda y: _get(f"{y}01", f"{min(y + SPAN - 1, y1)}12"), range(y0, y1 + 1, SPAN)))
    return [r for p in parts for r in p]


def points(raw):
    """받은 줄 → {(KSIC 세 자리, 지표): {"name", "v": {달: 값}}} — ecos.pack에 넣는 꼴."""
    by = {}
    for r in raw:
        kd, m = KIND.get(r.get("ITM_ID")), re.fullmatch(r"C(\d{3})", str(r.get("C2") or ""))
        if not kd or not m or r.get("C1") != "00":
            continue
        try:
            v = float(r["DT"])
        except (KeyError, TypeError, ValueError):      # 비공개·없음은 '-' 따위
            continue
        by.setdefault((m.group(1), kd), {"name": label(r["C2_NM"]), "v": {}})["v"][r["PRD_DE"]] = v
    return by
