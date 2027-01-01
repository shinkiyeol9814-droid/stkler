"""
사업정보 — 정기보고서(사업·반기·분기) 원문의 'II. 사업의 내용'에서 표를 뽑는다.

  - 부문별 매출(연간): 사업보고서 '매출 및 수주상황'(없으면 '주요 제품')의 첫 실적 표 — 제N기 열을 연도로 바꿔 억원으로
  - 수주잔고·가동률(보고서마다): 사용자의 Stockapp `dart_fin.py`(parse_backlog·parse_utilization) 로직을 옮겼다
  - 최근 보고서의 관련 표 원본(주요 제품 · 원재료 및 생산설비 · 매출 및 수주상황) — 화면에 표로 그대로 보인다

원문은 보고서 1건이 압축 400KB / 펼치면 6~10MB라 저장하지 않는다. 뽑은 결과만 biz 탭(종목당 한 줄 JSON)에 둔다.
원문은 한 번 나오면 바뀌지 않는다(정정은 새 접수번호) → 읽은 접수번호는 다시 받지 않는다.
"""
import base64
import gzip
import html
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile

from stkler import dart

# ---------------------------------------------------------------- 원문
_TAG = re.compile(r"<[^>]+>")
_TABLE = re.compile(r"<TABLE\b.*?</TABLE>", re.S | re.I)
_TR = re.compile(r"<TR\b[^>]*>(.*?)</TR>", re.S | re.I)
_CELL = re.compile(r"<(TH|TD|TE|TU)\b([^>]*)>(.*?)</\1>", re.S | re.I)
_TITLE = re.compile(r"<TITLE[^>]*>(.*?)</TITLE>", re.S | re.I)


def _zip_or_none(raw, rcept_no):
    """압축 파일이면 그대로, 아니면 None. 한도 초과(020)는 '파일 없음'으로 넘기지 않고 멈춘다."""
    if raw[:2] == b"PK":
        return raw
    m = re.search(rb"<status>(\d+)</status>", raw)
    st = m.group(1).decode() if m else "?"
    if st == "020":
        raise dart.RateLimited("원문 호출 한도")
    if st not in ("013", "014"):
        raise RuntimeError(f"DART 원문 {rcept_no} 상태 {st}")
    return None


def document(rcept_no):
    """원문 XML 전체(본문 + 첨부를 이어 붙임 — 첫 파일이 본문이라는 보장이 없다). DART에 파일이 없으면 None."""
    raw = _zip_or_none(dart._get("document.xml", rcept_no=rcept_no), rcept_no)
    if raw is None:
        return None
    z = zipfile.ZipFile(io.BytesIO(raw))
    parts = []
    for n in sorted(z.namelist(), key=lambda n: -z.getinfo(n).file_size):
        b = z.read(n)
        try:
            parts.append(b.decode("utf-8"))
        except UnicodeDecodeError:
            parts.append(b.decode("euc-kr", errors="replace"))
    return "\n".join(parts)


def _txt(x):
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", x))).strip()


def _attr(attrs, name):
    m = re.search(name + r'\s*=\s*"?(\d+)"?', attrs, re.I)
    return int(m.group(1)) if m else 1


def grid(block):
    """COLSPAN/ROWSPAN을 펼친 2차원 표."""
    out, carry = [], {}
    for rhtml in _TR.findall(block):
        row = {}
        for col in list(carry):
            t, rem = carry[col]
            row[col] = t
            if rem <= 1:
                del carry[col]
            else:
                carry[col] = [t, rem - 1]
        c = 0
        for _tag, attrs, inner in _CELL.findall(rhtml):
            while c in row:
                c += 1
            t = _txt(inner)
            cs, rs = _attr(attrs, "COLSPAN"), _attr(attrs, "ROWSPAN")
            for k in range(cs):
                row[c + k] = t
                if rs > 1:
                    carry[c + k] = [t, rs - 1]
            c += cs
        width = max(row) + 1 if row else 0
        out.append([row.get(i, "") for i in range(width)])
    return out


_ONE_NUM = re.compile(r"[(△▽-]?\d{1,3}(?:,\d{3})*\)?|-")


def _many(x):
    """한 칸에 든 숫자 여러 개 → ['63,878', '27,619', …]. 하나이거나 숫자가 아니면 []."""
    ps = (x or "").split()
    if len(ps) == 1 and ps[0].count(",") > 1:         # 줄 사이 공백마저 없는 칸 '63,87827,61991,496' — 앞 둘의 합이 끝 값일 때만
        cut = re.fullmatch(r"(\d{1,3}(?:,\d{3})+|-)(\d{1,3}(?:,\d{3})+|-)(\d{1,3}(?:,\d{3})+)", ps[0])
        n = [float(p.replace(",", "")) if p != "-" else 0 for p in cut.groups()] if cut else []
        return list(cut.groups()) if n and abs(n[0] + n[1] - n[2]) <= 2 else []
    if len(ps) < 2 or not any("," in p for p in ps) or not all(_ONE_NUM.fullmatch(p) for p in ps):
        return []
    return ps


def _unfold(g):
    """한 칸에 내수·수출·계 세 줄을 함께 적은 표(금강공업)를 줄마다 나눈다."""
    out = []
    for r in g:
        n = max((len(_many(c)) for c in r), default=0)
        if n < 2:
            out.append(r)
            continue
        cols = []
        for c in r:
            ps = _many(c)
            lab = [x.replace(" ", "") for x in re.findall(r"내\s*수|수\s*출|합\s*계|소\s*계|총\s*계|계", c)]
            cols.append(ps if len(ps) == n else lab if len(lab) == n else c.split() if len(c.split()) == n and set(c.split()) == {"-"} else [c] * n)
        out += [list(x) for x in zip(*cols)]
    return out


def num(x):
    """'1,234' '(1,234)' '△1,234' '-' → float | None. 한 칸에 '63,878 27,619 91,497'처럼 여러 줄이 든 것은 숫자 하나가 아니다(금강공업)."""
    if len(_many(x)) > 1:
        return None
    x = (x or "").replace(",", "").replace(" ", "").strip()
    neg = x.startswith("(") and x.endswith(")")
    if neg:
        x = x[1:-1]
    if x.startswith("△") or x.startswith("▽"):
        neg, x = True, x[1:]
    if re.fullmatch(r"-?\d+(\.\d+)?", x):
        v = float(x)
        return -v if neg else v
    return None


_UNIT_RE = re.compile(r"단위\s*[:：]\s*([^\)\]<,\s]+)")
_UNIT_MULT = {"조원": 1e12, "십억원": 1e9, "억원": 1e8, "백만원": 1e6, "천원": 1e3, "원": 1.0}


def unit_mult(txt, pos):
    """표 바로 앞의 '(단위 : 백만원)' → (원 배수, 단위 글자)."""
    last = None
    for m in _UNIT_RE.finditer(txt[max(0, pos - 3000):pos]):
        amt = re.match(r"[^)\]<]*금액\s*[:：]\s*(조원|십억원|억원|백만원|천원|원)", txt[max(0, pos - 3000) + m.start():pos])      # '(단위: 수량:톤, 금액:천원)'
        last = amt.group(1) if amt else m.group(1).strip()
    if not last:
        return None, None
    for k, v in _UNIT_MULT.items():
        if last.endswith(k):
            return v, last
    return None, last


# ---------------------------------------------------------------- 수주잔고 (Stockapp dart_fin.parse_backlog)
def table_unit(txt, pos, g):
    """표 안 첫 줄들의 '(단위: 천원)'이 있으면 그것, 없으면 표 앞 글."""
    head = " ".join(c for r in g[:2] for c in dict.fromkeys(r))
    if _UNIT_RE.search(head):
        return unit_mult(head, len(head))
    return unit_mult(txt, pos)


_REV_ROW = re.compile(r"^[ㆍ·•\-\[]*(?:[ⅠI1]\.?)?(매출액?|영업수익|수익\(매출액\)|매출액\(영업수익\)|매출및지분법손익|총매출액|수익)(\(주석?[\d,]*\))?\]?$")


def revenue(txt, fy=0):
    """이번 보고서의 누적 매출(억원) — '요약재무정보'(비어 있으면 손익계산서)의 이번 열(연결이 먼저 나온다). 부문·지역 표의 단위를 검산하는 데 쓴다. 못 찾으면 None.
    원으로 적고 '천원'이라 쓴 표가 요약표(애니플러스 2024.09)에도 손익계산서(동신건설 2023.09)에도 있다 — 둘이 1,000배·100만 배 다르면
    부문별 매출 표에 적힌 합계와 ±10%로 맞는 쪽을, 가릴 수 없으면 손익계산서를 믿는다."""
    m = re.search(r"<TITLE[^>]*>[^<]*요약\s*재무\s*정보[^<]*</TITLE>", txt)
    if not m:
        return None
    whole, txt = txt, txt[m.end():m.end() + 600000]      # 단위는 이 장 안에서만 찾는다 — 앞 장 끝의 '천원'을 가져온 적이 있다(우양피앤엘 2026.06)
    mult = first = None                               # 단위는 첫 표 앞에만 적고 매출은 둘째 표에 있는 회사(KCC) — 표에 단위가 없으면 앞 표의 단위를 잇는다
    for tm in _TABLE.finditer(txt):                   # 요약표가 비어 있으면 바로 뒤의 손익계산서
        g = grid(tm.group(0))
        unit = table_unit(txt, tm.start(), g)[0]
        mult = unit or mult
        i = next((i for i, r in enumerate(g) if r and _REV_ROW.match(r[0].replace(" ", ""))), None)
        if not i:
            continue
        r, labels = g[i], _head_labels(g, min(i, 3))
        cols = [c for c in range(1, len(r)) if num(r[c]) is not None]
        if not cols:
            continue
        v = num(r[_pick_cur(labels, [c for c in range(1, len(r)) if c in cols or r[c].strip() == "-" and _PER_ANY.search(labels[c])])])      # 3개월·누적이 나란하면 누적
        if v is None:                                 # 이번 기간이 '-'(매출 없음) — 지난해 값을 가져오지 않는다(지아이이노베이션)
            continue
        k = 1.0 if mult is None or v * mult > 1e15 else mult      # 단위가 없거나 '백만원'이라 적고 원으로 적은 표(마음AI) — 1,000조원이 넘는 매출은 없다
        if v * k < 1e8:
            continue
        v = v * k / 1e8
        if first is None:
            first = v
        elif unit and re.search(r"손\s*익\s*계\s*산\s*서", _txt(txt[max(0, tm.start() - 3000):tm.start()])[-300:]):
            if not any(0.98 <= first / v / b <= 1.02 for b in (1e3, 1e-3, 1e6, 1e-6)):
                return first
            return first if 0.9 <= (_seg_total(segments(whole, fy)) or 0) / first <= 1.1 else v
    return first


_BACKLOG_KW = re.compile(r"수주잔고|수주잔액|계약잔액")
_OPENING_KW = re.compile(r"기초|전기말|기시")       # 기초 잔액을 잡으면 추이가 일직선이 된다(HD현대중공업)
_TOTAL_KW = re.compile(r"^(합계|계|소계|총계)$")


def _pick_column(g):
    for i, row in enumerate(g):
        cols = [c for c, v in enumerate(row)
                if _BACKLOG_KW.search(v.replace(" ", "")) and not _OPENING_KW.search(v.replace(" ", ""))]
        if not cols:
            continue
        group = [cols[-1]]                         # 기초/기말이 나란히 있으면 기말이 뒤
        for c in reversed(cols[:-1]):
            if c == group[0] - 1 and row[c] == row[group[0]]:
                group.insert(0, c)
            else:
                break
        if i + 1 < len(g):                         # '수량/금액'으로 한 번 더 쪼개지는 양식
            money = [c for c in group if c < len(g[i + 1]) and "금액" in g[i + 1][c].replace(" ", "")]
            if money:
                return money[0], i + 2
        return group[-1], i + 1
    return None, None


_NOT_ORDER = re.compile(r"금융기관|통화선도|선물환|파생상품|계약환율|약정환율")       # 환헤지 계약의 '계약잔액'(016380·000490)
_FX_HDR = re.compile(r"USD|EUR|JPY|CNY|US\$|달러|외화|유로|엔화|위안")
_WON_HDR = re.compile(r"\((?:단위[:：])?(조원|십억원|억원|백만원|천원|원)\)")


def _backlog_unit(txt, pos, g, col, start):
    """수주 표의 단위 — 고른 열의 머리 칸 → 표 안 첫 줄들의 '(단위: 천원)' → 표 앞 글 순서(가까운 것부터).
    표 앞 글만 보면 다른 표의 단위를 집는다(2026-12-23: 234300의 '천원' 표를 백만원으로, 226340의 '원화환산' 열을 백만원으로 읽었다)."""
    hdr = "".join(r[col] for r in g[:start] if col < len(r)).replace(" ", "")
    if "원화환산" in hdr or "원화금액" in hdr:
        m = _WON_HDR.search(hdr)
        return (_UNIT_MULT[m.group(1)], m.group(1)) if m else (1.0, "원")
    if _FX_HDR.search(hdr):
        return None, None                          # 외화 잔고 — 환율을 모르니 쓰지 않는다
    m = _WON_HDR.search(hdr)
    if m:
        return _UNIT_MULT[m.group(1)], m.group(1)
    head = " ".join(c for r in g[:start] for c in dict.fromkeys(r))
    if _UNIT_RE.search(head):
        mult, unit = unit_mult(head, len(head))
        if mult is not None:
            return mult, unit
    return unit_mult(txt, pos)


def _balanced(row, col, total):
    """합계 줄 안에서 '수주총액 − 기납품액 = 잔고'가 맞는가(0.5% 안) — 맞으면 합계는 오타가 아니다."""
    vs = [v for v in (num(c) for c in row[:col]) if v]
    return any(abs(a - b - total) <= abs(total) * 0.005 for a in vs for b in vs if a is not b)


