"""
잠정실적 — 거래소 공정공시 '영업(잠정)실적'과 '매출액 또는 손익구조 30% 이상 변경'을 DART 원문에서 읽는다.
분기·사업보고서가 나오기 전(보통 1~6주)의 매출·영업이익·순이익이다. 확정 값은 dart_q가 받고, 화면은 확정이 있으면 그것을 쓴다.

원문은 원으로 읽어 dart_q와 맞춰 보고, 시트(prelim 탭)에는 억원으로 둔다(to_eok). 자회사 실적을 대신 낸 공시('자회사의 주요경영사항')와 월별 실적은 쓰지 않는다.
"""
import re
from datetime import date

from stkler import biz

KEYS = ("revenue", "op", "np", "np_ctrl")
COLS = (["code", "year", "q", "date", "rcept_no", "name", "kind", "fs", "use"] + list(KEYS) + [k + "_cum" for k in KEYS]
        + [k + "_py" for k in KEYS[:3]] + [k + "_pq" for k in KEYS[:3]] + ["e_revenue", "e_op", "e_np"])
_UNIT = {"원": 1, "천원": 1e3, "백만원": 1e6, "억원": 1e8, "십억원": 1e9, "조원": 1e12}
_LABEL = {"매출액": "revenue", "영업수익": "revenue", "영업이익": "op", "당기순이익": "np", "지배기업소유주지분순이익": "np_ctrl"}


def is_prelim(title):
    t = re.sub(r"\s+", "", title or "")
    return bool(re.search(r"영업\(잠정\)실적|손익구조", t)) and "자회사" not in t and "전망" not in t


def _day(s):
    m = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", s or "")
    try:
        return date(*map(int, m.groups())) if m else None
    except ValueError:
        return None


def _unit(s):
    m = re.search(r"단위[:：]?(십억원|조원|억원|백만원|천원|원)", re.sub(r"\s+", "", s or ""))
    return _UNIT[m.group(1)] if m else None


def _span(a, b):
    """시작일·종료일 → 개월 수(달 첫날~말일일 때만)."""
    if not a or not b or a.day != 1 or b < a:
        return None
    return (b.year - a.year) * 12 + b.month - a.month + 1


