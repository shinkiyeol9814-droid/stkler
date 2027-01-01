# AGENTS.md

AI 코딩 에이전트(Claude Code 등)를 위한 프로젝트 가이드. 코드를 고치기 전에 이 파일부터 읽을 것.
설정 절차·시트 탭 목록은 README.md에 있다. 이 파일은 "왜 이렇게 만들었나"와 "건드리면 깨지는 것"을 적는다.

---

## 프로젝트 개요

상장사를 검색하면 사업·재무·펀더멘탈·밸류에이션·주주환원·주식·컨센서스를 차트로 보여 주고, 스크리너·인사이트를
함께 제공하는 개인용 기업분석 사이트. 2026-12-10에 새로 만들었다. 시중 기업분석 서비스와 비슷한 기능을 목표로 하지만
**화면 디자인·코드·문구는 독자적으로 작성**한다(다른 서비스의 코드·로고·문구·브랜딩·이름을 가져오지 말 것).
- **이름: Stkler(스티클러)** — 2026-12-14 StkButler에서 바꿨다(다른 서비스 이름과 겹치지 않게). 파이썬 패키지도 `butler/` → `stkler/`.
  바꿀 수 없는 ID는 옛 이름 그대로 둔다: GCP 프로젝트 ID `stkbutler`, 서비스 계정 `stkbutler-batch@…`, OAuth 클라이언트 `stkbutler-web`.
  브라우저 저장 키 접두어 `stk:`는 새 이름에도 맞아 그대로 쓴다(사용자 저장값 유지).

- 사이트: https://shinkiyeol9814-droid.github.io/stkler/
- 리포: `shinkiyeol9814-droid/stkler` (**공개**)
- 데이터: 비공개 구글시트 `Stkler_DB` (ID는 `docs/config.js` — 공개돼도 되는 값. 접근은 시트 공유가 막는다). 종목별 큰 탭 다섯(`company`·`biz`·`flow_s`·`own`·`fin_q`)은 `Stkler_STOCK`, '사업의 내용' 원문(`biz_doc`)은 `Stkler_DOC`에 둔다(2026-12-28 — 아래 '시트 나누기')
- 자매 프로젝트: `D:\Claude\kosdaq-surge` (거래대금 급증·투신·종합 수급). 나중에 합칠 수 있게 Python 3.12·requests,
  GitHub Actions + Pages 구조를 맞췄다. 그 화면은 이 앱 안에 iframe으로 들어온다(아래 '수급·급증').

```
 새벽 01:30 KST  nightly.yml ─▶ 네이버(시세·요약재무·월봉·컨센서스) + DART(10년 재무·배당·직원) ─┐
 평일 낮 4회     insight.yml ─▶ DART 공시 + 네이버 리포트·뉴스·업종·지수·경제지표             ─┴▶ 구글시트
                                         (서비스 계정으로 쓰기)                                    ▲
 브라우저 ─ GitHub Pages(docs/) ─ 구글 로그인(spreadsheets.readonly 토큰) ─ Sheets API로 직접 읽기 ─┘
```

| 환경 | 버전 |
|---|---|
| GitHub Actions | Python 3.12 (워크플로에 고정) |
| 로컬 | Python 3.13 |
| 프런트엔드 | 빌드 도구 없음. 순수 HTML/CSS/JS + ECharts 5.5.1(CDN) + Pretendard(CDN) |

의존성은 `requests`, `gspread`(+`google-auth`)뿐이다. 무거운 라이브러리(pandas 등)를 들이지 말 것.

---

## ⚠️ 절대 하지 말 것

- **비밀값·데이터 커밋 금지.** DART 키, 서비스 계정 JSON, 수집 데이터(`local_db/`, `docs/local/`)는 공개 리포에 올리지 않는다.
  예외는 `docs/status.json`(배치 실행 시각·건수) 하나 — 60일 무커밋이면 GitHub이 예약 워크플로를 멈추므로 살려 두는 용도.
- **Apps Script를 다시 쓰지 말 것.** 사용자 회사망에서 `script.google.com`이 막혀 있다(TLS 단계에서 끊김). 그래서 프런트가
  Sheets API를 직접 읽는 구조로 바꿨다.
- **시크릿을 PowerShell 파이프로 넣지 말 것.** UTF-8 BOM이 붙어 첫 배치가 "Unexpected UTF-8 BOM"으로 죽었다.
  `printf '%s' "$값" | gh secret set 이름` 으로 넣는다. 코드도 방어한다(`store._env`, `dart.key`가 BOM을 벗긴다).
- 사용자를 대신해 OAuth 동의·결제·계정 설정을 바꾸지 말 것. 구글 클라우드 설정 변경은 사용자 확인 뒤에만.

---

## 색·차트 규칙

| 상태 | 색 |
|---|---|
| 상승 / 양수 | 빨강 `--up` (다크 `#ef5350`, 라이트 `#e5484d`) |
| 하락 / 음수 | 파랑 `--down` (다크 `#4a8ff0`, 라이트 `#1d6fd8`) |

- **다크가 기본.** `:root`가 다크, `:root[data-theme="light"]`가 라이트. 사용자가 고른 값은 localStorage `stk:theme`.
  `index.html` 머리의 인라인 스크립트가 첫 그림 전에 테마를 정한다(깜빡임 방지).
- 색은 CSS 변수로만. 차트는 그릴 때 `getComputedStyle`로 변수를 읽으므로 테마를 바꾸면 `route()`로 다시 그린다.
- 계열 색 `--s1..--s8`은 고정 순서(파랑·주황·청록·노랑·분홍·초록·보라·빨강). 다크 값은 다크 배경 `#161a20`에서
  색각 이상 구분·대비 검증을 통과한 단계다. 임의로 바꾸지 말 것.
- **크기가 크게 다른 값은 좌우 축으로 나눈다**(2026-12-19 사용자 요청 — 예전 'y축 하나' 규칙을 바꿨다). `card()`의 series에 `right: true`(단위가 다르면 `fmt`도),
  또는 카드에 `auto: true`(가장 큰 계열의 1/4도 안 되는 계열을 오른쪽 선으로). 범례에 (좌)·(우)가 붙고, 음수가 있으면 두 축의 0을 같은 높이에 맞춘다(`axisPair`).
  크기 비교가 뜻인 그래프(밴드, 기업비교, 투자자별 순매수, 목표주가 vs 현재가, 실제 vs 예상)는 한 축에 둔다.
- 모든 차트 카드에 표 보기 전환이 있다(색만으로 구분되지 않게).

---

## 파일 구조