def backlog(txt):
    """{total(억원), unit, items:[[이름, 억원]]} | None — 앞에 나온 표(사업의 내용, 전사 기준)를 쓴다."""
    for tm in _TABLE.finditer(txt):
        block = tm.group(0)
        head = _txt(block)[:4000]
        if not _BACKLOG_KW.search(head) or (_NOT_ORDER.search(head) and not re.search(r"수주|납기|납품|도급|공사", head)):
            continue
        g = grid(block)
        col, start = _pick_column(g)
        if col is None:
            continue
        mult, unit = _backlog_unit(txt, tm.start(), g, col, start)
        if mult is None:
            continue                               # 단위를 모르면 숫자에 의미가 없다
        total, acc, n, items, sure = None, 0.0, 0, [], False
        for row in g[start:]:
            if col >= len(row):
                continue
            v = num(row[col])
            if v is None:
                continue
            first = (row[0] if row else "").replace(" ", "")
            if _TOTAL_KW.match(first):
                total, sure = v, _balanced(row, col, v)
                break
            acc += v
            n += 1
            if row[0].strip():
                items.append([row[0].strip()[:40], round(v * mult / 1e8, 1)])
        if total is None and n:
            total = acc
        if total is None:
            continue
        if n and acc > 0 and not (acc * 0.5 <= total <= acc * 2.0):   # 합계 오타(삼성중공업 '323.129')
            if sure:
                items = []                         # 품목 줄의 칸이 밀린 보고서(182400) — 합계만 쓴다
            else:
                total = acc
        return {"total": round(total * mult / 1e8, 1), "unit": unit, "items": items[:15]}
    return None


# ---------------------------------------------------------------- 가동률 (Stockapp dart_fin.parse_utilization)
_UTIL_KW = re.compile(r"가동률")
_UTIL_SENT = re.compile(r"평균\s*가동률\s*[=:]?\s*([\d.]+)\s*%")
_UTIL_OWNER = re.compile(r"([^\s|.,·]{2,30}?)\s*의\s*가동률은")


def _pct(x):
    x = (x or "").replace(",", "").replace(" ", "").strip()
    if not x.endswith("%"):
        return None
    try:
        return float(x[:-1])
    except ValueError:
        return None


_PERIOD_HDR = re.compile(r"제\d+기|(19|20)\d{2}년|당(분|반)?기|전(분|반)?기")
_LABEL_HDR = re.compile(r"부문|구분|제품|품목|사업$")
_SKIP_HDR = re.compile(r"회사|사업장|공장|소재지|비고")
_UNIT_PCT = re.compile(r"단위\s*[:：]\s*%")


def _util_by_period(g, fy):
    """머리에 '가동률' 글자가 없고 기간 열마다 %가 적힌 표 → ([[부문, %]], 합계) | None.
    HS효성첨단소재: 사업부문 | 지배회사 및 주요종속회사 | 주요 제품 | 사업장 | 제9기3분기(2026년 1~9월) | 제8기 | 제7기 | 비고
    → 이번 보고서 기간 열(보고서 연도가 적힌 열, 없으면 첫 기간 열)만 읽는다. 표가 '가동률' 표인지는 부르는 쪽이 앞글로 판단한다."""
    for h, row in enumerate(g[:4]):
        per = [c for c, v in enumerate(row) if _PERIOD_HDR.search(v.replace(" ", ""))]
        if per:
            break
    else:
        return None
    col = next((c for c in per if fy and str(fy) in row[c].replace(" ", "")), per[0])
    if (col + 1 < len(row) and row[col + 1] == row[col]) or (col > 0 and row[col - 1] == row[col]):
        return None                                # 기간 칸이 병합돼 아래 줄에 세부 열(매출액·비중 등)이 있다 — 가동률 열을 알 수 없다
    lab = [c for c in range(col) if _LABEL_HDR.search(row[c].replace(" ", "")) and not _SKIP_HDR.search(row[c])] or [0]
    got, total = [], None
    for r in g[h + 1:]:
        if col >= len(r):
            continue
        v = _pct(r[col])
        if v is None or not 0 < v <= 300:
            continue
        parts = [(r[c] or "").strip() for c in lab if c < len(r)]
        if parts and _TOTAL_KW.match(parts[0].replace(" ", "")):
            total = v if total is None else total
            continue
        got.append((parts, v))
    if not got and total is None:
        return None
    k = 1                                          # 첫 라벨 칸(부문)으로 구분되면 그것만, 겹치면 다음 칸(제품)을 붙인다
    while k < len(lab) and len({tuple(p[:k]) for p, _ in got}) < len(got):
        k += 1
    rows = []
    for parts, v in got:
        ps = []
        for p in parts[:k]:
            if p and (not ps or ps[-1] != p):
                ps.append(p)
        rows.append([" · ".join(ps)[:40] or "-", v])
    return rows, total


def utilization(txt, fy=None):
    """{rows:[[부문, %]], total} | None"""
    rows, total = [], None
    prev_end = 0                                   # 앞 표(2줄 이상)가 끝난 곳 — 그 뒤 글이 이 표의 제목·단위다
    for tm in _TABLE.finditer(txt):
        block = tm.group(0)
        g = grid(block)
        lead = txt[max(prev_end, tm.start() - 1500):tm.start()]
        if sum(1 for r in g if any(c.strip() for c in r)) >= 2:
            prev_end = tm.end()
        if not _UTIL_KW.search(_txt(block)[:3000]):
            # 기간별 % 표: 바로 앞 글에 '가동률'이 있거나, 단위가 %이고 조금 더 앞 글(표 제외)에 '가동률'이 있을 때만
            lead_txt = _txt(lead).replace(" ", "")
            near = _UTIL_KW.search(lead_txt)
            if not near and _UNIT_PCT.search(_txt(lead)):
                near = _UTIL_KW.search(_txt(_TABLE.sub(" ", txt[max(0, tm.start() - 4000):tm.start()])).replace(" ", ""))
            if not near or len(g) < 2:
                continue
            got = _util_by_period(g, fy)
            if not got:
                continue
            for label, v in got[0]:
                if not any(x[0] == label for x in rows):
                    rows.append([label, v])
            if got[1] is not None and total is None:
                total = got[1]
            continue
        if len(g) < 2:
            continue
        hdr = col = None
        for i, row in enumerate(g):
            hits = [c for c, v in enumerate(row) if _UTIL_KW.search(v.replace(" ", ""))]
            if hits:
                hdr, col = i, hits[-1]
        if hdr is None:
            continue
        for row in g[hdr + 1:]:                    # 표가 여럿이면 모두 합친다(삼성전자: DX는 대수, DS는 시간)
            if col >= len(row):
                continue
            v = _pct(row[col])
            if v is None:
                continue
            parts = []
            for c in range(min(col, len(row))):
                cell = (row[c] or "").strip()
                if not cell or re.search(r"\d", cell):
                    break
                if not parts or parts[-1] != cell:
                    parts.append(cell)
            label = " · ".join(parts[:3]) or "-"
            if _TOTAL_KW.match(label.replace(" ", "")):
                total = v if total is None else total
                continue
            if not any(x[0] == label for x in rows):
                rows.append([label[:40], v])
    if rows or total is not None:
        return {"rows": rows[:15], "total": total}
    plain = re.sub(r"\s+", " ", _TAG.sub(" ", txt))     # 서술형(한화오션 '평균가동률 = 100.0%')
    out = []
    for m in _UTIL_SENT.finditer(plain):
        try:
            v = float(m.group(1))
        except ValueError:
            continue
        if not 0 < v <= 200:
            continue
        owners = _UTIL_OWNER.findall(plain[max(0, m.start() - 600):m.start()])
        label = re.sub(r"^[A-Za-z/]{1,4}(?=[가-힣])", "", owners[-1].strip()) if owners else "전사"
        if not any(x[0] == label for x in out):
            out.append([label[:40], v])
    return {"rows": out[:15], "total": None} if out else None


# ---------------------------------------------------------------- 사업의 내용 소절
SEC_KEEP = re.compile(r"주요\s*제품|원재료|생산|매출|수주")


def sections(txt):
    """'사업의 내용' 장의 소절 [(제목, 본문, 본문 시작 위치)]."""
    m = re.search(r"<TITLE[^>]*>\s*I{1,2}\.\s*사업의\s*내용\s*</TITLE>", txt)
    if not m:
        return []
    end = re.search(r"<TITLE[^>]*>\s*III\.", txt[m.end():])
    stop = m.end() + end.start() if end else len(txt)
    out, title, pos = [], None, m.end()
    for t in _TITLE.finditer(txt, m.end(), stop):
        if title is not None:
            out.append((title, txt[pos:t.start()], pos))
        title, pos = _txt(t.group(1)), t.end()
    if title is not None:
        out.append((title, txt[pos:stop], pos))
    return out


def detail_sections(txt, kw):
    """보고서 끝 'XII. 상세표' 장으로 빼 둔 소절(본문에는 '상세표-5 참조'만 있다 — 한국무브넥스) [(제목, 본문, 본문 시작 위치)]."""
    ts = list(_TITLE.finditer(txt))
    i = next((i for i, t in enumerate(ts) if re.match(r"[IVXⅠ-Ⅻ]+\s*\.\s*상세표", _txt(t.group(1)))), None)
    out = []
    for k in range(i + 1, len(ts)) if i is not None else ():
        name = _txt(ts[k].group(1))
        if not re.match(r"\d+\s*\.", name):              # 다음 장(전문가의 확인)·첨부 문서
            break
        if re.search(kw, name):
            out.append((name, txt[ts[k].end():ts[k + 1].start() if k + 1 < len(ts) else len(txt)], ts[k].end()))
    return out


def _short(title):
    return re.sub(r"^\d+\.\s*|\([^)]*\)", "", title).strip()


def tables(txt, max_rows=30, max_chars=30000):
    """관련 소절의 표 원본 [{s:소절, u:단위, r:[[셀...]], n:주석}] — 1행짜리 '(단위 : …)'·'※ …' 표는 앞뒤 표에 붙인다."""
    out, size = [], 0
    for title, body, base in sections(txt):
        if not SEC_KEEP.search(title):
            continue
        unit = None
        for tm in _TABLE.finditer(body):
            g = [[c[:60] for c in r] for r in grid(tm.group(0)) if any(c.strip() for c in r)]
            if not g:
                continue
            flat = " ".join(" ".join(r) for r in g)
            if len(g) == 1 and _UNIT_RE.search(flat) and len(flat) < 80:
                unit = _UNIT_RE.search(flat).group(1)
                continue
            if len(g) <= 2 and flat.lstrip().startswith("※"):
                if out:
                    out[-1]["n"] = (out[-1].get("n", "") + " " + flat[:300]).strip()
                continue
            if len(g) < 2:
                continue
            # 병합 셀을 펼치면 같은 값이 옆 칸에 반복된다 → 한 줄 안의 연속 중복을 접는다
            g = [[c for i, c in enumerate(r) if i == 0 or c != r[i - 1]] for r in g][:max_rows]
            t = {"s": _short(title), "u": unit, "r": g}
            size += len(str(t))
            if size > max_chars:
                return out
            out.append(t)
            unit = None
    return out


# ---------------------------------------------------------------- 기간 열이 있는 표 (부문 매출 · 연구개발비 · 지역)
_PER_ANY = re.compile(r"제\s*\d+\s*(?:\(\s*[당전]+\s*\)\s*)?(?:반|분)?기|20\d{2}|당\s*기|전\s*기|당\s*분\s*기|당\s*반\s*기|전\s*분\s*기")


_TERM = re.compile(r"제\s*(\d+)\s*(?:\(\s*[당전]+\s*\)\s*)?(?:반|분)?기")       # '제 28(당) 기'도 있다(로보티즈)


def _pick_cur(labels, cols, fy=0):
    """이번 보고서의 누적 열 — 가장 나중 기간(제N기·연도)을 고르고 그 안에서 누적 > 3개월 아닌 것 > 첫 열.
    연도를 옛날 순(왼쪽이 과거)으로 적는 회사가 있어 첫 열을 그냥 쓰면 안 된다(로보티즈, 2026-12-19)."""
    for rx in (_TERM, re.compile(r"((?:19|20)\d{2})")):
        k = {c: max((int(x) for x in rx.findall(labels[c])), default=None) for c in cols}
        if None in k.values():
            continue
        ok = [v for v in k.values() if rx is _TERM or not fy or v <= fy]
        if ok:
            cols = [c for c in cols if k[c] == max(ok)]
            break
    return next((c for c in cols if "누적" in labels[c]), None) or \
        next((c for c in cols if "3개월" not in labels[c].replace(" ", "")), cols[0])


_PROFIT = re.compile(r"영업이익|영업손익|순이익|순손익|총자산|자산총액")


def period_table(g, mult, fy):
    """기간 열이 2개 이상인 표 → {cols:[열 이름], cur:현재 누적 열 위치, years:{위치: 연도}, rows:[[머리 칸들, [값(억원)...]]]}.
    머리 줄(최대 3줄)을 열마다 이어 붙여 '제58기 3분기 · 누적'처럼 읽는다. 수량/금액으로 나뉘면 금액만."""
    first = next((i for i, r in enumerate(g) if any(num(c) is not None for c in r[1:])), None)
    if first is None or first == 0:
        return None
    head = g[max(0, first - 3):first]
    width = max(len(r) for r in g)
    labels = []
    for c in range(width):
        parts = []
        for r in head:
            v = (r[c] if c < len(r) else "").strip()
            if v and v not in parts:
                parts.append(v)
        labels.append(" ".join(parts))
    pcols = [c for c, l in enumerate(labels) if _PER_ANY.search(l)]
    lead_to = min(pcols, default=0)
    if any("금액" in labels[c] for c in pcols):
        pcols = [c for c in pcols if "금액" in labels[c]]
    pcols = [c for c in pcols if "수량" not in labels[c] and "비중" not in labels[c] and "%" not in labels[c]]
    if any("원화" in labels[c] for c in pcols):          # 수량·외화·원화가 나란한 표(419050)
        pcols = [c for c in pcols if "원화" in labels[c]]
    gain = [c for c in pcols if _PROFIT.search(labels[c].replace(" ", "")) and "매출" not in labels[c]]
    if gain and sum("매출" in labels[c] for c in pcols) != 1:      # 매출액·영업이익 열이 나란하면 매출만, 영업이익뿐인 표(웅진)는 쓰지 않는다
        pcols = [c for c in pcols if c not in gain]              # 매출이 한 열뿐이면 다른 해 머리를 잘못 적은 것(웅진 2024.06)
    if len(pcols) < 2:
        return None
    cur = _pick_cur(labels, pcols, fy)
    whole = [c for c in pcols if "3개월" not in labels[c].replace(" ", "")]
    term = {c: int(m.group(1)) for c in whole if (m := _TERM.search(labels[c]))}
    newest = max(term.values(), default=0)
    years = {c: _col_year(labels[c], newest - term[c] if len(term) == len(whole) else i, fy) for i, c in enumerate(whole)}
    rows = []
    for r in g[first:]:
        vals = [num(r[c]) if c < len(r) else None for c in pcols]
        if all(v is None for v in vals):
            continue
        lead = [_name(x) for x in r[:lead_to] if x.strip() and num(x) is None]
        if lead:
            rows.append([lead, [None if v is None else round(v * mult / 1e8, 1) for v in vals]])
    return {"cols": pcols, "cur": pcols.index(cur), "years": {pcols.index(c): y for c, y in years.items()}, "rows": rows}


