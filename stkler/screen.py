"""
스크리너 지표 표 — 종목 하나에 한 행. 화면은 screen 탭을 통째로 한 번 읽어 브라우저에서 거른다.

입력은 build.py가 만든 종목 묶음(obj)과 직원 표. 금액은 억원, 비율은 %, 배수는 배.
키 이름은 docs/screener.js의 M과 같아야 한다.

TTM = 최근 4개 분기 합(DART 분기 단독 값). DART가 없는 종목은 네이버 연간 요약으로 대신한다.
"""
from datetime import datetime, timedelta

COLS = [
    # 기본
    "code", "name", "market", "sector", "mktcap", "price", "chg",
    # 재무 (억원)
    "rev", "gp", "op", "np", "assets", "equity", "liab", "cfo", "capex", "fcf", "netcash",
    # 펀더멘탈 (%)
    "roe", "roa", "gpa", "gpm", "opm", "npm", "cogs_r", "sga_r",
    "rev_g", "gp_g", "op_g", "np_g", "eq_g", "debt_r", "cur_r", "capex_r",
    # 밸류에이션 (배)
    "per", "pbr", "psr", "por", "pfcfr", "peg", "fper", "netcash_r",
    # 주주환원
    "dps", "dyield", "payout", "dps_g", "div_years", "treasury_r", "buyback",
    # 주식
    "ret_1m", "ret_3m", "ret_6m", "ret_1y", "ret_3y", "hi52_gap", "lo52_gap", "foreign_rate", "float_r",
    # 컨센서스
    "target", "upside", "recomm", "feps_g",
    # 사업 (직원)
    "emp", "emp_f_r", "emp_g", "salary_avg", "rev_per_emp", "op_per_emp", "execs",
    # ---- 2026-12-22 추가. 새 열은 끝에만 더한다(시트 머리 줄을 이어 늘린다). 앱은 screen!A:EZ를 읽는다
    # 사업: 수주잔고(억원)·전년 같은 시점 대비·최근 1년 매출 대비, 관련 수출 품목('|'로 이음), 임원 평균보수(만원)
    "bl", "bl_g", "bl_r", "exp", "exec_avg",
    # 재무(최근 사업연도)
    "ppe_r", "intang_r", "capex_g",
    # 펀더멘탈(최근 사업연도)
    "roe_c", "roic", "inv_g", "recv_g", "pay_g", "at", "inv_d", "recv_d", "ccc", "ccr",
    # 주주환원
    "burn_n", "burn_r", "fcf_payout", "divt_g",
    # 주식: 연속 순매수 일수(+매수 −매도), 최근 20거래일 순매수 ÷ 시총, 최대주주·소액주주
    "fr_days", "in_days", "fr_20", "in_20", "major_r", "mr_n", "mr_r",
    # 컨센서스: 최근 90일 리포트 수, 1년 증권사 수, 올해 예상 증가율
    "rep_n", "brk_n", "erev_g", "eop_g", "enp_g",
]


def _t(tbl):
    """{"k":[..], "d":[[..]]} → [dict]."""
    return [dict(zip(tbl["k"], row)) for row in tbl.get("d", [])]


def _div(a, b, mul=1.0, nd=2):
    if a is None or b in (None, 0):
        return None
    return round(a / b * mul, nd)


def _growth(a, b):
    if a is None or b is None or b <= 0:
        return None
    return round((a / b - 1) * 100, 1)


def _sum(rows, k):
    vs = [r.get(k) for r in rows]
    return None if not vs or any(v is None for v in vs) else round(sum(vs), 1)


def _back(ttm, a1, a0):
    """TTM과 같은 성장률이 되도록 전년 값을 역산 — 네이버 연간 증가율을 TTM 비교에 쓴다."""
    if ttm is None or not a1 or a0 is None:
        return None
    return ttm * a0 / a1


