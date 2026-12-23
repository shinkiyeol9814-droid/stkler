"""
이상값 점검 — 혼자 크게 튀는 값을 찾아 outlier 탭에 남긴다(값은 고치지 않는다, 사람이 원문을 보고 판단).

2026-12-23에 만들었다: 수주잔고를 1,000배로 읽은 종목이 있었는데 배치는 '정상'으로 끝났다. 회사가 보고서에 단위를 잘못 적기도 한다.

규칙 둘
  spike: 앞뒤 값끼리는 비슷한데(NEAR배 안) 그 값만 양쪽보다 R배 넘게 크거나 작다. 최신 값은 뒤가 없으니 앞 두 값과 견준다.
         큰 계약·합병처럼 값이 옮겨 간 뒤 그대로 머무는 변화는 앞뒤가 비슷하지 않아 걸리지 않는다.
         첫 값은 앞이 없어 분할·지주사 전환으로 바뀐 것과 구분되지 않으므로 단위 오류로 보이는 배율만 남긴다.
  sum  : 사업부문·지역 매출의 합이 같은 기간 재무제표 매출과 단위만큼 다르거나 SUM_R배 넘게 크다(보고서 전체의 단위를 잘못 읽으면 spike로는 안 보인다).
         합이 조금 작은 것은 자회사 하나의 표만 실린 보고서라 뺀다(SK).
"""
import json
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
NEAR = 5
SUM_R = 100
UNIT_ONLY = {"분기 매출액", "연간 매출액", "자본총계", "발행주식수"}   # 기술료 수익·감자·액면분할처럼 진짜로 크게 바뀌는 항목 — 단위 오류로 보이는 배율만 남긴다
# 항목: (배율 R, 이보다 작은 값끼리는 보지 않음)
RULES = {
    "수주잔고": (50, 10), "분기 매출액": (20, 10), "연간 매출액": (10, 10), "자산총계": (10, 50), "자본총계": (20, 50),
    "직원 수": (10, 30), "평균급여": (5, 0), "임원 평균보수": (20, 0), "발행주식수": (10, 0), "소액주주 수": (30, 100), "연구개발비": (50, 5),
}


def _unit(r):
    """배율이 1,000배·100만 배 근처면 단위(원·천원·백만원)를 잘못 적거나 읽은 것으로 보인다."""
    r = max(r, 1 / r)
    return any(b / 2.5 <= r <= b * 2.5 for b in (1e3, 1e6))


def spikes(series, R, floor):
    """[(기간, 값)] 오래된 순 → [(기간, 값, 견준 값, 배율)]"""
    s = [(p, float(v)) for p, v in series if v is not None and v > 0]
    out, i = [], 0
    for i, (p, v) in enumerate(s):
        if len(s) < 3:
            break
        a, b = (s[i - 1][1], s[i + 1][1]) if 0 < i < len(s) - 1 else (s[1][1], s[2][1]) if i == 0 else (s[-2][1], s[-3][1])
        if max(a, b) / min(a, b) > NEAR or max(v, a, b) < floor:
            continue
        ref = (a * b) ** 0.5
        if min(v / a, v / b) >= R or max(v / a, v / b) <= 1 / R:
            if i or _unit(v / ref):
                out.append((p, v, ref, v / ref))
    return out


def _t(tbl):
    return [dict(zip(tbl["k"], r)) for r in (tbl or {}).get("d", [])]