def _name(x):
    """'해 양플 랜 트' '합 계' 처럼 글자 사이에 낀 공백을 뺀다('DX 부문'은 그대로)."""
    return re.sub(r"(?<=[가-힣])\s+(?=[가-힣])", "", x.replace("&cr;", " ").strip())


def _col_year(label, i, fy):
    m = re.search(r"(20\d{2}|19\d{2})", label)
    return int(m.group(1)) if m else fy - i


_NOT_SALES = re.compile(r"영업이익|영업손익|순이익|이익|손실|내부|조정|제거|연결조정|비중|%")


_NOTE = re.compile(r"\(\s*(주\s*\d*|\*\s*\d*)\s*\)|\s*\*+\s*\d*$")       # 이름 뒤 각주 '(주1)' '(*1)' — 보고서마다 붙었다 빠졌다 한다
_SUBTOTAL = re.compile(r"^(부문|사업부문|품목|제품)?(합계|소계|총계|계)$")
_TRADE = re.compile(r"^(수출|내수|국내|해외)$")
_GRAND = ("합계", "총합계", "매출합계", "매출총계", "매출계", "영업수익", "매출액", "총매출액")


def _same_sum(vs, s):
    """vs의 줄들을 더하면 s인가 — 값이 있는 모든 열에서(반올림 오차 0.5%까지)."""
    ok = 0
    for i, t in enumerate(s):
        if t is None:
            continue
        if abs(sum(v[i] or 0 for v in vs) - t) > max(1.0, abs(t) * 0.005):
            return False
        ok += bool(t)
    return ok > 0


def _drop_sums(kept, tot):
    """부문 합이 합계보다 크면 소계 줄을 값으로 찾아 뺀다 — 이름·층이 제각각이어도 바로 앞(또는 뒤) 줄들의 합과 같은 줄은 소계다."""
    over = lambda ks: tot is not None and any(t and sum(v[i] or 0 for _, v in ks) > t * 1.02 + 1 for i, t in enumerate(tot))
    i = 0
    while over(kept) and i < len(kept):
        path, v = kept[i]
        pre = next((n for n in range(2, i + 1) if _same_sum([x for _, x in kept[i - n:i]], v)), None)
        post = None if pre else next((n for n in range(2, len(kept) - i) if _same_sum([x for _, x in kept[i + 1:i + 1 + n]], v)), None)
        named = _SUBTOTAL.match(path[-1].replace(" ", "")) or any(_SUBTOTAL.match(x.replace(" ", "")) for x in path)
        if named or pre or post:
            kept = kept[:i] + kept[i + 1:]
            i = 0
        else:
            i += 1
    return kept


def _label_rows(cand):
    """[[머리 칸들, 값들]] → [[이름, 값들]]. 같은 부문이 여러 줄이면 '부문 · 품목', 묶음마다 합계 줄이 있으면 그 줄만.
    같은 이름이 두 번 나오지 않는다(화면이 이름으로 묶는다)."""
    # 영업이익·내부매출 줄이 섞인 표(부문 · 매출액/영업이익)는 매출 줄만, 머리의 '- ' 표시는 뺀다
    cand = [([_NOTE.sub("", re.sub(r"^[-·ㆍ\s]+", "", x)).strip() for x in lead], v) for lead, v in cand]
    cand = [(lead, v) for lead, v in cand if lead[0] and not _NOT_SALES.search(" ".join(lead[1:] or lead).replace(" ", ""))]
    cand = [(lead[:-1] if len(lead) > 1 and re.fullmatch(r"매출액?|순?매출|영업수익", lead[-1].replace(" ", "")) else lead, v)
            for lead, v in cand]
    tot, body, sums = None, [], []
    for lead, v in cand:
        path = []
        for x in lead:
            if x and (not path or path[-1] != x):
                path.append(x)
        first = path[0].replace(" ", "")
        if _TOTAL_KW.match(first) or first in _GRAND or re.fullmatch(r"(총|순)매출액?(합계|총계|계)?", first):
            tot = v                                  # 합계가 수출·내수·합계로 여러 줄이면 마지막 줄
            sums.append((path[-1].replace(" ", ""), v))
        else:
            body.append((path, v))
    if len(sums) == 2 and {n for n, _ in sums} in ({"내수", "수출"}, {"국내", "해외"}):       # 합계 아래 내수·수출만 있고 둘을 더한 줄이 없다(마음AI)
        tot = [a if b is None else b if a is None else round(a + b, 1) for a, b in zip(sums[0][1], sums[1][1])]
    # 묶음 합계 줄이 있으면(부문마다 수출·내수·합계) 그 묶음은 합계 줄만. 합계가 두 겹이면 바깥 것을, 바깥이 하나뿐이면 안쪽 것을 쓴다
    # '차부품 | 소계 | 수출·내수·합계'처럼 소계 안을 다시 나눈 줄은 '차부품 | 합계'와 같다(한국무브넥스)
    body = [([path[0], *path[2:]] if len(path) > 2 and _SUBTOTAL.match(path[1].replace(" ", "")) else path, v) for path, v in body]
    subs = [tuple(path[:-1]) for path, _ in body if len(path) > 1 and _SUBTOTAL.match(path[-1].replace(" ", ""))]
    outer = {a for a in subs if not any(b != a and a[:len(b)] == b for b in subs)}
    heads = {tuple(path[:1]) for path, _ in body}
    if len(outer) == 1 and len(heads) == 1:
        inner = {a for a in subs if a not in outer}
        outer = inner if len(inner) > 1 else outer
        body = [(path, v) for path, v in body if not (_SUBTOTAL.match(path[-1].replace(" ", "")) and tuple(path[:-1]) not in outer)]
    if len(outer) == 1:
        # 한 묶음에만 소계가 있고 그 안이 품목이면(RFHIC: 제품 › GaN 트랜지스터·전력증폭기·MMIC·소계) 소계를 버리고 품목을 남긴다 — 둘 다 두면 두 번 더해진다
        a = next(iter(outer))
        inside = [(path, v) for path, v in body if len(path) == len(a) + 1 and tuple(path[:-1]) == a]
        leaf = [(path, v) for path, v in inside if not _SUBTOTAL.match(path[-1].replace(" ", ""))]
        sub = [v for path, v in inside if _SUBTOTAL.match(path[-1].replace(" ", ""))]
        if len(leaf) >= 2 and len(sub) == 1 and len(heads) > 1 and not any(_TRADE.match(path[-1].replace(" ", "")) for path, _ in leaf) \
                and _same_sum([v for _, v in leaf], sub[0]):
            body = [(path, v) for path, v in body if not (tuple(path[:-1]) == a and _SUBTOTAL.match(path[-1].replace(" ", "")))]
            outer = set()
    kept = []
    for path, v in body:
        own = next((a for a in outer if tuple(path[:len(a)]) == a), None)
        if own is None:
            kept.append((path, v))
        elif tuple(path[:-1]) == own and _SUBTOTAL.match(path[-1].replace(" ", "")):
            kept.append((list(own), v))
    # 묶음 합계 없이 품목마다 수출·내수로만 갈린 표(클래시스)는 품목까지만 — 지역 구분은 지역별 매출에서 본다
    kept = [(path[:-1] if len(path) > 1 and _TRADE.match(path[-1].replace(" ", "")) else path, v) for path, v in kept]
    kept = _drop_sums(kept, tot)
    merged = {}
    for path, v in kept:
        k = tuple(path)
        merged[k] = v if k not in merged else [a if b is None else b if a is None else round(a + b, 1) for a, b in zip(merged[k], v)]
    kept = [(list(k), v) for k, v in merged.items()]
    count = {}
    for path, _ in kept:
        count[path[0]] = count.get(path[0], 0) + 1
    names = [path[0][:40] if count[path[0]] == 1 or len(path) == 1 else f"{path[0]} · {path[-1][:24]}"[:48] for path, _ in kept]
    names = [n if names.count(n) == 1 else " · ".join(path)[:60] for n, (path, _) in zip(names, kept)]
    return [[n, v] for n, (_, v) in zip(names, kept)] + ([["합계", tot]] if tot is not None else [])


_PRICE = re.compile(r"가격\s*(변동|추이|현황)|판매\s*단가|평균\s*단가")
_PRICE_UNIT = re.compile(r"단위\s*[:：]\s*[^)<]*원\s*/")


def _sales_rows(g, mult, fy, rev):
    """부문 표를 읽고 그 보고서의 매출(rev, 억원)로 검산한다 → (표, 줄들, 맞는가) | None. 회사가 적은 값이 틀린 두 가지만 고친다:
    단위(머리엔 '천원', 값은 백만원 — 대웅 2023.12)와 합계 칸 오타(95,365를 95.365로).
    올해 열만 단위가 다른 표(서진오토모티브)도 있어 다른 해 열은 자릿수가 어긋날 때만 함께 고친다."""
    def read(k):
        t = period_table(g, mult * k, fy)
        return (t, _label_rows(t["rows"])) if t and len(t["rows"]) >= 2 else (None, None)

    def total(rows, i):
        tot = next((v[i] for n, v in rows if n == "합계"), None)
        return tot or sum(v[i] or 0 for n, v in rows if n != "합계")

    t, rows = read(1)
    if not t:
        return None
    cur = t["cur"]
    T = total(rows, cur)
    if not rev or rev <= 10 or 1 / 20 < T / rev < 20:
        return t, rows, True
    for k in (1, 1e3, 1e-3, 1e6, 1e-6):              # 반올림(0.1억)에 값이 사라지지 않게 배수를 곱해 다시 읽는다
        t2, r2 = read(k)
        items = sum(v[cur] or 0 for n, v in r2 if n != "합계")
        if not 0.9 <= items / rev <= 1.1 and not 0.9 <= total(r2, cur) / rev <= 1.1:
            continue
        if not 0.9 <= total(r2, cur) / rev <= 1.1:
            next(v for n, v in r2 if n == "합계")[cur] = round(items, 1)
        was = {n: v for n, v in rows}
        for i in range(len(t2["cols"])):
            c = total(r2, i)
            if k != 1 and i != cur and c and not 1 / 30 < c / rev < 30:
                for n, v in r2:
                    v[i] = was[n][i] if n in was else None
        return t2, r2, True
    return t, rows, False


def segments(txt, fy, rev=None):
    """부문별 매출 → {"cur": [[이름, 이번 보고서 누적 값]], "years": [[이름, {연도: 값}]](사업보고서만 의미)} | None.
    '매출 및 수주상황'(없으면 '주요 제품')의 기간 열 2개 이상인 첫 표. 가격 변동 표는 건너뛴다.
    rev(그 보고서의 매출)가 있으면 검산해 단위를 바로잡고, 자릿수가 어긋난 표(자회사 하나의 표 등)는 넘어가 맞는 표를 찾는다."""
    secs = sections(txt)
    single = off = None                              # single: 품목이 하나뿐인 회사(한미반도체) — 나눌 게 없어도 매출 합계는 보여 준다
    order = [s for s in secs if re.search(r"매출", s[0])] + detail_sections(txt, "매출") + [s for s in secs if re.search(r"주요\s*제품", s[0])]
    for title, body, base in order:
        after = 0                                    # 마지막 큰 표가 끝난 곳 — 그 뒤의 글이 이 표의 제목이다
        for tm in _TABLE.finditer(body):
            g = _unfold(grid(tm.group(0)))
            if len(g) < 3:
                continue
            lead, after = _txt(body[after:tm.start()])[-400:], tm.end()
            head = " ".join(c for r in g[:3] for c in dict.fromkeys(r))
            pr = [m.end() for m in _PRICE.finditer(lead)]
            if (pr and "매출" not in lead[pr[-1]:]) or _PRICE.search(head) or _PRICE_UNIT.search(lead[-60:] + head):
                continue
            mult, _ = table_unit(body, tm.start(), g)
            if mult is None:
                continue
            read = _sales_rows(g, mult, fy, rev)
            if not read:
                continue
            t, rows, fits = read
            cur = [[n, v[t["cur"]]] for n, v in rows if v[t["cur"]] is not None]
            years = [[n, {y: v[i] for i, y in t["years"].items() if v[i] is not None}] for n, v in rows]
            got = {"cur": cur[:20], "years": years[:20]}
            if not fits:
                r = (_seg_total(got) or 0) / rev
                off = off or (got if len(rows) >= 2 and 1 < r <= 50 else None)      # 지주사(SK스퀘어)는 부문 합이 연결 매출보다 훨씬 크다
                continue
            if len(rows) >= 2:
                return got
            if rows and cur and not single and "매출" in title:
                single = got
    return single or off or (_old_segments(txt, fy, rev) if not secs else None)


