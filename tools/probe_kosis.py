"""KOSIS(국가데이터처) 통계표 찾기 시험 — probe.yml mode=kosis. 시트에 쓰지 않는다.

codes 칸이 '찾기:낱말|낱말'이면 통합검색, '표:통계표ID,통계표ID'면 분류·항목과 최근 값 몇 줄을 찍는다. 응답은 probe_biz/에 남긴다(아티팩트).
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

BASE = "https://kosis.kr/openapi"
OUT = Path("probe_biz")


def get(path, **q):
    q = {"apiKey": os.environ.get("KOSIS_API_KEY", "").strip().lstrip("\ufeff"), "format": "json", "jsonVD": "Y", **q}
    err = ""
    for n in range(6):                      # 깃허브에서 KOSIS로 가는 연결이 가끔 안 된다
        try:
            return requests.get(f"{BASE}/{path}", params=q, timeout=(8, 60)).json()
        except (requests.RequestException, ValueError) as e:      # 예외 글에는 키가 든 주소가 있다
            err += type(e).__name__ + " "
            time.sleep(2)
    return {"err": err}


def main():
    OUT.mkdir(exist_ok=True)
    kind, _, arg = sys.argv[1].partition(":")
    if kind == "찾기":
        res = ThreadPoolExecutor(4).map(lambda w: (w, get("statisticsSearch.do", method="getList", searchNm=w, orgId="101", resultCount=40, startCount=1)), arg.split("|"))
        seen = set()
        for w, j in res:
            print(f"## {w}: {len(j) if isinstance(j, list) else j}")
            for r in j if isinstance(j, list) else []:
                if r["TBL_ID"] not in seen:
                    seen.add(r["TBL_ID"])
                    print("  ", r["TBL_ID"], r["TBL_NM"], r.get("STRT_PRD_DE"), r.get("END_PRD_DE"), "|", r.get("STAT_NM"))
        return
    for t in arg.split(","):
        meta = get("statisticsData.do", method="getMeta", type="ITM", orgId="101", tblId=t)
        (OUT / f"{t}_meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        print(f"## {t}: {len(meta) if isinstance(meta, list) else meta}")
        for r in meta if isinstance(meta, list) else []:
            print("  ", r.get("OBJ_ID"), r.get("OBJ_NM"), r.get("ITM_ID"), r.get("ITM_NM"), r.get("UP_ITM_ID") or "")
        objs = [o for o in dict.fromkeys(r.get("OBJ_ID") for r in meta) if o != "ITEM"] if isinstance(meta, list) else []
        rows = get("Param/statisticsParameterData.do", method="getList", orgId="101", tblId=t, itmId="ALL", prdSe="M", newEstPrdCnt=1,
                   **{f"objL{i + 1}": "ALL" for i in range(len(objs) or 1)})
        (OUT / f"{t}_rows.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        print("  최근:", len(rows) if isinstance(rows, list) else rows)
        for r in (rows if isinstance(rows, list) else [])[:3]:
            print("   ", {k: v for k, v in r.items() if not k.endswith("_ENG")})


main()
