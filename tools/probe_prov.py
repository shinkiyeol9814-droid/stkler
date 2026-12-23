"""잠정실적 공시(영업(잠정)실적·손익구조 변경) 시험 — 시트에 쓰지 않는다. 기간 안의 공시 이름을 세고 표본 원문을 probe_biz/prov_{접수번호}.html로 남긴다."""
import collections
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stkler import biz, dart  # noqa: E402

out = Path("probe_biz")
out.mkdir(exist_ok=True)
bgn, end, per = (sys.argv[1].split(",") + ["40"])[:3]
rows = []
for cls in "YK":
    page = 1
    while True:
        d = dart._get("list.json", bgn_de=bgn, end_de=end, corp_cls=cls, pblntf_ty="I", page_no=page, page_count=100)
        lst = d.get("list", []) if isinstance(d, dict) else d or []
        rows += lst
        if len(lst) < 100:
            break
        page += 1
hit = [r for r in rows if re.search(r"잠정|손익구조", r["report_nm"])]
print(len(rows), "건 중", len(hit), "건 · DART", dart.CALLS, "회")
for k, n in collections.Counter(re.sub(r"\s+", "", r["report_nm"]) for r in hit).most_common(30):
    print(n, k)
by = collections.defaultdict(list)
for r in hit:
    by[re.sub(r"\s+", "", r["report_nm"])].append(r)
pick = [r for v in by.values() for r in v[::max(1, len(v) // int(per))][:int(per)]]


def one(r):
    try:
        t = biz.document(r["rcept_no"])
    except Exception as e:
        return r, repr(type(e))
    if t:
        (out / f"prov_{r['rcept_no']}.html").write_text(t, encoding="utf-8")
    return r, bool(t)


with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(one, pick))
print("원문", collections.Counter(str(x) for _, x in res))
(out / "prov_index.json").write_text(json.dumps([r for r, _ in res], ensure_ascii=False), encoding="utf-8")
