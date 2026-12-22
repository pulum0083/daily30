# 하이퍼리퀴드 24시간 선물의 전날 정규장 마감 대비 등락을 모은다 — 코스피 시초가 예측의 1순위 신호(§103)
"""코스피 아침 잡에서 fetch_data 다음에 돈다.
  data/latest_kospi.json 의 night_futures   예측·검증·화면이 모두 여기서 읽는다(leading_signal.night_moves)
  data/hl_signals.json                      기록용 — briefings.json 예측 행의 `hl`로 옮긴다
네 종목이 다 모이지 않으면 예측은 미국장 식으로 돌아가고 관리자에게 알린다.
"""
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kr_official_closes import session_close_hhmm  # noqa: E402
from leading_signal import NIGHT_COINS as COINS, night_moves  # noqa: E402
from session_label import prev_kospi_session  # noqa: E402

KST = timezone(timedelta(hours=9))
OUT = Path(__file__).resolve().parent.parent / "data" / "hl_signals.json"
LATEST = OUT.with_name("latest_kospi.json")
CUTOFF_HOUR = 8           # 이 시각 뒤에 다시 돌려도 08:00까지의 값만 쓴다 — 오늘 장이 이미 반영된 값을 예측에 넣지 않는다
STALE_SEC = 3 * 3600      # 마지막 체결봉이 이보다 오래됐으면 '지금 값'으로 치지 않는다


def _candles(coin: str, start_ms: int, end_ms: int) -> list:
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": f"xyz:{coin}", "interval": "15m",
                                                         "startTime": start_ms, "endTime": end_ms}}).encode()
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body,
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=15))


def move_pct(candles: list, base_ts: float, now_ts: float):
    """base_ts에 끝난 15분봉 대비 가장 최근 봉 등락(%). 어느 쪽 봉이든 없거나 오래됐으면 None."""
    rows = sorted((c["t"] / 1000, float(c["c"])) for c in candles)
    base = [c for t, c in rows if t + 900 <= base_ts and base_ts - (t + 900) < STALE_SEC]
    now = [(t, c) for t, c in rows if t <= now_ts and now_ts - t < STALE_SEC]
    if not base or not now:
        return None
    return round((now[-1][1] / base[-1] - 1) * 100, 3)


def collect(today: date, now_ts: float, fetch=_candles) -> dict:
    prev = prev_kospi_session(today)
    if prev is None:
        return {}
    close = session_close_hhmm(prev.strftime("%Y%m%d"))        # 보통 1530, 수능일 1630
    base_ts = datetime(prev.year, prev.month, prev.day, int(close[:2]), int(close[2:]), tzinfo=KST).timestamp()
    now_ts = min(now_ts, datetime(today.year, today.month, today.day, CUTOFF_HOUR, tzinfo=KST).timestamp())
    moves = {}
    for coin in COINS:
        try:
            v = move_pct(fetch(coin, int((base_ts - 3600) * 1000), int(now_ts * 1000)), base_ts, now_ts)
        except Exception as e:
            print(f"[hl_signals] {coin} 조회 실패: {e}", file=sys.stderr)
            continue
        if v is not None:
            moves[coin] = v
    return moves


def put_into_latest(moves: dict, now: datetime) -> bool:
    """오늘 만든 latest_kospi.json에만 넣는다 — 낡은 파일에 오늘 값을 섞지 않는다."""
    try:
        d = json.loads(LATEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if str(d.get("generated_at", ""))[:10] != now.strftime("%Y-%m-%d"):
        print("[hl_signals] latest_kospi.json이 오늘 것이 아니라 넣지 않는다", file=sys.stderr)
        return False
    d["night_futures"] = {"asof": now.isoformat(timespec="seconds"), "moves": moves}
    LATEST.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def main():
    now = datetime.now(KST)
    moves = collect(now.date(), now.timestamp())
    OUT.write_text(json.dumps({"date": now.strftime("%Y-%m-%d"), "generated_at": now.isoformat(timespec="seconds"),
                               "moves": moves}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[hl_signals] {moves}")
    put_into_latest(moves, now)
    if night_moves({"night_futures": {"moves": moves}}) is None:
        from send_telegram import send_admin_alert
        send_admin_alert(f"⚠️ 코스피 예측: 밤사이 선물 네 개를 다 받지 못해 오늘은 미국장 식으로 계산합니다.\n받은 값: {moves or '없음'}")


if __name__ == "__main__":
    main()
