// cron-job.org를 대체하는 Cloudflare Workers 스케줄러
// cron 트리거 → GitHub Actions workflow_dispatch 호출

const REPO = 'pulum0083/daily30';

async function dispatch(env, workflow, inputs = null) {
  const body = inputs ? { ref: 'main', inputs } : { ref: 'main' };
  const resp = await fetch(
    `https://api.github.com/repos/${REPO}/actions/workflows/${workflow}/dispatches`,
    {
      method: 'POST',
      headers: {
        Authorization:          `Bearer ${env.GH_PAT}`,
        Accept:                 'application/vnd.github+json',
        'Content-Type':         'application/json',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent':           'doubleshot-worker/1.0',
      },
      body: JSON.stringify(body),
    }
  );
  if (resp.status !== 204) {
    const text = await resp.text();
    throw new Error(`GitHub API ${resp.status}: ${text}`);
  }
}

export default {
  async scheduled(event, env) {
    // scheduledTime은 UTC ms. KST = UTC+9
    const kst    = new Date(event.scheduledTime + 9 * 3600_000);
    const dow    = kst.getUTCDay();   // 0=일, 1=월 … 6=토
    const h      = kst.getUTCHours();
    const m      = kst.getUTCMinutes();
    const mins   = h * 60 + m;

    const isWeekday  = dow >= 1 && dow <= 5; // 월~금
    const isTueSat   = dow >= 2 && dow <= 6; // 화~토 (accuracy)

    console.log(`[cron] KST ${h}:${String(m).padStart(2,'0')} dow=${dow}`);

    // ── 정기 브리핑 (정확한 시각 매칭) ───────────────────────────────────

    // 코스피 시초가: 07:25 KST 월~금
    if (h === 7 && m === 25 && isWeekday) {
      console.log('[cron] → kospi briefing');
      return dispatch(env, 'daily_report.yml', { briefing_type: 'kospi', dry_run: 'false' });
    }

    // 코스피 마감: 16:25 KST 월~금. 장이 늦게 닫히는 날(수능일 16:30 마감)은 그만큼 미룬다.
    // 날짜는 scripts/kr_official_closes.py SHIFTED_SESSIONS와 함께 고친다.
    const ymd = `${kst.getUTCFullYear()}-${String(kst.getUTCMonth() + 1).padStart(2, '0')}-${String(kst.getUTCDate()).padStart(2, '0')}`;
    const CLOSE_AT = {};   // 장 시간이 바뀐 날만 넣는다 — 예: { '2027-11-18': [17, 25] } (수능일 10:00~16:30, §91)
    const [ch, cm] = CLOSE_AT[ymd] || [16, 25];
    if (h === ch && m === cm && isWeekday) {
      console.log('[cron] → kospi-close briefing');
      return dispatch(env, 'daily_report.yml', { briefing_type: 'kospi-close', dry_run: 'false' });
    }

    // 미국 시장: 21:15 KST 월~금
    if (h === 21 && m === 15 && isWeekday) {
      console.log('[cron] → us briefing');
      return dispatch(env, 'daily_report.yml', { briefing_type: 'us', dry_run: 'false' });
    }

    // 예측 정확도: 09:10 KST 화~토
    if (h === 9 && m === 10 && isTueSat) {
      console.log('[cron] → accuracy check');
      return dispatch(env, 'daily_report.yml', { briefing_type: 'accuracy', dry_run: 'false' });
    }

    // 주말 종목뉴스: 09/12/15/18/21 KST 토·일 (3시간 간격)
    // cron 표현식엔 요일을 넣지 않는다 — UTC 23시 항목이 KST로는 다음날이라
    // cron의 DOW(UTC 기준)와 KST 기준 주말 여부가 어긋난다. 항상 이 KST 변환값으로 판정한다.
    //
    // ⚠️ 09/12/15 KST는 wrangler.toml의 MARKET 이슈 크론이, 18/21 KST는 별도 크론이 발화시킨다
    // (두 크론 다 이 h/m 조건에 걸림). 겹치는 시각을 두 크론 모두에 넣으면 Cloudflare가
    // scheduled()를 두 번 호출해 같은 슬롯이 중복 dispatch된다(2026-07-26 실사고 — 09:00
    // 동시 실행 2건이 같은 stock-news.json을 커밋하려다 rebase 충돌). wrangler.toml에서
    // 시각을 늘릴 땐 반드시 다른 크론과 겹치지 않는지 먼저 확인할 것.
    //
    // ⚠️ kospi-news-live.yml이 아니라 반드시 stock-news-weekend.yml을 호출한다.
    // kospi-news-live.yml은 fetch_news_live.py·fetch_movers_why.py도 같이 돌리는데
    // 둘 다 요일 게이팅이 없어 주말에 호출하면 "장중 이슈" 오발행·movers 데이터
    // 덮어쓰기 사고가 난다(SERVICE_RULES §10). stock-news-weekend.yml은
    // fetch_stock_news.py 하나만 돌도록 분리된 전용 워크플로우다.
    const isWeekend = dow === 0 || dow === 6;
    if (isWeekend && m === 0 && [9, 12, 15, 18, 21].includes(h)) {
      console.log('[cron] → weekend stock news');
      const jobs = [dispatch(env, 'stock-news-weekend.yml')];
      // 주간 장기 리포트 텔레그램: 토요일 09:00 KST(2026-11-09 사용자 결정). 리포트는 07:25에 미리 만들어 둔다(아래).
      // 같은 09:00 슬롯이라 크론을 새로 늘리지 않는다 — 한 번 호출에 두 워크플로우를 함께 dispatch한다.
      if (dow === 6 && h === 9) {
        console.log('[cron] → weekly report telegram');
        jobs.push(dispatch(env, 'weekly-report.yml', { telegram: 'on' }));
      }
      const res = await Promise.allSettled(jobs);
      const bad = res.filter(r => r.status === 'rejected');
      if (bad.length) throw bad[0].reason;
      return;
    }

    // 주간 장기 리포트 만들기: 토요일 07:25 KST — 코스피 시초가 크론(22:25 UTC)이 매일 발화하므로 그 슬롯을 함께 쓴다.
    // 미국 금요일 장은 06:00 KST에 끝났다. 09:00 발송 전에 페이지를 만들고 배포까지 끝내 두려는 것이다.
    if (dow === 6 && h === 7 && m === 25) {
      console.log('[cron] → weekly report build');
      return dispatch(env, 'weekly-report.yml', { telegram: 'on' });
    }

    // ── 이슈 브리핑 (시간대 범위 매칭) ──────────────────────────────────

    if (!isWeekday) return; // 주말 제외

    // MARKET:      09:00~15:30 KST, :00/:30 마다
    if (mins >= 540 && mins <= 930 && (m === 0 || m === 30)) {
      console.log('[cron] → issue briefing MARKET');
      return dispatch(env, 'kospi-news-live.yml');
    }

    // POST_MARKET: 16:35~20:35 KST, :35 마다
    if (mins >= 995 && mins <= 1235 && m === 35) {
      console.log('[cron] → issue briefing POST_MARKET');
      return dispatch(env, 'kospi-news-live.yml');
    }

    // US_MARKET:   21:30~23:30 KST, :30 마다
    if (mins >= 1290 && mins <= 1410 && m === 30) {
      console.log('[cron] → issue briefing US_MARKET');
      return dispatch(env, 'kospi-news-live.yml');
    }

    console.log('[cron] no matching job, skip');
  },

  // 좋아요 카운터 — 페이지(like-btn.js)가 workers.dev로 직접 부른다(CORS). Vercel을 거치면 모든 방문자 IP가 Vercel 하나로 보여 분당 상한이 사이트 전체에 걸린다
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!url.pathname.endsWith('/likes')) return new Response('not found', { status: 404 });
    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors(request) });
    if (request.method !== 'GET' && request.method !== 'POST') return new Response('method', { status: 405 });
    const stub = env.LIKES.get(env.LIKES.idFromName('site'));
    const ip = request.headers.get('cf-connecting-ip') || request.headers.get('x-forwarded-for') || '';
    const r = await stub.fetch('https://likes/count', {
      method: request.method,
      headers: { 'x-ip': ip },
      body: request.method === 'POST' ? await request.text() : undefined,
    });
    const h = new Headers(cors(request));
    h.set('content-type', 'application/json');
    h.set('cache-control', 'no-store');
    return new Response(await r.text(), { status: r.status, headers: h });
  },
};