def parse(txt, filed=""):
    """원문 → {year, q, kind, fs, revenue…(이번 분기), …_cum(누적), …_py(전년 같은 분기), …_pq(직전 분기)} | None.
    손익구조 공시는 연간 값만 있다 → 누적만 채우고 _py에는 직전 연도 연간 값을 넣는다(kind='Y')."""
    span, mult, got, year_doc = [None, None], None, {}, False
    fs = "OFS"
    put = lambda k, v: got.setdefault(k, None if v is None else float(v * mult))
    for tm in biz._TABLE.finditer(txt or ""):
        for row in biz.grid(tm.group(0)):
            c = [re.sub(r"\s+", " ", x or "").strip() for x in row]
            n = [re.sub(r"[\s\-·]+", "", x) for x in c]
            if len(c) < 2:
                continue
            if n[0] == "당기실적" and span[0] is None:
                ds = [d for d in map(_day, c[1:]) if d]
                if len(ds) >= 2:
                    span = [ds[0], ds[-1]]
            elif re.match(r"\d\.(연결)?실적내용", n[0]):
                fs = "CFS" if "연결" in n[0] else fs
                mult = _unit(" ".join(c)) or mult
            elif n[0].startswith("구분(단위"):              # 코스닥 서식은 단위가 머리 칸에 있다
                mult = _unit(n[0]) or mult
            elif "재무제표의종류" in n[0]:
                fs = "CFS" if "연결" in n[-1] else "OFS"
            elif n[0] == "시작일":
                span[0] = span[0] or _day(c[2] if len(c) > 2 else c[1])
            elif n[0] == "종료일":
                span[1] = span[1] or _day(c[2] if len(c) > 2 else c[1])
            elif "손익구조변동내용" in n[0]:
                mult, year_doc = _unit(n[0]) or mult, True
            if not mult or n[0] not in _LABEL:
                continue
            k = _LABEL[n[0]]
            if n[1] == "당해실적" and len(c) >= 7:      # 구분 구분 당기 전기 증감 전환 전년 증감 전환
                put(k, biz.num(c[2]))
                put(k + "_pq", biz.num(c[3]))
                put(k + "_py", biz.num(c[6]))
            elif n[1] == "누계실적":
                put(k + "_cum", biz.num(c[2]))
            elif year_doc and len(c) >= 4:              # 매출액 매출액 당해 직전 증감금액 …
                put(k + "_cum", biz.num(c[2]))
                put(k + "_py", biz.num(c[3]))
    months = _span(*span)
    if not months or span[1].month % 3 or (span[1].year, span[1].month) != (span[0].year, span[1].month):
        return None
    f = _day(f"{filed[:4]}-{filed[4:6]}-{filed[6:8]}") if len(filed) >= 8 else None
    if f and not 0 <= (f - span[1]).days <= 200:       # 기간을 잘못 적은 공시
        return None
    if months != (12 if year_doc else 3):
        return None
    if all(got.get(k) is None and got.get(k + "_cum") is None for k in ("revenue", "op")):
        return None
    return {"year": span[1].year, "q": span[1].month // 3, "kind": "Y" if year_doc else "Q", "fs": fs, **got}


def to_eok(r):
    return {k: round(v / 1e8, 2) if isinstance(v, float) and k.startswith(KEYS) else v for k, v in r.items()}


def _f(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def settle(r, dq):
    """dart_q의 그 종목 줄들({(연도, 분기): 줄})과 맞춰 본다.
    - 이번 분기 값이 비면 누적 − 앞 분기 누적으로 채운다(손익구조 공시의 4분기).
    - use='Y': 공시에 적힌 지난해(없으면 직전 분기) 값이 우리가 가진 값과 맞을 때만. 별도로만 낸 회사, 단위 오기, 결산월이 다른 회사를 여기서 거른다."""
    y, q = int(r["year"]), int(r["q"])
    if q > 1:
        prev = dq.get((y, q - 1)) or {}
        for k in KEYS[:3]:
            cum, p, cur = _f(r.get(k + "_cum")), _f(prev.get(k + "_cum")), _f(r.get(k))
            if cum is not None and p is not None and (cur is None or (q == 4 and cur == cum and abs(p) > abs(cum) * 0.02)):
                r[k] = cum - p                          # 이번 분기 칸에 연간 값을 그대로 적은 회사도 있다
    def mine(yy, qq, k):
        o = dq.get((yy, qq)) or {}
        v = _f(o.get(k))
        if qq == 4 and r["kind"] == "Q" and v is not None:      # dart_q의 4분기는 연간 값
            c = _f((dq.get((yy, 3)) or {}).get(k + "_cum"))
            return None if c is None else v - c
        return v
    r["use"] = ""
    pairs = [("_py", y - 1, q)] + ([("_pq", y - (q == 1), q - 1 or 4)] if r["kind"] == "Q" else [])
    for suf, yy, qq in pairs:
        tests = [(_f(r.get(k + suf)), mine(yy, qq, k)) for k in KEYS[:3]]
        tests = [(a, b) for a, b in tests if a is not None and b]
        if tests:
            if any(abs(a - b) <= max(abs(b) * 0.03, 1e8) for a, b in tests) and abs(tests[0][0] - tests[0][1]) <= abs(tests[0][1]) * 0.25:
                r["use"] = "Y"
                break
    base = (dq.get((y - 1, q)) or dq.get((y, q - 1)) or {}).get("fs")      # 별도 실적을 연결 추이에 이어 붙이지 않는다
    if (r["fs"] == "OFS") != (base == "OFS") or (_f(r.get("op")) is None and _f(r.get("revenue")) is None):
        r["use"] = ""
    if r["kind"] == "Y":                                # 견줄 값도 분기로 바꿔 둔다(공시엔 연간만 있다)
        r["kind"] = "Q"
        for k in KEYS[:3]:
            r[k + "_py"], r[k + "_pq"] = mine(y - 1, 4, k), mine(y, 3, k)
        r["kind"] = "Y"
    return r