def _old_segments(txt, fy, rev):
    """소절 제목이 없는 옛 보고서(2019년 무렵까지) — 어느 표가 매출 표인지 제목으로 알 수 없어, 장 전체에서 합계가 그 보고서의 매출과 ±1%로 맞는 표만 쓴다.
    기간이 많은 표를 먼저(회사별 2개년 표보다 부문별 3개년 표 — 한국무브넥스)."""
    m = re.search(r"<TITLE[^>]*>\s*I{1,2}\.\s*사업의\s*내용\s*</TITLE>", txt)
    if not m or not rev or rev <= 10:
        return None
    end = re.search(r"<TITLE[^>]*>\s*III\.", txt[m.end():])
    body, best = txt[m.end():m.end() + end.start() if end else len(txt)], None
    for tm in _TABLE.finditer(body):
        g = _unfold(grid(tm.group(0)))
        mult = table_unit(body, tm.start(), g)[0] if len(g) >= 3 else None
        read = mult and _sales_rows(g, mult, fy, rev)
        if not read:
            continue
        t, rows, _ = read
        rows = [[re.sub(r"^매출액? · ", "", n), v] for n, v in rows]
        if any(n.endswith(" · 순매출액") for n, _ in rows):         # 부문마다 총매출액·내부매출·순매출액을 적은 표(화승코퍼레이션)는 순매출액만
            rows = [[n.replace(" · 순매출액", ""), v] for n, v in rows if n == "합계" or n.endswith(" · 순매출액")]
        cur = [[n, v[t["cur"]]] for n, v in rows if v[t["cur"]] is not None]
        if not 0.95 <= sum(v for n, v in cur if n != "합계") / rev <= 1.05:      # 합계 줄만 맞고 품목이 겹치거나 빠진 표
            continue
        names = [n.replace(" ", "") for n, _ in rows if n != "합계"]
        if len(cur) < 2 or len(names) > 12 or not 0.99 <= (_seg_total({"cur": cur}) or 0) / rev <= 1.01 or \
                sum(bool(_REGION.match(n)) for n in names) * 2 >= len(names) or any(re.search(r"차입금|자본|부채|자산|원가", n) for n in names):
            continue
        years = []
        for n, v in rows:
            d = {}
            for i, y in sorted(t["years"].items()):          # 같은 해의 둘째 열은 비중이다
                if v[i] is not None:
                    d.setdefault(y, v[i])
            years.append([n, d])
        k = len(set(t["years"].values()))
        if best is None or k > best[0]:
            best = (k, {"cur": cur[:20], "years": years[:20]})
    return best and best[1]


# ---------------------------------------------------------------- 연구개발비
_RD_SUM = re.compile(r"연구개발비용?\s*(합\s*계|총\s*계|계)|^합\s*계$|^계$")
_RD_RATIO = re.compile(r"매출액?\s*(대비|비율|비중)|비율|비중")


def rnd(txt, fy):
    """{"cur": 억원, "ratio": %, "years": {연도: 억원}} | None — '연구개발활동' 소절의 연구개발비 표."""
    for title, body, base in sections(txt):
        if "연구개발" not in title:
            continue
        for tm in _TABLE.finditer(body):
            block = tm.group(0)
            if "연구개발" not in _txt(block)[:3000]:
                continue
            g = grid(block)
            mult, _ = unit_mult(body, tm.start())
            if mult is None:
                continue
            t = period_table(g, mult, fy)
            if not t:
                continue
            total = next((v for lead, v in t["rows"] if _RD_SUM.search(" ".join(lead).replace(" ", "")) or _RD_SUM.search(lead[0])), None)
            if total is None or total[t["cur"]] is None:
                continue
            ratio = None
            for r in g:
                lab = " ".join(x for x in r[:2] if num(x) is None)
                if _RD_RATIO.search(lab):
                    vals = [_pct(x) if _pct(x) is not None else num(x) for x in r[1:]]
                    vals = [v for v in vals if v is not None]
                    if vals and 0 <= vals[0] < 100:
                        ratio = vals[0]
                        break
            return {"cur": total[t["cur"]], "ratio": ratio,
                    "years": {y: total[i] for i, y in t["years"].items() if total[i] is not None}}
    return None


# ---------------------------------------------------------------- 지역별 매출 (연결재무제표 주석)
_REGION = re.compile(r"^(국내|한국|대한민국|내수|수출|해외|외국|국외|본사소재지|미국|미주|북미|북중미|남미|중남미|유럽|구주|중국|아시아|아주|일본|중동|아프리카|"
                     r"오세아니아|대양주|아메리카|북아메리카|남아메리카|인도|베트남|동남아|동남아시아|기타|기타지역|기타국가|미국외|캐나다|독일|영국|홍콩|대만|싱가포르|호주|"
                     r"멕시코|브라질|러시아|터키|튀르키예|태국|말레이시아|필리핀|폴란드|프랑스|이탈리아|스페인|헝가리|CIS)")
_REG_SUM = re.compile(r"합계|총계|^계$|소계|조정|연결후|제거")
_REG_HOME = re.compile(r"^(국내|한국|대한민국|본사소재지(국가)?|내수)(매출액?)?$")
_REG_ABROAD = re.compile(r"^(해외|외국|국외|수출)(매출액?)?$")
_REG_SALES = re.compile(r"매출|수익")
_REG_BAD = re.compile(r"자산|부채|지분율|보조금|보증|차입|비용|이익|손실|손익|종업원|직원")


def _reg_name(x):
    """지역 이름을 보고서끼리 이어지게 — '국내:'·'한국'·'대한민국' → 국내, '해외매출' → 해외, '기타국가' → 기타."""
    n = _clean(_NOTE.sub("", _name(x))).rstrip(":：")
    if _REG_HOME.match(n):
        return "국내"
    if _REG_ABROAD.match(n):
        return "수출" if n.startswith("수출") else "해외"
    n = {"기타국가": "기타", "기타지역": "기타", "구주": "유럽", "아주": "아시아"}.get(n, n)
    return n[:20]


def _reg_tidy(out):
    """'해외' 줄과 그 안의 북미·일본… 줄이 같이 있으면 해외 줄을 뺀다(두 번 더해진다). 이름이 겹치면 지역별 표가 아니다."""
    names = [n for n, _ in out]
    if len(set(names)) != len(names):
        return None
    if set(names) == {"국내", "기타"}:              # 국내와 나머지뿐이면 '기타'가 곧 해외 — 보고서마다 '기타'·'외국'으로 달리 적는다(RFHIC)
        out = [["해외" if n == "기타" else n, v] for n, v in out]
    for n, v in out:
        if n in ("해외", "수출"):
            rest = [x for m, x in out if m not in ("국내", "해외", "수출")]
            if len(rest) >= 2 and abs(sum(rest) - v) <= max(1, abs(v) * 0.03):
                out = [r for r in out if r[0] != n]
    return out if len(out) >= 2 and sum(v for _, v in out) > 10 else None


def regions(txt, fy=0, *totals):
    """{"cur": [[지역, 억원]]} | None — 주석의 지역별 매출 표(지역이 줄이든 열이든, 이번 보고서의 누적 값).
    totals(그 보고서의 매출, 부문 표의 합계)를 주면 첫 표의 지역 합이 어느 것과도 0.7~1.35배 밖일 때 3% 안으로 맞는 다른 표를 찾는다. 없으면 매출 표가 아니라고 보고 버린다(삼성바이오 2025.12: 지역 합 563 vs 매출 45,570)."""
    got = _regions(txt, fy, None)
    totals = [t for t in totals if t and t > 10]
    if not got:
        return _regions_wide(txt, fy, totals)
    if not totals:
        return got
    r = [sum(v for _, v in got["cur"]) / t for t in totals]
    if not 0.9 <= r[0] <= 1.1:                        # 매출과 꼭 맞는 다른 표가 있으면 그것 — 기아는 '북중미' 열이 빠져 0.57배, 지역마다 내부매출이 든 표는 1.2배
        near = lambda out: 0.97 <= sum(v for _, v in out) / totals[0] <= 1.03
        exact = max(filter(None, [_regions(txt, fy, near), _regions_wide(txt, fy, totals)]), key=lambda x: len(x["cur"]), default=None)
        if exact and (len(exact["cur"]) >= len(got["cur"]) or not 0.7 <= r[0] <= 1.35) and 0.97 <= sum(v for _, v in exact["cur"]) / totals[0] <= 1.03:
            return exact
    if any(0.7 <= x <= 1.35 for x in r) and 0.5 <= r[0] <= 2:
        return got
    better = next((b for t in totals if (b := _regions(txt, fy, lambda out: 0.97 <= sum(v for _, v in out) / t <= 1.03))), None)
    return better or _regions_wide(txt, fy, totals)


def _regions_wide(txt, fy, totals):
    """앞의 방법으로 못 찾은 지역 매출을 원문의 모든 표에서 — '매출실적' 표의 내수·수출 줄(품목마다 되풀이되면 더한다), 머리가 여러 겹인 표.
    합이 그 보고서의 매출과 맞을 때만 쓴다(그래서 표 앞 글은 보지 않는다). 매출을 모르면 쓰지 않는다."""
    if not totals:
        return None
    totals = totals[:1]                               # 보고서 매출 하나만(모르면 부문 합계) — 부문 합계에만 맞는 표는 자회사 하나의 표일 때가 있다(동원산업)
    m = re.search(r"<TITLE[^>]*>[^<]*재무제표\s*주석", txt)
    ts = [t for t in _TABLE.finditer(txt) if _HOME_RAW.search(t.group(0))]
    if m:                                             # 주석의 표가 먼저, 다음이 사업의 내용
        ts = [t for t in ts if t.start() >= m.start()] + [t for t in ts if t.start() < m.start()]
    loose = gross = None                              # 매출과 3% 안으로 맞는 표가 먼저, 없으면 7% 안(상품·기타를 뺀 표)
    for tm in ts:
        g = _unfold(grid(tm.group(0)))
        mult, _ = table_unit(txt, tm.start(), g)
        by = {} if m and tm.start() >= m.start() else {"by": "sales"}
        if len(g) < 2 or _NOT_SALES.search(_clean(" ".join(dict.fromkeys(c for r in g[:4] for c in r)))):
            continue
        if any(re.match(r"회사명", _clean(c)) for r in g[:4] for c in r) and not any(_clean(c) in ("내수", "수출") for r in g for c in r[:6]):
            continue                                  # 종속·관계기업의 매출 표
        for lo, reads in ((0.97, _reg_axes(g)), (0.93, _reg_sums(g, fy))):
            for out in reads:
                k = mult or _guess_unit(sum(v for _, v in out), totals[0])
                if k is None:
                    continue
                out = [[n, round(v * k / 1e8, 1)] for n, v in out]
                if sum(v for _, v in out) / totals[0] > 1.03:       # '해외'와 그 안의 미국·유럽…이 같이 있는 표(에스피지)
                    out = _reg_tidy(out) or out
                fit = sum(v for _, v in out) / totals[0]
                if lo <= fit <= 1.03:
                    if len(out) == 1:
                        out.append(["해외", 0.0])         # 매출이 모두 국내
                    out = _reg_tidy(out)
                    if out and fit >= 0.97:
                        return {"cur": out[:12], **by}
                    loose = loose or {"cur": out[:12], **by} if out else loose
                elif 1.03 < fit <= 1.35 and not gross and any(re.search(r"조정|제거", c) for r in g for c in r[:12]) \
                        and any(abs((num(c) or 0) * k / 1e8 / totals[0] - 1) <= 0.005 for r in g for c in r):
                    gross = (t := _reg_tidy(out)) and {"cur": t[:12], **by}      # 지역 사이 거래가 든 표 — 조정한 합계가 보고서 매출과 같다(코스맥스)
    return loose or gross


_HOME_RAW = re.compile(r">[^<]{0,12}(국\s*내|한\s*국|대\s*한\s*민\s*국|내\s*수|본사\s*소재지)[^<]{0,12}<")
_NOT_SALES = re.compile(r"수주잔고|발주처|계약명|도급액|지분율|소재국|장부가액|한도금액|이자율|자산총액|투자액")      # 공사 하나하나의 매출을 더한 것이 우연히 매출과 맞은 적이 있다(POSCO홀딩스 2026.09)
_REG_CELL = re.compile(r"^(국내|한국|대한민국|내수|수출|수출입|해외|국외|외국)(매출액?|판매|시장|지역|법인|건설)?$")


def _is_reg(n):
    if n.startswith("기타") and re.search(r"매출|부문|수익|상품|제품|용역", n) or re.search(r"(대한민국|한국|국내)(및|와|,)", n):
        return False
    return bool(_REG_CELL.match(n) or _REGION.match(n) and len(n) <= 14 and not _REG_SUM.search(n) and not _REG_BAD.search(n))


def _reg_key(raw):
    n = _clean(_name(raw))
    if n.startswith("기타"):
        return "해외" if re.search(r"국외|해외", n) else "기타"
    if re.match(r"본사소재지(이외|외)", n):
        return "해외"
    k = _REG_CELL.match(n)
    return _reg_name(k.group(1).replace("수출입", "수출") if k else raw)


def _reg_sums(g, fy):
    """지역(내수·수출)이 줄 이름인 표 → 지역마다 더한 것 후보들. 전체 합계 줄, 소계 줄, 낱낱의 줄 순서로 낸다."""
    width = max(len(r) for r in g)
    first = next((i for i, r in enumerate(g) if i and any(_is_reg(_clean(_name(c))) for c in r[:5]) and any(num(c) is not None or c.strip() == "-" for c in r[1:])), None)
    if not first:
        return
    cnt = lambda k: sum(1 for r in g[first:] if k < len(r) and _is_reg(_clean(_name(r[k]))) and not _clean(r[k]).startswith("기타"))
    k = max(range(min(5, width)), key=cnt)
    rows = [r for r in g[first:] if k < len(r) and _is_reg(_clean(_name(r[k])))]
    if not rows or not any(_reg_key(r[k]) == "국내" for r in rows):
        return
    labels = _head_labels(g, first)
    cols = [c for c in range(k + 1, width) if any(c < len(r) and num(r[c]) is not None for r in rows) and not re.search(r"수량|비중|비율|구성비|%|증감", labels[c])]
    if not cols:
        return
    cur = _pick_cur(labels, cols, fy)
    others = lambda r: [_clean(c) for i, c in enumerate(r[:cols[0]]) if i != k]
    grand = [r for r in rows if any(re.match(r"(총|매출)?(합계|총계|계)$", x) for x in others(r))]
    subs = [r for r in rows if any(re.search(r"소계$|합계$", x) for x in others(r))]
    for part in (grand, subs, [r for r in rows if r not in subs and r not in grand]):
        out = {}
        for r in part:
            v = num(r[cur]) if cur < len(r) else None
            out[_reg_key(r[k])] = out.get(_reg_key(r[k]), 0) + (v or 0)
        if out and any(out.values()):
            yield [[n, v] for n, v in out.items()]


