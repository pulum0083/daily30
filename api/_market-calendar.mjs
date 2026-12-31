// 한국 증시 개장 캘린더 — 주말·공휴일 판정 + 거래일 라벨 (scripts/holiday_check.py 2026 목록 포팅)

const HOLIDAYS = new Set([
  // 2026 (KRX 휴장)
  '2026-01-01', '2026-02-16', '2026-02-17', '2026-02-18', '2026-03-02',
  '2026-05-01', '2026-05-05', '2026-05-25', '2026-06-03', '2026-07-17',
  '2026-08-17', '2026-09-24', '2026-09-25', '2026-09-26', '2026-10-05',
  '2026-10-09', '2026-12-25', '2026-12-31',
  // 2027 (KRX 휴장)
  '2027-01-01', '2027-02-08', '2027-02-09', '2027-03-01', '2027-05-03',
  '2027-05-05', '2027-05-13', '2027-07-19', '2027-08-16', '2027-09-14',
  '2027-09-15', '2027-09-16', '2027-10-04', '2027-10-11', '2027-12-27',
  '2027-12-31',
  // 2025 말 (이전 거래일 판정 보조)
  '2025-12-25', '2025-12-31',
]);

const WD = ['일', '월', '화', '수', '목', '금', '토'];

function kstNow() { return new Date(Date.now() + 9 * 60 * 60 * 1000); }
function ymd(d) { return d.toISOString().slice(0, 10); }

// 주말 또는 공휴일이면 true (KST 기준)
export function isKospiHoliday(d) {
  const day = d.getUTCDay(); // shifted date의 UTC요일 = KST요일
  return day === 0 || day === 6 || HOLIDAYS.has(ymd(d));
}

// 장 시간이 바뀐 날 [개장, 마감(종가 봉 시작), 종가 봉 마지막] — scripts/kr_official_closes.py SHIFTED_SESSIONS,
// web/assets/stocks-home.js KR_LATE_OPEN과 같은 표다(§91·§109). 마감이 늦어지는 날은 workers/cron CLOSE_AT도 함께 고친다.
export const SHIFTED_SESSIONS = {
  '20261119': ['1000', '1630', '1639'],   // 수능일
  '20270104': ['1000', '1530', '1539'],   // 2027년 첫 거래일
};
export const sessionHours = (ymd) => SHIFTED_SESSIONS[String(ymd || '')] || ['0900', '1530', '1539'];
const hoursMin = (k) => sessionHours(k.toISOString().slice(0, 10).replace(/-/g, '')).map((t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(2)));

// 지금 정규장이 열려 있는가 (평일·비휴일 09:00~15:30 KST, 장 시간이 바뀐 날은 그날 시간)
export function krMarketOpen() {
  const k = kstNow();
  if (isKospiHoliday(k)) return false;
  const m = k.getUTCHours() * 60 + k.getUTCMinutes();
  const [open, close] = hoursMin(k);
  return m >= open && m <= close;
}

// 한국 장이 조용한 시간 — 휴장일, 또는 08:50 전·15:45 뒤. 개장 10분 전부터는 조용하지 않은 것으로 봐
// 개장 직후 5분 캐시에 남은 어제 값이 나가지 않게 하고, 15:45까지는 종가 확정을 기다린다(2026-12-12).
export function krQuietHours(now = Date.now()) {
  const k = new Date(now + 9 * 60 * 60 * 1000);
  if (isKospiHoliday(k)) return true;
  const m = k.getUTCHours() * 60 + k.getUTCMinutes();
  return m < 8 * 60 + 50 || m >= 15 * 60 + 45;
}

// 장이 끝나면 값이 바뀌지 않는 API(kospi-live·signals)의 캐시 — 조용한 시간엔 5분, 아니면 60초 폴링보다 짧은 20+20초
// (2026-12-12 Vercel Active CPU 무료 한도 93% — 사용자 결정).
export function krIndexCacheControl(now = Date.now()) {
  return krQuietHours(now) ? 's-maxage=300, stale-while-revalidate=60' : 's-maxage=20, stale-while-revalidate=20';
}

export function kstTodayYmd() { return ymd(kstNow()); }

const SESSION_OPEN = 9 * 60;        // 09:00
const SESSION_CLOSE = 15 * 60 + 30; // 15:30

// KST 자정 기준 분(min)을 받아 정규장 경과 비율 0~1을 반환한다(순수 함수, 테스트용).
// 장중 누적 거래량을 '종일 평균 거래량'과 비교할 때 분모를 이 비율로 축소해 축을 맞춘다.
export function sessionProgressAt(min, open = SESSION_OPEN, close = SESSION_CLOSE) {
  if (min <= open) return 0;
  if (min >= close) return 1;
  return (min - open) / (close - open);
}

// 지금 시점의 정규장 경과 비율. 휴장일·장 마감 후는 1(종일 기준).
export function krSessionProgress() {
  const k = kstNow();
  if (isKospiHoliday(k)) return 1;
  const [open, close] = hoursMin(k);
  return sessionProgressAt(k.getUTCHours() * 60 + k.getUTCMinutes(), open, close);
}

// 'YYYY-MM-DD' → 그 날짜를 포함해 거슬러 올라간 마지막 거래일 'YYYY-MM-DD'.
// 주말·공휴일이면 직전 거래일로 보정한다(비거래일에 생성된 스냅샷 날짜 교정용).
export function lastTradingDay(s) {
  const [y, m, d] = String(s).split('-').map(Number);
  if (!y || !m || !d) return s;
  const dt = new Date(Date.UTC(y, m - 1, d));
  for (let i = 0; i < 15 && isKospiHoliday(dt); i++) {
    dt.setUTCDate(dt.getUTCDate() - 1);
  }
  return ymd(dt);
}

// 'YYYY-MM-DD' → 'M/D(요일)'  예: '2026-06-26' → '6/26(금)'
export function labelFromYmd(s) {
  const [y, m, d] = String(s).split('-').map(Number);
  if (!y || !m || !d) return '';
  const dt = new Date(Date.UTC(y, m - 1, d));
  return `${m}/${d}(${WD[dt.getUTCDay()]})`;
}