def streak(vals):
    """연속 순매수(+)·순매도(−) 일수. 마지막 날부터 거꾸로 같은 방향이 이어진 날을 센다. 0·빈 값에서 끊긴다."""
    n = 0
    for v in reversed(vals):
        if not v or (n and (v > 0) != (n > 0)):
            break
        n += 1 if v > 0 else -1
    return n


BL_OLD = 400        # 이보다 오래된 수주잔고는 '지금 값'으로 쓰지 않는다(일)
BL_JUMP = 20        # 1년 새 20배 넘게 늘거나 줄면 단위를 잘못 읽은 것으로 보고 증가율을 비운다

BL_REV = 300        # 수주잔고가 1년 매출의 300배를 넘으면 단위를 잘못 읽은 것(보통 1,000배)으로 보고 비운다. 장기 공급계약은 30~200배도 실제로 있다(068240·182400)
MAX_PAY = 50000     # 직원 평균급여 5억·임원 평균보수 200억(만원)을 넘으면 보고서의 단위 오기로 보고 비운다
MAX_EXEC = 2000000


def _cap(v, top):
    return None if v is None or v > top else v


def _backlog(bl, now):
    """biz 탭의 {기간 'YYYY.MM': {total: 억원}} → (최근 잔고, 전년 같은 시점 대비 %)."""
    got = {p: x["total"] for p, x in (bl or {}).items() if x and x.get("total")}
    if not got:
        return None, None
    p = max(got)
    if datetime(int(p[:4]), int(p[5:7]), 1) < now - timedelta(days=BL_OLD):
        return None, None
    v, v0 = got[p], got.get(f"{int(p[:4]) - 1}{p[4:]}")
    if not v0 or not 1 / BL_JUMP <= v / v0 <= BL_JUMP:
        return v, None
    return v, _growth(v, v0)


