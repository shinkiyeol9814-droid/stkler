// Stkler 서버 (Cloudflare Worker `stkler-price`) — ① 한국투자증권 Open API에서 현재가·일봉만 읽어 준다 ② 관심기업 등을 구글 계정별로 저장한다.
// 이 파일은 공개 리포에 있다. 비밀값은 Cloudflare의 Settings > Variables and Secrets에만 둔다.
//   KIS_APP_KEY, KIS_APP_SECRET : 증권사 키 (Secret)
//   ALLOW_EMAIL                 : 시세를 볼 수 있는 구글 계정(쉼표로 여러 개, Secret). 비어 있으면 아무도 못 본다
//   KV                          : KV 바인딩 — 계정별 설정(pref:…)과 증권사 접근 토큰(하루짜리)을 둔다. 발급할 때마다 알림톡이 가고 1분에 한 번만 되므로 다시 쓴다
// 주문·계좌 API는 넣지 말 것. 부르는 주소는 아래 토큰 발급·관심종목 시세조회·기간별 시세(일봉) 셋뿐이다.
const KIS = "https://openapi.koreainvestment.com:9443";
const CLIENT_ID = "564360495264-alfmol6esk5l7jst999mrirrv7em5d63.apps.googleusercontent.com";
const ORIGINS = ["https://shinkiyeol9814-droid.github.io", "http://localhost:8000"];
const SHEET = "1Tr4rqxK_NXzPxQA257FwqL053rIiRJITvw1kEsc6Pz4";      // 데이터 시트(docs/config.js) — 읽을 수 있는 계정만 설정을 저장한다
const MAX = 30;                       // 한 번에 조회할 수 있는 종목 수(증권사 한도)

let token = null;                     // {t, exp}
let issuing = null, failedAt = 0;
const users = new Map();              // 로그인 토큰 해시 → {ok, id, sheet, exp}
const quotes = new Map();             // 종목코드 → {at, v} — 여러 탭이 함께 불러도 증권사에는 한 번만

const val = (x) => String(x || "").replace(/^\uFEFF/, "").trim();
class Fail extends Error { constructor(status, code) { super(code); this.status = status; } }

async function kisToken(env, fresh) {
  const now = Date.now();
  if (!fresh && token && token.exp > now) return token.t;
  if (!fresh && env.KV) {
    const saved = await env.KV.get("kis_token", "json");
    if (saved && saved.exp > now) { token = saved; return saved.t; }
  }
  if (issuing) return issuing;
  if (now - failedAt < 65000) throw new Fail(503, "token_wait");       // 발급은 1분에 한 번만 된다
  issuing = (async () => {
    failedAt = now;                                                   // 성공하면 지운다
    const r = await fetch(`${KIS}/oauth2/tokenP`, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ grant_type: "client_credentials", appkey: val(env.KIS_APP_KEY), appsecret: val(env.KIS_APP_SECRET) }) });
    const j = await r.json().catch(() => ({}));
    if (!j.access_token) throw new Fail(502, `token_${j.error_code || r.status}`);
    token = { t: j.access_token, exp: Date.now() + (Math.min(+j.expires_in || 86400, 86400) - 1800) * 1000 };
    if (env.KV) await env.KV.put("kis_token", JSON.stringify(token), { expirationTtl: 86400 });
    failedAt = 0;
    return token.t;
  })().finally(() => { issuing = null; });
  return issuing;
}

/** 증권사 시세 조회 한 번 — what은 실패했을 때 붙일 이름 */
async function kis(env, path, trId, p, what, tries = 0) {
  const r = await fetch(`${KIS}/uapi/domestic-stock/v1/quotations/${path}?${p}`, { headers: {
    authorization: `Bearer ${await kisToken(env)}`, appkey: val(env.KIS_APP_KEY), appsecret: val(env.KIS_APP_SECRET),
    tr_id: trId, custtype: "P", "content-type": "application/json; charset=utf-8" } });
  const j = await r.json().catch(() => ({}));
  if (j.rt_cd === "0") return j;
  if (!tries && ["EGW00121", "EGW00123"].includes(j.msg_cd)) {         // 토큰이 무효·만료 — 새로 받아 한 번만 다시
    token = null;
    await kisToken(env, true);
    return kis(env, path, trId, p, what, 9);
  }
  if (tries < 3 && j.msg_cd === "EGW00201") {                          // 초당 호출 한도 — 잠깐 쉬었다 다시
    await new Promise((ok) => setTimeout(ok, 400 * (tries + 1)));
    return kis(env, path, trId, p, what, tries + 1);
  }
  throw new Fail(502, `${what}_${j.msg_cd || r.status}`);
}

