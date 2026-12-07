// 지금 미국 박스 '한미 반도체' 30분 띠 데이터 — 한국 메모리(네이버 1분봉)와 미국 메모리(로빈후드 5분봉)의 30분 경계 등락
// 2026-12-07 미국 23시간 거래 첫날 실측: 야후·네이버 1분봉엔 미국 개별 종목 오버나이트 봉이 없고, 로빈후드 공개 5분봉
// (marketdata/historicals, bounds=24_5)에만 있다. 공식 API가 아니라 막히면 미국 점이 비고 띠 칸은 '·'으로 남는다(§0).
// 경계 m(09:00=0, 30분 간격)마다
//  · 한국 = 삼성전자·SK하이닉스 평균, 각자 전일 공식 종가 대비 — 그 시각까지의 마지막 1분봉
//  · 미국 = MU·SNDK 평균, 직전 정규장 종가 대비 — 그 경계 앞 30분 안에 실제 체결이 있을 때만(없으면 점을 비운다)
// 두 종목이 다 있어야 점을 낸다(한 종목 평균을 '두 종목 평균'으로 보이지 않는다).
import { minuteBars, prevClose } from './_vs-prices.mjs';
import { isKospiHoliday } from './_market-calendar.mjs';
import { SHIFTED_SESSIONS } from './_kr-regular-session.mjs';

export const KR_CODES = ['005930', '000660'];
export const US_SYMS = ['MU', 'SNDK'];
const HDR = { 'User-Agent': 'Mozilla/5.0' };

async function getJson(url) {
  const r = await fetch(url, { headers: HDR, signal: AbortSignal.timeout(6000) });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

const pct = (v, b) => (typeof v === 'number' && b > 0 ? (v / b - 1) * 100 : null);
const avg = (a) => (a.length && a.every((v) => typeof v === 'number') ? Math.round(a.reduce((s, v) => s + v, 0) / a.length * 100) / 100 : null);
const hhmm = (m) => String(9 + Math.floor(m / 60)).padStart(2, '0') + String(m % 60).padStart(2, '0');

// 로빈후드 5분봉 → {심볼: {base, bars: [[봉 끝 epoch ms, 종가]]}} — 체결이 없는 봉(interpolated)은 뺀다.
export function parseRobinhood(json) {
  const out = {};
  for (const r of (json && json.results) || []) {
    if (!r || !r.symbol) continue;
    const base = Number(r.previous_close_price);
    const bars = (r.historicals || []).filter((b) => !b.interpolated)
      .map((b) => [Date.parse(b.begins_at) + 300000, Number(b.close_price)])
      .filter((b) => isFinite(b[0]) && isFinite(b[1]));
    out[r.symbol] = { base: base > 0 ? base : null, bars };
  }
  return out;
}

// 순수 계산 — kr: {code: {base, bars:[{t:'HHMM', v}]}}, us: parseRobinhood 결과, day0: 그날 09:00 KST epoch ms, nowMs
export function bandPoints(kr, us, day0, nowMs) {
  const out = { kr: [], us: [] };
  for (let m = 0; m <= 390; m += 30) {
    const T = day0 + m * 60000;
    if (T > nowMs) break;
    const k = KR_CODES.map((c) => {
      const s = kr[c];
      if (!s || !s.base) return null;
      let v = null;
      for (const b of s.bars) { if (b.t <= hhmm(m)) v = b.v; else break; }
      return pct(v, s.base);
    });
    const kv = avg(k);
    if (kv != null) out.kr.push([m, kv]);
    const u = US_SYMS.map((sym) => {
      const s = us[sym];
      if (!s || !s.base) return null;
      let v = null;
      for (const [t, px] of s.bars) if (t > T - 1800000 && t <= T) v = px;
      return pct(v, s.base);
    });
    const uv = avg(u);
    if (uv != null) out.us.push([m, uv]);
  }
  return out;
}

// 오늘(KST) 한국 장이 열리는 평일만. 장 시간이 다른 날(수능일)은 30분 칸이 어긋나니 내지 않는다.
export async function fetchKrUsBand(now = new Date(), fetchJson = getJson) {
  const k = new Date(now.getTime() + 9 * 3600000);
  if (isKospiHoliday(k)) return null;
  const ymd = k.toISOString().slice(0, 10).replace(/-/g, '');
  if (SHIFTED_SESSIONS[ymd]) return null;
  const day0 = Date.UTC(k.getUTCFullYear(), k.getUTCMonth(), k.getUTCDate(), 0, 0) ;   // 09:00 KST = 00:00 UTC
  if (now.getTime() < day0) return null;
  const [krRows, rh] = await Promise.all([
    Promise.all(KR_CODES.map(async (c) => {
      const [bars, base] = await Promise.all([minuteBars('item', c, ymd, fetchJson), prevClose('item', c, ymd, fetchJson)]);
      return [c, { base, bars }];
    })).catch(() => []),
    fetchJson(`https://api.robinhood.com/marketdata/historicals/?symbols=${US_SYMS.join(',')}&interval=5minute&span=day&bounds=24_5`)
      .then(parseRobinhood).catch(() => ({})),
  ]);
  const p = bandPoints(Object.fromEntries(krRows), rh, day0, now.getTime());
  return p.kr.length ? p : null;
}