def _more(obj, side, rev, mc, Y, NA, now):
    """2026-12-22에 더한 지표. side = {bl: 수주잔고, fd: 투자자별 일별, fs: [외국인, 기관] 연속일} (build.side_data)."""
    out = {}
    # ---- 사업
    bl, bl_g = _backlog(side.get("bl"), now)
    if bl and rev and rev > 0 and bl / rev > BL_REV:
        print(f"  screen {obj['code']}: 수주잔고 {bl:,.0f}억 = 매출의 {bl / rev:,.0f}배 — 단위 의심, 비움")
        bl = bl_g = None
    oy = _t(obj["OY"]) if obj.get("OY") else []
    last = lambda k: next((r[k] for r in reversed(oy) if r.get(k) is not None), None)
    ea = last("exec_avg")
    out.update(bl=bl, bl_g=bl_g, bl_r=_div(bl, rev, 100, 1) if rev and rev > 0 else None,
               exp="|".join(i[0] for i in (obj.get("X") or {}).get("it", [])) or None,
               exec_avg=None if ea is None else _cap(round(ea / 1e4), MAX_EXEC))
    # ---- 최근 사업연도 전체 재무제표. 종목 화면(회전율·현금 회전일수·CCR 카드)과 같은 식
    i = next((i for i in range(len(Y) - 1, -1, -1) if Y[i].get("cur_assets") is not None and Y[i].get("cfo") is not None), None)
    if i is not None:
        y = Y[i]
        p = next((r for r in Y if r["y"] == y["y"] - 1), {})
        avg = lambda k: None if y.get(k) is None else y[k] if p.get(k) is None else (y[k] + p[k]) / 2
        g = lambda k: _growth(y.get(k), p.get(k))
        rv = y.get("revenue") if (y.get("revenue") or 0) > 0 else None
        cost = y["cogs"] if (y.get("cogs") or 0) > 0 else rv
        ab = lambda v: None if v is None else abs(v)
        inv_d, recv_d, pay_d = _div(avg("inv"), rv, 365, 1), _div(avg("recv"), rv, 365, 1), _div(avg("payable"), cost, 365, 1)
        # ROIC = 영업이익 × (1 − 세율) ÷ (자본 + 차입금 − 현금·단기금융자산). 세율이 0~40% 밖이면 22%로 본다
        tax = _div(y.get("tax"), y.get("pretax"), 1, 4) if (y.get("pretax") or 0) > 0 else None
        tax = tax if tax is not None and 0 <= tax <= 0.4 else 0.22
        debt = sum(y.get(k) or 0 for k in ("borrow_st", "borrow_cl", "bonds", "borrow_lt"))
        ic = None if y.get("equity") is None else y["equity"] + debt - (y.get("cash") or 0) - (y.get("st_fin") or 0)
        if ic is not None and ic < 0.05 * (y.get("assets") or 0):      # 투하자본이 거의 없으면(현금이 대부분) 비율이 뜻이 없다
            ic = None
        fcf = None if y.get("capex") is None else y["cfo"] - abs(y["capex"])
        dv = y["div_total"] if y.get("div_total") is not None else ab(y.get("div_paid"))
        ec = y.get("equity_ctrl")
        out.update(ppe_r=_div(y.get("ppe"), y.get("assets"), 100, 1), intang_r=_div(y.get("intang"), y.get("assets"), 100, 1),
                   capex_g=_growth(ab(y.get("capex")), ab(p.get("capex"))),
                   roe_c=_div(y.get("np_ctrl"), ec, 100, 1) if ec and ec > 0 else None,
                   roic=_div(y["op"] * (1 - tax), ic, 100, 1) if y.get("op") is not None and ic and ic > 0 else None,
                   inv_g=g("inv"), recv_g=g("recv"), pay_g=g("payable"), at=_div(rv, avg("assets")),
                   inv_d=inv_d, recv_d=recv_d, ccc=None if None in (inv_d, recv_d, pay_d) else round(inv_d + recv_d - pay_d, 1),
                   ccr=_div(y["cfo"], y.get("np"), 100, 1) if (y.get("np") or 0) > 0 else None,
                   fcf_payout=_div(dv, fcf, 100, 1) if fcf and fcf > 0 else None,
                   divt_g=_growth(y.get("div_total"), p.get("div_total")))
    # ---- 주주환원·주주
    issued = next((r[1] for r in reversed(obj.get("SH") or []) if r[1]), None) or (obj.get("shares") or {}).get("issued")
    if oy:
        out["burn_n"] = sum(1 for r in oy if r.get("ts_burn"))        # 소각을 음수로 적는 회사가 있다
        out["burn_r"] = _cap(_div(abs(oy[-1].get("ts_burn") or 0), issued, 100, 2), 50)
    out.update(major_r=next((r[4] for r in reversed(obj.get("SH") or []) if r[4] is not None), None),
               mr_n=last("mr_holders"), mr_r=last("mr_shares_rate"))
    # ---- 투자자별 순매수
    fd = side.get("fd") or []
    if fd:
        fs = side.get("fs") or [streak([r[1] for r in fd]), streak([r[2] for r in fd])]
        d20 = lambda j: _div(sum(r[j] or 0 for r in fd[-20:]), mc, 100, 2)
        out.update(fr_days=fs[0], in_days=fs[1], fr_20=d20(1), in_20=d20(2))
    # ---- 컨센서스
    tg, d90 = obj.get("TG") or [], (now - timedelta(days=90)).strftime("%Y-%m-%d")
    if tg:
        out.update(rep_n=sum(1 for r in tg if r[0] >= d90), brk_n=len({r[1] for r in tg if r[1]}))
    est = [n for n in _t(obj["N"]) if n.get("freq") == "Y" and n.get("est")]
    act = {str(n["period"])[:4]: n for n in NA}
    e = min((n for n in est if str(n["period"])[:4] not in act), key=lambda n: str(n["period"]), default=None)
    a = act.get(str(int(str(e["period"])[:4]) - 1)) if e else None
    if a:
        npk = "np_ctrl" if e.get("np_ctrl") is not None and a.get("np_ctrl") is not None else "np"
        out.update(erev_g=_growth(e.get("revenue"), a.get("revenue")), eop_g=_growth(e.get("op"), a.get("op")),
                   enp_g=_growth(e.get(npk), a.get(npk)))
    return out