async function fetchQuotes(env, codes) {
  const p = new URLSearchParams();
  codes.forEach((c, i) => { p.set(`FID_COND_MRKT_DIV_CODE_${i + 1}`, "J"); p.set(`FID_INPUT_ISCD_${i + 1}`, c); });
  const j = await kis(env, "intstock-multprice", "FHKST11300006", p, "quote");
  const out = {};
  for (const x of j.output || []) {
    const price = Math.abs(+x.inter2_prpr), chg = +x.prdy_ctrt;
    if (x.inter_shrn_iscd && price > 0 && Number.isFinite(chg)) out[x.inter_shrn_iscd] = [price, chg];
  }
  return out;
}

async function quote(env, codes) {
  const now = Date.now(), need = codes.filter((c) => !(now - (quotes.get(c)?.at || 0) < 2000));
  if (need.length) {
    const got = await fetchQuotes(env, need);
    if (quotes.size > 3000) quotes.clear();
    for (const c of need) quotes.set(c, { at: now, v: got[c] || null });
  }
  return Object.fromEntries(codes.map((c) => [c, quotes.get(c)?.v]).filter(([, v]) => v));
}

/** 일봉(수정주가) — to(YYYYMMDD)부터 거꾸로 STEP일씩 n번. [[날짜, 시, 고, 저, 종, 거래량]] 옛날 → 최근.
 *  증권사가 한 번에 100거래일까지만 주므로 그 안에 드는 폭으로 나눠 부른다. 저장하지 않고 1분만 다시 쓴다. */
const STEP = 135;
const days = new Map();               // "코드:to:n" → {at, v}
const ymd = (ms) => new Date(ms).toISOString().slice(0, 10).replace(/-/g, "");
async function daily(env, code, to, n) {
  const key = `${code}:${to}:${n}`, hit = days.get(key);
  if (hit && Date.now() - hit.at < 60000) return hit.v;
  const end = Date.UTC(+to.slice(0, 4), +to.slice(4, 6) - 1, +to.slice(6)), D = 86400000, by = {};
  const one = async (i) => {
    const b = end - i * STEP * D;
    const j = await kis(env, "inquire-daily-itemchartprice", "FHKST03010100", new URLSearchParams({ FID_COND_MRKT_DIV_CODE: "J", FID_INPUT_ISCD: code,
      FID_INPUT_DATE_1: ymd(b - (STEP - 1) * D), FID_INPUT_DATE_2: ymd(b), FID_PERIOD_DIV_CODE: "D", FID_ORG_ADJ_PRC: "0" }), "daily");
    for (const x of j.output2 || []) {
      const c = +x.stck_clpr;
      if (!/^\d{8}$/.test(x.stck_bsop_date || "") || !(c > 0)) continue;
      const o = +x.stck_oprc || c, h = +x.stck_hgpr || Math.max(o, c), l = +x.stck_lwpr || Math.min(o, c);      // 거래정지일은 시·고·저가 0
      by[x.stck_bsop_date] = [x.stck_bsop_date, o, h, l, c, +x.acml_vol || 0];
    }
  };
  for (let i = 0; i < n; i += 3) await Promise.all([i, i + 1, i + 2].filter((k) => k < n).map(one));
  const v = Object.keys(by).sort().map((k) => by[k]);
  if (days.size > 200) days.clear();
  days.set(key, { at: Date.now(), v });
  return v;
}

/** 이 사이트에서 로그인한 허용 계정인지 — 다른 앱이 받은 구글 토큰은 aud가 달라 막힌다. */
async function user(req, env) {
  const t = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
  if (!t) throw new Fail(401, "login");
  const h = await sha(t), hit = users.get(h);
  if (hit && hit.exp > Date.now()) return hit;
  const r = await fetch("https://oauth2.googleapis.com/tokeninfo", { method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ access_token: t }) });
  if (!r.ok) throw new Fail(401, "login");
  const i = await r.json();
  const list = val(env.ALLOW_EMAIL).toLowerCase().split(",").map((x) => x.trim()).filter(Boolean);
  if (i.aud !== CLIENT_ID || !i.sub) throw new Fail(403, "not_allowed");
  const u = { t, id: (await sha(`stkler:${i.sub}`)).slice(0, 32), sheet: null, exp: Date.now() + Math.min(600, +i.expires_in || 0) * 1000,
    ok: String(i.email_verified) === "true" && list.includes(String(i.email || "").toLowerCase()) };
  if (users.size > 500) users.clear();
  users.set(h, u);
  return u;
}
const sha = async (x) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(x)))].map((b) => b.toString(16).padStart(2, "0")).join("");