def _reg_axes(g):
    """지역이 열인 표 — 머리가 여러 겹이거나(코웨이: 지역마다 총매출·내부매출·합계), '국내매출 | 해외매출'처럼 이름에 매출이 붙은 것."""
    first = next((i for i, r in enumerate(g) if i and any(num(x) is not None for x in r[1:])), None)
    if not first:
        return
    bad = re.compile(r"전\s*\)?\s*(분\s*기|반\s*기|기)|3\s*개월")
    rows = [r for r in g[first:first + 12] if r and not _REG_BAD.search(r[0]) and not bad.search(r[0]) and any(num(x) is not None for x in r[1:])]
    for row in sorted(rows, key=lambda r: not _REG_SALES.search(r[0])):       # 매출·수익 줄이 먼저, 없으면 '인터넷서비스'·'당분기' 같은 줄(합이 매출과 맞을 때만 쓰인다)
        got = {}
        for c in range(1, len(row)):
            path = [r[c] for r in g[:first] if c < len(r) and r[c].strip() and num(r[c]) is None]
            regs = [x for x in path if _is_reg(_clean(_name(x)))]
            if num(row[c]) is None or not regs or any(_AX_ADJ.search(x) for x in path) or bad.search(" ".join(path)):
                continue
            got.setdefault(_reg_key(regs[-1]), []).append((bool(re.search(r"합계$", _clean(path[-1]))), num(row[c])))
        if "국내" in got:
            yield [[n, next((v for t, v in reversed(xs) if t), None) or sum(v for _, v in xs)] for n, xs in got.items()]


def _regions(txt, fy, fits):
    m = re.search(r"<TITLE[^>]*>[^<]*(연결\s*)?재무제표\s*주석", txt)
    for start in ([m.start()] if m else []) + [0]:     # 주석에 없으면 사업의 내용(매출 실적 표)에서
        got = _regions_from(txt, start, fy, fits)
        if got:
            return got if start else {**got, "by": "sales"}      # 주석이 아니라 '매출실적' 표에서
    return None


def _regions_from(txt, start, fy, fits=None):
    part, at = None, 0                       # '당분기(3개월)' 표와 '당분기(누적)' 표가 따로면(삼성전자 2023) 누적을 쓴다 — 3개월뿐이면(1분기) 그것
    for tm in _TABLE.finditer(txt, start):
        block = tm.group(0)
        head = _txt(block[:6000])[:1500]
        near = txt[max(0, tm.start() - 600):tm.start()]
        follow = part and tm.start() - at < 10000              # 3개월 표 바로 뒤의 누적 표(앞글에 '지역'이 없다)
        if not follow and not re.search(r"지역|국가|소재지", head) and not re.search(r"지역", near):
            continue
        g = grid(block)
        mult, _ = table_unit(txt, tm.start(), g)
        if mult is None or len(g) < 2 or "지분율" in head[:300]:         # 종속기업 표(소재지·지분율·장부가액)는 매출이 아니다(두산밥캣)
            continue
        before = _txt(txt[max(0, tm.start() - 2500):tm.start()])[-120:]
        out = _reg_rows(g, before, fy) or _reg_cols(g)
        out = out and _reg_tidy([[n, round(v * mult / 1e8, 1)] for n, v in out])
        quarter = "3개월" in before[-45:].replace(" ", "") and "누적" not in before[-45:]
        if out and fits and not quarter and not fits(out):
            continue
        if out and quarter:
            if not part:
                part, at = {"cur": out[:12]}, tm.start()
        elif out:
            return {"cur": out[:12]}
    return part if not fits or part and fits([tuple(x) for x in part["cur"]]) else None


def _head_labels(g, first):
    labels = []
    for c in range(max(len(r) for r in g)):
        parts = []
        for r in g[:first]:
            v = r[c].strip() if c < len(r) else ""
            if v and v not in parts and not v.startswith("(단위"):
                parts.append(v)
        labels.append(" ".join(parts))
    return labels


def _reg_rows(g, before, fy):
    """지역이 줄인 표 — 첫 칸(또는 '지역 | 한국'처럼 둘째 칸)이 지역 이름."""
    for k in (0, 1):
        rows = [r for r in g if len(r) > k + 1 and _REGION.match(_clean(_name(r[k]))) and any(num(x) is not None for x in r[k + 1:])]
        if len(rows) >= 2:
            break
    else:
        return None
    first = g.index(rows[0])
    labels = _head_labels(g, first)
    cols = [c for c in range(k + 1, len(labels)) if any(c < len(r) and num(r[c]) is not None for r in rows)]
    cols = [c for c in cols if not re.search(r"비중|비율|%|수량", labels[c]) and not (_REG_BAD.search(labels[c]) and not _REG_SALES.search(labels[c]))]
    if not cols:
        return None
    sales = [c for c in cols if _REG_SALES.search(labels[c])]
    cols = sales or cols
    # 열 머리에 매출·수익이 없으면 표 바로 앞 글로 확인한다(비유동자산·종속기업 표를 매출로 읽지 않게)
    if not sales and not _REG_SALES.search(" ".join(labels[:k + 1]) + before):
        return None
    if not sales and _REG_BAD.search(before[-40:]) and not _REG_SALES.search(before[-40:]):
        return None
    cur = _pick_cur(labels, cols, fy)
    return [[_reg_name(r[k]), num(r[cur])] for r in rows if cur < len(r) and num(r[cur]) is not None]


def _reg_cols(g):
    """지역이 열인 표(공시 서식: 지역 > 국내·외국 > 한국·북미… > 3개월·누적) — 매출 줄 하나를 읽는다."""
    row = next((r for r in g if _REG_SALES.search(r[0] if r else "") and not _REG_BAD.search(r[0]) and sum(num(x) is not None for x in r[1:]) >= 2), None)
    if not row:
        return None
    hd = [r for r in g[:g.index(row)] if not any(num(x) is not None for x in r[1:])]
    deep = next((i for i in range(len(hd) - 1, -1, -1) if len({_clean(_name(x)) for x in hd[i][1:] if _REGION.match(_clean(_name(x)))}) >= 2), None)
    if deep is None:
        return None
    per = [" ".join(r[c] for r in hd[deep + 1:] if c < len(r)) for c in range(len(row))]
    cum = any("누적" in x for x in per)
    out = []
    for c in range(1, min(len(row), len(hd[deep]))):
        raw, v = _clean(_name(hd[deep][c])), num(row[c])
        if v is None or not raw or _REG_SUM.search(raw) or (cum and "누적" not in per[c]) or _REG_SALES.search(raw):
            continue
        up = _clean(_name(hd[deep - 1][c])) if deep and c < len(hd[deep - 1]) else ""
        if raw in ("내수", "수출") and _REG_HOME.match(up):      # 국내 법인의 내수·수출(삼성전기)
            out.append([f"국내({raw})", v])
        else:
            out.append([_reg_name(raw), v])
    known = sum(1 for n, _ in out if _REGION.match(_clean(n)))
    return out if len(out) >= 2 and known * 2 > len(out) else None


# ---------------------------------------------------------------- 부문별 영업이익 (재무제표 주석 '영업부문')
_SEGNOTE = re.compile(r"영업\s*부문|보고\s*부문|부문\s*정보")
_OP_ROW = re.compile(r"^(부문|보고부문|계속(?:사업|영업)?)?(영업활동으로부터의|영업|운영|부문|부문영업)(이익|손익|손실|\(손실\)이익|\(손\)익|이익\(손실\))")
_LOSS_ROW = re.compile(r"^(부문|보고부문)?(영업|부문|부문영업)손실(\(\*?\d*\))?$")       # '영업손실'이라 적고 손실을 양수로 적은 줄은 부호를 뒤집는다
# 매출은 부문 간 거래를 포함한 총매출 우선 — 순매출은 일부 보고서에만 있어, 섞으면 분기 계산과 이익률이 틀어진다(현대차)
_SALES_ROW = [re.compile(r"^(총|부문|총부문)?(매출액?|영업수익|수익)(\((매출액|수익|영업수익)\))?$"),
              re.compile(r"^(외부|순|순외부)(고객)?(으로부터의)?(매출|영업수익|수익)"), re.compile(r"^(총|부문)(매출|영업수익|수익)")]
_NOT_SEG = re.compile(r"합계|^계$|소계|총계|중단영업|조정|제거|내부|연결|공통|상계|배부|미배분|(?<!발)전사(?!업)|재분류|변경효과|변경전|변경후|^제\d+\([당전]\)기|^차이$|consolidat|elimin|total", re.I)
_PERW = re.compile(r"당\s*기|(?<![발회충])전\s*기(?!\s*(?:자|전자|장|차|공사|기기|동|제품|부문|사업|로|강판|통신|설비|부품|버스))|당\s*분\s*기|전\s*분\s*기|당\s*반\s*기|전\s*반\s*기|누\s*적|3\s*개\s*월|6\s*개\s*월|9\s*개\s*월|제\s*\d+\s*기|20\d{2}\s*년?")


def _clean(x):
    return re.sub(r"[\s\-·ㆍ:：]+", "", x or "")


def _pick_period(labels, cols):
    """당기·누적 열만 남긴다(전기·3개월 열은 버림). 연도가 적힌 표는 가장 늦은 해."""
    lab = {c: labels[c] for c in cols}
    yrs = {c: int(m.group(0)) for c in cols for m in [re.search(r"20\d{2}", lab[c])] if m}
    if len(set(yrs.values())) > 1:
        top = max(yrs.values())
        cols = [c for c in cols if yrs.get(c, top) == top]
    if any(re.search(r"당\s*(기|분\s*기|반\s*기)", lab[c]) for c in cols) and any(re.search(r"전\s*(기|분\s*기|반\s*기)", lab[c]) for c in cols):
        cols = [c for c in cols if not re.search(r"전\s*(기|분\s*기|반\s*기)", lab[c])]
    if any("누적" in lab[c].replace(" ", "") for c in cols) and any("3개월" in lab[c].replace(" ", "") for c in cols):
        cols = [c for c in cols if "3개월" not in lab[c].replace(" ", "")]
    return cols


_GENERIC = re.compile(r"^(구분|부문|보고부문|영업부문|사업부문|보고부문별|부문별|부문명|사업부|보고영업부문)$")


# XBRL 주석 표(2023년 말부터)의 머리에 겹겹이 붙는 축 이름 — 부문 이름이 아니다
_AXIS = re.compile(r"^(기업전체총계|기업전체|부문의합계|합계|\d분기|상반기|반기|고객의유형|외부고객|내부고객|중요한조정사항|\(?단위.*)$")


def _seg_tidy(n):
    """보고서마다 조금씩 다른 표기를 맞춘다: '기타(*1'·'DS부문'·'DS 부문' → '기타'·'DS'."""
    n = re.sub(r"\s*\(\s*(\*|주\s*\d).*$", "", n).strip()
    n = re.sub(r"^(기타)\s*(보고|영업|사업)?\s*부문$", r"\1", n)
    return re.sub(r"\s*부문$", "", n).strip() or n


def _seg_name(parts):
    """머리 칸들 → 부문 이름 — '부문'·'보고부문' 같은 머리말, 기간·날짜 글자를 빼고 처음 남는 칸('컴포넌트 / 수동소자…'면 앞 칸)."""
    for p in parts:
        q = re.sub(r"\(?\s*(20\d{2}|\d{2})?\s*[.년]\s*\d{1,2}\s*[.월]\s*\d{1,2}\s*일?\s*\)?", "", p)   # 2022. 12. 31
        q = _PERW.sub("", q).strip(" ()[]:")
        if not _clean(q) or _GENERIC.match(_clean(q)) or _AXIS.match(_clean(q)) or num(q) is not None:
            continue
        return _name(q)
    return ""


def _loss_sign(label, vals):
    return -1 if _LOSS_ROW.match(label) and all(v >= 0 for v in vals if v is not None) else 1


def _seg_from_grid(g, mult):
    """표 하나 → [[부문, 매출(억), 영업이익(억)]] | None. 부문이 열(머리)이거나 행(첫 칸)인 두 꼴."""
    isnum = lambda c: num(c) is not None and not re.match(r"\s*20\d{2}(?![\d,.])", c)      # 머리의 연도('2022'·'2023 3분기')는 숫자로 안 본다
    first = next((i for i, r in enumerate(g) if any(isnum(c) for c in r[1:])), None)
    if not first:
        return None
    width = max(len(r) for r in g)
    xb = next((i for i, r in enumerate(g[:first]) if (r[0] or "").strip()), first)         # 첫 칸이 빈 줄이 이어지면 모두 머리다(XBRL — 부문·고객 유형·3개월/누적)
    head = g[:xb] if xb >= 3 else g[max(0, first - 3):first]
    abbr = next((r for r in g[xb:first] if "약칭" in (r[0] or "")), None) if xb >= 3 else None   # LG전자: 부문 약칭(HS·MS…) 줄
    labels, plist = [], []
    for c in range(width):
        parts = []
        for r in head:
            v = (r[c] if c < len(r) else "").strip()
            v = re.sub(r"제?\s*\d+\s*\(\s*([당전])\s*\)\s*(분\s*기|반\s*기|기)", r"\1\2", v)       # '제 38(당)기' → '당기'
            if v and v not in parts and not re.match(r"\(?\s*단위", v):
                parts.append(v)
        labels.append(" ".join(parts))
        plist.append(parts)
    body = g[first:]
    eok = lambda v: None if v is None else round(v * mult / 1e8, 1)
    def lead(r):                                  # 숫자 앞의 마지막 글자 칸('부문 | (주)LG | 588,220' → (주)LG)
        k = next((i for i, x in enumerate(r) if i and num(x) is not None), len(r))
        names = [x for x in r[:k] if x.strip(" -–—") and num(x) is None and not _GENERIC.match(_clean(x))]
        return re.sub(r"^(\([가-하\d]\)|[①-⑳]|\d+[.)])|\((\*|주)\d*\)", "", _clean(names[-1])) if names else ""      # '(가)매출액'·'매출액(*2)' → '매출액'
    # 꼴 B: 머리에 '영업이익' 열 — 행마다 부문
    hl = [_clean(_PERW.sub("", l)) for l in labels]           # 머리 글자에서 기간 말을 뺀 것('당기 영업이익' → '영업이익')
    opc = [c for c in range(1, width) if _OP_ROW.search(hl[c])]
    if opc:
        opc = _pick_period(labels, opc)
        sc = []
        for rx in _SALES_ROW:
            sc = [c for c in range(1, width) if rx.search(hl[c]) and c not in opc]
            if sc:
                break
        sc = _pick_period(labels, sc) if sc else []
        out = []
        for r in body:
            n = lead(r)
            if not n or _NOT_SEG.search(n):
                continue
            o = num(r[opc[0]]) if opc[0] < len(r) else None
            s = num(r[sc[0]]) if sc and sc[0] < len(r) else None
            if o is not None:
                out.append([_seg_tidy(_name(n))[:30], eok(s), eok(o)])
        return out if len(out) >= 2 else None
    # 꼴 A: 행에 '영업이익' — 열마다 부문
    oprow = next((r for r in body if _OP_ROW.search(lead(r))), None)
    if not oprow:
        return None
    srow = None
    for rx in _SALES_ROW:
        srow = next((r for r in body if rx.search(lead(r)) and "내부" not in lead(r)), None)
        if srow:
            break
    cols = [c for c in range(1, width) if c < len(oprow) and num(oprow[c]) is not None]
    sign = _loss_sign(lead(oprow), [num(oprow[c]) for c in cols])
    if _PERW.search(" ".join(labels[c] for c in cols)):
        cols = _pick_period(labels, cols)
    out, seen = [], set()
    for c in cols:
        deep = [x for x in plist[c] if _clean(_PERW.sub("", x))]                           # 가장 안쪽 머리 칸(3개월·누적은 빼고)
        if deep and re.search(r"합계$", _clean(deep[-1])) and not re.match(r"고객의유형", _clean(deep[-1])):
            continue                                                                       # 전체 합계 열('고객의 유형 합계'는 그 부문의 합계라 남긴다)
        n = (abbr[c].strip() if abbr and c < len(abbr) else "") or _seg_name(plist[c])
        n = _seg_tidy(n)
        if not n or _NOT_SEG.search(_clean(n)) or n in seen:
            continue
        seen.add(n)
        s = num(srow[c]) if srow and c < len(srow) else None
        out.append([n[:30], eok(s), eok(sign * num(oprow[c]))])
    tot = [num(oprow[c]) for c in range(1, min(width, len(oprow))) if re.search(r"합계|총계|^계$", _clean(labels[c]))]
    if len(out) == 1 and any(t is not None and eok(sign * t) == out[0][2] for t in tot):      # 나머지 부문이 이번 기간에 모두 '-'(실적 없음)인 표
        for c in range(1, width):
            n = _seg_tidy(_seg_name(plist[c]))
            if c not in cols and c < len(oprow) and oprow[c].strip() in ("-", "–") and n and n not in seen and not _NOT_SEG.search(_clean(n)) and not re.search(r"전\s*(분\s*기|반\s*기|기)", labels[c]):
                seen.add(n)
                out.append([n[:30], 0.0, 0.0])
    return out if len(out) >= 2 else None


