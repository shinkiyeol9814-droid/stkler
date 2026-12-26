"""
업황 — 업종별 생산·출하·재고 지수와 가동률 (한국은행 ECOS OpenAPI, 원자료는 국가데이터처 광업제조업동향조사). 키 ECOS_API_KEY.

  901Y032 산업별 생산/출하/재고 지수 (KSIC 두 자리 업종 — 세 자리는 kosis.py) · 901Y035 제조업 생산능력/가동률 지수 (세 자리까지)
  한 번에 통계표 하나를 통째로 받는다(항목 코드를 비우면 모든 업종 × 모든 지수). 매달 말쯤 지난달 값이 나온다.

종목과는 기업개요의 업종코드(KSIC)로 잇는다: '26221' → 262 전자부품, 26 전자·통신장비. 화면이 앞자리로 찾는다.
이 값은 **국내 업종 전체의 통계**다 — 그 회사의 실적이 아니다.
"""
import json
import os
import re

import requests

BASE = "https://ecos.bok.or.kr/api"
YEARS = 12            # 10년 그래프 + 전년 대비에 쓸 앞 1년 + 여유

# 업종 이름(공백·기호를 뺀 앞부분) → KSIC. 세 자리는 901Y035에만 있다
KSIC2 = {"식료품": "10", "음료": "11", "담배": "12", "섬유제품": "13", "의복": "14", "가죽": "15", "목재": "16", "펄프": "17", "인쇄": "18",
         "코크스": "19", "화학물질": "20", "의료용물질": "21", "고무": "22", "비금속광물제품": "23", "1차금속": "24", "금속가공제품": "25",
         "전자부품컴퓨터": "26", "의료정밀": "27", "전기장비": "28", "기타기계": "29", "자동차및트레일러": "30", "기타운송장비": "31",
         "가구": "32", "기타제품": "33", "전기가스증기": "35"}
# 901Y035 항목 코드의 글자 → KSIC 두 자리. 세 자리는 그 뒤 숫자를 붙인다(I32AO2 → 26 + 2 = 262). 숫자가 분류와 어긋나는 것만 따로 적는다
CAP2 = dict(zip("ABCDFGHIJKLMNOPQRSTUV", ["10", "11", "12", "13", "15", "16", "17", "19", "20", "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33"]))
CAP3 = {"I32AA7": "107", "I32AC1": "120", "I32AD5": "133", "I32AD3": "134", "I32AD4": "139", "I32AH3": "179", "I32AL4": "239", "I32AN2": "259",
        "I32AQ6": "289", "I32AT4": "313", "I32AT2": "312", "I32AU1": "320", "I32AV1": "331", "I32AV3": "333", "I32AV5": "334", "I32AV4": "339"}
KIND = {("901Y032", "2"): "prod", ("901Y032", "4"): "ship", ("901Y032", "6"): "inv",      # 계절조정
        ("901Y032", "1"): "prod0", ("901Y032", "3"): "ship0", ("901Y032", "5"): "inv0",      # 원지수 — 전년 대비는 이것으로
        ("901Y035", "I11A"): "cap", ("901Y035", "I11C"): "util", ("901Y035", "I11B"): "util0"}


def key():
    return os.environ.get("ECOS_API_KEY", "").strip().lstrip("\ufeff")


def _clean(n):
    return re.sub(r"[\s,.·;]+", "", n or "")


def ksic(table, code, name):
    """항목 → KSIC 앞자리('26'·'262') | 'C'(제조업 전체) | None."""
    n = _clean(name)
    if n == "제조업":
        return "C"
    if table == "901Y032":
        return next((v for k, v in KSIC2.items() if n.startswith(k)), None)
    if code in CAP3:
        return CAP3[code]
    m = re.fullmatch(r"I32A([A-V])(\d?)", code)
    return CAP2.get(m.group(1), "") + m.group(2) or None if m and m.group(1) in CAP2 else None


def label(name):
    return re.sub(r"\s*제조업?$", "", re.split(r";", name)[0]).strip()


def fetch(table, a, b, k=None, items="", n=100000):
    """통계표의 월별 값 [{ITEM_CODE1, ITEM_NAME1, ITEM_CODE2, TIME, DATA_VALUE}]."""
    try:
        r = requests.get(f"{BASE}/StatisticSearch/{k or key()}/json/kr/1/{n}/{table}/M/{a}/{b}{items}", timeout=120)
    except requests.RequestException as e:      # 예외 글에는 키가 든 주소가 있다 — 종류만 남긴다(로그가 공개다)
        raise RuntimeError(f"ECOS 연결 실패 {type(e).__name__}") from None
    if r.status_code != 200:
        raise RuntimeError(f"ECOS HTTP {r.status_code}")
    j = r.json()
    if "StatisticSearch" not in j:
        raise RuntimeError(f"ECOS {(j.get('RESULT') or {}).get('CODE')}")
    return j["StatisticSearch"]["row"]


def rows(raw, now):
    """받은 줄들 [(통계표, 줄 목록)] → industry_idx 탭 줄 [{ind, kind, name, start, updated, json}] — json은 start 달부터의 값 목록(빈 달은 null)."""
    by = {}
    for table, rs in raw:
        for r in rs:
            kd = KIND.get((table, str(r["ITEM_CODE2"])))
            c = ksic(table, r["ITEM_CODE1"], r["ITEM_NAME1"])
            if not kd or not c or r.get("DATA_VALUE") in (None, ""):
                continue
            x = by.setdefault((c, kd), {"name": label(r["ITEM_NAME1"]) if c != "C" else "제조업 전체", "v": {}})
            x["v"][r["TIME"]] = float(r["DATA_VALUE"])
    return pack(by, now)


def pack(by, now):
    out = []
    for (c, kd), x in sorted(by.items()):
        a, b = min(x["v"]), max(x["v"])
        ms, y, m = [], int(a[:4]), int(a[4:])
        while f"{y}{m:02d}" <= b:
            ms.append(f"{y}{m:02d}")
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        out.append({"ind": f"K{c}", "kind": kd, "name": x["name"], "start": a, "updated": now,
                    "json": json.dumps([x["v"].get(t) for t in ms], separators=(",", ":"))})
    return out