def find(co, biz):
    """종목 묶음(company JSON)과 사업정보(biz JSON) → [{item, period, value, near, ratio, kind}]"""
    Q, Y, OY = _t(co.get("Q")), _t(co.get("Y")), _t(co.get("OY"))
    dot = lambda p: f"{str(p)[:4]}.{str(p)[4:6]}"
    biz = biz or {}
    S = {
        "수주잔고": [(p, (biz["bl"][p] or {}).get("total")) for p in sorted(biz.get("bl") or {})],
        "연구개발비": [(p, (biz["rq"][p] or {}).get("v")) for p in sorted(biz.get("rq") or {}) if p.endswith(".12")],   # 분기는 누적이라 사업보고서끼리만
        "분기 매출액": [(dot(q["p"]), q.get("revenue")) for q in Q],
        "연간 매출액": [(str(y["y"]), y.get("revenue")) for y in Y],
        "자산총계": [(dot(q["p"]), q.get("assets")) for q in Q],
        "자본총계": [(dot(q["p"]), q.get("equity")) for q in Q],
        "직원 수": [(str(r[0]), r[1]) for r in co.get("E") or []],
        "평균급여": [(str(r[0]), r[3]) for r in co.get("E") or []],
        "임원 평균보수": [(str(r["y"]), None if r.get("exec_avg") is None else r["exec_avg"] / 1e4) for r in OY],
        "발행주식수": [(str(r[0]), r[1]) for r in co.get("SH") or []],
        "소액주주 수": [(str(r["y"]), r.get("mr_holders")) for r in OY],
    }
    out = []
    for item, s in S.items():
        for p, v, ref, r in spikes(s, *RULES[item]):
            if item in UNIT_ONLY and not _unit(r):
                continue
            out.append({"item": item, "period": p, "value": v, "near": round(ref, 1), "ratio": float(f"{r:.4g}"), "kind": "단위" if _unit(r) else "튐"})
    # 부문·지역 매출 합 ↔ 재무제표 매출(그 해 누적)
    cum = {}
    for q in Q:
        y, m = q["p"][:4], q["p"][4:6]
        prev = 0 if m == "03" else cum.get(f"{y}.{int(m) - 3:02d}")
        if q.get("revenue") is not None and prev is not None:
            cum[f"{y}.{m}"] = prev + q["revenue"]
    cum.update({f"{y['y']}.12": y["revenue"] for y in Y if y.get("revenue") is not None})
    for key, item in (("sq", "사업부문별 매출"), ("gq", "지역별 매출")):
        for p, rows in sorted((biz.get(key) or {}).items()):
            rows, rev = rows or [], cum.get(p)
            tot = next((v for n, v in rows if n == "합계" and v), None) or sum(v for n, v in rows if v and n != "합계")
            if not rev or rev < 10 or not tot or tot <= 0:
                continue
            r = tot / rev
            if r >= SUM_R or _unit(r):
                out.append({"item": item, "period": p, "value": round(tot, 1), "near": round(rev, 1), "ratio": float(f"{r:.4g}"), "kind": "단위" if _unit(r) else "합계 다름"})
    return out


def scan(st):
    """시트의 company·biz 탭을 나눠 읽어 전 종목을 점검한다."""
    bz = {}
    for r in st.scan("biz"):
        try:
            o = json.loads(r["json"])
        except (ValueError, TypeError, KeyError):
            continue
        bz[str(r["code"]).zfill(6)] = {k: o.get(k) for k in ("bl", "rq", "sq", "gq")}
    rows, n = [], 0
    for r in st.scan("company"):
        c = str(r["code"]).zfill(6)
        try:
            co = json.loads(r["json"])
            got = find(co, bz.get(c))
        except (ValueError, TypeError, KeyError) as e:
            print(f"outlier {c}: {e!r}")
            continue
        n += 1
        rows += [{"code": c, "name": co.get("name"), **x} for x in got]
    return rows, n


def run(st):
    """outlier 탭을 다시 쓴다. first = 처음 찾은 날 — 어제 없던 것만 '새로'로 센다."""
    key = lambda r: (str(r["code"]).zfill(6), r["item"], str(r["period"]))
    old = {key(r): r.get("first") for r in st.read("outlier")}
    rows, n = scan(st)
    today = datetime.now(KST).strftime("%Y-%m-%d")
    for r in rows:
        r["first"] = old.get(key(r)) or today
    st.replace("outlier", rows)
    new = [r for r in rows if key(r) not in old]
    print(f"outlier: {n}종목 점검 · 이상값 {len(rows)}건({len({r['code'] for r in rows})}종목) · 새로 {len(new) if old else 0}건"
          + ("" if old else " (첫 점검)"))
    for r in new[:15] if old else []:                    # 아침 점검이 읽는다
        print(f"  새 이상값: {r['name']}({r['code']}) {r['item']} {r['period']} — 견준 값의 {r['ratio']:,.4g}배")
    return rows