def _not_region(rows):
    """지역별 표(본사 소재지 국가·외국·미주…)를 부문 표로 잘못 잡지 않게."""
    if not rows:
        return None
    own = lambda n: re.match(r"기타(?!지역|국가|국외|해외)|한국(?!및)[가-힣]{4,}$", n)      # '기타'·'기타상품판매'·'한국기업평가'는 지역이 아니다
    etc = sum(1 for n, *_ in rows if re.match(r"기타(부문)?$", _clean(n)))            # '기타'는 지역 표에도 부문 표에도 있다(한화오션: 해양·기타)
    reg = sum(1 for n, *_ in rows if not own(_clean(n)) and (_REGION.match(_clean(n)) or re.search(r"국가|외국|지역|소재지", n)))
    return None if reg and (reg + etc) * 2 >= len(rows) else rows


def _guess_unit(size, rev):
    """단위를 적지 않은 표 — 합(표의 숫자 그대로)이 보고서 매출(억원)과 ±10%로 맞는 단위. 없으면 None."""
    return next((k for k in (1.0, 1e3, 1e6, 1e8) if rev and rev > 10 and abs(size * k / 1e8 / rev - 1) <= 0.1), None)


def _seg_unit(g, rev):
    got = _seg_from_grid(g, 1e8)                      # 1e8을 곱하면 표의 숫자 그대로
    return _guess_unit(sum(abs(s or 0) for _, s, _ in got), rev) if got else None


def _fit_unit(got, g, mult, rev):
    """부문 매출 합이 보고서 매출(rev, 억원)과 1,000의 거듭제곱만큼 다르면 단위를 잘못 읽은 것 — 배수를 고쳐 다시 읽는다(대주전자재료 2016·2019: 천원을 원으로).
    부문 간 거래가 있어 합이 매출보다 클 수 있으므로 0.6~3배면 맞는 것으로 본다. 가릴 수 없으면 그대로 둔다."""
    size = lambda rows: sum(abs(s or 0) for _, s, _ in rows)
    if not rev or rev <= 10 or all(s is None for _, s, _ in got) or 1 / 20 < size(got) / rev < 20:
        return got
    for k in (1e3, 1e-3, 1e6, 1e-6):
        new = _seg_from_grid(g, mult * k)
        if new and 0.6 <= size(new) / rev <= 3:
            return new
    return got


# 머리가 여러 겹인 표(XBRL)에서 부문 이름이 아닌 칸 — 축 이름, 수익 인식 시기, 고객 유형, 기간
_AX_SKIP = re.compile(r"^(부문의?|영업부문|보고부문|사업부문|기업전체|기업전체총계|연결실체|제품과용역|재화나용역의이전시기|한시점에.*|기간에걸쳐.*|고객.*유형|외부고객|내부고객|"
                      r"계약유형|수익원천|구분|3개월|누적|당기|당분기|당반기|\d분기|반기|상반기|\(?단위.*)$")
_AX_ADJ = re.compile(r"조정|제거|상계|내부거래")


def _head_grid(g):
    """머리가 여러 줄인 표 → (열마다 머리 칸들, 숫자가 나오는 줄 번호) | None. 첫 칸이 빈 머리 줄이 둘 이상이어야 한다."""
    isnum = lambda c: num(c) is not None and not re.match(r"\s*20\d{2}(?![\d,.])", c)
    first = next((i for i, r in enumerate(g) if any(isnum(c) for c in r[1:])), 0)
    head = [r for r in g[:first] if not (r[0] or "").strip() and any(c.strip() for c in r)]
    if len(head) < 2:
        return None
    return [[r[c].strip() if c < len(r) else "" for r in head] for c in range(max(len(r) for r in g))], first


def _seg_axes(g, mult):
    """머리가 여러 겹인 부문 표 → [[부문, 매출(억), 영업이익(억)]] | None. `_seg_from_grid`가 못 읽는 꼴:
    부문 이름 아래에 '재화나 용역의 이전 시기' 축이 더 있고 영업이익은 그 합계 열에만 있는 표(LG생활건강·OCI), 조정사항 열이 부문마다 되풀이되는 표(SK텔레콤)."""
    hg = _head_grid(g)
    if not hg:
        return None
    paths, first = hg
    body = g[first:]
    lead = lambda r: re.sub(r"^(\([가-하\d]\)|[①-⑳]|\d+[.)])|\((\*|주)\d*\)", "", _clean(r[0]))
    oprow = next((r for r in body if r and _OP_ROW.search(lead(r)) and sum(num(c) is not None for c in r[1:]) >= 2), None)
    if not oprow:
        return None
    srow = next((r for rx in _SALES_ROW for r in body if r and rx.search(lead(r)) and "내부" not in lead(r) and any(num(c) is not None for c in r[1:])), None)
    at = lambda r, c: num(r[c]) if r and c < len(r) else None
    cols = [c for c in range(1, len(paths)) if at(oprow, c) is not None]
    main = [c for c in cols if not any(_AX_ADJ.search(x) for x in paths[c])]
    labels = [" ".join(dict.fromkeys(p)) for p in paths]
    cols = _pick_period(labels, main)
    names, total = {}, {}
    for c in cols:
        ps = [re.sub(r"\s+", " ", x) for x in dict.fromkeys(paths[c]) if x]
        total[c] = any(re.search(r"합계$", _clean(x)) for x in ps)
        names[c] = [q for x in ps if not re.search(r"합계$", _clean(x)) and not _AX_SKIP.match(_clean(x)) and (q := _seg_name([x]))]
    out, sign = [], _loss_sign(lead(oprow), [at(oprow, c) for c in cols])

    def split(cs, k):
        groups = {}
        for c in cs:
            if len(names[c]) > k:
                groups.setdefault(names[c][k], []).append(c)
        for n, xs in groups.items():
            subs = {names[c][k + 1] for c in xs if len(names[c]) > k + 1}
            if len(subs) >= 2:                                    # 묶음(통신사업) 아래에 부문(무선·유선)이 더 있다
                split(xs, k + 1)
                continue
            pick = [c for c in xs if total[c]] or xs
            c = pick[-1]
            o = at(oprow, c) if len(pick) == 1 or total[c] else sum(at(oprow, x) for x in pick)
            v = [x for x in (at(srow, x) for x in ([c] if len(pick) == 1 or total[c] else pick)) if x is not None]
            if not _NOT_SEG.search(_clean(n)):
                out.append([_seg_tidy(n)[:30], round(sum(v) * mult / 1e8, 1) if v else None, round(sign * o * mult / 1e8, 1)])

    split(cols, 0)
    return out if len(out) >= 2 and len({n for n, *_ in out}) == len(out) else None


def _bad_seg(got, rev):
    """부문 표가 아닌 것 — 회사 이름뿐(종속기업 현황), 수정 전·후, 계속·중단영업, 매출이 보고서 매출과 20배 넘게 다른 표."""
    ns = [_clean(n) for n, *_ in got]
    if any(re.match(r"[수정]정[전후]|계속영업|예측치|실적치|괴리율|(지배|종속)기업$|(지배|종속)회사$", n) for n in ns):
        return True
    if all(s is None for _, s, _ in got) and sum(bool(re.search(r"주\)|㈜|\(주|Co\.|Ltd|Inc|LLC|GmbH|Corp", n, re.I)) for n, *_ in got) * 2 >= len(got):
        return True
    size = sum(abs(s or 0) for _, s, _ in got)
    return bool(rev and rev > 10 and size and size / rev < 1 / 20)       # 큰 쪽은 요약표의 매출이 틀린 때가 있어 두고 본다(해성산업 2023.09)


_OP_RAW = re.compile(r"[영운]\s*[업영]\s*(이\s*익|손\s*익|손\s*실|\(\s*손\s*실?\s*\)\s*이?\s*익)|부\s*문\s*(이\s*익|손\s*익|손\s*실)|영업활동으로부터의\s*(이익|손익)")


def seg_profit(txt, rev=None):
    """부문별 매출·영업이익(이번 보고서 누적) [[부문, 매출, 영업이익]] | None — 연결재무제표 주석의 영업부문 표."""
    m = re.search(r"<TITLE[^>]*>[^<]*연결\s*재무제표\s*주석", txt) or re.search(r"<TITLE[^>]*>[^<]*재무제표\s*주석", txt)
    if not m:
        return None
    end = re.search(r"<TITLE[^>]*>[^<]*(?<!연결)(?<!연결 )재무제표\s*주석", txt[m.end():]) if "연결" in m.group(0) else None
    stop = m.end() + end.start() if end else len(txt)
    nxt = re.compile(r"<TITLE[^>]*>\s*(\d+\s*\.\s*)?재무제표\s*</TITLE>").search(txt, m.end())
    if end and nxt and len(_txt(txt[m.end():nxt.start()][:200000])) < 1500:      # 연결재무제표가 없는 회사 — 연결 주석은 제목뿐이라 별도 주석을 본다(영흥 012280)
        txt = txt[nxt.start():]
        m, stop = re.search(r"<TITLE[^>]*>[^<]*재무제표\s*주석", txt), len(txt)
        if not m:
            return None
    seen, best = set(), None
    for k in _SEGNOTE.finditer(txt, m.start(), stop):
        if best and k.end() > best[1] + 40000:
            break
        for tm in _TABLE.finditer(txt, k.end(), stop):     # 끝을 자르면 긴 표가 안 잡힌다 → 시작 위치로 멈춘다
            if tm.start() > k.end() + 20000:
                break
            if tm.start() in seen:
                continue
            seen.add(tm.start())
            if not _OP_RAW.search(tm.group(0)):     # 영업이익 글자가 없는 표는 펼치지 않는다(XBRL 주석은 표가 수백 개)
                continue
            g = grid(tm.group(0))
            if len(g) < 3:
                continue
            mult, _ = unit_mult(txt, tm.start())
            if mult is None:                        # 단위를 표 첫 줄에 적은 회사(HD현대중공업)
                inner = " ".join(g[0])
                mult, _ = unit_mult(inner, len(inner))
            if mult is None:
                mult = _seg_unit(g, rev)
            if mult is None:
                continue
            got, deep = _not_region(_seg_from_grid(g, mult)), _not_region(_seg_axes(g, mult))
            if deep and (not got or len(deep) > len(got)):          # '통신사업' 아래 무선·유선처럼 부문이 한 겹 더 안에 있는 표(SK텔레콤)
                got = deep
            if not got:
                continue
            got = _fit_unit(got, g, mult, rev)
            if _bad_seg(got, rev):
                continue
            # 3개월 표와 누적 표를 따로 싣는 회사(삼성전자 3분기)는 누적을 쓴다 — 표 바로 앞 글로 가린다
            w = re.findall(r"전\s*(?:분\s*기|반\s*기|기)|당\s*(?:분\s*기|반\s*기|기)|누\s*적", _txt(txt[max(0, tm.start() - 1500):tm.start()])[-60:] + " " + " ".join(g[0][:3]))
            prior = [x for x in w if "적" not in x][-1:]
            if best is None:
                best = (got, tm.start())
                if w and "적" in w[-1]:
                    return got
            elif w and "적" in w[-1] and not (prior and prior[0].startswith("전")) and len({x[0] for x in got} & {x[0] for x in best[0]}) >= 2:
                return got
    if best:
        return best[0]
    got = _seg_wide(txt, m.start(), stop, rev)
    if not got and not single_segment(txt):           # 지역이 곧 보고부문인 회사(농심: 한국·중국·미국…)
        got = _seg_wide(txt, m.start(), stop, rev, area=True)
    return got


def _when(txt, pos):
    """표 바로 앞 글의 기간 말 → 'prior'(전기·전분기) | 'quarter'(3개월) | ''(당기·누적·모름)."""
    near = _txt(txt[max(0, pos - 1500):pos])[-60:]
    w = re.findall(r"전\s*(?:분\s*기|반\s*기|기)|당\s*(?:분\s*기|반\s*기|기)", near)
    if w and w[-1].startswith("전"):
        return "prior"
    return "quarter" if "3개월" in near.replace(" ", "") and "누적" not in near else ""


