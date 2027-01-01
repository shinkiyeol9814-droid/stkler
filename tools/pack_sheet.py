"""원본 시트 다이어트 — sheet.yml이 부른다. 큰 탭을 종목당 한 줄로 묶고(store.PACKED), 안 쓰는 탭을 지운다.

list         : 탭별 칸 수. SCHEMA에 없는 탭은 '안 씀'으로 표시
pack  탭,탭  : 임시 탭에 묶어 쓰고 → 다시 읽어 옛 탭과 값 하나하나 대조 → 같을 때만 이름을 바꾸고 옛 탭을 지운다.
               지운 탭은 구글시트의 '버전 기록'에서 되살릴 수 있다.
drop  탭     : SCHEMA에 없고 내용이 빈 탭만 지운다
check        : 데이터 점검 화면(docs/datacheck.js)과 같은 범위를 읽어 탭별로 들어온 종목 수만 찍는다(공개 로그라 종목·값은 안 찍음)
probe 초,초  : 그만큼 쉰 뒤 첫 응답까지 걸린 시간(읽기만). 누가 앱을 열어 두면 시트가 깨어 있어 짧게 나온다.
util         : biz 탭에서 원문 표(T)에 기간별 % 가동률 표가 있는데 그 기간 가동률(ut)이 빈 종목 수(읽기만, biz.VER 5 확인용)
seg          : biz 탭에서 최신 보고서의 부문별 매출이 빈 종목 수와 종목코드 보기(읽기만)
bl           : 수주잔고가 단위를 잘못 읽었을 만한 종목(보고서 사이 100배 넘게 뛰거나 저장된 원문 표의 단위 표시가 다르다)을 센다. 읽기만
outlier      : 이상값 규칙을 돌려 항목별 건수와 보기를 찍는다(시트에 쓰지 않음, 규칙을 고칠 때)
size         : 탭별 글자 수(구글시트는 칸 수와 별개로 내용이 너무 커지면 저장을 거부한다) + biz_doc의 보고서별 크기. 읽기만
size  파일   : 위와 같고, 시트별 합계를 {"db": 본 시트, "stock": Stkler_STOCK, "doc": Stkler_DOC(못 열면 null)}로 파일에도 적는다(nightly.yml이 배치 끝에 부른다)
move  탭,탭  : 본 시트의 탭을 store.AWAY가 가리키는 시트로 복사 → 다시 읽어 줄마다 대조. 옛 탭은 지우지 않는다. 비우면 Stkler_STOCK의 다섯 탭
dropold 탭,탭: 옮긴 뒤 본 시트에 남은 옛 탭 지우기 — 새 탭에 모든 종목이 같거나 더 나중 값으로 있을 때만(구글시트 '버전 기록'에서 되살릴 수 있다)
screen       : 스크리너 지표마다 채워진 종목 수와 값 분포(최소·5%·중앙·95%·최대) — 집계만 찍는다. 읽기만
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from stkler.store import AWAY, PACK_HDR, PACKED, SCHEMA, SheetStore, _cell, _col, pack, sheet_id, unpack  # noqa: E402

PAUSE = 1.1        # 분당 60회 한도
RAW = "UNFORMATTED_VALUE"


def read(w, step):
    """머리 줄부터 모든 줄(서식 없는 원래 값). 빈 줄은 뺀다."""
    out = []
    for i in range(1, w.row_count + 1, step):
        out += [list(r) for r in w.get(f"A{i}:{_col(w.col_count)}{min(i + step - 1, w.row_count)}", value_render_option=RAW)]
        time.sleep(PAUSE)
    return [r for r in out if any(v not in ("", None) for v in r)]


def canon(rows, cols):
    """종목 → 줄 목록(글자로). 종목 사이 순서는 묶으면서 바뀌므로 종목 안의 순서만 본다."""
    by = {}
    for r in rows:
        by.setdefault(str(r["code"]), []).append(tuple(str(_cell(r.get(c))) for c in cols))
    return by


def do_pack(st, tab):
    assert tab in PACKED, tab
    if tab not in st._ws:
        print(f"{tab}: 옛 탭 없음 — 이미 묶음")
        return
    if f"{tab}_c" in st._ws:
        sys.exit(f"{tab}: 옛 탭과 묶은 탭이 둘 다 있음 — 확인 필요, 아무것도 안 함")
    old = st._ws[tab]
    vals = read(old, 20000)
    hdr, cols = vals[0], SCHEMA[tab]
    if hdr != cols[:len(hdr)]:
        sys.exit(f"{tab}: 머리 줄이 SCHEMA와 다름 {hdr}")
    rows = [dict(zip(hdr, r)) for r in vals[1:]]
    bad = [r for r in rows if r.get("code") in ("", None)]
    if bad:
        sys.exit(f"{tab}: 코드 없는 줄 {len(bad)}개 — 중단")
    for r in rows:
        c = str(r["code"])
        r["code"] = c.zfill(6) if c.isdigit() else c
    data, tmp = pack(tab, rows), f"{tab}_tmp"
    for w in st.sh.worksheets():
        if w.title == tmp:
            st.sh.del_worksheet(w)          # 지난번에 끊긴 임시 탭
    new = st.sh.add_worksheet(title=tmp, rows=len(data) + 1, cols=2)
    st._write(new, PACK_HDR, data, st.PACK_CHUNK)
    got = read(new, 500)
    a, b = canon(rows, cols[1:]), canon(unpack(tab, got[1:]), cols[1:])
    n = sum(map(len, b.values()))
    if got[0] != PACK_HDR or a != b or n != len(rows):
        sys.exit(f"{tab}: 대조 실패(옛 {len(rows)}줄 · 새 {n}줄, 다른 종목 {[k for k in a if a[k] != b.get(k)][:5]}) — 옛 탭은 그대로 둠")
    cells = old.row_count * old.col_count
    new.update_title(f"{tab}_c")
    st.sh.del_worksheet(old)
    print(f"{tab}: {len(rows):,}줄·{len(a):,}종목 대조 일치 · {cells:,}칸 → {len(data) * 2 + 2:,}칸 · "
          f"가장 긴 칸 {max(len(d[1]) for d in data):,}자 · 옛 탭 삭제", flush=True)


def do_check(st):
    js = (Path(__file__).resolve().parent.parent / "docs" / "datacheck.js").read_text(encoding="utf-8")
    uni = {}
    for tab, cols in re.findall(r'range: "(\w+)!([A-Z]+:[A-Z]+)"', js) + [("market", "A:H"), ("meta", "A:B")]:
        rows = st._ws[tab].get(cols, value_render_option=RAW)
        time.sleep(PAUSE)
        hdr, rows = rows[0], [r for r in rows[1:] if r and r[0] not in ("", None)]
        z = lambda v: str(v).zfill(6)
        if tab == "universe":
            uni = {z(r[0]): (r[2], len(r) > 6 and bool(r[6])) for r in rows}
            for m in ("KOSPI", "KOSDAQ"):
                print(f"  {m}: {sum(v[0] == m for v in uni.values()):,}종목 · DART 고유번호 {sum(v == (m, True) for v in uni.values()):,}")
        codes = {z(r[0]) for r in rows}
        n = {m: sum(v[0] == m and c in codes for c, v in uni.items()) for m in ("KOSPI", "KOSDAQ")}
        nd = {m: sum(v == (m, True) and c in codes for c, v in uni.items()) for m in n}
        i = next((hdr.index(k) for k in ("updated", "date", "dt") if k in hdr), None)
        last = max((str(r[i]) for r in rows if len(r) > i), default="") if i is not None else ""
        print(f"  {tab:12}{cols:6}{len(rows):>8,}줄 · 전체 {n} · DART 대상 {nd} · 마지막 {last!r} · 머리 {hdr}", flush=True)
        if tab == "biz":          # 수집 단계와 읽은 보고서 수(src = 접수번호 쉼표 목록)
            full = [r for r in st._ws[tab].get("A:D", value_render_option=RAW)[1:] if r and r[0] not in ("", None)]
            lv, ns = {}, sorted(len([x for x in str(r[3] if len(r) > 3 else "").split(",") if x and x[0] != "v"]) for r in full)
            for r in full:
                lv[str(r[2])] = lv.get(str(r[2]), 0) + 1
            print(f"    단계별 종목 {lv} · 종목당 읽은 보고서 중앙값 {ns[len(ns) // 2]}, 최대 {ns[-1]} · 12건 이상 {sum(n >= 12 for n in ns):,}종목")
            prog = {"sq": {}, "oq": {}}
            for r in st.read_where("biz", [z(x[0]) for x in full if str(x[2]) == "2"][:300]):
                obj = json.loads(r["json"])
                for k, d in prog.items():
                    P = {str(p) for p, v in (obj.get(k) or {}).items() if v}                        # '2026.09' 누적
                    n = sum(p[5:] == "03" or f"{p[:5]}{int(p[5:]) - 3:02d}" in P for p in P)        # 화면에 나오는 분기(12월 결산 기준)
                    d[n] = d.get(n, 0) + 1
            for k, nm in (("sq", "매출"), ("oq", "영업이익")):
                print(f"    2단계 종목의 부문 {nm}이 나오는 분기 수 → 종목 수: {dict(sorted(prog[k].items()))}")
        if tab == "meta":
            print("   ", {str(r[0]): str(r[1])[:24] for r in rows if str(r[0]).endswith(("_empty", "last_run"))})
    qs = {}                          # 분기 재무: 종목마다 최근 12분기 중 몇 개가 있나
    for r in st.read("dart_q"):
        if str(r.get("revenue") or r.get("op") or r.get("assets") or ""):
            qs.setdefault(z(r["code"]), set()).add((int(float(r["year"])), int(float(r["q"]))))
    last12 = sorted({q for v in qs.values() for q in v})[-12:]
    n = sorted(len(v & set(last12)) for v in qs.values())
    print(f"  분기 재무 최근 12분기 {last12[0]}~{last12[-1]}: 12개 모두 {sum(x == 12 for x in n):,}종목 · 8개 이상 {sum(x >= 8 for x in n):,} · 전체 {len(n):,}")


def do_seg(st):
    w = st._ws["biz"]
    n, miss, some = 0, [], []
    for i in range(2, w.row_count + 1, 200):
        for r in w.get(f"A{i}:E{min(i + 199, w.row_count)}", value_render_option=RAW):
            try:
                o = json.loads(r[4])
            except (ValueError, IndexError, TypeError):
                continue
            n += 1
            p = max((o.get("src") or {}).values(), default="")
            if not (o.get("sq") or {}).get(p):
                (some if o.get("sq") else miss).append(str(r[0]).zfill(6))
        time.sleep(PAUSE)
    print(f"biz {n:,}종목 · 부문 매출이 하나도 없음 {len(miss):,} · 최신 보고서만 빔 {len(some):,}")
    print("  하나도 없음:", ",".join(miss[:120]))
    print("  최신만 빔:", ",".join(some[:60]))


def do_util(st):
    import json
    from stkler import biz
    w = st._ws["biz"]
    n = cand = fixable = 0
    codes = []
    for i in range(2, w.row_count + 1, 200):
        rows = w.get(f"A{i}:E{min(i + 199, w.row_count)}", value_render_option=RAW)
        time.sleep(PAUSE)
        for r in rows:
            if len(r) < 5 or not r[4]:
                continue
            n += 1
            try:
                o = json.loads(r[4])
            except ValueError:
                continue
            T = o.get("T") or {}
            p = T.get("p", "")
            if not p or (o.get("ut") or {}).get(p):
                continue
            hit = [t for t in T.get("t", []) if t.get("u") == "%" and re.search(r"원재료|생산", t.get("s", ""))
                   and not any("가동률" in c for row in t.get("r", [])[:3] for c in row)]
            if not hit:
                continue
            cand += 1
            if any(biz._util_by_period(t["r"], int(p[:4])) for t in hit):
                fixable += 1
                codes.append(str(r[0]).zfill(6))
    print(f"biz {n:,}종목 · 최신 보고서에 머리에 '가동률' 없는 % 표가 있고 ut가 빈 종목 {cand:,} · 그중 기간별 % 꼴로 읽히는 종목 {fixable:,}")
    print(f"  예: {codes[:30]}")




STEP = {"biz_doc": 40, "biz": 200, "company": 300, "flow_s": 400, "own": 400, "fin_q": 300}      # 한 번에 읽는 줄 수(JSON이 큰 탭)


def load(w, hdr):
    """탭 전체를 원래 값 그대로(글자·숫자 구분까지). 짧은 줄은 빈칸으로 채우고 빈 줄은 뺀다."""
    from concurrent.futures import ThreadPoolExecutor
    step = STEP.get(w.title, 400)

    def rng(i):
        r = [list(x) + [""] * (len(hdr) - len(x)) for x in w.get(f"A{i}:{_col(len(hdr))}{min(i + step - 1, w.row_count)}", value_render_option=RAW)]
        time.sleep(PAUSE * 3)
        return r

    with ThreadPoolExecutor(3) as ex:
        return [r for part in ex.map(rng, range(1, w.row_count + 1, step)) for r in part if any(v != "" for v in r)]


def old_tab(st, tab):
    assert tab in AWAY, tab
    return next((w for w in st.sh.worksheets() if w.title == tab), None)


def do_move(st, tab):
    old, hdr = old_tab(st, tab), SCHEMA[tab]
    if old is None:
        print(f"{tab}: 본 시트에 없음 — 이미 옮김")
        return
    rows = load(old, hdr)
    if rows[0] != hdr:
        sys.exit(f"{tab}: 머리 줄이 다름 {rows[0]}")
    if len({str(r[0]).zfill(6) for r in rows[1:]}) != len(rows) - 1:
        sys.exit(f"{tab}: 같은 종목이 두 줄 — 중단")
    print(f"{tab}: 읽음 {len(rows) - 1:,}줄 · {sum(len(str(v)) for r in rows for v in r) / 1e6:.1f}백만 자", flush=True)
    new = st.ws(tab)
    if new.spreadsheet_id != sheet_id(AWAY[tab]):
        sys.exit(f"{tab}: 새 탭이 Stkler_{AWAY[tab]}에 있지 않음 — 중단")
    got = load(new, hdr)
    if got == [hdr]:                          # 비어 있을 때만 쓴다 — 이미 배치가 쓴 값을 옛 값으로 덮지 않게
        st._write(new, hdr, rows[1:], 400)
        got = load(new, hdr)
    if got != rows:
        sys.exit(f"{tab}: 대조 실패(옛 {len(rows) - 1}줄 · 새 {len(got) - 1}줄) — 옛 탭은 그대로 둠")
    print(f"{tab}: 대조 일치 {len(got) - 1:,}줄", flush=True)


def do_dropold(st, tab):
    """옮긴 뒤 본 시트에 남은 옛 탭을 지운다. 새 탭에 모든 종목이 있고, 줄마다 값이 같거나 더 나중에 쓴 것일 때만."""
    old, hdr = old_tab(st, tab), SCHEMA[tab]
    if old is None:
        print(f"{tab}: 본 시트에 없음 — 이미 지움")
        return
    if st.ws(tab).spreadsheet_id != sheet_id(AWAY[tab]):
        sys.exit(f"{tab}: 새 탭이 Stkler_{AWAY[tab]}에 있지 않음 — 중단")
    a, b = ({str(r[0]).zfill(6): r for r in load(w, hdr)[1:]} for w in (old, st.ws(tab)))
    at = hdr.index("updated")
    same = sum(b.get(c) == r for c, r in a.items())
    bad = [c for c, r in a.items() if c not in b or (b[c] != r and str(b[c][at]) < str(r[at]))]
    print(f"{tab}: 옛 {len(a):,}줄 · 새 {len(b):,}줄 · 같음 {same:,} · 새 탭이 더 나중 {len(a) - same - len(bad):,} · 문제 {len(bad)}", flush=True)
    if bad or not a:
        sys.exit(f"{tab}: 새 탭에 없거나 더 옛 줄이 있음 — 지우지 않음")
    st.sh.del_worksheet(old)
    print(f"{tab}: 본 시트에서 지움", flush=True)


def do_size(st, path=""):
    from concurrent.futures import ThreadPoolExecutor

    def one(w):
        step, n, rows, per = STEP.get(w.title, 400 if w.title.endswith("_c") else 8000), 0, 0, []
        for i in range(1, w.row_count + 1, step):
            for r in w.get(f"A{i}:{_col(w.col_count)}{min(i + step - 1, w.row_count)}", value_render_option=RAW):
                n += sum(len(str(v)) for v in r)
                rows += any(v not in ("", None) for v in r)
                if w.title == "biz_doc" and i + rows > 1 and len(r) > 3 and ":" in str(r[2]):
                    at, z = 3, []
                    for h in str(r[2]).split(","):
                        k = int(h.split(":")[1])
                        z.append(sum(len(str(v)) for v in r[at:at + k]))
                        at += k
                    per.append(z)
            time.sleep(PAUSE * 3)
        return w.title, n, rows, per

    with ThreadPoolExecutor(3) as ex:
        parts = {nm: sh and list(ex.map(one, sh.worksheets())) for nm, sh in (("db", st.sh), ("stock", st.away["STOCK"]), ("doc", st.away["DOC"]))}
    chars = {nm: sum(x[1] for x in v) if v else None for nm, v in parts.items()}      # 한도는 시트마다 따로다
    res = [x for v in parts.values() for x in v or []]
    for t, n, rows, per in sorted(res, key=lambda x: -x[1]):
        print(f"  {t:16}{n / 1e6:>8.1f}백만 자 {rows:>8,}줄")
        for k in range(4):
            v = [z[k] for z in per if len(z) > k]
            if v:
                print(f"      {k + 1}번째 보고서 {len(v):,}건 · {sum(v) / 1e6:.1f}백만 자 · 평균 {sum(v) // len(v):,}")
    print("  합계 " + " · ".join(f"{nm} {'못 잼' if v is None else f'{v / 1e6:.1f}백만 자'}" for nm, v in ((f"Stkler_{k.upper()}", v) for k, v in chars.items())))
    if path:
        Path(path).write_text(json.dumps(chars), encoding="utf-8")


def do_bl(st):
    """단위가 의심되는 수주잔고: 이웃한 보고서끼리 100배 넘게 다르거나, 원문 표(T)의 수주 표를 새 해석으로 읽은 단위가 저장된 것과 다른 종목."""
    from stkler import biz
    jump, unit, hedge, top, n = [], [], [], [], 0
    for r in st.scan("biz"):
        try:
            o = json.loads(r["json"])
        except (ValueError, TypeError, KeyError):
            continue
        bl = {p: x for p, x in (o.get("bl") or {}).items() if x and x.get("total")}
        n += bool(bl)
        c = str(r["code"]).zfill(6)
        if bl:
            top.append((bl[max(bl)]["total"], c))
        v = [bl[p]["total"] for p in sorted(bl)]
        if any(max(a, b) / min(a, b) > 100 for a, b in zip(v, v[1:]) if a > 0 and b > 0):
            jump.append(c)
        if any(re.search(r"금융(부채|자산)|파생|통화|선물환|은행|매도|매입", str(i[0])) for x in bl.values() for i in x.get("items") or []):
            hedge.append(c)
        p = (o.get("T") or {}).get("p", "")
        for t in (o.get("T") or {}).get("t", []):
            g = t.get("r") or []
            col, start = biz._pick_column(g) if g else (None, None)
            if col is None:
                continue
            u = biz._backlog_unit("", 0, g, col, start)[1]      # 표 안에 적힌 단위만
            if u and (p not in bl or bl[p].get("unit") != u):
                unit.append(c)
            break
    print(f"수주잔고 있는 종목 {n:,} · 100배 넘게 뜀 {len(jump)} · 표 안 단위와 다름 {len(unit)} · 환헤지로 보임 {len(hedge)}")
    print("hedge=" + ",".join(hedge) + " unit=" + ",".join(unit) + " top=" + ",".join(c for _, c in sorted(top)[-8:]))
    print("codes=" + ",".join(sorted(set(jump + unit))))



def do_outlier(st):
    from collections import Counter
    from stkler import outlier
    rows, n = outlier.scan(st)
    print(f"이상값 {len(rows):,}건 · {len({r['code'] for r in rows}):,}종목 / {n:,}")
    for (item, kind), k in sorted(Counter((r["item"], r["kind"]) for r in rows).items()):
        some = [r for r in rows if r["item"] == item and r["kind"] == kind][:8]
        print(f"  {item} · {kind} {k}: " + ", ".join(f"{r['name']} {r['period']} x{r['ratio']:.4g}" for r in some))
    for item in ("사업부문별 매출", "지역별 매출"):      # 원문을 찾아볼 종목 — 코드·기간·배율만(로그가 공개다)
        by = {}
        for r in rows:
            if r["item"] == item:
                by.setdefault(r["code"], []).append(f"{r['period']}x{r['ratio']:.3g}")
        print(f"[{item}] {len(by)}종목")
        for c, v in by.items():
            print(f"  {c} " + " ".join(v))


def do_screen(st):
    from stkler.screen import COLS
    vals = st._ws["screen"].get_all_values(value_render_option=RAW)
    hdr, rows = vals[0], [r for r in vals[1:] if any(r)]
    print(f"screen {len(rows):,}종목 · 열 {len(hdr)} · 머리 줄이 COLS와 {'같음' if hdr == COLS else '다름'}")
    for i, k in enumerate(hdr):
        v = [r[i] for r in rows if i < len(r) and r[i] not in ("", None)]
        x = sorted(n for n in v if isinstance(n, (int, float)))
        q = lambda p: f"{x[min(len(x) - 1, int(len(x) * p))]:,.2f}"
        print(f"  {k:12}{len(v):6,}" + (f"   {q(0)} | {q(.05)} | {q(.5)} | {q(.95)} | {q(1)}" if x else ""))


def do_audit(st):
    """사업정보(biz)가 종목마다 어디까지 찼는가 — 최신 보고서에 값이 있는지, 빠진 분기, 단위가 어긋난 부문 영업이익. 개수와 코드만 찍는다."""
    from collections import defaultdict
    cap = {str(r["code"]).zfill(6): float(r.get("mktcap") or 0) for r in st.read("universe")}
    big = set(sorted(cap, key=cap.get, reverse=True)[:300])
    from stkler import biz
    hit, n, nb, new = defaultdict(list), 0, 0, 0
    back = lambda p, k: (lambda t: f"{t // 12}.{t % 12 + 1:02d}")(int(p[:4]) * 12 + int(p[5:]) - 1 - k)
    for r in st.scan("biz"):
        try:
            o = json.loads(r["json"])
        except (ValueError, TypeError, KeyError):
            continue
        c = str(r["code"]).zfill(6)
        src = set((o.get("src") or {}).values())
        if not src or c not in cap:
            continue
        n += 1
        nb += c in big
        new += (o.get("ver") or 0) >= biz.VER
        p = max(src)
        run = [back(p, 3 * i) for i in range(12)]
        first = min((x for x in src if x >= run[-1]), default=p)
        if any(x not in src for x in run if x > first):
            hit["보고서가 중간에 빠짐(최근 3년)"].append(c)
        if p < "2026.09":
            hit["최신 보고서가 2026.09보다 옛것"].append(c)
        for k, name in (("sq", "부문 매출"), ("gq", "지역 매출"), ("rq", "연구개발비"), ("em", "직원"), ("ut", "가동률"), ("bl", "수주잔고")):
            d = {x: v for x, v in (o.get(k) or {}).items() if v}
            said = ((o.get("why") or {}).get(p) or {}).get("reg") if k == "gq" else None      # 회사가 공시하지 않음(biz.why_no_region)
            if said and p not in d:
                hit[f"{name}: 최신 보고서에 회사가 공시하지 않음"].append(c)
            elif not d:
                hit[f"{name}: 하나도 없음"].append(c)
            elif k == "em":
                continue
            elif p not in d:
                hit[f"{name}: 최신 보고서만 빔"].append(c)
            elif k in ("sq", "gq") and any(x in src and x not in d for x in run[:9]):
                hit[f"{name}: 최근 2년 중간이 빔"].append(c)
            if k == "sq" and p in d and back(p, 12) in d:
                a, b = ({x[0] for x in d[y]} - {"합계"} for y in (p, back(p, 12)))
                if not a & b:
                    hit["부문 매출: 1년 전과 이름이 하나도 안 맞음"].append(c)
        oq, one = {x: v for x, v in (o.get("oq") or {}).items() if v}, max(o.get("one") or {"": 0}) >= back(p, 12)      # 사업보고서에만 적는 회사가 많다
        said = ((o.get("why") or {}).get(p) or {}).get("op")
        if p in oq:
            hit["부문 영업이익: 최신까지 있음"].append(c)
        elif said in ("no", "none"):
            hit["부문 영업이익: 최신 보고서에 회사가 공시하지 않음"].append(c)
        elif oq and max(oq) >= back(p, 12):
            hit["부문 영업이익: 최근 1년 안에 끊김"].append(c)
        elif oq:
            hit["부문 영업이익: 1년 넘은 옛 값뿐" + ("(지금은 단일부문)" if one else "")].append(c)
        else:
            hit["부문 영업이익: 없음" + ("(단일부문)" if one else "(표를 못 찾음)")].append(c)
        ann = {}
        for y in (o.get("seg") or {}).values():
            for nm, v in y:
                if nm == "합계":
                    ann.update(v)
        off = []
        for x, v in oq.items():
            tot = next((z for m, z in (o.get("sq") or {}).get(x) or [] if m == "합계"), None) or (ann.get(x[:4]) if x[5:] == "12" else None)
            sv = sum(abs(z[1] or 0) for z in v)
            if tot and tot > 10 and any(z[1] is not None for z in v) and not 0.02 < sv / tot < 50:
                off.append(x)
            elif sv < 1.5 and all(abs(z[2] or 0) < 0.2 for z in v):
                off.append(x)
        if off:
            hit["부문 영업이익 표의 단위가 어긋남" + ("(최근 3년 안)" if max(off) >= run[-1] else "(옛 보고서만)")].append(c)
    print(f"biz {n:,}종목 (그중 시총 상위 300: {nb})")
    print(f"  새 판(v{biz.VER})으로 읽은 종목: {new:,}")
    for k in sorted(hit):
        v = sorted(hit[k], key=lambda c: -cap[c])
        print(f"  {k}: {len(v):,} · 상위300 {sum(c in big for c in v)} · {','.join(v[:25])}")
    for k in hit:
        if "단위가" in k or k.startswith(("부문 영업이익: 없음(표", "부문 영업이익: 1년 넘은 옛 값뿐", "부문 영업이익: 최근 1년", "지역 매출")):     # 다시 읽을 종목(nightly.yml codes)
            print("codes " + k + "=" + ",".join(sorted(hit[k])))


def main():
    mode, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    st = SheetStore()
    if mode == "probe":
        for gap in map(int, arg.split(",")):
            time.sleep(gap)
            for nm, tab in (("Stkler_DB", "universe"), ("Stkler_STOCK", "company"), ("Stkler_DOC", "biz_doc")):
                res = []
                for i in (40, 41):
                    t = time.time()
                    st._ws[tab].get(f"A{i}:C{i}", value_render_option=RAW)
                    res.append(f"{time.time() - t:.2f}s")
                print(f"{gap}초 쉰 뒤 {nm} 첫 읽기 {res[0]} · 바로 다음 {res[1]}", flush=True)
        return
    if mode == "check":
        do_check(st)
        return
    if mode == "outlier":
        do_outlier(st)
        return
    if mode in ("move", "dropold"):
        for t in (arg.split(",") if arg else [t for t, k in AWAY.items() if k == "STOCK"]):
            (do_move if mode == "move" else do_dropold)(st, t.strip())
        return
    if mode == "size":
        do_size(st, arg)
        return
    if mode == "bl":
        do_bl(st)
        return
    if mode == "screen":
        do_screen(st)
        return
    if mode == "audit":
        do_audit(st)
        return
    if mode == "seg":
        do_seg(st)
        return
    if mode == "util":
        do_util(st)
        return
    if mode == "pack":
        for t in arg.split(","):
            do_pack(st, t.strip())
    elif mode == "drop":
        w = st._ws.get(arg)
        base = arg[:-2] if arg.endswith("_c") else arg
        if w is None or base in SCHEMA:
            sys.exit(f"{arg}: 없거나 쓰는 탭 — 지우지 않음")
        if any(any(r) for r in w.get_all_values()):
            sys.exit(f"{arg}: 내용이 있음 — 지우지 않음")
        st.sh.del_worksheet(w)
        print(f"{arg}: 빈 탭 삭제")
    elif mode != "list":
        sys.exit("list | pack | drop | probe")
    tot = 0
    for w in [w for sh in (st.sh, *st.away.values()) if sh for w in sh.worksheets()]:
        n = w.row_count * w.col_count
        tot += n
        base = w.title[:-2] if w.title.endswith("_c") else w.title
        print(f"  {w.title:16}{w.row_count:>8} x {w.col_count:<4}= {n:>10,}{'' if base in SCHEMA else '   ← 안 씀'}")
    print(f"  합계 {tot:,}칸")


if __name__ == "__main__":
    main()