| 경로 | 역할 |
|---|---|
| `batch.py` | 배치 진입점. `--steps all\|a,b` `--codes 005930,...`. 단계별 try/except — 한 단계가 죽어도 다음 단계(특히 build)는 돈다 |
| `stkler/naver.py` | 네이버 공개 API: 시총순 목록, 종목 요약(integration), 요약재무, 월봉. `pmap`(스레드 8) |
| `stkler/dart.py` | DART OpenAPI: 고유번호, 다중회사 주요계정, 전체 재무제표, 배당, 기업개요, 주식수, 직원·임원. 호출 수 `CALLS` |
| `stkler/store.py` | 저장소. `SCHEMA`(탭 → 헤더), `LocalStore`(local_db/*.csv) / `SheetStore`(gspread), `Meta`(진행 상태) |
| `stkler/build.py` | 원본 탭 → 종목별 JSON(`company` 탭) + 스크리너 표(`screen`) + 투자신호(`signal`) |
| `stkler/screen.py` | 스크리너 지표 계산. **`COLS`가 screen 탭 헤더** |
| `stkler/signals.py` | 투자신호 규칙 |
| `stkler/outlier.py` | 이상값 점검 → `outlier` 탭. 아래 '이상값 점검' 참고 |
| `stkler/trade.py` · `stkler/trade_items.py` | 관세청 품목별 수출(data.go.kr, `DATA_GO_KR_KEY`) · HS코드 ↔ 관련 종목 카탈로그(사용자의 stockapp2에서 옮김) |
| `stkler/biz.py` | 사업정보: 정기보고서 원문(document.xml)에서 부문별 매출·수주잔고·가동률·관련 표. 수주잔고·가동률 해석은 사용자의 Stockapp `dart_fin.py`를 옮김 |
| `stkler/ecos.py` | 업황: 한국은행 ECOS의 업종별 생산·출하·재고(901Y032)·생산능력·가동률(901Y035) 지수 → `industry_idx` 탭. 키 `ECOS_API_KEY`. 세 자리 업종의 생산·출하·재고는 `stkler/kosis.py`(KOSIS, 키 `KOSIS_API_KEY`) |
| `stkler/prelim.py` | 잠정실적 공시(영업(잠정)실적·손익구조 변경) 읽기 → `prelim` 탭. 아래 '잠정실적' 참고 |
| `stkler/insight.py` | 공시·리포트·뉴스·업종·지수·환율·경제지표 수집, 시장심리 지수 계산 |
| `tools/probe_biz.py` | 사업정보 수집 시험(`probe.yml`, 시트에 안 씀) — 결과 JSON을 docs/local에 두면 화면 확인 |
| `tools/probe_fq.py` | 분기 전체 재무제표 시험(`probe.yml` mode=fq). mode=local은 종목 몇 개의 docs/local 묶음을 아티팩트로 만든다(DART까지 채워진 로컬 미리보기) |
| `tools/export_local.py` | local_db → docs/local/*.json (로그인 없는 로컬 미리보기용) |
| `docs/index.html` | 로그인 화면 + 앱 틀(사이드바 메뉴 3묶음) |
| `docs/app.js` | 데이터 계층(Sheets API), 로그인(GIS 토큰), 라우터, 기업 화면(탭·카드·차트), 검색, 테마, 버전 이력 |
| `docs/screener.js` | 스크리너 화면 — `window.STK_PAGES.screener` |
| `docs/insight.js` | 인사이트 화면 — `window.STK_PAGES.insight` |
| `docs/compare.js` | 기업비교(`#/compare/{코드,…}`, 최대 5개 — localStorage `stk:cmp`). 포트폴리오 화면은 사용자 요청으로 뺐다(2026-12-23) — 다시 넣지 말 것 |
| `tools/probe_own.py` | 주주·자사주·공급계약 수집 시험(`probe.yml` 입력 `mode=own`/`own-raw`, `dump`=계정 이름 정규식) |
| `docs/featuremap.js` | ETC > 기능맵(`#/featuremap`, 임시) — 비교 서비스 이름은 'B사'로만 적는다(공개 리포). 기능을 더하면 `ROWS`의 상태도 고칠 것. 항목 이름(앞 세 값)이 메모 키라 바꾸지 말고, 꼭 옮겨야 하면 `MOVED`에 옛 키 → 새 키를 적는다. 메모는 localStorage `stk:fmap:memo`, 사용자가 '메모 복사' 글을 붙여 넣으면 그 요청대로 구현 |
| `docs/datacheck.js` | ETC > 데이터 점검(`#/datacheck`) — 탭마다 코드·날짜 열만 읽어(`api("cols", {ranges})`, 사본 없음, 시트 파일마다 요청 하나) 코스피·코스닥별로 들어온 종목 수·빠진 종목을 센다. 탭·열 순서를 바꾸면 `SETS`의 범위도 고칠 것. 대조는 `sheet.yml` mode=check(집계 수만 찍는다) |
| `docs/valuation.js` | 종목 화면 '가치평가' 탭(`#/{코드}/sim`) — `window.STK_VAL`. Stkapp 가치평가 시뮬레이터를 옮긴 것 |
| `docs/changelog.json` | 앱의 '버전 이력'(사이드바 위 버전 단추). **아래 '버전 이력 규칙' 참고** |
| `docs/config.js` | OAuth 클라이언트 ID·시트 ID(공개 값). `?local` 로컬 모드, `?surge=local` |
| `docs/privacy.html` | 개인정보처리방침 — OAuth 앱 '게시' 상태에 필요(지우지 말 것) |
| `.github/workflows/nightly.yml` | 매일 01:30 KST 전 단계 + 시트 글자 수 재기 + Heartbeat(status.json 커밋) |
| `.github/workflows/insight.yml` | 평일 KST 08:30·12:30·16:30·19:30 인사이트 단계 + universe(현재가·등락을 낮에도 갱신) |
| `.github/workflows/price.yml` | 평일 장중 현재가·등락·시가총액만(`--steps price`, 1분 안). 시트를 쓰는 다른 실행이 있으면 건너뛴다 |
| `worker/price.js` | 실시간 시세 중계 + 계정별 저장(`/prefs`) (Cloudflare Worker `stkler-price`, 2026-12-23). 한국투자증권 API로 **시세 조회만** 한다 — 주문·계좌 API를 넣지 말 것(같은 키로 주문도 된다). 비밀값(`KIS_APP_KEY`·`KIS_APP_SECRET`·`ALLOW_EMAIL`)과 KV 바인딩은 Cloudflare에만. 자동 배포가 아니다: 고치면 사용자가 Cloudflare 편집 화면에 붙여 넣는다. 설정 점검은 `/health`(값 없이 되는지만) |
| `.github/workflows/scheduler.yml` | cron-job.org의 `tick`을 받아 KST 시각으로 nightly·insight를 깨운다 |

---

## 접근 제어 (서버 없음)

- **접근 = 드라이브 폴더 `Stkler`(시트 셋이 든 폴더)의 공유 목록.** 프런트는 로그인한 사용자의 `spreadsheets.readonly` 토큰으로 시트를 읽고,
  공유받지 않은 계정은 구글이 403을 낸다. 앱은 이를 `AuthError(noAccess)`로 받아 **접근 요청하기**(폴더 URL을 열어
  구글 기본 '액세스 요청') 단추와 **다른 계정으로 로그인**을 보여 준다. 관리자는 요청 메일에서 뷰어로 공유만 하면 된다.
  폴더를 뷰어로 공유하면 안의 `Stkler_DB`·`Stkler_STOCK`·`Stkler_DOC`가 한꺼번에 열린다(2026-12-28 사용자 요청 — 전엔 시트마다 공유했다). 폴더 ID는 `docs/config.js`의 `FOLDER_ID`.
  **폴더에 다른 파일을 넣지 말 것**(폴더를 공유받은 모두가 보게 된다). 데이터 시트를 더 나누면 이 폴더에 넣는다.
  2026-12-28 전에 받은 사람(둘)과 배치 서비스 계정은 시트마다 직접 공유돼 있다 — 이들을 빼거나, 새 시트를 만들 땐 시트별 공유도 볼 것.
- OAuth 앱은 **게시(프로덕션)** 상태. 테스트 사용자 등록이 필요 없다. 구글 심사를 받지 않아 첫 로그인에 '확인되지 않은 앱'
  경고가 뜨고, 사용자 한도는 **평생 100명**(재설정 불가). 민감 범위(spreadsheets.readonly)라 심사 없이 한도가 풀리지 않는다.
  게시에는 홈페이지·개인정보처리방침 URL이 필요해 `docs/privacy.html`을 둔다.
- 토큰은 localStorage `stk:token`(2026-12-26 사용자 요청 — 전엔 탭을 닫으면 사라졌다). 구글 토큰은 1시간짜리라 끝나기 10분 전부터 **사용자가 화면을 누를 때** 구글 창을 잠깐 띄워 이어 받는다(`renewed`).
  끝난 토큰이면 로그아웃하지 않고 읽기가 `needToken()`에서 기다린다. 새 fetch를 더할 때도 `needToken()`이나 `tokenOk()`를 거칠 것. 토큰 객체는 바꿔 끼우지 말고 그 자리에서 고친다. 403/404 → 접근 요청 화면.
  단 403 본문이 scope 부족(`ACCESS_TOKEN_SCOPE_INSUFFICIENT`)이면 동의 화면에서 Sheets 항목을 체크하지 않은 것 →
  체크 안내(`SCOPE_MSG`)를 보이고 다음 로그인은 `prompt: "consent"`. 접근 요청 링크는 `?authuser=로그인한 이메일`로 연다.
- **로그아웃에서 `google.accounts.oauth2.revoke`를 부르지 말 것.** 동의가 취소돼 매번 동의 화면을 다시 거친다.
- 종목 목록(universe)은 localStorage `stk:universe`에 두고 로그인 직후 먼저 그린다(직접 로그아웃·권한 없음이면 지움).
- 배치는 서비스 계정(`stkbutler-batch@stkbutler.iam.gserviceaccount.com`, 시트 편집자)으로 쓴다.

---

## 배치 단계와 시각

`batch.py --steps all` 순서: universe → snapshot → prices → flow → dart_q → biz → biz_doc → dart_fq → dart_full → dart_holder(최신 해) → dart_emp → dart_holder_old(지난 해) → disclosure → prelim → dart_own
→ research(+target) → news → sector → market → export → industry → build → outlier. (biz는 dart_q 다음 — 자기 몫 `BIZ_CALLS`(8,000회)를 먼저 쓴다. 새 보고서는 전날 공시 탭에서 찾는다)

| 단계 | 하는 일 | 증분 규칙 |
|---|---|---|
| universe | 코스피·코스닥 시총순 목록(ETF·ETN 제외, 우선주 포함) + DART 고유번호 | 매일 전체 교체. 평일 낮 insight에서도 다시 받는다 — 상단 칩·최근 본 종목·종목 머리글의 현재가·등락이 이 값(지수와 시점을 맞추려고, 2026-12-14) |
| snapshot | 종목 요약·요약재무(연간·분기·추정) | 매일 전체(8스레드, 약 2.5분) |
| prices | 월봉 | 없는 종목은 2015년부터, 있으면 지난달까지 빠진 달만 |
| dart_q | 분기 주요계정(100개사 한 번에) | 없는 (종목, 분기)만. 제출 기한 + 60일 지난 분기는 `meta.dart_q_done`에 넣고 건너뜀 |
| dart_full | 사업보고서 전체 재무제표·배당·기업개요·주식수 | 앵커 연도(fy, fy−3, …)만 부른다 — 한 번에 3개년이 온다. 시총 큰 순 |
| dart_fq | 1~3분기 보고서의 전체 재무제표 → `fin_q` (code, updated, have, json) — json `{"2026.3": {항목: 억원}}`, **손익·현금흐름은 그 해 누적**, 재무상태는 분기말 | (종목, 분기)당 1회. dart_q에 있는 분기만, 최근 `FQ_YEARS`(5)년. 상위 300사 2년 → 나머지 2년·상위 3년째 → … 하루 `FQ_CALLS`(3,000)·`FQ_MINUTES`(40). `--codes`면 이미 받은 분기도 다시 |
| dart_emp | 직원·임원 현황(최근 네 해) | 없는 것만. 남은 DART 몫으로 |
| dart_holder | 연도별 주식수(stockTotqySttus)·최대주주+특수관계인 지분율(hyslrSttus) → `shares_y`, 최신 해 주주 목록 → `holder`(종목마다 최신 해만) | (종목, 연도)당 2회. 최신 해는 dart_emp보다 먼저(2026-12-15 — 뒤에 두니 몫이 안 남아 0건이었다), 지난 해(`HOLDER_YEARS` 6)는 `dart_holder_old`로 dart_emp 뒤에. 없는 건 `meta.dart_holder_empty` |
| flow | 종목별 투자자(외국인·기관·개인) 일별 순매수 최근 120거래일(네이버 `/api/stock/{코드}/trend`, 한 번에 60일·`bizdate`로 앞 페이지) → `flow_s` (code, updated, json) | 매일 통째로 다시(약 5,200회, 몇 분) |
| dart_own | 연도별 임원 보수(hmvAuditAllSttus)·자기주식 취득/처분/소각(tesstkAcqsDspsSttus)·소액주주(mrhlSttus) → `own_y`. 종목별 이력 5% 대량보유(majorstock)·임원 소유보고(elestock)·자사주 결정(tsstkAqDecsn/DpDecsn/AqTrctrCnsDecsn, 3년)·공급계약(공시 원문, 5년치·최근 100건 — 2026-12-25 전엔 10건이었다. 5년치를 받은 종목은 parts에 `ct5`) → `own` (code, updated, parts, json) | 순서: 공시 탭에 새로 뜬 것(그 종목·그 묶음만) → 시총 상위 `OWN_TOP`(300)의 최신 해 own_y·이력 → 나머지의 최신 해·이력(parts가 4개 안 된 종목) → 지난 해(6년). 몫 `OWN_CALLS`(3,000) — 앞 단계가 DART_BUDGET을 다 써도 이만큼은 쓰고, `OWN_HARD`(18,500)는 넘지 않는다 |
| disclosure | 상장사 공시(코스피 Y·코스닥 K) | 마지막 날짜 하루 전부터 다시 받아 합침. 30일 보관 |
| prelim | 잠정실적 공시 원문 → `prelim`(금액 **억원**) | 공시 탭에 새로 뜬 것만(`meta.prelim_seen`), 첫 실행은 2026-10-01부터. 낮 insight에서도 돈다. 400일 보관 |
| biz | 사업정보(정기보고서 원문) → `biz` 탭 (code, updated, lvl, src, json) | 1단계(목록+최근 보고서 5건+최신·3년 전 사업보고서 — 분기·4분기 누적 계산용) 전 종목 → 2단계(최근 13건 = 12개 분기, +6·9년 전). 단 시총 상위 `BIZ_TOP2`(300)사는 1단계가 덜 끝나도 2단계를 먼저(2026-12-16 — 1단계만으로는 분기 추이가 4개뿐). 해석이 바뀌면 `biz.VER`을 올린다(낮은 판은 다시 읽음 — 3: 부문 영업이익, 4: 사업의 개요 본문 `ov`, 2026-12-14, 5: 기간별 % 가동률 표, 2026-12-15, 6: 부문 영업이익 XBRL 표·누적·이름 맞추기, 2026-12-16, 9: 소계·지역 검산, 2026-12-19, 10: 보고서 매출로 검산, 2026-12-23, 11: 상세표·옛 서식, 2026-12-27, 12: 여러 겹 머리·내수/수출 합산·빈 까닭, 2027-01-01). 읽은 판은 src 열 끝에 `v6.1`(`biz.MARK` = VER.FIX)처럼 적고, 2단계까지 끝난 종목도 판이 낮으면 통째로 다시 읽는다. 이미 받은 종목은 공시 탭의 새 정기보고서만. `BIZ_MINUTES`(150 — 2026-12-17 90에서 늘림, 하룻밤 약 200사. `DART_MINUTES` 240·nightly timeout 330분과 한 묶음)·`BIZ_WORKERS`(12)·`BIZ_CALLS`(8,000 — 2026-12-13 늘림, 하룻밤 약 1,050사) |
| biz_doc | '사업의 내용' 원문(글·표) → `biz_doc` (code, updated, have, c1…c8). have `"2026.09:1,2026.06:2"` = 기간:칸 수(최신이 앞), 칸을 이으면 base64(gzip(JSON)) | 시총 상위 300사는 최근 4개 보고서, 나머지는 최신 1건. biz가 원문을 읽을 때 함께 저장하고(호출이 더 들지 않는다), 이 단계는 이미 읽어 둔 종목만 `DOC_CALLS`(2,500)까지 |
| industry | 업종별 생산·출하·재고·가동률 지수 | 매일 통째로(2회 호출). 키가 없으면 건너뜀 |
| research / news | 증권사 리포트 / 증시 주요 뉴스 | 합쳐서 90일 / 3일 보관 |
| target (research 안) | 기업 리포트 상세(`/api/research/company/{id}`)의 의견·목표가·작성일 주가 → `target` | 새 리포트만. 처음엔 목록을 40쪽씩 거슬러 1년 전까지(`meta.target_page`/`target_back`). 1년 보관 |
| sector | 네이버 업종 79개 + 소속 종목, 기간 수익률 | 매번 교체 |
| market | 코스피·코스닥·원/달러 일별, 시장 폭, 외국인, 시장심리 | 첫 실행 2015년부터, 이후 최근 40일만 다시 받아 합침 |
| export | 관세청 품목별 수출(HS 10자리 × 월, 달러·kg) → `export` 탭 | 처음 2017년부터(카탈로그에 새로 넣은 코드도), 이후 최근 13개월만 다시 받아 합침. 1년 이내 창으로 호출(HS당 1회/일). 연결이 5번 연달아 안 되면 그날은 건너뛴다(`trade.GIVE_UP`) |
| build | company·screen·signal | 매번 다시 만든다(`--codes`면 그 종목 줄만 `upsert`, signal은 전체 실행 때만) |

- **DART 한도:** 하루 20,000회. 배치 몫은 `DART_BUDGET`(기본 15,000) — 낮 인사이트(공시 목록 수십 회) 몫을 남긴다.
  status 020이면 `RateLimited` → 그날은 멈추고 다음 날 이어서. 첫 백필은 2~3일 밤에 나뉜다.
- 두 워크플로는 concurrency 그룹 **`sheet-writer`** 를 공유한다(동시에 시트를 쓰지 않게). 새 워크플로도 같은 그룹을 쓸 것.
- nightly는 timeout 330분. 사업정보 백필 중엔 4시간쯤(05시 반 무렵 끝). 평소(백필 뒤)는 15~30분.
- **DART는 동시에 `DART_WORKERS`(기본 8)개씩 부른다.** 첫 백필 실측(2026-12-11): 다중회사 주요계정이 한 번에 평균 **25초**
  (496회에 12,208초). 하나씩 기다리면 210분이 호출 몇백 번에 끝난다. 스레드마다 세션(`dart._session`), 호출 수는 잠금으로 센다.
  너무 늘리면 DART가 IP를 막을 수 있으니 올릴 땐 조금씩.
- **DART 연결이 끊기면 쉬었다 이어 받는다(2026-12-22).** 03:34부터 1시간쯤 연결이 안 돼 2,400여 건이 버려졌는데 배치는 성공으로 끝났다(원인은 요청 몰림으로 짐작, 확인 못 함).
  `dart._get`이 1분 600회(`DART_PER_MIN`)로 속도를 묶고, 8건 연달아 실패하면 모두 5분씩 쉬었다 하던 요청부터 다시 보낸다. 합쳐 `DART_WAIT`(75분)까지, 그래도 안 되면
  `dart.Down`(RateLimited의 한 종류)으로 그 단계를 멈춘다. 쉰 시간은 biz·dart_fq의 시간 몫에서 뺀다(`dart_clock`). 배치 끝의 `DART: 호출 …` 줄을 `check_night.py`가 읽는다.
  requests 예외 글에는 키가 든 주소가 있으니 그대로 찍지 말고 종류만 남길 것(로그가 공개다).
- **meta 값은 셀 한도(5만 자)를 넘으면 `key#1`, `key#2` … 여러 줄로 나눠 저장한다(`Meta.PART`).** 2026-12-12 `dart_full_empty`가
  5만 자를 넘어 meta 저장이 터졌고, 그 예외가 main 밖으로 나가 dart_emp~build가 모두 건너뛰어졌다(등락 0%·옛 시세가 남음).
  main의 저장은 `save_meta()`로 감싸 실패해도 다음 단계가 돈다.
- **fv=3(2026-12-14):** 지분법손익·기타수익/비용·투자부동산·관계기업투자·영업권·매입채무를 더했다. 다시 받을 연도가 많아 **밤마다 종목당 기준 연도 하나만** 올린다(`step_dart_full`의 `upgraded`) — 최근 연도부터 며칠에 걸쳐 채워진다.
- **전체 재무제표 계정 ID(`dart.FULL_IDS`)는 실측으로 맞췄다(2026-12-12, probe.yml의 `dump` 입력으로 계정 ID를 찍어 볼 수 있다).** 설비투자는 `…PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities`(전엔 틀린 ID라 FCF가 늘 비었다), 자사주는 `dart_AcquisitionOfTreasuryShares`. 표준코드가 없는 재무상태표 줄은 이름으로(`FULL_NAMES`). 감가상각비는 대부분 주석에만 있어 EBITDA는 일부 회사만. 항목을 늘리면 `FULL_VER`을 올린다 — dart_y의 fv가 낮은 줄은 다시 받고 (종목, 연도)마다 마지막 줄만 남긴다.
- **DART 주요계정 이름은 보고서마다 다르다:** 사업보고서 '당기순이익(손실)', 분기·반기는 '분기순이익(손실)'·'반기순이익(손실)'.
  `dart._acct`가 공백·'(손실)'을 지우고 분기/반기를 당기로 맞춘다. 이걸 못 읽어 분기 np가 통째로 비었었다(PER·ROE·순이익률 공백).
  고친 뒤 첫 실행에 `meta.dart_q_np_fix`로 끝난 분기 표시를 지우고 np가 빈 줄만 다시 받는다(다시 받으면 마지막 줄만 남기게 정리).
- **dart_q는 최신 분기부터, `DART_Q_MINUTES`(기본 60분)까지만.** 첫 백필 때 dart_q(47개 분기 × 100사 묶음)만 2시간 넘게 걸려
  DART 시간 상한(210분) 안에 dart_full이 거의 못 돌았다(2026-12-11). 남은 오래된 분기는 다음 날 이어 받는다.
- **진행 로그:** DART 단계는 `log()`로 `[경과 h:mm · DART 누적 호출]`을 붙여 분기마다·500회 저장마다 찍는다
  (Actions 로그에서 어디까지 왔는지 보인다).
- **중간 반영:** dart_full 도중 `BUILD_MINUTES`(기본 20분)마다, 그사이 DART 연간 재무를 받은 종목만 build해
  company·screen의 그 줄만 바꾼다(`SheetStore.upsert`) — 백필 중에도 받은 종목부터 앱에 뜬다. 바뀌지 않는 탭(price_m 등)은
  `_BUILD_CACHE`에 한 번만 읽는다. 투자신호(signal)는 마지막 전체 build에서만 만든다.
- **탭 전체 교체(`replace`)는 지우지 않고 덮어쓴 뒤 남는 아래 줄만 지운다** — 먼저 지우면 그 사이 앱이 빈 탭을 읽는다.

### ⚠️ 시각은 cron-job.org가 정한다 (`scheduler.yml`, 2026-12-11)
GitHub 자체 `schedule`은 믿을 수 없다 — 2026-12-10 18:00 UTC(03:00 KST) 새벽 배치가 **아예 발화하지 않았다**
(자매 프로젝트 Stkapp에서도 7~10시간 지연을 실측). 그래서:
- cron-job.org 잡 **`stkler_tick`** 하나가 매일 KST 시 {1, 3, 8, 12, 16, 19} × 분 {0, 30}에
  `POST https://api.github.com/repos/shinkiyeol9814-droid/stkler/dispatches` 본문 `{"event_type": "tick"}`을 보낸다.
  (Stkapp에서 안 쓰게 된 `run_surge_batch` 잡을 이름·주소를 바꿔 재활용.) 토큰은 fine-grained, Contents: Read and write,
  **cron-job.org에만** 있다 — 리포·시크릿에 넣지 말 것.
- `scheduler.yml`이 KST 시각을 보고 ±15분 안의 칸만 실행: 매일 01:30 → nightly(2026-12-22 03:00에서 옮김), 03:00 → nightly 예비(`backup=true` — 도는 중이거나 오늘 돌았으면 건너뜀), 평일 08:30·12:30·16:30·19:30 → insight.
  평일 09:00~16:10의 나머지 tick은 price.yml(2026-12-23) — 더 자주 돌리려면 cron-job.org의 시각만 늘리면 된다. 그 밖의 tick은 아무것도 안 한다. 시험은 수동 실행 입력 `at`(예: `4 08:30` = 목요일 08:30).
- 각 워크플로의 `schedule`은 tick이 끊겼을 때를 위한 **예비**로 남겼다. nightly 예비는 그날(KST) 이미 돌았으면
  (`docs/status.json`의 `last_full.end`) 건너뛴다. insight는 두 번 돌아도 합치기만 하므로 막지 않는다.

---

## 데이터 규칙

- 금액 단위: 시트 원본은 DART=원, 네이버 요약재무=억원. 화면용(`company` JSON, `screen`)은 모두 **억원**.
  예외: 주가·주당 값은 원, 평균급여는 만원.
- 분기 손익은 보고서 값 그대로(1~3분기 = 3개월). **4분기 = 연간 − 3분기 누적**(`build.quarters`, 누적값 `*_cum` 우선).
- 분기 전체 재무제표(fin_q)는 **화면이 합친다**(app.js `withFq`): 이번 누적 − 앞 분기 누적, 4분기 = 연간 − 3분기 누적. build·screen은 쓰지 않는다.
  손익계산서는 `thstrm_add_amount`가 누적(`thstrm_amount`는 3개월), 현금흐름표는 `thstrm_amount`가 누적이다(6종목 54개 보고서에서 주요계정 누적과 대조).
  재무 카드는 `fin(co, 항목들)`로 고른 단위의 값을 받는다 — 분기 값이 없으면 연간으로 대신하고 `.u`에 적힌다. 1년 치로 재는 지표(회전율·ROE)는 `finT`.
  밸류에이션 밴드는 예전 분기 값(`co.Q0`)으로 계산한다.
- 연간은 전체 재무제표(dart_y)가 주요계정(dart_q 4분기)보다 우선. 연결(CFS) 우선, 없으면 별도(OFS).
- 12월 결산이 아닌 회사는 분기 라벨이 실제 회계 분기와 어긋난다(알려진 한계).
- `company` 탭: 종목당 한 행 `(code, updated, json)`. 표는 `{k:[열...], d:[[...]]}` 꼴. **셀 한도 50,000자** —
  넘치면 사업 설명과 컨센서스 이력부터 줄인다(`MAX_CELL`).
- **⚠️ 글자 수 한도:** 칸 수와 별개로 시트 내용이 약 2억 자를 넘으면 구글이 **모든 저장을 거부한다**("This document is too large to continue editing").
  2026-12-26 새벽 원문(`biz_doc` 6,300만 자)을 본 시트에 쌓다가 dart_own 뒤 모든 단계가 실패했다 → `biz_doc`를 Stkler_DOC로 옮겼다.
  옮긴 뒤 본 시트 약 1.4억 자. 큰 글을 담는 탭을 더하기 전에 `sheet.yml` mode=size로 잴 것.
  2026-12-28부터 새벽 배치가 끝에 시트마다 글자 수를 재서 `docs/status.json`의 `last_full.chars`에 남긴다. 아침 점검이 1.7억 자를 넘으면 알린다(아래 '확인할 곳').
- **시트 나누기(2026-12-28):** 탭 → 파일은 `store.AWAY`(배치)와 app.js `AWAY`(화면) 두 곳에 적고 **둘이 같아야 한다**. ID는 `docs/config.js` 한 곳. 코드는 예전처럼 탭 이름만 쓰면 된다(`st.read`, `sheets()`가 알아서 가른다).
  나눈 까닭은 용량과 속도다. 7분 쉰 뒤 첫 읽기: 나누기 전 Stkler_DB(1.45억 자) 5.3초 → 나눈 뒤 Stkler_STOCK(1.0억 자, 7.7만 칸) 2.2~2.5초, Stkler_DB(0.45억 자, 129만 칸) 3.4~5.1초, Stkler_DOC 1.1~1.4초.
  글자가 가장 적은 Stkler_DB가 가장 느리다 — 글자 수만으로는 설명되지 않는다(칸 수나 탭 수로 짐작, 확인 못 함). 잴 땐 `sheet.yml` mode=probe.
  잠드는 것은 파일마다 따로라 화면이 `warm`·`warm:STOCK`·`warm:DOC`로 따로 적고, 앱을 열 때와 1분마다 `wakeStock()`이 Stkler_STOCK도 깨워 둔다.
  시트를 못 열면 배치는 그 탭을 쓰는 단계만 실패한다. **본 시트에 같은 이름의 탭을 새로 만들지 않는다.** 탭을 더 옮길 땐 `sheet.yml` mode=move(복사·대조) → 화면·배치 배포 → mode=dropold(새 탭이 온전할 때만 옛 탭 삭제).
- 시트 전체 한도 1,000만 셀이지만 **칸 수가 많으면 구글이 파일을 여는 데 오래 걸린다** — 620만 칸일 때 몇 분 쉰 뒤 첫 읽기 11~14초.
  그래서 2026-12-15에 `price_m`·`dart_q`·`dart_y`(여기까지 132만 칸)와 `naver_fin`을 종목당 한 줄로 묶어 84만 칸으로 줄였다 — 132만 칸일 때 40분·7분 쉰 뒤 첫 읽기 4.6초·3.7초, 84만 칸일 때 4.4초·4.5초로 같았다 — 칸을 더 줄여도 이득이 없다(누가 앱을 열어 두면 깨어 있어 0.5초로 나오니 잴 때 30분 넘게 쉴 것)(`store.PACKED`, 실제 탭 이름 `{탭}_c`,
  열 code·json). 코드는 예전처럼 `st.read("price_m")`로 dict 목록을 주고받는다. append는 줄을 덧붙이고, 12,000줄을 넘으면 다시 모은다.
  묶은 탭엔 upsert·read_cols·read_where를 못 쓴다. SCHEMA 열은 끝에만 더할 것(json이 순서로 저장된다). 줄이 많아질 새 탭은 PACKED에 넣을 것.
  도구: `sheet.yml`(수동) → `tools/pack_sheet.py` list(칸 수)·pack(대조 뒤 교체)·drop(빈 탭)·probe(응답 시간).
- 종목코드는 시트에서 숫자로 읽힐 수 있다 → 프런트는 `pad()`로 6자리를 맞춘다. 코드 열은 문자열로 다룰 것.

### 수출실적 (`export` 탭, 2026-12-12)
- 관세청 '품목별 수출입실적(GW)' `apis.data.go.kr/1220000/Itemtrade/getItemtradeList`. 키는 data.go.kr 계정 키(stockapp2와 같음).
  조회 기간 1년 이내만, 응답의 집계 행(hsCode "-", year "총계")은 버린다(안 버리면 2배), 초당 한도 → 429면 쉬었다 다시.
- **국가 전체 품목 통계다 — 회사 실적이 아니다.** 화면에도 그렇게 적는다. 품목 ↔ 종목은 `trade_items.py`의 '관련 종목' 이름이
  종목명과 정확히 같을 때만 붙는다. build가 company JSON의 `X`({m, fx, it:[[품목, 테마, 백만달러[], 톤[], [HS코드…]]]}, 최근 96개월·8품목)로 넣고,
  화면이 월평균 원/달러로 억원 환산·달력 분기/4분기 누적/연도로 묶는다. 단가 = 금액 ÷ 중량(달러/kg).

### 사업정보 (`biz` 탭, 2026-12-12)
- 원문 한 건이 DART에서 **30초 안팎**(압축 400KB, 펼치면 6~10MB) — 그래서 단계로 나눠 시총 큰 순으로 며칠에 걸쳐 채운다.
  원문은 저장하지 않고 뽑은 것만 종목당 한 줄 JSON(≤49,000자, 넘치면 원문 표부터 줄임). src 열에 읽은 접수번호 — 같은 원문은 다시 받지 않는다.
- 배치는 큰 json 열을 통째로 읽지 않는다: `read_cols("biz", 4)`로 앞 열만, 바꿀 종목만 `read_where`.
- 부문별 매출: 사업보고서 '매출 및 수주상황'(없으면 '주요 제품')에서 기간 열(제N기·연도·당기/전기)이 2개 이상인 첫 표.
  **이번 누적 열은 `_pick_cur`로 고른다** — 첫 열이 아니라 가장 나중 제N기·연도(로보티즈는 왼쪽이 옛 해), 그 안에서 누적 우선. '제 28(당) 기' 표기도 기간이다.
  묶음마다 합계 줄이 있으면 합계 줄만, 수출·내수로만 갈리면 품목까지 합친다. 한 보고서에 같은 이름이 두 번 나오면 안 된다(화면이 이름으로 묶는다).
  제N기는 보고서 연도부터 거꾸로 매긴다. 부문 간 내부거래 포함(회사가 그렇게 적는다). 영업이익은 이 장에 없어 아직 없다.
- **매출 표가 본문에 없을 때(v11, 2026-12-27):** 'XII. 상세표' 장의 '매출 및 수주상황'도 본다(`detail_sections` — 한국무브넥스는 본문에 '상세표-5 참조'만 있다).
  2019년 무렵까지의 보고서는 소절 제목이 없어 어느 표가 매출인지 모른다 → 장 전체에서 합계가 보고서 매출과 ±1%로 맞는 표만 쓴다(`_old_segments`).
  빈 종목은 `sheet.yml` mode=seg로 센다.
- 지역별 매출(`regions`, v7): 지역이 줄인 표(`_reg_rows`)와 열인 표(`_reg_cols`, 공시 서식) 둘 다. 매출·수익이 표에 적힌 것만(비유동자산 표를 읽은 적이 있다),
  이름은 국내·해외로 맞추고 '해외' = 상세 지역 합이면 해외를 뺀다. **검산: 지역 합 = 부문 표의 합계**(2026-12-19, 8종목에서 대조 — 현대차는 부문 표에 금융이 없어 다르다).
  해석을 고칠 땐 `probe.yml` `deep=1`로 원문을 받아 로컬에서 다시 읽어 볼 것.
- 직원 현황(`em`, v8): 정기보고서 '직원 등 현황' 표(`biz.staff`) — [수, 여성, 급여 총액 억, 1인 평균 만원], 급여는 그 해 누적. 1·3분기 보고서엔 안 싣는 회사가 많아(삼성전자·현대차) 화면이 반기 간격으로 바꾼다.
  연도 보기는 예전처럼 company `E`(empSttus API). API를 분기로 더 부르지 않으려고 이미 받는 원문에서 뽑는다.
- **소계 빼기(v9, 2026-12-19):** 한 묶음에만 소계가 있으면(RFHIC: 제품 › 품목들·소계) 소계를 버리고 품목을 남긴다. 그래도 부문 합이 합계보다 2% 넘게 크면
  `_drop_sums`가 앞뒤 줄의 합과 같은 줄을 소계로 보고 뺀다(대한전선). 품목이 하나뿐이면 한 줄이라도 쓴다(한미반도체).
  지역 합이 부문 합계와 ±30%를 넘게 다르면 3% 안으로 맞는 표를 다시 찾고, 0.5~1.6배 밖이면 버린다. 국내와 '기타'뿐이면 기타 = 해외.
- **매출로 검산(2026-12-23):** 부문·지역 표는 같은 보고서의 매출(`biz.revenue` — 요약재무정보, 비어 있으면 손익계산서의 누적 열)과 견준다. 부문 합이 20배 넘게 어긋날 때만
  손대고(`_sales_rows`), 1,000의 거듭제곱을 곱해 ±10%로 맞으면 회사가 단위를 잘못 적은 것으로 보고 고친다(대웅 2023.12, 올해 열만 원 단위인 043370). 합계 칸 오타(95,365 → 95.365)는 부문 합으로 바꾼다.
  둘 다 아니면 다음 표를 찾고, 없으면 비운다(자회사 하나의 표만 있는 세아홀딩스·아이티센글로벌). 가격변동 표(`_PRICE`)·영업이익뿐인 표·지분율 표는 매출로 읽지 않는다.
  지역 합은 매출이나 부문 합계의 0.7~1.35배여야 쓴다. 단위는 표 안의 '(단위: …)'가 앞글보다 먼저(`table_unit`). 한 칸에 내수·수출·계를 함께 적은 표(금강공업)는 `_unfold`가 나눈다.
  **요약재무정보 표에 단위가 없으면 앞 표의 단위를 잇는다**(2026-12-24, KCC — 원으로 보고 맞게 읽은 부문 매출을 1,000분의 1로 줄였다).
  단, 단위는 요약재무정보 장 안에서만 찾는다(2026-12-30, 우양피앤엘 — 앞 장 끝의 '천원'을 가져와 부문 매출이 1,000배가 됐다).
  회사가 단위를 잘못 적는 곳은 요약표(애니플러스 2024.09)일 때도 손익계산서(동신건설 2023.09, 2026-12-31)일 때도 있다. 둘이 1,000배·100만 배 다르면
  부문 표에 적힌 합계와 ±10%로 맞는 쪽을, 가릴 수 없으면 손익계산서를 믿는다.
  달러로만 적은 회사(두산밥캣)는 부문별 매출이 빈다. `biz.VER` 10으로 전 종목을 다시 읽는다(하룻밤 약 500사, 시총 큰 순 — 2026-12-24 새벽부터 엿새쯤).
- 부문별 영업이익도 부문 매출 합이 보고서 매출과 1,000의 거듭제곱만큼 다르면 단위를 고친다(`_fit_unit`, 2027-01-01 — 21종목. `biz.VER`은 올리지 않고 그 종목만 다시 읽었다).
- 화면의 4분기 누적: 최근이 5개 분기 넘게 이어지면 그 구간만 분기마다 그린다(`unitSeries`의 tail — 전엔 옛 해에 빈 분기가 있으면 결산월마다라 25.12 다음이 26.09였다). 부문 영업이익이 최신 보고서보다 1년 넘게 옛 값뿐이면 '연도'에서만 그린다.
- 얼마나 찼는지는 `sheet.yml` mode=audit(1분쯤)로 센다 — 항목마다 빈 종목 수와 코드.
- `one`: 보고부문이 단일부문이라고 적은 보고서 → 부문별 영업이익이 없는 이유를 화면에 적는다(로보티즈·GST·클래시스·레인보우로보틱스).
- `bl`·`ut`·`gq`·`em`은 13건을 넘어도 옛 사업보고서(3년 간격) 값을 남긴다(`_KEEP_ANNUAL`, 연도 보기용). 분기 추이를 그릴 땐 화면이 `recentRun`으로 뗀다.
- **v12(2027-01-01) — 지역 매출을 주석에서 못 찾으면 모든 표를 본다(`_regions_wide`):** 지역 합이 **보고서 매출**과 맞는(±3%, 안 되면 ±7%) 표만 쓴다. 매출실적 표의 내수·수출 줄도 더한다.
  부문 합계만 맞추면 자회사 표가 걸리고(동원산업), 공사별 매출을 더한 것이 우연히 맞기도 한다(POSCO홀딩스 → `_NOT_SALES`).
  매출실적 표에서 읽은 기간은 `gb`에 적는다 — 내수·수출 기준이라 주석(대개 법인 소재지 기준)과 국내 비중이 크게 다르다(삼성중공업 98% ↔ 8%). 화면은 둘을 섞지 않고, 뺀 보고서를 카드에 적는다.
- **빈 까닭(`why`, v12):** `{기간: {op, reg}}`. op `one` 단일부문 · `no` 부문 표에 영업이익이 없음 · `none` 영업부문 주석이 없음, reg `kr` 매출 대부분이 국내라고 적음 · `no` 나눈 표가 없음.
  표가 있어 보이는데 못 읽었으면 적지 않는다 — 화면이 '공시하지 않습니다'와 '아직 읽지 못했습니다'를 이것으로 가른다. 못 읽은 것을 공시 안 함으로 적지 않게 `why_no_op`·`why_no_region`은 조심스러운 쪽으로 둘 것.
  해석을 고치면 원문 표본(`probe.yml` mode=biz, `deep=1`/`2`)으로 **앞 판과 견줘** 잃은 값이 없는지 볼 것. 몇 종목이 어느 까닭인지는 `sheet.yml` mode=audit.
- 수주잔고 단위(2026-12-23): 고른 열의 머리(원화환산·(천원)) → 표 안 첫 줄의 '(단위: …)' → 표 앞 글 순서로 찾는다(`_backlog_unit`). 외화 열은 쓰지 않는다.
  합계 줄에서 수주총액 − 기납품액 = 잔고가 맞으면 품목 합과 달라도 합계를 믿는다. 의심 종목은 `sheet.yml` mode=bl로 세고, 고친 뒤 몇 종목만 다시 읽을 땐 `--steps biz --codes …`(이미 읽은 보고서도 다시 읽는다).
- 수주잔고: '기초' 열을 잡으면 추이가 일직선 → 기말 열. 합계 행 오타는 개별 합으로 대신(Stockapp에서 겪은 것들).
- 가동률: 머리에 '가동률'이 있는 표(삼성전자형)는 그 열을 읽는다. 머리에 없고 기간 열(제N기·연도)마다 %가 적힌 표(HS효성첨단소재형)는
  바로 앞 글에 '가동률'이 있거나 단위가 %이고 조금 앞 글에 '가동률'이 있을 때만, 이번 보고서 기간 열을 읽는다(`biz._util_by_period`, v5).
  시트에서 이 꼴로 빈 종목 수는 `sheet.yml` mode=util.
- 부문별 영업이익(`oq`, v3): '사업의 내용'에는 없어 **연결재무제표 주석의 영업부문 표**를 읽는다(`biz.seg_profit`). 꼴이 둘 —
  부문이 열(행에 매출·영업이익)이거나 부문이 행(열에 매출·영업이익). 당기·누적 열만, 합계·조정·내부 열은 버린다.
  부문 이름은 머리 칸에서 '부문'·'보고부문'·날짜를 뺀 첫 칸. 단일 부문 회사(예: SK하이닉스)는 표가 없다.
  **2023년 말부터의 XBRL 표**는 머리가 3~7줄이고 바깥 축 이름('기업 전체 총계'·'부문의 합계')이 겹겹이 붙는다 — `_AXIS`가 건너뛰고, 합계 열은 가장 안쪽 머리 칸으로 가린다.
  3개월/누적은 열(LG전자)이나 표(삼성전자 3분기)로 나뉜다 → 늘 누적. 매출은 총매출(부문 간 거래 포함) 우선 — 순매출은 일부 보고서에만 있어 섞으면 이익률이 틀어진다(현대차).
  이름이 바뀐 부문은 `_align`이 최신 이름으로 잇는다. 보고서는 13건을 보관해야(`merge(keep=13)`) 12개 분기가 나온다. 네이버처럼 부문 영업이익을 공시하지 않는 회사도 있다.
  **원문이 없는 보고서(2026-12-17):** `document.xml`이 상태 014를 주는 보고서가 있다 — [첨부정정]본(원래 보고서엔 있음)과 드물게 정정 없는 보고서(한화에어로 2026.03).
  `report_list`가 먼저 낸 접수번호를 `alt`에 두고 `parse_report`가 차례로 읽는다. 모두 없으면 `fnlttXbrl.xml`(공식 API)에서 부문 매출·영업이익만(`xbrl_segments`, 결과에 `part` — 먼저 둔 다른 값은 지우지 않는다).
  못 받은 것만 다시 찾게 하려면 `biz.FIX`를 올린다(읽은 보고서는 다시 안 받음). DART 홈페이지 뷰어(`dsaf001/main.do`·`report/viewer.do`)는 robots.txt가 막으니 쓰지 말 것.
  고칠 땐 probe.yml `deep=1`로 원문 13건을 아티팩트로 받아 로컬에서 `seg_profit`을 돌려 볼 것(DART는 한 건에 30초).
  probe.yml 입력 `seg=1`로 못 찾은 보고서의 표를 찍어 볼 수 있다.

### 업황 (`industry_idx` 탭, 2026-12-25)
- 줄 = 업종 × 지표: ind `K`+업종코드(KSIC 2~3자리, `KC` 제조업 전체 — 화면이 숫자 열을 6자리로 맞추므로 K를 붙인다), kind prod·ship·inv·util은 계절조정, 뒤에 0이 붙으면 원지수, cap은 원지수뿐.
  화면은 수준은 계절조정, 전년 같은 달 대비는 원지수로 낸다. 종목과는 기업개요 `induty_code` 앞 3자리 → 2자리로 잇는다. ECOS 표의 코드가 KSIC과 어긋나는 업종이 있어 `ecos.ksic`이 고친다.
- **국내 업종 전체의 통계다 — 회사 실적이 아니다.** 화면에도 그렇게 적는다. 제조업만 있다.
- ECOS에는 출하·생산·재고가 두 자리 업종까지만 있어(반도체·전자부품이 한 묶음) 세 자리(`K261`)는 `stkler/kosis.py`가 국가데이터처 KOSIS 표 DT_1F02001에서 받는다(키 `KOSIS_API_KEY`, 2026-12-26).
  두 표의 두 자리 값은 같다. KOSIS는 깃허브에서 연결이 가끔 안 된다 — 여러 번 다시 해 보고, 그래도 안 되면 시트에 있던 세 자리 값을 그대로 둔다.
  화면은 세 자리 값이 없는 지표(조선·의약품의 재고 등)만 두 자리 값을 '큰 업종'으로 보여 준다. 수집만 시험하려면 `probe.yml` mode=industry(시트에 안 씀).

### 사업의 내용 원문 (`biz_doc` 탭, 2026-12-25)
- `biz.full_text`가 원문의 'II. 사업의 내용'을 절마다 글과 표로 뽑는다(그림은 '(그림)'). 화면(app.js `docView`)이 `DecompressionStream`으로 풀어 그린다. 원문 글은 늘 `esc()`를 거칠 것.
- 문장이 붙어 있는 것('있습니다.지역별로는')은 DART 원문이 그렇다 — 화면에서 줄을 나눈다.

### 잠정실적 (`prelim` 탭, 2026-12-23)
- 회사가 거래소에 내는 '영업(잠정)실적(공정공시)'·'매출액 또는 손익구조 30% 이상 변경'이 DART에도 올라온다. 서식은 코스피·코스닥이 조금 다르다(단위가 코스닥은 머리 칸에).
  자회사 실적을 대신 낸 공시, 월별 실적(기간 1개월), 12월 결산이 아닌 손익구조 공시는 버린다. 손익구조 공시는 연간 값만 있어 3분기 누적을 빼 4분기를 낸다.
- **`use`='Y'인 줄만 재무 추이에 이어 붙인다:** 연결·별도가 dart_q와 같고, 공시에 적힌 지난해(없으면 직전 분기) 값이 우리 값과 맞을 때만(`prelim.settle`). 별도로만 내는 회사(콜마홀딩스)를 섞으면 실적이 급감한 것처럼 보인다.
- **시트의 분기 재무(dart_q)에는 넣지 않는다.** 화면(app.js `withPrelim`)이 마지막 확정 분기의 바로 다음 분기일 때만 붙이고 `pv`로 표시한다((잠정) 글자·옅은 점선 막대).
  보고서가 dart_q에 들어오면 조건이 안 맞아 저절로 확정 값만 남는다. 스크리너·기업비교·이상값 점검은 확정 값만 쓴다. 투자신호는 잠정도 쓰고 '(잠정)'을 적는다.
- `e_*`는 공시를 읽은 때의 분기 컨센서스 — 실적이 나오면 네이버에서 사라지므로 그때 적어 둔다(소급 불가). CH(컨센서스 이력)는 **연간** 추정이라 분기 실적과 견주면 안 된다(서프라이즈 신호가 그렇게 틀려 있었다).
- 정정 보고서: 한 번 받은 분기는 다시 안 묻는데, 최근 3일 안에 [기재정정] 분기·반기·사업보고서가 뜬 종목은 dart_q·dart_fq·dart_full이 다시 받는다(`batch.corrected`).
- 해석을 고칠 땐 `probe.yml` mode=prov(codes 칸에 `20261020,20261118,45`)로 원문 표본을 받아 로컬에서 `prelim.parse`를 돌려 볼 것.

### 스크리너 (`screen` 탭)
- **키 이름은 세 곳이 같아야 한다:** `stkler/screen.py`의 `COLS`·`row()`, `docs/screener.js`의 `M`. 하나만 바꾸면 필터가 조용히 빈다.
- 새 열은 `COLS` **끝에만** 더한다(머리 줄을 이어 늘린다). 앱은 `screen!A:EZ`까지 읽는다. 채워진 수·값 분포는 `sheet.yml` mode=screen(집계만)으로 본다.
- 2026-12-23에 34개 추가(`screen._more`). 수주잔고(biz `bl`)와 투자자별 순매수(flow_s)는 company JSON에 없어 build가 두 탭을 따로 읽는다(`build.side_data` — 전체면 `scan`으로
  200줄씩, 일부 종목이면 `read_where`). 수주잔고는 400일 넘게 묵었으면 비우고, 1년 새 20배 넘게 달라지면 단위 오독으로 보고 증가율만, 매출의 300배를 넘으면 잔고도 비운다.
  연속 순매수 일수는 flow 단계가 **주식 수로** 세어 `s`에 넣는다(억원으로 반올림한 `d`로 세면 작은 종목이 끊긴다). 서프라이즈는 컨센서스 기록이 쌓이면, 내부자 장내매수는 API에 구분이 없어 뺐다.
- TTM = 최근 4개 분기 합(DART). DART가 없으면 네이버 분기 4개, 그것도 없으면 네이버 최근 연간. 성장률은 1년 전 TTM과 비교.
- 기간 수익률은 **월말 종가** 대비 현재가(일봉을 저장하지 않는다). 1주 수익률이 없는 이유.
- 값이 없는 종목은 그 필터에서 빠진다(화면에 안내 문구).
- 필터 상태는 localStorage(`scr:*`). 내 필터(`scr:saved`)만 계정별로 저장한다(아래 '계정별 저장').

### 이상값 점검 (`stkler/outlier.py`, 2026-12-23)
- build 뒤에 company·biz 탭을 읽어 혼자 튀는 값을 `outlier` 탭(code, name, item, period, value, near, ratio, kind, first)에 적는다. **값은 고치지 않는다.**
  `first`는 처음 찾은 날 — 로그에는 새로 나온 것만 `새 이상값:` 줄로 찍고(보기 15개), `check_night.py`가 이것을 판정에 넣는다. 이 줄 꼴을 바꾸면 둘 다 고칠 것.
- 규칙은 앞뒤끼리는 비슷한데(5배 안) 그 값만 크게 다른 것 + 부문·지역 매출 합이 재무제표 매출과 단위만큼 다른 것. 값이 옮겨 간 뒤 머무는 진짜 변화는 걸리지 않는다.
  기술료·감자·액면분할처럼 실제로 튀는 항목(`UNIT_ONLY`)은 1,000배·100만 배 근처만. 규칙을 고치면 `sheet.yml` mode=outlier로 먼저 세어 볼 것(시트에 안 씀).
- 화면은 app.js `ODD_CARD`가 항목 → 카드 제목으로 잇는다. **카드 제목이나 항목 이름을 바꾸면 이 표도 고칠 것.**

### 투자신호 (`stkler/signals.py`)
- **숫자로 확인되는 사실만.** "~할 수 있는가?" 같은 전망·해석·매수 권유 문구를 넣지 말 것(화면에도 '권유 아님' 안내).
- company JSON `CH`(컨센서스 이력)는 `[날짜, 기간, 영업이익, EPS, 목표가, 매출]` — 매출은 2026-12-14 끝에 붙였다. 앞 열 순서를 바꾸면 signals.py·화면이 깨진다.
  `SH`는 `[연도, 발행, 자기, 유통, 최대주주 지분율%]`, `HD`는 `{y, d:[[이름, 관계, 주식수, 지분율%]]}`.
  `P`는 `[월, 종가, 외국인 지분율, 거래량]`(거래량은 2026-12-14 끝에 붙임), `OY`는 own_y 표(임원 보수 원·자기주식 주·소액주주),
  `TG`는 `[[날짜, 증권사, 의견, 목표가, 작성일 주가]]`(최근 80건). naver_fin Q의 추정 행은 WiseReport 분기 컨센서스(frq=1, 추정 3분기).
- **own 탭 JSON**(화면이 종목 하나씩 읽는다, app.js `codeJson`): `mj [[YYYYMMDD, 보고자, 주식수, 지분율%, 증감%p, 사유]]`,
  `el [[YYYYMMDD, 보고자, 직위, 증감 주수, 보유 주수, 비율%]]`(최근 200건 — 거래 단가는 API에 없어 화면은 월말 종가로 금액을 어림),
  `td [[YYYYMMDD, 취득|처분|신탁계약, 주식수, 금액원, 시작, 종료, 목적, 접수번호]]`, `ct [[YYYYMMDD, 접수번호, 계약명, 상대, 억원, 매출액 대비%, 시작, 종료, 정정]]`.
  공급계약은 `biz.contract`가 공시 원문 표에서 읽는다(계약금액·매출액대비·계약상대·시작일·종료일).
- 서프라이즈는 잠정실적 공시 때의 분기 컨센서스(prelim `e_op`)와 영업이익의 차이 ±10% 이상(2026-12-23 — 전엔 연간 추정인 consensus_hist와 견줘 틀렸다).

### 시장심리 지수 (`insight.fear_greed`)
- 독자 지표(외부 지수를 베끼지 않는다). 구성 7개를 각각 최근 252거래일 백분위로 바꿔 평균, 3개 이상 있을 때만 값.
  모멘텀(코스피÷125일 평균), 가격 강도(52주 범위 내 위치), 변동성(20일, 역), 원/달러 20일 변화(역),
  상승 종목 비율(10일 평균), 52주 고가 근처 − 저가 근처 종목 비율, 외국인 10일 순매수.
- 시장 폭·신고가·외국인은 그날 스냅샷으로만 만들 수 있어 **운영 시작일부터 쌓인다**(과거 백필 불가).

### 공시 분류 (`insight.CATS`)
- 보고서명 키워드로 분류, **위에서부터 먼저 맞는 것**(투자위험 → IR → 실적 → 주주가치 → 자본구조 → 계약·투자 → 지분·이슈 → 기타).
  순서를 바꾸면 결과가 바뀐다. 예: '기한의이익상실'은 투자위험이 먼저 잡아야 한다.

---

## 외부 API에서 알아낸 것 (바꾸기 전에 읽을 것)

**네이버** (키 없음, 미국 러너에서도 동작)
- 시총순 목록 `m.stock.naver.com/api/stocks/marketValue/{KOSPI|KOSDAQ}?page&pageSize=100` — pageSize 100이 상한.
  받는 사이 순위가 바뀌어 경계 종목이 빠지므로 **두 번 받아 합친다**. `stockEndType == "stock"`만.
- 종목 요약 `/api/stock/{code}/integration` — totalInfos(PER·EPS·추정PER·PBR·배당·외국인·52주), consensusInfo(목표가·의견 1~5).
- 요약재무 `/api/stock/{code}/finance/{annual|quarter}` — 행 제목으로 찾는다(`FIN_ROWS`). 금액은 억원.
- 월봉 `api.stock.naver.com/chart/domestic/item/{code}/month?startDateTime&endDateTime`.
- 지수 일봉 `api.stock.naver.com/chart/domestic/index/{KOSPI|KOSDAQ}/day` — 2015년부터 한 번에 온다.
- 원/달러 `api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices?page&pageSize=60` (페이지당 60일).
- 경제지표 묶음 `m.stock.naver.com/front-api/marketIndex/majors` (환율·국채·국내금리·기준금리·에너지·금속·해운).
- 업종 `m.stock.naver.com/api/stocks/industry` (79개) / `.../industry/{no}` (소속 종목).
- 리포트 `m.stock.naver.com/api/research/{company|industry}?page&pageSize=50`, 링크 `m.stock.naver.com/research/{kind}/{id}`.
- 뉴스 `m.stock.naver.com/front-api/news/category?category=mainnews&page&pageSize=20`
  (`/api/news/mainnews`는 HTML 오류 페이지를 준다). 링크 `n.news.naver.com/mnews/article/{officeId}/{articleId}`.
- 외국인 순매수(오늘만) `m.stock.naver.com/api/index/KOSPI/trend`.
- WiseReport(encparam) 스크래핑은 하지 않는다(자동화 정책상 막혔고, 10년 재무는 DART로 충분).
- **예외 — 컨센서스 3개년:** 네이버 모바일 API는 추정을 올해 한 해만 준다. 사용자의 Stockapp 가치평가가 쓰던
  `comp.wisereport.co.kr/company/ajax/c1050001_data.aspx?flag=2&cmp_cd={코드}&finGubun=MAIN&frq=0&sDT={YYYYMMDD}`
  (Referer `…/c1050001.aspx?cmp_cd=`, encparam 불필요)가 실적 4년 + 추정 3년을 억원으로 준다(`naver.consensus`).
  snapshot에서 목표주가가 있는 종목만 부르고, 연간 추정 행(naver_fin est)을 이것으로 바꾼다. NP는 지배순이익.
  consensus_hist에는 올해·내년 추정만 넣는다(셀 한도).

**DART** (`opendart.fss.or.kr`, 키 `DART_API_KEY`)
- status `000` 정상, `013` 데이터 없음(→ 빈 목록), `020` 한도 초과(→ `RateLimited`).
- `fnlttMultiAcnt`는 100개사를 한 번에 — 전 종목·분기 1개에 약 28회.
- `fnlttSinglAcntAll`(사업보고서)은 당기·전기·전전기 3개년을 준다 → 앵커 연도만 부른다.
- `list.json`은 corp_code 없이 부르면 **검색 기간 3개월 한도**. page_count 최대 100.
- `empSttus`(직원), `exctvSttus`(임원)는 사업보고서(11011) 기준. 최근 네 해(2026-12-12 두 해에서 늘림).

---

## 화면 (`docs/`)

- 라우팅은 해시: `#/` 홈, `#/watch`, `#/{코드}/{탭}/{하위}`(탭: summary·stock·business·finance·fundamental·valuation·return·consensus, 하위 탭은 app.js `SUBS` — 가치평가는 `valuation/sim`, 주주현황은 `return/holder`, 옛 `#/{코드}/sim`도 받는다), `#/screener`, `#/insight/{feed|earnings|disclosure|research|news|signal|sector|market}`,
  `#/surge` `#/flow` `#/inst`(수급·급증). 사이드바 `data-nav`와 `route()`의 `navKey`가 맞아야 현재 메뉴가 강조된다.
- 새 화면은 별도 파일에서 `window.STK_PAGES.이름 = async (ctx) => {}`로 등록하고 `index.html`에 스크립트를 넣는다.
  `ctx = {view, api, fmt, esc, LS, sub, css, echarts, charts, onAuth}`. 차트는 `ctx.charts`에 넣어야 화면 전환 때 정리된다.
- **로딩(v1.25):** 시트(당시 620만 칸)는 읽지 않으면 잠든다 — 2026-12-15 실측: 깨어 있으면 첫 바이트 0.2~0.4초, 4분 쉰 뒤엔 11~14초(1분은 괜찮음).
  범위 크기·동시 요청 수·batchGet은 차이가 없었다. 그래서 `copyFirst()`가 IndexedDB `stkler`(7일, 로그아웃·권한 없음이면 지움)의 사본을 먼저 그리고
  뒤에서 조용히(`quiet`, 진행률에 안 올림) 받아 달라졌으면 `redraw()`한다. 보는 동안은 `keepWarm()`이 1분마다 한 칸을 읽는다(마지막 조작 뒤 30분까지).
  사본이 없는 첫 읽기는 시트 칸 수를 줄여 4~5초가 됐다(아래 '데이터 규칙'). company 등 JSON 꼴을 바꿀 땐 옛 사본이 잠깐 그려질 수 있음을 생각할 것.
- **그래프에 추정치 잇기(v1.42.1):** `withEst(co, series(co), 단위)`가 실적 뒤에 증권사 추정(`N`의 est 줄)을 `est: 1`·'(E)'로 붙인다 — 실적 바로 다음 기간부터 끊기지 않는 만큼만,
  실적에 없는 항목(은행 매출)은 안 붙인다. 순이익 추정은 지배기업 몫. 월별 배수·밴드는 `estMonths`(내년 12월까지, 추정치를 달마다 곧게 잇고 시가총액은 지금 값).
  `card()`가 막대는 빗금, 선은 점선으로 그린다(선은 같은 이름의 `sub` 계열 둘로 나눠 긋고 본래 계열은 점·말풍선만). '추정 포함/실적만'은 `stk:est`.
  과거 배수 통계(밴드의 하위 10%·중앙·상위 10%)는 실적 구간으로만 낸다. 추정이 끼면 안 되는 표·비교·계산에는 `series()`를 그대로 쓸 것.
- **차트는 `EC.init`으로 만든다**(app.js, 별도 화면은 `ctx.echarts`가 이것): `legend.top: 0`이면 범례를 차트 밖 HTML(`.lgd`)로 그려 겹치지 않게 하고,
  ResizeObserver로 폭 변화에 맞춘다. 좁은 화면 규칙은 style.css 맨 끝 블록(860px) — 새 격자는 `minmax(min(Npx, 100%), 1fr)`로.
  가로축에 적을 기간은 `EC`의 `axisStep`이 고른다(v1.35): 최신 기간(추정 (E)이 있으면 마지막 실적)부터 거꾸로, 분기는 한 분기 걸러 — 차트마다 `interval`·`hideOverlap`을 따로 적지 말 것.
- **구글 읽기 한도(2027-01-01):** Sheets API는 **계정마다 1분에 읽기 60번**(프로젝트 전체 300번)이고 넘으면 429다. 데이터 점검이 열 때마다 26번씩 읽어 새로고침 두세 번에 걸렸고, 그때 로그인 화면으로 내보내 다시 새로고침하게 만들었다.
  이제 `fetchSheet()`가 429·5xx면 모든 읽기를 함께 쉬었다 다시 보내고(`slowTill`), 잠깐의 오류로는 로그인 화면에 보내지 않는다(권한·만료 `AuthError`만). 여러 범위를 한 화면에서 읽을 땐 `sheetsAll()`(batchGet — 파일마다 요청 하나)을 쓸 것. 새 시트 읽기는 `sheets()`·`sheetsAll()`만 거친다.
  얼마나 썼는지는 GCP 콘솔 → Google Sheets API → 측정항목(1시간, Credentials로 거르기)에서 본다.
- **진행률·행 지도(v1.21):** `sheets()`는 본문을 조각마다 세며 읽어(`readCounted`) 위쪽 `#netbar`와 화면의 모든 `.loading`에 막대·%를 붙인다.
  분모는 지난번 크기(localStorage `stk:sz`, 키 = 탭!열 꼴), 처음엔 `NET_GUESS`. 종목별 탭(company·own·flow_s·biz)의 코드→행 지도는
  localStorage `stk:rows:{탭}`(3일)에 두고 `A{행}:{열}{행}`을 읽어 A열이 그 종목인지 확인한다 — 다르면 지도를 새로 받는다(`rowCell`).
  콘솔에서 `STK_DEBUG = true`면 읽기마다 걸린 ms·KB를 찍는다.
- **시세(v1.40):** 현재가·등락·시가총액은 universe 탭이 기준이다. `api("screen")`은 `withPrice()`가 universe 값으로 덮어 돌려준다(PER 등은 새벽 값).
  `watchPrice()`가 1분마다 `universe!I2`(갱신 시각) 한 칸을 읽어 달라졌을 때만 목록을 다시 받고, 스크리너는 `stk:price` 이벤트로 표만 다시 그린다.
  장 시작 전 네이버는 전 종목 등락을 0으로 준다 → `batch._keep_before_open`이 앞 값을 둔다. 네이버 API는 다른 사이트의 브라우저 요청을 403으로 막아 화면에서 직접 못 부른다.
- **머리글 주식수(2026-12-27):** 상장주식수 = universe의 시가총액 ÷ 주가(app.js `listed`). DART 발행주식수(`shares`·`SH`)는 연 1회라 증자·분할 뒤 어긋날 수 있어 쓰지 않는다. 우선주는 우선주 수가 나온다.
- **실시간 시세(v1.42):** `pollLive()`가 평일 09:00~15:40에 5초마다 `CFG.PRICE_URL`(worker/price.js)을 불러 `live`에 두고 `applyLive()`가 universe에 덮는다(1분 지난 값은 안 쓴다).
  대상은 보고 있는 종목·관심기업·상단 칩(최대 90종목)뿐 — 스크리너는 장중 배치 값. 화면은 `stk:live` 이벤트로 **숫자만** 바꾼다(차트·입력 중인 칸은 그대로).
  401·403이면 이번 로그인 동안 다시 묻지 않고, 그 밖의 실패는 30초~5분 쉰다. 로컬 미리보기는 `docs/local/quote.json`(`{"q":{"005930":[가격, 등락]}}`)을 읽는다.
  시세를 볼 수 있는 계정은 Cloudflare의 `ALLOW_EMAIL`(시트 공유와 별개). 증권사 약관상 다른 사람에게 보여도 되는지 확인하지 못했으니 본인 계정만 둘 것.
- **일봉(2026-12-24):** 주식정보의 '주가 차트'(app.js `candleCard`)가 worker `/daily?code&to&n`을 불러 그린다 — 시트에 저장하지 않고 보는 종목만, 브라우저 메모리에 10분.
  증권사(`inquire-daily-itemchartprice`, 수정주가)가 한 번에 100거래일까지만 줘서 worker가 135일씩 나눠 부른다(요청 하나에 최대 6번 = 810일). 앱은 필요한 만큼 거꾸로 이어 받는다.
  주봉·월봉은 화면에서 일봉을 묶어 만든다(`barsOf`). 장중엔 오늘 봉이 있을 때만 실시간 가격으로 마지막 봉을 고친다. 시세가 허용된 계정(`ALLOW_EMAIL`)만 보이고 나머지는 안내 문구.
  로컬 미리보기는 `docs/local/daily_{코드}.json`(`{"step":810,"d":[[날짜,시,고,저,종,거래량]]}`). worker가 새 판인지는 주소 `/`의 `v`(3)와 `/health`의 `daily`로 본다.
- **관심기업 새 소식(2026-12-24):** app.js `watchNews()`가 disclosure·prelim·research·target 탭을 관심기업으로 걸러 최근 30일을 한 줄로 세우고(`newsCard`), 메뉴의 관심기업 옆에 안 읽은 개수를 단다(`newsBadge`, 10분마다).
  잠정실적은 연결 우선이고 같은 접수번호의 공시는 뺀다. 목표주가는 **같은 증권사의 바로 앞 값**과 견준다. 희망가 도달은 소식이 아니라 지금 상태라 가격이 벗어나면 사라지고, 다시 닿으면 새 소식이 된다.
  읽음은 `stk:wn:read`({코드: {_: 이 날보다 앞은 읽은 것, id: 소식 날짜}})로 계정별로 저장한다(2026-12-28). 덜 받은 기기가 다른 기기의 표시를 지우지 않게 목록이 아니라 **날짜로** 정리한다(35일). 처음 보는 종목은 최근 3일 것만 새 소식. '주요 공시만'(`stk:wn:all`)은 개수에도 적용된다.
- **계정별 저장(2026-12-23):** 관심기업(`watch`)·희망가(`wish`)·내 필터(`scr:saved`)·새 소식 읽음(`wn:read`)을 Cloudflare KV `pref:{구글 sub 해시}`에 둔다. 데이터 시트를 읽을 수 있는 계정이면 된다(시세용 `ALLOW_EMAIL`과 별개).
  화면은 늘 localStorage를 쓰고 `syncPrefs()`가 뒤에서 맞춘다 — 로그인 직후, `LS.set` 뒤 1.5초, 화면으로 돌아왔을 때(1분 지났으면). 저장할 키를 늘리려면 app.js `SYNC`와 worker `prefs()`의 검사 둘 다 고칠 것.
  `stk:sync`의 base(마지막으로 맞춘 값)와 견줘 **여기서 더한 것·지운 것만** 서버 값에 얹는다. KV는 늦게 퍼져 옛 값을 줄 수 있어 `t`가 뒤로 가면 base를 쓴다. 다른 계정으로 로그인하면 섞지 않고 바꾼다.
  읽음은 종목 안의 id마다 합치고(`mergeRead`), worker가 `v` 3 이상으로 답할 때만 맞춘다(옛 worker면 이 브라우저에만).
  이 값들은 `LS.set`으로만 고칠 것(직접 localStorage에 쓰면 서버로 안 간다). KV 무료 한도는 하루 쓰기 1,000번이라 자주 바뀌는 값은 넣지 말 것.
- 데이터 읽기는 `api(action)` 한 곳으로: `universe`, `company`, `screen`(세션 1회), `insight`(탭별 10분 캐시).
- 로컬 미리보기: `?local`이면 로그인 없이 `docs/local/*.json`을 읽는다(인사이트는 `insight_{탭}.json`).
- **수급·급증:** kosdaq-surge 페이지를 iframe으로 띄운다 — `…/kosdaq-surge/?embed=1&theme=dark|light#{flow|inst}`.
  kosdaq-surge 쪽이 `embed`면 머리글·화면 탭을 숨기고 `theme`로 테마를 맞춘다. 데이터는 그 리포 JSON 그대로 두고
  시트로 옮기지 않는다(공개 시세 데이터이고 하루 4번 갱신이라 시트보다 낫다). 같은 github.io 출처라 CORS 문제 없음.
- 종목 메모 기능은 사용자 요청으로 뺐다(2026-12-10). 다시 넣지 말 것. 기능맵의 메모(2026-12-15 사용자 요청)는 별개다 — 구현 요청을 적는 곳.
- **막대/꺾은선 전환:** 사업부문·지역·수출의 쌓은 막대는 `shaped(ser)`를 거친다(`stk:shape`). 임직원 화면은 사용자 요청으로 네 카드만 남겼다(2026-12-25) — 늘리지 말 것.
- 늦게 오는 데이터(own·flow_s)를 쓰는 카드는 `later(g, promise, draw)`로 자리를 먼저 만든다(격자 순서 유지). 별도 화면 ctx에는 `card·pieCard·section·yearly·monthlyValuation·universe()`도 들어 있다.
- **홈·관심기업·종목 소식(v1.17)** 은 새 데이터 없이 인사이트 탭(market·sector·disclosure·research·signal)과 screen을 다시 쓴다.
  관심기업 매수/매도 희망가는 localStorage `stk:wish`. 카드의 '복사' 단추는 `el._tsv()`(차트 카드) 또는 카드 안 표를 탭 구분 텍스트로 복사한다 —
  새 카드 함수를 만들면 `addCopy(el)`를 부를 것. 밴드는 `bandCard()` 하나로 그린다(PDR·POCFR·PFCFR은 연간 값을 다음 해 4월부터 반영).
- **가치평가(밴드) 탭** (`valuation.js`, 2026-12-11): 사용자가 Stkapp에서 쓰던 '가치평가 시뮬레이터'를 옮겼다(그쪽 코드는 사용자 것이라 로직을 그대로 따른다).
  - 평가방식 PER(지배순이익)·POR(영업이익)·PBR(지배자본)·PEG(순이익 × 전년 대비 성장률%) × 목표배수 → 올해·+1·+2년 목표가.
  - 밴드 = 보이는 기간 월말 배수 중 5~95% 구간의 최소~최대 4단계, 평균, 현재. 연도 지표는 12/28에 찍고 직선으로 잇는다.
    지표가 처음 양수인 해 앞은 자른다(앞을 평평하게 복사하면 밴드가 거짓말을 한다). 주가 축은 주가·목표·평균·현재 선에 맞춘다.
  - 연도: DART 연간 우선, 없으면 네이버. 추정은 컨센서스 3개년(올해~+2년, 아래 WiseReport 컨센서스). 커버리지가 없는 종목만 빈 줄을 만들어 사용자가 채운다.
    고친 값은 localStorage `stk:val:est:{코드}`(서버 저장 없음). 평가방식·배수·기간도 localStorage `stk:val:*`.
  - 주가는 월봉(일봉을 저장하지 않는다) + 현재가. **EV/EBITDA는 뺐다** — 감가상각비·순차입금이 시트에 없다.

---

## 버전 이력 규칙

- 앱 사이드바 위의 `vX.Y` 단추가 `docs/changelog.json`을 연다. 새 버전이 나오면 단추에 빨간 점(localStorage `stk:ver-seen`).
- 팝업에는 최근 10건만 나온다(전체는 파일과 git에 남는다).
- **짧게 쓴다(사용자 요청, Stkapp과 같은 규칙, 2026-12-23):** 한 버전에 **음슴체 한 줄, 40자 안팎**. 예: "스크리너 필터 34개 추가함". 자세한 설명은 커밋 글과 이 파일에.
- **번호는 천천히 올린다:** `x.y.z`. 가운데(y)는 새 탭·새 화면·로그인 같은 **큰 기능만**, 카드·필터 추가·화면 개선·버그 수정은 끝자리(z). 맨 앞(x)은 전면 개편.
- **하루 한 건:** 같은 날 또 바꾸면 그날 항목의 글에 합치고 번호는 그대로 둔다(큰 기능이 더해질 때만 y를 올린다). 화면에서 달라진 게 없으면 넣지 않는다. 1.42 다음은 1.42.1.
- 꼴: `{ "v": "1.42.1", "d": "YYYY-MM-DD", "items": ["…함"] }`, 최신이 맨 위.

---

## 로컬 실행

```powershell
pip install -r requirements.txt
python batch.py --codes 005930,000660 --steps universe,snapshot,prices,build   # local_db/*.csv (STORE 기본 local)
python tools/export_local.py                                                   # docs/local/*.json
python -m http.server 8000 --directory docs                                    # http://localhost:8000/?local
```

- DART 키는 GitHub 시크릿에만 있다. 로컬에서 DART 단계를 돌리려면 `$env:DART_API_KEY`를 직접 넣는다.
  공시(disclosure) 같은 DART 단계는 Actions에서 확인한다(`gh workflow run insight.yml`).
- `local_db/`, `docs/local/`은 커밋하지 않는다(.gitignore).
- 파일은 LF로 쓴다(Python은 `newline="\n"`).
- 브라우저 캐시 때문에 고친 JS가 안 보이면 `?r=숫자`를 붙여 연다.
- **배포 자동 반영(app.js '새 배포 자동 반영'):** Pages는 모든 파일을 10분 캐시하고 배포마다 Last-Modified가 바뀐다.
  `HEAD index.html`(no-store)의 시각이 `document.lastModified`보다 새로우면 페이지가 쓰는 같은 출처 파일을
  `fetch(cache:"reload")`로 다시 받아 캐시를 갈아 끼우고 새로고침한다. 열 때·탭으로 돌아올 때는 자동, 보는 중엔 10분마다
  확인해 '지금 적용' 안내. 되풀이 방지 `sessionStorage stk:updated-to`. 새 JS/CSS 파일은 index.html의 태그로 넣어야 대상에 든다.

---

## 확인할 곳

- 실행 기록: https://github.com/shinkiyeol9814-droid/stkler/actions — 단계마다 "단계: 건수"와 걸린 초가 찍힌다.
  `!! 단계 실패:`가 있으면 그 단계만 실패한 것(다음 단계는 돌았다).
- `docs/status.json`: `last_run`·`summary`는 마지막 nightly 실행(일부만 돌린 수동 실행 포함), `last_full`은 전 단계·전 종목 배치의
  시작·끝·실행 번호·실패 단계. 새벽 배치가 돌았는지는 `last_full`로 본다(2026-12-16·23: 아침 수동 실행이 `last_run`을 덮어 '빠짐'으로 잘못 봤다).
  `last_full.chars`는 그 배치 끝에 잰 글자 수 `{"db": Stkler_DB, "stock": Stkler_STOCK, "doc": Stkler_DOC}`(정수, nightly의 'Sheet size' 단계 → `pack_sheet.py size`). 한도는 시트마다 따로라 합치지 말 것.
  `chars`가 null이면 그 배치에서 못 잰 것, `stock`·`doc`만 null이면 그 시트를 못 연 것 — 앞날 값을 이어 쓰지 않는다. 재기가 실패해도 배치는 실패로 치지 않는다.
- `python tools/check_night.py [--sheet] [--date YYYY-MM-DD]`: 새벽 배치 점검(읽기만, gh 로그인 필요). 단계 누락·실패·종목 수 부족·수출 호출 실패·낮 갱신·사이트를 보고 '판정'을 찍는다.
  사용자 PC의 Claude 예약 작업 `stkler-batch-check`가 매일 아침 부른다. 단계를 더하면 `STEPS`도 고칠 것.
- GCP 콘솔(프로젝트 `stkbutler`) → Google 인증 플랫폼: 게시 상태·사용자 수(100명 한도).
- Pages 설정: Settings → Pages (main `/docs`).