def _seg_wide(txt, start, stop, rev, area=False):
    """'영업부문' 글자에서 멀거나 머리가 여러 겹이라 못 읽은 부문 표를 주석 전체에서 찾는다. 매출이 있는 표는 보고서 매출의 0.5~4배일 때만."""
    part = None
    for tm in _TABLE.finditer(txt, start, stop):
        if not _OP_RAW.search(tm.group(0)) or "부문" not in tm.group(0) + txt[max(0, tm.start() - 1500):tm.start()]:
            continue
        when = _when(txt, tm.start())
        if when == "prior":
            continue
        g = grid(tm.group(0))
        mult, _ = table_unit(txt, tm.start(), g)
        mult = mult or _seg_unit(g, rev)
        if mult is None or len(g) < 3:
            continue
        for read in (_seg_axes, _seg_from_grid):
            got = read(g, mult)
            got = got if area else _not_region(got)
            if not got or _bad_seg(got, rev):
                continue
            size = sum(abs(s or 0) for _, s, _ in got)
            if not size or rev and rev > 10 and not 0.5 <= size / rev <= 4:
                continue
            if when != "quarter":
                return got
            part = part or got
    return part


_ONE_SEG = re.compile(r"단일(?:의)?(?:보고|영업|사업)?부문|하나의(?:보고|영업|사업)부문(?:을가지고|으로구성|으로운영|으로보고|만)|부문이1개|1개의(?:보고|영업|사업)?부문(?:만|으로구성|을가지고)")


def single_segment(txt):
    """회사가 '보고부문이 단일부문'이라고 적었는가 — 그러면 부문별 영업이익 표가 없다(못 찾은 것이 아니다)."""
    return any(_ONE_SEG.search(re.sub(r"\s+", "", _TAG.sub("", txt[m.start():m.start() + 300]))) for m in re.finditer(r"단일|하나의|1개|부문이\s*1", txt))


_FOREIGN_RAW = re.compile(r">[^<]{0,12}(수\s*출|해\s*외|국\s*외|외\s*국|미\s*국|중\s*국|일\s*본|아\s*시\s*아|유\s*럽|미\s*주|베\s*트\s*남)[^<]{0,12}<")
_HOME_ONLY = re.compile(r"(매출|수익|영업|거래)[^.]{0,40}((모두|전부|전액|대부분|100%)[^.]{0,12}(국내|대한민국|한국)|(국내|대한민국|한국)(에서)?(만|모두|전부|전액|대부분)|국내에(서만)?\s*귀속)")


def _notes(txt):
    """재무제표 주석의 글(태그째) — 연결 주석, 제목뿐이면 별도 주석까지. 주석 장이 없는 보고서면 ''."""
    ms = list(re.finditer(r"<TITLE[^>]*>[^<]*재무제표\s*주석", txt))
    return txt[ms[0].start():] if ms else ""


def why_no_op(txt):
    """부문별 영업이익이 빈 까닭 — one 단일부문이라고 적음, none 영업부문 주석이 없음, no 부문은 나누지만 영업이익은 적지 않음,
    '' 영업이익이 든 부문 표가 있어 보이는데 못 읽음(공시하지 않았다고 말하면 안 된다)."""
    if single_segment(txt):
        return "one"
    n = _notes(txt)
    if len(n) < 20000:
        return ""
    seg = False
    for m in re.finditer(r"(영업|보고|사업)\s*부\s*문|부문\s*(별|정보)|별도로\s*(공시|보고)할\s*부문", n):
        seg = True
        for tm in _TABLE.finditer(n, m.start(), m.start() + 40000):
            before = _TAG.sub("", n[max(0, tm.start() - 1500):tm.start()])
            if _OP_RAW.search(tm.group(0)) and re.search(r"부\s*문", tm.group(0) + before[-400:]):
                return ""
    return "no" if seg else "none"


def why_no_region(txt):
    """지역별 매출이 빈 까닭 — kr 매출이 모두(대부분) 국내라고 적음, no 국내·해외로 나눈 매출 표가 없음, '' 표가 있어 보이는데 못 읽음."""
    if len(_notes(txt)) < 20000:
        return ""
    for tm in _TABLE.finditer(txt):
        t = tm.group(0)
        if _HOME_RAW.search(t) and _FOREIGN_RAW.search(t):
            near = _TAG.sub("", txt[max(0, tm.start() - 1200):tm.start()])[-250:] + _TAG.sub("", t)
            if re.search(r"매\s*출|수\s*익", near) and re.search(r"\d,\d{3}", t):
                return ""
    return "kr" if _HOME_ONLY.search(re.sub(r"\s+", " ", _TAG.sub("", _notes(txt)))) else "no"


# ---------------------------------------------------------------- 직원 현황 ('임원 및 직원 등의 현황' 표)
def staff(txt):
    """[직원 수, 여성, 급여 총액(억, 그 해 누적), 1인 평균(만원, 그 해 누적)] | None.
    분기마다 적는 회사도 있고(로보티즈·레인보우로보틱스), 반기·사업보고서에만 적는 회사도 많다(삼성전자·현대차)."""
    for tm in _TABLE.finditer(txt):
        if not re.search(r"근\s*속", tm.group(0)):
            continue
        g = grid(tm.group(0))
        hn = next((i for i, r in enumerate(g) if any(_clean(c) in ("남", "여", "남자", "여자", "남성", "여성") for c in r[:3])), None)
        if not hn:
            continue
        width = max(len(r) for r in g)
        lab = ["".join(dict.fromkeys(_clean(r[c].replace("&cr;", "")) for r in g[:hn] if c < len(r))) for c in range(width)]
        find = lambda rx: next((c for c in range(width) if re.search(rx, lab[c])), None)
        cn, ct, ca = find(r"합계$"), find(r"급여총액"), find(r"평균급여")
        if cn is None:
            continue
        val = lambda r, c: num(r[c]) if c is not None and c < len(r) else None
        body = g[hn:]
        sex = lambda r: next((_clean(c)[0] for c in r[:3] if _clean(c) in ("남", "여", "남자", "여자", "남성", "여성")), "")
        sub = [r for r in body if sex(r) and re.search(r"합계|총계|소계", _clean(r[0]))]      # '성별합계 | 여' 줄이 있으면 그것만(사업부 줄과 겹친다)
        rows = sub if {sex(r) for r in sub} == {"남", "여"} else [r for r in body if sex(r) and r not in sub]
        tot = next((r for r in reversed(body) if not sex(r) and re.search(r"합계|총계|^계$", _clean(r[0]))), None)
        n = val(tot, cn) if tot else None
        if not n:
            n = sum(val(r, cn) or 0 for r in rows)
        if not n:
            continue
        f = sum(val(r, cn) or 0 for r in rows if sex(r) == "여")
        pay = (val(tot, ct) if tot else None) or sum(val(r, ct) or 0 for r in rows) or None
        eok = avg = None
        if pay:
            ok = lambda m: m and 1.5e6 <= pay * m / n <= 1e9                                 # 1인당 150만~10억 원(1분기 누적부터 연간까지)
            mult, _ = unit_mult(txt, tm.start())
            avg0 = (val(tot, ca) if tot else None)
            mult = mult if ok(mult) else next((m for m in (1e6, 1e3, 1.0) if ok(m)), None)
            if mult:
                eok, avg = round(pay * mult / 1e8, 2), round(pay * mult / n / 1e4)
                if avg0 and ok(mult) and 0.5 < avg0 * mult / (pay * mult / n) < 2:            # 회사가 적은 1인 평균(월 평균 인원 기준)이 있으면 그 값
                    avg = round(avg0 * mult / 1e4)
        return [int(n), int(f) if f <= n and rows else None, eok, avg]
    return None


# ---------------------------------------------------------------- 자회사 (타법인 출자현황 API)
def subsidiaries(corp_code, year):
    """[[법인명, 지분율%, 장부가(억원), 목적, 총자산(억원), 순이익(억원)]] 장부가 큰 순 30개 — 사업보고서 기준. 금액 단위는 원."""
    rows = dart._get("otrCprInvstmntSttus.json", corp_code=corp_code, bsns_year=str(year), reprt_code="11011")
    out = []
    for r in rows if isinstance(rows, list) else []:
        nm = re.sub(r"\s*\(주\s*\d+\)|\s*\(\*\d*\)", "", re.sub(r"\s+", " ", r.get("inv_prm") or "")).strip()
        if not nm or nm in ("합계", "계", "-"):
            continue
        eok = lambda k: None if dart.amt(r.get(k)) is None else round(dart.amt(r.get(k)) / 1e8, 1)
        out.append([nm[:40], dart.amt(r.get("trmend_blce_qota_rt")), eok("trmend_blce_acntbk_amount"),
                    re.sub(r"\s+", "", r.get("invstmnt_purps") or "")[:20], eok("recent_bsns_year_fnnr_sttus_tot_assets"),
                    eok("recent_bsns_year_fnnr_sttus_thstrm_ntpf")])
    out.sort(key=lambda x: -(x[2] or 0))
    return out[:30]


# ---------------------------------------------------------------- 보고서 목록 · 종목 하나 수집
_PNM = re.compile(r"(사업|반기|분기)보고서\s*\((\d{4})\.(\d{2})\)")


def report_list(corp_code, bgn="20150101", end=None):
    """정기보고서 [{rcept_no, period:'YYYY.MM', annual, nm, dt}] 최신순 — 정정이 있으면 늦게 낸 것.
    먼저 낸 것은 alt에 둔다: [첨부정정]은 원문 파일이 없을 때가 있다(한화에어로스페이스 2025년 사업보고서)."""
    from datetime import date
    rows = dart._get("list.json", corp_code=corp_code, bgn_de=bgn, end_de=end or date.today().strftime("%Y%m%d"),
                     pblntf_ty="A", page_count="100")
    latest = {}
    for x in sorted(rows if isinstance(rows, list) else [], key=lambda z: z.get("rcept_dt", "")):
        r = parse_name(x.get("report_nm", ""))
        if r:
            was = latest.get(r["period"])
            latest[r["period"]] = {**r, "rcept_no": x["rcept_no"], "dt": x.get("rcept_dt", ""),
                                   "alt": [was["rcept_no"]] + was["alt"] if was else []}
    return sorted(latest.values(), key=lambda z: z["period"], reverse=True)


def parse_name(nm):
    m = _PNM.search(nm or "")
    if not m:
        return None
    return {"period": f"{m.group(2)}.{m.group(3)}", "annual": m.group(1) == "사업", "nm": re.sub(r"\s+", " ", nm).strip()}


VER = 12     # 해석이 바뀌면 올린다(12: 머리가 여러 겹인 표·내수/수출 줄 합산·단위 없는 표·빈 까닭 2027-01-01, 11: '상세표'로 빼 둔 매출 표, 소절 제목이 없는 옛 보고서 2026-12-27, 10: 부문·지역 매출을 보고서 매출로 검산 2026-12-23, 9: 한 묶음에만 있는 소계·값으로 찾은 소계 빼기, 품목 하나뿐인 회사, 지역 합 검산 2026-12-19, 8: 직원 현황·단일 부문 표시·옛 사업보고서의 수주잔고·가동률·지역 보관 2026-12-19, 7: 옛날 순 연도 열·'제 N(당) 기'·묶음 합계·지역 매출 2026-12-19, 3: 부문 영업이익, 4: 사업의 개요 본문 2026-12-14, 5: 기간별 % 가동률 표 2026-12-15, 6: 부문 영업이익 XBRL 표·누적·이름 맞추기 2026-12-16) — 낮은 판의 종목은 2단계에서 원문을 다시 읽는다


FIX = 1      # 해석은 그대로인데 못 받은 보고서를 다시 찾아야 할 때 올린다 — 읽은 것은 두고 빠진 보고서만 받는다(1: 원문 없는 정정본 2026-12-17)
MARK = f"v{VER}.{FIX}"      # biz 탭 src 열 끝에 적는 판


def xbrl_segments(rep):
    """원문이 없는 보고서의 부문별 매출·영업이익 — 공식 API의 재무제표 원본(XBRL)에서. [[부문, 매출(억), 영업이익(억)]] 누적 | None."""
    mon = rep["period"][5:]
    rc = ("11011",) if rep["annual"] else ("11012",) if "반기" in rep["nm"] else ("11013", "11014") if mon <= "06" else ("11014", "11013")
    for c in rc:
        raw = _zip_or_none(dart._get("fnlttXbrl.xml", rcept_no=rep["rcept_no"], reprt_code=c), rep["rcept_no"])
        if raw:
            return _xbrl_seg(raw, rep["period"])
    return None


_XI, _XD = "{http://www.xbrl.org/2003/instance}", "{http://xbrl.org/2006/xbrldi}"
_XL, _LK = "{http://www.w3.org/1999/xlink}", "{http://www.xbrl.org/2003/linkbase}"


def _xbrl_seg(raw, period):
    z = zipfile.ZipFile(io.BytesIO(raw))
    inst = next((n for n in z.namelist() if n.endswith(".xbrl")), None)
    lab = next((n for n in z.namelist() if n.endswith("lab-ko.xml")), None)
    if not inst or not lab:
        return None
    loc, res, name = {}, {}, {}
    tree = ET.fromstring(z.read(lab))
    for el in tree.iter(_LK + "loc"):
        loc[el.get(_XL + "label")] = el.get(_XL + "href", "").split("#")[-1]
    for el in tree.iter(_LK + "label"):
        if el.get(_XL + "role", "").endswith("/label"):
            res[el.get(_XL + "label")] = el.text or ""
    for el in tree.iter(_LK + "labelArc"):
        if el.get(_XL + "to") in res:
            name.setdefault(loc.get(el.get(_XL + "from")), res[el.get(_XL + "to")])
    root = ET.fromstring(z.read(inst))
    ctx = {}
    for c in root.iter(_XI + "context"):           # 연결 + 부문 축 하나만 있는, 이번 보고서 말에 끝나는 기간
        p = c.find(_XI + "period")
        s, e = p.findtext(_XI + "startDate"), p.findtext(_XI + "endDate")
        if not s or e[:7] != period.replace(".", "-"):
            continue
        dims = {m.get("dimension").split(":")[-1]: m.text.strip() for m in c.iter(_XD + "explicitMember")}
        if not dims.pop("ConsolidatedAndSeparateFinancialStatementsAxis", "ConsolidatedMember").endswith("ConsolidatedMember"):
            continue
        if len(dims) == 1 and next(iter(dims)) in ("SegmentConsolidationItemsAxis", "SegmentsAxis"):
            ctx[c.get("id")] = (s, next(iter(dims.values())))
    vals = {}
    for el in root:
        c, tag = ctx.get(el.get("contextRef")), el.tag.split("}")[-1]
        k = {"Revenue": 1, "OperatingIncomeLoss": 2, "ProfitLossFromOperatingActivities": 2}.get(tag)
        if c and k and (el.text or "").strip():
            vals.setdefault(c[0], {}).setdefault(c[1], {})[k] = round(float(el.text) / 1e8, 1)
    if not vals:
        return None
    out = []
    for mem, v in vals[min(vals)].items():         # 가장 이른 시작일 = 누적(반기·3분기 보고서엔 3개월 값도 있다)
        nm = re.sub(r"\s*\[[^\]]*\]\s*$", "", name.get(mem.replace(":", "_"), "")).strip()
        if nm and not _GENERIC.match(_clean(nm)) and not _NOT_SEG.search(_clean(nm)) and 2 in v:
            out.append([_seg_tidy(nm), v.get(1), v[2]])
    return out if len(out) >= 2 else None


