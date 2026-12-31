// 한국 종목 정규장(09:00~15:30) 시·고·저·종·거래량 — 장이 닫힌 뒤 애프터장이 섞이지 않은 값의 단일 소스(§48·§30)
// stocks-live(주도주 타일)·hl-night(야간 추정가 앵커)·signals(장 마감 특이 신호)가 함께 쓴다. '_' 접두라 라우트로 배포되지 않는다.
import { isKospiHoliday, lastTradingDay, sessionHours } from './_market-calendar.mjs';
import { toNum } from './_naver-quote.mjs';

const HDR = { 'User-Agent': 'Mozilla/5.0', Referer: 'https://finance.naver.com/' };

// 장이 닫힌 뒤(애프터장 16:00~20:00, 밤·주말)엔 실시간 응답의 closePrice·저가·거래대금에
// 애프터장 체결이 섞인다 — 9/14 17:10 SK하이닉스 closePrice 1,686,000(공식 종가 1,697,000),
// 같은 날 저녁 삼성전자 lowPrice 248,000(정규장 저가 248,500, §48). 그 시간엔 1분봉으로
// 정규장(09:00~15:30) 값을 직접 만든다.
// 1분봉 accumulatedTradingVolume은 이름과 달리 봉 하나의 거래량이라 합이 정규장 거래량이다
// (9/14 SK하이닉스 09:00~15:30 합 3,742,905 + 애프터장 256,370 ≈ 일봉 4,001,549).
// 창에 더 이른 날짜의 15:30 봉이 있으면 그 종가가 전일 공식 종가(prevClose)다.
// 종가 단일가가 연장되면 종가 봉이 15:30이 아니라 15:31~15:39에 찍힌다(2026-11-12 엘앤에프·한미약품·HD현대중공업 —
// 15:30 봉 없이 15:32 봉 하나, 값은 야후 공식 종가와 같다). 15:40부터는 장후 시간외 종가매매라,
// 그날 15:30~15:39 사이 첫 봉을 종가 봉으로 본다. 파이썬 kr_official_closes.closing_bar와 같은 규칙이다(§30).
// 장 시간 표와 sessionHours는 _market-calendar.mjs에 있다(장중 판정도 같은 표를 쓴다).
export { sessionHours, SHIFTED_SESSIONS } from './_market-calendar.mjs';
export const hhmmAdd = (hhmm, m) => {
  const t = Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(2, 4)) + m;
  return String(Math.floor(t / 60)).padStart(2, '0') + String(t % 60).padStart(2, '0');
};
const minOf = (hhmm) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(2, 4));
// 오늘(T)과 어제(Y)를 맞대는 법. 개장·마감이 함께 밀렸으면(수능일) 개장 뒤 같은 시각끼리 — shift분만큼 어제 시각을 옮긴다.
// 개장만 늦었으면(새해 첫 거래일 10:00~15:30) 같은 시계 시각끼리 — 옮기면 어제 쪽이 15:30을 넘어 버린다.
// 이때 곡선은 둘 다 09:00을 0분으로 그리고, 거래한 시간이 달라 누적값(거래량·진폭)은 장중에 비교하지 않는다(lateOnly).
export function pairSessions(T, Y) {
  const [oT, cT] = sessionHours(T), [oY, cY] = sessionHours(Y);
  const dOpen = minOf(oY) - minOf(oT), dClose = minOf(cY) - minOf(cT);
  const shift = dOpen === dClose ? dOpen : 0;
  return { shift, originT: shift ? oT : '0900', originY: shift ? oY : '0900', lateOnly: dOpen !== dClose };
}
// ymd를 주면 그날 장 시간으로 판정한다 — 수능일의 15:30 봉은 장중 가격이다(종가 봉은 16:30~16:39).
export const isCloseWindow = (hm, ymd) => { const [, c, e] = sessionHours(ymd); return hm >= c && hm <= e; };