def row(obj, emp_rows, side=None, now=None):
    s = obj.get("snap") or {}
    price, mktcap_won = s.get("price"), s.get("mktcap")
    mc = None if mktcap_won is None else round(mktcap_won / 1e8, 1)     # 억원
    Q = [q for q in _t(obj["Q"]) if q.get("revenue") is not None or q.get("op") is not None]
    Y = _t(obj["Y"])
    NA = [n for n in _t(obj["N"]) if n.get("freq") == "Y" and not n.get("est")]
    NQ = [n for n in _t(obj["N"]) if n.get("freq") == "Q" and not n.get("est")]

    # ---- 손익 TTM (DART 분기 → 없으면 네이버 최근 연간)
    last4, prev4 = Q[-4:], Q[-8:-4]
    if len(last4) == 4:
        rev, op, np_ = _sum(last4, "revenue"), _sum(last4, "op"), _sum(last4, "np")
        rev0, op0, np0 = (_sum(prev4, k) for k in ("revenue", "op", "np")) if len(prev4) == 4 else (None,) * 3
    elif len(NQ) >= 4:                                   # 네이버 최근 4개 분기 + 성장률은 연간 비교
        rev, op, np_ = (_sum(NQ[-4:], k) for k in ("revenue", "op", "np"))
        a1, a0 = (NA[-1] if NA else {}), (NA[-2] if len(NA) > 1 else {})
        rev0, op0, np0 = (_back(x, a1.get(k), a0.get(k)) for x, k in ((rev, "revenue"), (op, "op"), (np_, "np")))
    elif NA:
        rev, op, np_ = NA[-1].get("revenue"), NA[-1].get("op"), NA[-1].get("np")
        p = NA[-2] if len(NA) > 1 else {}
        rev0, op0, np0 = p.get("revenue"), p.get("op"), p.get("np")
    else:
        rev = op = np_ = rev0 = op0 = np0 = None

    # ---- 재무상태 (최근 분기말 → 없으면 최근 연간)
    bq = Q[-1] if Q else {}
    yl = Y[-1] if Y else {}
    yp = Y[-2] if len(Y) > 1 else {}
    assets = bq.get("assets") if bq.get("assets") is not None else yl.get("assets")
    equity = bq.get("equity") if bq.get("equity") is not None else yl.get("equity")
    liab = bq.get("liabilities") if bq.get("liabilities") is not None else yl.get("liabilities")
    eq_prev = Q[-5].get("equity") if len(Q) >= 5 else yp.get("equity")

    # ---- 연간 (원가·현금흐름·배당)
    ycf = next((y for y in reversed(Y) if y.get("cfo") is not None), {})
    yrev = next((y for y in reversed(Y) if y.get("revenue") is not None and y.get("cogs") is not None), {})
    gp = None if yrev.get("cogs") is None else round(yrev["revenue"] - yrev["cogs"], 1)
    yrev_p = next((y for y in Y if y["y"] == yrev.get("y", 0) - 1), {})
    gp0 = None if yrev_p.get("cogs") is None or yrev_p.get("revenue") is None else yrev_p["revenue"] - yrev_p["cogs"]
    cfo, capex = ycf.get("cfo"), ycf.get("capex")
    fcf = None if cfo is None else round(cfo - abs(capex or 0), 1)
    cash = ycf.get("cash")
    netcash = None if cash is None or liab is None else round(cash - liab, 1)

    dy = [y for y in Y if y.get("dps")]
    dps_last = dy[-1]["dps"] if dy else None
    dps_prev = dy[-2]["dps"] if len(dy) > 1 else None
    streak = 0
    for y in reversed(Y):
        if y.get("dps"):
            streak += 1
        elif streak:
            break

    sh = obj.get("shares") or {}
    issued = sh.get("issued")

    # ---- 주가 수익률 (월말 종가 기준)
    P = [p for p in obj.get("P", []) if p[1]]

    def ret(m):
        return _growth(price, P[-m][1]) if price and len(P) >= m else None

    hi, lo = s.get("high52"), s.get("low52")
    eps = s.get("eps")
    np_g = _growth(np_, np0)
    per = s.get("per") or (_div(mc, np_) if np_ and np_ > 0 else None)

    # ---- 직원 (최근 두 해)
    er = sorted(emp_rows, key=lambda r: int(r["year"]))
    e1 = er[-1] if er else {}
    e0 = er[-2] if len(er) > 1 else {}
    emp = e1.get("emp")

    out = {
        "code": obj["code"], "name": obj.get("name"), "market": obj.get("market"),
        "mktcap": mc, "price": price, "chg": s.get("chg"),
        "rev": rev, "gp": gp, "op": op, "np": np_, "assets": assets, "equity": equity, "liab": liab,
        "cfo": cfo, "capex": None if capex is None else abs(capex), "fcf": fcf, "netcash": netcash,
        "roe": _div(np_, equity, 100, 1) if equity else (NA[-1].get("roe") if NA else None), "roa": _div(np_, assets, 100, 1), "gpa": _div(gp, assets, 100, 1),
        "gpm": _div(gp, yrev.get("revenue"), 100, 1), "opm": _div(op, rev, 100, 1), "npm": _div(np_, rev, 100, 1),
        "cogs_r": _div(yrev.get("cogs"), yrev.get("revenue"), 100, 1),
        "sga_r": _div(yrev.get("sga"), yrev.get("revenue"), 100, 1),
        "rev_g": _growth(rev, rev0), "gp_g": _growth(gp, gp0), "op_g": _growth(op, op0), "np_g": np_g,
        "eq_g": _growth(equity, eq_prev), "debt_r": _div(liab, equity, 100, 1) if equity else (NA[-1].get("debt_ratio") if NA else None),
        "cur_r": _div(bq.get("cur_assets"), bq.get("cur_liab"), 100, 1),
        "capex_r": _div(abs(capex) if capex is not None else None, ycf.get("revenue"), 100, 1),
        "per": per, "pbr": s.get("pbr") or _div(mc, equity),
        "psr": _div(mc, rev) if rev and rev > 0 else None, "por": _div(mc, op) if op and op > 0 else None,
        "pfcfr": _div(mc, fcf) if fcf and fcf > 0 else None,
        "peg": _div(per, np_g) if per and np_g and np_g > 0 else None,
        "fper": s.get("fper"), "netcash_r": _div(netcash, mc, 100, 1),
        "dps": s.get("dps") or dps_last, "dyield": s.get("div_yield"), "payout": dy[-1].get("payout") if dy else None,
        "dps_g": _growth(dps_last, dps_prev), "div_years": streak or None,
        "treasury_r": _div(sh.get("treasury"), issued, 100, 2),
        "buyback": 1 if (ycf.get("buyback") or 0) > 0 else 0 if ycf else None,
        "ret_1m": ret(1), "ret_3m": ret(3), "ret_6m": ret(6), "ret_1y": ret(12), "ret_3y": ret(36),
        "hi52_gap": _growth(price, hi), "lo52_gap": _growth(price, lo),
        "foreign_rate": s.get("foreign_rate"), "float_r": _div(sh.get("float"), issued, 100, 1),
        "target": s.get("target_price"), "upside": _growth(s.get("target_price"), price),
        "recomm": s.get("recomm"), "feps_g": _growth(s.get("feps"), eps) if eps and eps > 0 else None,
        "emp": emp, "emp_f_r": _div(e1.get("emp_f"), emp, 100, 1), "emp_g": _growth(emp, e0.get("emp")),
        "salary_avg": None if e1.get("salary_avg") is None else _cap(round(e1["salary_avg"] / 1e4), MAX_PAY),   # 만원
        "rev_per_emp": _div(rev, emp, 1, 2), "op_per_emp": _div(op, emp, 1, 2),                  # 억원/인
        "execs": e1.get("execs"),
    }
    out.update(_more(obj, side or {}, rev, mc, Y, NA, now or datetime.now()))
    return out