def _seg_total(seg):
    cur = (seg or {}).get("cur") or []
    return next((v for n, v in cur if n == "합계"), None) or sum(v for _, v in cur) or None


def parse_report(rep, with_tables, with_doc=False):
    """보고서 하나 → {bl, ut, seg, rd, reg, T?}. 원문이 없으면 먼저 낸 같은 기간 보고서(alt), 그것도 없으면 XBRL의 부문 실적만
    ({op, part}) → 그것도 없으면 None."""
    txt = next((t for t in map(document, [rep["rcept_no"], *rep.get("alt", [])]) if t), None)
    if not txt:
        op = xbrl_segments(rep)
        print(f"  원문 없음: {rep['rcept_no']} {rep['nm']} → {'XBRL 부문 실적만' if op else '건너뜀'}")
        return {"op": op, "part": True} if op else None
    fy = int(rep["period"][:4])
    out = {"bl": backlog(txt), "ut": utilization(txt, fy), "seg": (seg := segments(txt, fy, rev := revenue(txt, fy))), "rd": rnd(txt, fy), "reg": regions(txt, fy, rev, _seg_total(seg)),
           "op": seg_profit(txt, rev), "em": staff(txt)}
    out["why"] = {k: w for k, w in (("op", not out["op"] and why_no_op(txt)), ("reg", not out["reg"] and why_no_region(txt))) if w}
    out["one"] = out["why"].get("op") == "one"
    if with_doc:
        out["doc"] = full_text(txt)
    if with_tables:
        out["T"] = tables(txt)
        out["ov"] = overview(txt)
    return out


def _bigrams(s):
    s = _clean(s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _align(d):
    """부문 이름이 바뀐 것을 최신 이름으로 — 이웃한 두 기간에서 사라진 이름과 새 이름이 비슷하면 같은 부문으로 본다
    (광학통신솔루션 → 광학솔루션, Haman → Harman). 비슷하지 않으면(H&A → HS) 개편으로 보고 그대로 둔다."""
    ps = sorted(d)
    for i in range(len(ps) - 1, 0, -1):
        new, old = [r[0] for r in d[ps[i]]], [r[0] for r in d[ps[i - 1]]]
        gone, come = [n for n in old if n not in new], [n for n in new if n not in old]
        for g in sorted(gone, key=lambda n: max([len(_bigrams(n) & _bigrams(c)) for c in come], default=0), reverse=True):
            sim = lambda c: len(_bigrams(g) & _bigrams(c)) * 2 / max(1, len(_bigrams(g)) + len(_bigrams(c)))
            c = max(come, key=sim, default=None)
            if c and not (sim(c) >= 0.6 or c.startswith(g) or g.startswith(c)):
                # 나머지 부문(둘 이상)이 그대로인데 하나만 사라지고 하나만 생겼으면 이름만 바뀐 것(자동차 → 차량)
                alone = len(gone) == len(come) == 1 and len([n for n in old if n in new and n != "합계"]) >= 2
                c = c if alone else None
            if c:
                come.remove(c)
                gone = [n for n in gone if n != g]
                for r in d[ps[i - 1]]:
                    if r[0] == g:
                        r[0] = c


_KEEP_ANNUAL = ("bl", "ut", "gq", "em")     # 3년 간격으로 받은 옛 사업보고서 값도 남긴다(화면의 '연도' 보기)


def merge(obj, rep, got, keep=13):
    """종목 묶음(obj)에 보고서 하나의 결과를 넣는다. 같은 기간은 새 접수번호가 이긴다.
    보고서별(기간 'YYYY.MM') 값: bl 수주잔고, ut 가동률, sq 부문 매출 누적, rq 연구개발비 누적, gq 지역 매출 누적,
      oq 부문 [매출, 영업이익] 누적(주석 영업부문 — v3), em 직원 [수, 여성, 급여 총액 억, 1인 평균 만원] (v8)
    why {기간: {op: one|no|none, reg: kr|no}}: 회사가 공시하지 않아 빈 까닭(why_no_op·why_no_region, 못 읽은 것이면 없음)
    gb {기간: 1}: 지역 매출을 주석(대개 법인 소재지 기준)이 아니라 매출실적 표(내수·수출 기준)에서 읽은 보고서
    one {기간: 1}: 단일 부문이라고 적은 보고서, ann: 읽은 사업보고서 기간들
    사업보고서 다년 값: seg {보고서연도: [[부문, {연도: 값}]]}, rdy {연도: 값}"""
    p = rep["period"]
    obj["ver"] = VER
    obj.setdefault("src", {})[rep["rcept_no"]] = p
    seg, rd, reg = got.get("seg") or {}, got.get("rd") or {}, got.get("reg") or {}
    per = {"bl": got.get("bl"), "ut": got.get("ut"), "sq": seg.get("cur"),
           "rq": {"v": rd["cur"], "r": rd.get("ratio")} if rd else None, "gq": reg.get("cur"), "oq": got.get("op"), "em": got.get("em")}
    for k, v in per.items():
        d = obj.setdefault(k, {})
        if v:
            d[p] = v
        elif not got.get("part"):                   # 부문 실적만 얻은 보고서(원문 없음)는 먼저 읽어 둔 다른 값을 지우지 않는다
            d.pop(p, None)
        ann = {a for a in obj.get("ann", [])} | ({p} if rep["annual"] else set())
        for old in sorted(d)[:-keep]:               # 누적끼리 빼서 분기를 내므로 12개 분기엔 13건
            if not (k in _KEEP_ANNUAL and old in ann):
                d.pop(old)
        if k in ("oq", "sq"):
            _align(d)
    gb = {**obj.get("gb", {}), p: int(reg.get("by") == "sales")}
    obj["gb"] = {q: 1 for q, v in gb.items() if v and q in obj["gq"]}
    if rep["annual"]:
        obj["ann"] = sorted({*obj.get("ann", []), p})
    if not got.get("part"):
        obj["one"] = {**obj.get("one", {}), p: 1} if got.get("one") else {q: 1 for q in obj.get("one", {}) if q != p}
        obj["why"] = {q: w for q, w in {**obj.get("why", {}), p: got.get("why")}.items() if w}      # 화면 안내 문구 — 회사가 공시하지 않은 것과 못 읽은 것을 가린다
    if rep["annual"]:
        if seg.get("years"):
            s = obj.setdefault("seg", {})
            s[p[:4]] = seg["years"]
            for old in sorted(s)[:-6]:                    # 최근 셋 + 3·6·9년 전
                s.pop(old)
        for y, v in (rd.get("years") or {}).items():
            obj.setdefault("rdy", {}).setdefault(str(y), v) if str(y) != p[:4] else obj.setdefault("rdy", {}).__setitem__(str(y), v)
    if got.get("T") is not None and p >= (obj.get("T") or {}).get("p", ""):
        obj["T"] = {"p": p, "nm": rep["nm"], "rno": rep["rcept_no"], "t": got["T"]}
        if got.get("ov"):
            obj["ov"] = {"p": p, "t": got["ov"]}
    return obj


def want_reports(reps, recent=8, anchors=3):
    """받을 보고서: 최근 recent건(분기 추이) + 그보다 오래된 사업보고서는 3년 간격 anchors건(한 건에 3개년이 있다)."""
    pick = reps[:recent]
    annual = [r for r in reps if r["annual"]]
    if annual:
        if annual[0] not in pick:                   # 최신 사업보고서는 늘 받는다(부문 매출 3개년)
            pick.append(annual[0])
        fy = int(annual[0]["period"][:4])
        for k in range(1, anchors + 1):
            a = next((r for r in annual if int(r["period"][:4]) == fy - 3 * k), None)
            if a and a not in pick:
                pick.append(a)
    return pick


# ---------------------------------------------------------------- 사업의 내용 원문(화면에서 그대로 읽기) → biz_doc 탭
_BLOCK = re.compile(r"(<TABLE\b.*?</TABLE>)|<P\b[^>]*>(.*?)</P>|<(?:IMG|IMAGE)\b", re.S | re.I)
DOC_CELL = 45000      # 시트 한 칸에 넣을 글자 수(한도 50,000)
DOC_PARTS = 2         # 보고서 하나가 쓸 수 있는 칸 수


def _lines(x):
    """줄바꿈(&cr;)은 살리고 나머지 공백은 하나로."""
    return "\n".join(t for t in (re.sub(r"\s+", " ", html.unescape(p)).strip() for p in re.split(r"&(?:amp;)?cr;", _TAG.sub(" ", x))) if t)


def full_text(txt):
    """'사업의 내용' 장 전체 → [{s: 소절 제목, b: [글 | {t: [[칸, ...], ...]}]}]. 칸은 글자이거나, 합친 칸이면 [글자, 가로, 세로]."""
    out = []
    for title, body, _ in sections(txt):
        bs = []
        for m in _BLOCK.finditer(body):
            if m.group(1):
                rows = []
                for r in _TR.findall(m.group(1)):
                    row = []
                    for _tag, attrs, inner in _CELL.findall(r):
                        t, cs, rs = _lines(inner), _attr(attrs, "COLSPAN"), _attr(attrs, "ROWSPAN")
                        row.append([t, cs, rs] if cs > 1 or rs > 1 else t)
                    if row:
                        rows.append(row)
                if any((c if isinstance(c, str) else c[0]) for r in rows for c in r):
                    bs.append({"t": rows})
            elif m.group(2) is not None:
                t = _lines(m.group(2))
                if t:
                    bs.append(t)
            elif not bs or bs[-1] != "(그림)":
                bs.append("(그림)")
        out.append({"s": re.sub(r"^\d+\.\s*", "", title).strip(), "b": bs})      # (제조서비스업)·(금융업)처럼 두 벌인 회사가 있어 괄호는 둔다
    return out


def doc_cells(rep, secs):
    """원문 하나 → 시트 칸에 넣을 글 1~DOC_PARTS개(gzip + base64, 이어 붙여 푼다). 너무 길면 가장 긴 소절의 뒤에서부터 덜어 낸다."""
    size = lambda x: len(x) if isinstance(x, str) else len(json.dumps(x, ensure_ascii=False))
    while True:
        raw = json.dumps({"p": rep["period"], "nm": rep["nm"], "rno": rep["rcept_no"], "d": secs}, ensure_ascii=False, separators=(",", ":"))
        z = base64.b64encode(gzip.compress(raw.encode("utf-8"), 9, mtime=0)).decode()
        if len(z) <= DOC_CELL * DOC_PARTS:
            return [z[i:i + DOC_CELL] for i in range(0, len(z), DOC_CELL)]
        big = max(secs, key=lambda x: sum(map(size, x["b"])))
        if not big["b"]:
            return []
        big["b"] = big["b"][:len(big["b"]) * 9 // 10]
        big["cut"] = 1


# ---------------------------------------------------------------- 사업의 개요 (최신 보고서)
OV_MAX = 3000


def overview(txt):
    """'사업의 내용' 장의 '1. 사업의 개요' 본문(표 제외) → 문단 목록을 '\n'으로 이은 글 (최대 OV_MAX자) | None."""
    for title, body, _ in sections(txt):
        if not re.search(r"사업의\s*개요", title):
            continue
        body = _TABLE.sub(" ", body)
        paras = []
        for m in re.finditer(r"<P\b[^>]*>(.*?)</P>", body, re.S | re.I):
            t = _txt(m.group(1))
            if len(t) >= 8 and not t.startswith(("※", "(단위")):
                paras.append(t)
        if not paras:
            t = _txt(body)
            paras = [t] if t else []
        out, n = [], 0
        for t in paras:
            if n + len(t) > OV_MAX:
                if not out:
                    out.append(t[:OV_MAX] + "…")
                break
            out.append(t)
            n += len(t)
        return "\n".join(out) or None
    return None


# ---------------------------------------------------------------- 단일판매ㆍ공급계약체결 공시
_CT_SKIP = re.compile(r"해지|취소|변경")


def is_contract(title):
    t = re.sub(r"\s+", "", title or "")
    return ("공급계약체결" in t or "판매ㆍ공급계약" in t or "판매·공급계약" in t) and not _CT_SKIP.search(t)


def contract(rcept_no):
    """공급계약 공시 원문 → {nm 계약명, party 계약상대, amt 억원, ratio 매출액 대비 %, start, end} | None."""
    txt = document(rcept_no)
    if not txt:
        return None
    got = {}
    for tm in _TABLE.finditer(txt):
        for row in grid(tm.group(0)):
            cells = [c.strip() for c in row]
            vals = [c for c in cells if c]
            if len(vals) < 2:
                continue
            label = re.sub(r"\s+", "", "".join(dict.fromkeys(vals[:-1])))
            val = vals[-1]
            def put(k, v):
                if k not in got and v not in (None, "", "-"):
                    got[k] = v
            if "계약금액" in label and "amt" not in got:
                v = num(val)
                if v is not None:
                    mult = 1e8 if "억원" in label else 1e6 if "백만원" in label else 1e3 if "천원" in label else 1.0
                    put("amt", round(v * mult / 1e8, 1))
            elif "매출액대비" in label:
                put("ratio", num(val.replace("%", "")))
            elif re.search(r"판매ㆍ?공급계약내용|계약명|계약내용$", label) and not re.search(r"[\d\-※]", val[:1] or "x"):
                put("nm", val[:60])
            elif re.search(r"계약상대방?$|계약상대방?\(|^\d\.계약상대", label) or label.endswith("계약상대"):
                put("party", val[:40])
            elif "시작일" in label:
                put("start", dart._ymd(val))
            elif "종료일" in label:
                put("end", dart._ymd(val))
    return got if got.get("amt") is not None or got.get("party") else None