export function regularSessionFromBars(bars) {
  const rows = (Array.isArray(bars) ? bars : [])
    .filter((b) => b && typeof b.localDateTime === 'string' && b.localDateTime.length >= 12);
  const closeBars = new Map();   // 날짜 → 그날 종가 봉(15:30~15:39 사이 첫 봉)
  for (const b of rows) {
    if (!isCloseWindow(b.localDateTime.slice(8, 12), b.localDateTime.slice(0, 8))) continue;
    const d = b.localDateTime.slice(0, 8), cur = closeBars.get(d);
    if (!cur || b.localDateTime < cur.localDateTime) closeBars.set(d, b);
  }
  const days = [...closeBars.keys()].sort();
  if (!days.length) return null;
  const day = days[days.length - 1];
  const closeBar = closeBars.get(day);
  const end = closeBar.localDateTime.slice(8, 12);
  const sess = rows.filter((b) => {
    const hm = b.localDateTime.slice(8, 12);
    return b.localDateTime.slice(0, 8) === day && hm >= sessionHours(day)[0] && hm <= end;
  });
  const highs = sess.map((b) => toNum(b.highPrice)).filter((v) => v != null);
  const lows = sess.map((b) => toNum(b.lowPrice)).filter((v) => v != null);
  const close = toNum(closeBar.currentPrice);
  if (close == null || !highs.length || !lows.length) return null;
  const vols = sess.map((b) => toNum(b.accumulatedTradingVolume)).filter((v) => v != null);
  const prevBar = days.length > 1 ? closeBars.get(days[days.length - 2]) : null;
  // 그 전 세션 종가 봉 — 주도주 한 줄 목록이 '직전 세션 등락 vs 그 전 세션 등락'을 날짜와 함께 비교한다(§79).
  const prev2Bar = days.length > 2 ? closeBars.get(days[days.length - 3]) : null;
  return {
    date: day, close, open: toNum(sess[0].openPrice), high: Math.max(...highs), low: Math.min(...lows),
    volume: vols.length ? vols.reduce((a, v) => a + v, 0) : null,
    prevClose: prevBar ? toNum(prevBar.currentPrice) : null,
    prevDate: prevBar ? prevBar.localDateTime.slice(0, 8) : null,
    prev2Close: prev2Bar ? toNum(prev2Bar.currentPrice) : null,
    prev2Date: prev2Bar ? prev2Bar.localDateTime.slice(0, 8) : null,
  };
}

const ymd = (d) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit' })
  .format(d).replace(/-/g, '');

// 그 날(day) 애프터장의 hm 이하 마지막 1분봉 체결가 — 주도주 목록이 애프터장 시간에 '지난 거래일 같은 시각'과 맞댄다(§79, 2026-11-23).
// 애프터장은 그날 종가 봉 30분 뒤(평일 16:00)부터다. 없으면 null — 다른 시각 값으로 채우지 않는다(§0).
export function afterBarAt(bars, day, hm) {
  const from = hhmmAdd(sessionHours(day)[1], 30);
  let best = null;
  for (const b of Array.isArray(bars) ? bars : []) {
    const t = b && typeof b.localDateTime === 'string' ? b.localDateTime : '';
    if (t.slice(0, 8) !== day) continue;
    const h = t.slice(8, 12);
    if (h < from || h > hm) continue;
    const v = toNum(b.currentPrice);
    if (v != null && (!best || t > best.t)) best = { t, time: h, price: v };
  }
  return best ? { time: best.time, price: best.price } : null;
}

