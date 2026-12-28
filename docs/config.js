// 배포 설정 — 비밀값이 아니다(공개돼도 된다).
// 실제 접근 제어는 구글이 한다: 데이터 폴더(FOLDER_ID)나 시트에 '뷰어'로 공유된 계정만 Sheets API로 읽을 수 있다.
window.STK_CONFIG = {
  // Google Cloud 프로젝트 stkbutler → OAuth 클라이언트 'stkbutler-web'
  GOOGLE_CLIENT_ID: "564360495264-alfmol6esk5l7jst999mrirrv7em5d63.apps.googleusercontent.com",
  // 데이터 구글시트 ID (docs.google.com/spreadsheets/d/<이 부분>/edit)
  SHEET_ID: "1Tr4rqxK_NXzPxQA257FwqL053rIiRJITvw1kEsc6Pz4",
  // '사업의 내용' 원문만 따로 둔 구글시트(Stkler_DOC). 배치(stkler/store.py)도 이 줄에서 ID를 읽는다.
  DOC_SHEET_ID: "1MmjXLT_3H7zeJdGFfqSzXi7_oZRFgIZtFdp9ygbjiz0",
  // 종목별 큰 탭(company·biz·flow_s·own·fin_q)을 둔 구글시트(Stkler_STOCK). 배치도 이 줄에서 ID를 읽는다.
  STOCK_SHEET_ID: "1YdXChmVnqjLcg3Jf725T5a2P1jbWg1bDEIHAboyYK_I",
  // 위 세 시트가 든 드라이브 폴더(Stkler). 접근 요청은 이 폴더로 받는다 — 폴더 하나를 공유하면 셋 다 열린다
  FOLDER_ID: "19-PEWj8nVNaoJaH5ghiSmWuCmqLtC7mB",
  // 실시간 시세 중계(worker/price.js, Cloudflare). 비우면 장중 배치 시세만 쓴다
  PRICE_URL: "https://stkler-price.shinkiyeol9814.workers.dev",
};

// 로컬 개발: http://localhost:8000/?local 로 열면 로그인 없이 docs/local/*.json을 읽는다
// (python tools/export_local.py 로 local_db → docs/local 생성. docs/local은 커밋하지 않는다)
if (location.search.includes("local") && /^(localhost|127\.0\.0\.1)$/.test(location.hostname)) {
  window.STK_CONFIG.API_URL = "local";
  if (location.search.includes("surge=local")) window.STK_CONFIG.SURGE_URL = "http://localhost:8011/";   // kosdaq-surge/docs를 8011에 띄운 경우
}