/** 계정별 설정 — 데이터 시트를 공유받은 계정만. GET {who, t, d} / PUT 본문 {watch, wish, saved, read} → {who, t} */
async function prefs(req, env) {
  const u = await user(req, env);
  if (u.sheet == null) {
    const r = await fetch(`https://sheets.googleapis.com/v4/spreadsheets/${SHEET}/values/universe!A1`, { headers: { authorization: `Bearer ${u.t}` } });
    if (!r.ok && ![401, 403, 404].includes(r.status)) throw new Fail(502, "sheet");
    u.sheet = r.ok;
  }
  if (!u.sheet) throw new Fail(403, "not_allowed");
  if (!env.KV) throw new Fail(503, "kv");
  const key = `pref:${u.id}`;
  if (req.method === "GET") {
    const v = await env.KV.get(key, "json");
    return { v: 3, who: u.id, t: v?.t || 0, d: v?.d || {} };
  }
  const raw = await req.text();
  if (raw.length > 400000) throw new Fail(413, "too_big");
  let b;
  try { b = JSON.parse(raw); } catch { throw new Fail(400, "bad_json"); }
  const map = (x) => x && typeof x === "object" && !Array.isArray(x);
  if (!map(b) || !Array.isArray(b.watch) || b.watch.length > 1000 || !b.watch.every((c) => /^[0-9A-Z]{6}$/.test(c)) || !map(b.wish) || !map(b.saved) || (b.read !== undefined && !map(b.read))) throw new Fail(400, "bad_prefs");
  const t = Date.now();
  const read = b.read ?? (await env.KV.get(key, "json"))?.d?.read;       // 읽음 표시를 모르는 옛 화면이 저장해도 지우지 않는다
  await env.KV.put(key, JSON.stringify({ t, d: { watch: b.watch, wish: b.wish, saved: b.saved, read } }));
  return { who: u.id, t };
}

/** 설정 점검 — 값은 내보내지 않고 되는지만. 누구나 부를 수 있어 결과를 1분 동안 다시 쓴다. */
let health = null;
async function check(env) {
  if (health && Date.now() - health.at < 60000) return health.v;
  const v = { keys: !!(val(env.KIS_APP_KEY) && val(env.KIS_APP_SECRET)), kv: !!env.KV, allow: !!val(env.ALLOW_EMAIL), token: false, quote: false, daily: false };
  if (v.keys) {
    try {
      await kisToken(env);
      v.token = true;
      v.quote = !!(await quote(env, ["005930"]))["005930"];
      v.daily = (await daily(env, "005930", ymd(Date.now() + 9 * 3600000), 1)).length > 0;
    } catch (e) { v.error = e instanceof Fail ? e.message : "network"; }
  }
  health = { at: Date.now(), v };
  return v;
}

export default {
  async fetch(req, env) {
    const origin = req.headers.get("origin"), url = new URL(req.url);
    const headers = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", vary: "Origin" };
    if (ORIGINS.includes(origin)) headers["access-control-allow-origin"] = origin;
    const send = (o, status = 200) => new Response(JSON.stringify(o), { status, headers });
    if (req.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: { ...headers, "access-control-allow-headers": "authorization", "access-control-allow-methods": "GET, PUT", "access-control-max-age": "86400" } });
    }
    if (req.method !== "GET" && !(req.method === "PUT" && url.pathname === "/prefs")) return send({ error: "method" }, 405);
    try {
      if (url.pathname === "/prefs") return send(await prefs(req, env));
      if (url.pathname === "/health") return send(await check(env));
      if (url.pathname === "/quote") {
        if (!(await user(req, env)).ok) throw new Fail(403, "not_allowed");
        const codes = [...new Set((url.searchParams.get("codes") || "").split(","))].filter((c) => /^[0-9A-Z]{6}$/.test(c)).slice(0, MAX);
        return send({ at: Date.now(), q: codes.length ? await quote(env, codes) : {} });
      }
      if (url.pathname === "/daily") {                                 // ?code=005930&to=20261224&n=6
        if (!(await user(req, env)).ok) throw new Fail(403, "not_allowed");
        const q = url.searchParams, code = q.get("code") || "", to = q.get("to") || "", n = Math.min(6, Math.max(1, Math.floor(+q.get("n")) || 1));
        if (!/^[0-9A-Z]{6}$/.test(code) || !/^20\d\d(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$/.test(to)) throw new Fail(400, "bad_query");
        return send({ at: Date.now(), step: STEP * n, d: await daily(env, code, to, n) });
      }
      return send({ name: "stkler-price", v: 3 });
    } catch (e) {
      return send({ error: e instanceof Fail ? e.message : "network" }, e instanceof Fail ? e.status : 502);      // 예외 글에는 주소·키가 섞일 수 있어 그대로 내보내지 않는다
    }
  },
};