export async function fetchClosedSession(code, now = new Date(), opts = {}) {
  try {
    const start = ymd(new Date(now.getTime() - 7 * 86400000));   // 주말·연휴를 넘겨 직전 거래일까지
    const r = await fetch(
      `https://api.stock.naver.com/chart/domestic/item/${code}/minute?startDateTime=${start}0900&endDateTime=${ymd(now)}${sessionHours(ymd(now))[2]}`,
      { headers: HDR, signal: AbortSignal.timeout(6000) },
    );
    if (!r.ok) return null;
    const bars = await r.json();
    const reg = regularSessionFromBars(bars);
    if (!reg) return null;
    const k = new Date(now.getTime() + 9 * 3600000);
    const hm = String(k.getUTCHours()).padStart(2, '0') + String(k.getUTCMinutes()).padStart(2, '0');
    const prevAfter = opts.prevAfter && reg.prevDate ? afterBarAt(bars, reg.prevDate, hm) : null;
    // 등락은 비운다 — 새벽 넥스트레이드 프리마켓이 열리면 실시간의 '전일 종가'가 다음 날로 넘어가
    // 이 세션의 전일 종가와 어긋날 수 있다. 밤 화면은 등락을 쓰지 않는다.
    return {
      code, price: reg.close, session: 'regular-closed', sessionDate: reg.date,
      changePct: null, changeAbs: null, prevClose: null,
      prevSessionClose: reg.prevClose,                    // 이 세션의 전일 공식 종가(1분봉) — 섹터 페이지 마감 등락에 쓴다
      prevSessionDate: reg.prevDate,
      prev2SessionClose: reg.prev2Close,                  // 그 전 세션 공식 종가 — 주도주 목록의 '전날 등락'(§79)
      prev2SessionDate: reg.prev2Date,
      open: reg.open, high: reg.high, low: reg.low, tradingValue: null,
      ...(prevAfter ? { prevAfter } : {}),                // 직전 거래일 같은 시각 애프터장 체결가(애프터장 시간에만)
    };
  } catch (e) {
    return null;
  }
}

const dayBefore = (dash) => {
  const [y, m, d] = dash.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d - 1)).toISOString().slice(0, 10);
};

// 정규장이 끝난 마지막 거래일(session)과 그 전 거래일(prev), 'YYYYMMDD'. 오늘이 거래일이고 15:30이 지났으면
// session은 오늘이다. krMarketOpen()이 15:30까지 장중으로 보므로 15:31부터 오늘로 넘어간다.
export function lastClosedSessions(now = new Date()) {
  const k = new Date(now.getTime() + 9 * 3600000);
  const today = k.toISOString().slice(0, 10);
  const min = k.getUTCHours() * 60 + k.getUTCMinutes();
  const [, c] = sessionHours(today.replace(/-/g, ''));
  const session = !isKospiHoliday(k) && min > Number(c.slice(0, 2)) * 60 + Number(c.slice(2)) ? today : lastTradingDay(dayBefore(today));
  const prev = lastTradingDay(dayBefore(session));
  return { session: session.replace(/-/g, ''), prev: prev.replace(/-/g, '') };
}

// 끝난 정규장 값은 바뀌지 않는다 — 세션 날짜가 같으면 인스턴스 메모리에서 다시 쓴다(폴링마다 1분봉 재조회 방지).
let cachedSession = null;
const sessionCache = new Map();

// 마지막으로 끝난 정규장의 종가·거래량·전일 공식 종가·등락률. 그 세션의 15:30 봉이나 전일 15:30 봉이 없으면
// null — 다른 날짜 값이나 애프터장 가격으로 채우지 않는다(운영 규칙 0).
export async function fetchLastRegularSession(code, now = new Date()) {
  const { session, prev } = lastClosedSessions(now);
  if (cachedSession !== session) { sessionCache.clear(); cachedSession = session; }
  if (sessionCache.has(code)) return sessionCache.get(code);
  try {
    const r = await fetch(
      `https://api.stock.naver.com/chart/domestic/item/${code}/minute?startDateTime=${prev}${sessionHours(prev)[1]}&endDateTime=${session}${sessionHours(session)[2]}`,
      { headers: HDR, signal: AbortSignal.timeout(6000) },
    );
    if (!r.ok) return null;
    const reg = regularSessionFromBars(await r.json());
    if (!reg || reg.date !== session || !(reg.prevClose > 0) || reg.volume == null) return null;
    const out = { ...reg, changePct: Math.round((reg.close / reg.prevClose - 1) * 10000) / 100 };
    sessionCache.set(code, out);
    return out;
  } catch (e) {
    return null;
  }
}