const ALLOW = /^https:\/\/(www\.)?doubleshot\.space$|^http:\/\/localhost(:\d+)?$/;
function cors(request) {
  const o = request.headers.get('origin') || '';
  return ALLOW.test(o) ? { 'access-control-allow-origin': o, 'access-control-allow-methods': 'GET, POST', 'vary': 'origin' } : {};
}

// 사이트 전체 좋아요 누적 숫자 하나. 한 번에 최대 50, 같은 IP는 1분에 300까지만 받는다.
const LIKE_MAX_PER_POST = 50;
const LIKE_MAX_PER_MIN = 300;
export class LikeCounter {
  constructor(state) {
    this.state = state;
    this.recent = new Map(); // ip → { t: 분 시작 ms, n }
  }
  async fetch(request) {
    let count = (await this.state.storage.get('count')) || 0;
    if (request.method === 'POST') {
      let n = 0;
      try { n = Math.floor(Number(JSON.parse(await request.text()).n)); } catch { n = 0; }
      if (!(n >= 1)) return json({ error: 'n' }, 400);
      n = Math.min(n, LIKE_MAX_PER_POST);
      const ip = request.headers.get('x-ip') || '?';
      const now = Date.now();
      const rec = this.recent.get(ip);
      const cur = rec && now - rec.t < 60_000 ? rec : { t: now, n: 0 };
      const room = Math.max(0, LIKE_MAX_PER_MIN - cur.n);
      n = Math.min(n, room);
      cur.n += n;
      this.recent.set(ip, cur);
      if (this.recent.size > 5000) this.recent.clear();
      if (n > 0) { count += n; await this.state.storage.put('count', count); }
      return json({ count, added: n });
    }
    return json({ count });
  }
}
function json(o, status = 200) {
  return new Response(JSON.stringify(o), { status, headers: { 'content-type': 'application/json' } });
}
