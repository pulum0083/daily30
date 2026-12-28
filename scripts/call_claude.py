#!/usr/bin/env python3
"""
Claude에게 브리핑 분석을 요청하고 JSON만 받는다(HTML은 generate_html.py가 만든다).

모델은 Sonnet 5.6, 막히면 마지막 시도에서 Sonnet 5로 돌아간다(ask_claude). 프롬프트 캐시는 쓰지 않는다 —
브리핑마다 시스템 프롬프트가 다르고 5분 안에 다시 부르는 일이 드물어 저장 할증만 냈다(2026-12-22).

Usage:
    python3 scripts/call_claude.py --type kospi [--date 2026-04-14]
    python3 scripts/call_claude.py --type us
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parent))
# 역할별 모듈로 나눈 정의 — 원래 이름(call_claude.X)으로도 그대로 읽힌다.
from claude_common import (  # noqa: F401
    BASE_DIR, DATA_DIR, GURU_QUOTES_FILE, QUOTE_TODAY_FILE, KST, load_config,
)
from claude_prompts import (  # noqa: F401
    FORMAT_POOL, FORMAT_WEIGHTS, FORMAT_POOL_CLOSE, FORMAT_WEIGHTS_CLOSE, SECTOR_POOL, SECTOR_BY_KEY,
    HEADLINE_CRAFT, KOSPI_SYSTEM_PROMPT, US_SYSTEM_PROMPT, KOSPI_CLOSE_SYSTEM_PROMPT,
)
from prompt_directives import (  # noqa: F401
    _investor_to_eok, _us_news_session_directive, _session_label_directive, _index_position_directive, _officeholder_directive, _title_variety_directive, warn_semi_title, _us_session_log_directive,
    _calendar_tense_directive, _event_when_directive, _after_hours_directive,
)
from analysis_history import (  # noqa: F401
    load_sector_history, save_sector_to_history, build_sector_avoidance_hint,
    pick_sector, _hl_snapshot, _signal_snapshot, _direction_from_pct, save_prediction_to_briefings,
    build_calibration_hint,
)
from telegram_messages import (  # noqa: F401
    get_web_base_url, _today_kospi_prediction, _cumulative_kospi_accuracy, _ma5_telegram_lines, _sp500_lines, _nasdaq_change_lines,
    save_telegram_message, save_closing_telegram_message,
)
import us_session_map  # noqa: E402


def get_anthropic_api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        cfg = load_config()
        key = cfg.get("anthropic", {}).get("api_key", "")
    if not key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY not set. "
            "Set the environment variable or add anthropic.api_key to config.json"
        )
    return key


def load_market_data(briefing_type: str) -> dict:
    path = DATA_DIR / f"latest_{briefing_type}.json"
    if not path.exists():
        raise FileNotFoundError(f"Market data not found: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_news_summary(briefing_type: str) -> dict:
    path = DATA_DIR / f"news_summary_{briefing_type}.json"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    today = datetime.now(KST).strftime("%Y-%m-%d")
    generated = data.get("generated_at", "")[:10]
    if generated != today:
        print(f"[call_claude] 뉴스 파일 날짜 불일치 ({generated} ≠ {today}) — 무시", file=sys.stderr)
        return {}
    return data


def save_analysis(briefing_type: str, analysis: dict) -> None:
    path = DATA_DIR / f"analysis_{briefing_type}.json"
    analysis["generated_at"] = datetime.now(KST).isoformat()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)
    print(f"[call_claude] Saved → {path}")


def extract_json(text: str) -> dict:
    """Parse JSON from Claude's response, stripping any accidental markdown fences or trailing text."""
    text = text.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        text = text.strip()
    # Extract only the JSON object (first { ... matching }) to handle trailing text
    start = text.find("{")
    if start != -1:
        depth = 0
        in_str = False
        escape = False
        for i, ch in enumerate(text[start:], start):
            if escape:
                escape = False
                continue
            if ch == "\\" and in_str:
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        text = text[start:i + 1]
                        break
    data = json.loads(text)

    # Guarantee up_pct + down_pct == 100
    pred = data.get("prediction", {})
    up = pred.get("up_pct", 50)
    dn = pred.get("down_pct", 50)
    if up + dn != 100:
        print(f"[call_claude] WARNING: up_pct({up}) + down_pct({dn}) = {up+dn}, normalizing down_pct to {100-up}")
        pred["down_pct"] = 100 - up
        data["prediction"] = pred

    return data


# ─────────────────────────────────────────────────────────────────────────────
# Core: Call Claude API
# ─────────────────────────────────────────────────────────────────────────────
MODEL = "claude-sonnet-5-6"
FALLBACK_MODEL = "claude-sonnet-5"      # 새 모델이 요청을 거절하거나 세 번째 시도까지 온 날의 대신 — 브리핑이 통째로 빠지지 않게


def compact_json(data) -> str:
    """프롬프트에 넣을 JSON — 줄바꿈·들여쓰기와 화면 그래프용 숫자 배열(*sparkline*)을 뺀다. 분석에 쓰는 값은 그대로다."""
    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if "sparkline" not in str(k)}
        return [strip(v) for v in o] if isinstance(o, list) else o
    return json.dumps(strip(data), ensure_ascii=False, separators=(",", ":"))


def ask_claude(system_prompt: str, user_content: str) -> dict:
    """분석 JSON을 받아 온다. 새 모델로 두 번, 그래도 안 되면 이전 모델로 한 번."""
    client = anthropic.Anthropic(api_key=get_anthropic_api_key())
    last_error: Exception | None = None
    skip_new = False
    for attempt, model in enumerate((MODEL, MODEL, FALLBACK_MODEL)):
        if skip_new and model == MODEL:
            continue
        if attempt > 0:
            print(f"[call_claude] 재시도 {attempt}/2 ({model}) — {last_error}")
        # 5.6은 생각하기를 끌 수 없어 effort로만 줄인다. 이전 모델은 예전 설정 그대로 부른다.
        extra = {"output_config": {"effort": "low"}} if model == MODEL else {"thinking": {"type": "disabled"}}
        try:
            response = client.messages.create(
                model=model,
                # 2026-09-04 사고: 4096에서 응답이 잘려 JSON 파싱이 3회 모두 실패했다. 상한을 올려도 실제 출력이
                # 늘지는 않는다. 5.6은 생각한 양도 이 상한에 들어간다.
                max_tokens=16000,
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}],
                **extra,
            )
        except anthropic.APIError as e:
            if model == FALLBACK_MODEL:
                raise                       # 크레딧 소진·키 오류는 이전 모델도 같다 — 그대로 올려 관리자에게 알린다(§40)
            last_error, skip_new = e, True
            continue

        usage = response.usage
        print(f"[call_claude] {model} — Input: {usage.input_tokens}, Output: {usage.output_tokens} tokens")
        try:
            # 잘림은 JSON 파싱 오류로 위장돼 원인 파악을 늦춘다 — 먼저 명시적으로 잡는다.
            if getattr(response, "stop_reason", None) == "max_tokens":
                raise ValueError(f"Claude 응답이 max_tokens에서 잘렸습니다 (출력 {usage.output_tokens} 토큰)")
            text = next((b.text for b in response.content if b.type == "text"), "")
            if response.stop_reason == "refusal" or not text:
                raise ValueError(f"Claude가 답을 주지 않았습니다 (stop_reason={response.stop_reason})")
            return extract_json(text)
        except (KeyError, ValueError) as e:      # json.JSONDecodeError는 ValueError다
            print(f"[call_claude] ERROR calling Claude API: {e}")
            last_error = e
    raise RuntimeError(f"Claude API 3회 모두 실패: {last_error}")


def call_claude(briefing_type: str, date_str: str, force_direction: str | None = None) -> dict:
    system_prompt = KOSPI_SYSTEM_PROMPT if briefing_type == "kospi" else US_SYSTEM_PROMPT

    market_data = load_market_data(briefing_type)
    news_summary = load_news_summary(briefing_type)

    # Pass only what's needed for analysis — exclude heavy market_data_js (sidebar only)
    analysis_data = {
        k: v for k, v in market_data.items()
        if k not in ("market_data_js",)  # sidebar data not needed for analysis
    }
    # 환율: 네이버 실시간 API 1순위, 실패 시 market_data_js 폴백.
    # yfinance USDKRW=X는 주말·공휴일 공백 문제가 있어 네이버를 우선 사용한다.
    from fetch_data import fetch_naver_usdkrw
    usdkrw = fetch_naver_usdkrw()
    if not usdkrw.get("price"):
        usd_data = (market_data.get("market_data_js") or {}).get("usd") or {}
        if usd_data.get("price"):
            usdkrw = {"price": usd_data["price"], "change_pct": usd_data.get("change_pct")}
    if usdkrw.get("price"):
        analysis_data["usdkrw"] = usdkrw
        _fx_chg = usdkrw.get("change_pct")
        print(f"[call_claude] usdkrw = {usdkrw['price']}원 "
              f"({f'{_fx_chg:+.2f}%' if _fx_chg is not None else '등락률 없음'})")
    if briefing_type == "kospi" and analysis_data.get("investor_trading"):
        analysis_data["investor_trading"] = _investor_to_eok(analysis_data["investor_trading"])
    user_content = f"오늘 날짜: {date_str}\n\n"
    user_content += _session_label_directive(date_str, briefing_type, news_summary)
    user_content += _calendar_tense_directive(analysis_data)
    user_content += _event_when_directive(date_str, analysis_data)
    user_content += _index_position_directive(analysis_data)
    user_content += _officeholder_directive()
    user_content += _title_variety_directive(date_str, briefing_type)
    try:   # 실제 기준금리·마지막 결정 방향 — 'FOMC 금리 인하 폭' 같은 지어낸 방향을 막는다(2026-12-09 점검)
        import gate_fed
        user_content += gate_fed.fed_directive(gate_fed.fed_state())
    except Exception as e:
        print(f"[call_claude] 기준금리 지시 생략: {e}", file=sys.stderr)
    if briefing_type == "kospi":
        user_content += _us_session_log_directive(date_str, analysis_data)
        user_content += _after_hours_directive(analysis_data)
        user_content += us_session_map.directive((analysis_data or {}).get("us_session_map"))   # 지수 뒤 자금 이동(2026-11-19)
    if briefing_type == "us":   # 정규장 전 흐름 두 구간 — '프리마켓'이 어느 구간인지 섞지 않게(2026-12-09)
        import us_premarket_flow
        user_content += us_premarket_flow.directive(us_premarket_flow.load(date_str))
    user_content += f"시장 데이터:\n{compact_json(analysis_data)}\n\n"
    if news_summary:
        user_content += f"뉴스 요약:\n{compact_json(news_summary)}\n"

    # 선행신호 방향 prior 주입 — SOX·선물 등 market_data_js 누락 신호도 함께 전달
    if briefing_type == "kospi":
        from leading_signal import compute_prior, format_prior_for_prompt
        prior = compute_prior(market_data)
        user_content += format_prior_for_prompt(prior)
        print(f"[call_claude] Leading-signal prior: {prior['direction']} ({prior['strength']}, 상승 {prior['up_pct']}%, {prior['source']})")
        # 자기 실적 캘리브레이션 표 — up_pct가 실현 분포와 무관하게 표류하는 것을 막는다
        calib = build_calibration_hint("kospi")
        if calib:
            user_content += calib
            print("[call_claude] 캘리브레이션 표 주입됨")
    elif briefing_type == "us":
        # 미국은 프리마켓 선물·SOX·VIX 기반 advisory prior (방향 강제 없음)
        from leading_signal import compute_prior_us, format_prior_for_prompt_us
        prior = compute_prior_us(market_data)
        user_content += format_prior_for_prompt_us(prior)
        print(f"[call_claude] Leading-signal prior (US): {prior['direction']} ({prior['strength']}, score {prior['score']})")

    # 검증게이트 오버라이드 재생성용 — 방향 강제 (validate_analysis가 --force-direction으로 재호출). 코스피 전용.
    if force_direction and briefing_type == "kospi":
        user_content += (
            f"\n## ⛔ 방향 강제 지시 (필수)\n"
            f"이번 브리핑의 `prediction.direction`은 반드시 **{force_direction}**로 한다. "
            f"reasons·reason_title·todays_view 등 모든 본문을 이 방향과 일관되게 작성한다. "
            f"선행신호 prior가 전일 국내 등락보다 우선한다는 판단에 따른 강제다.\n"
        )
        print(f"[call_claude] ⛔ force_direction = {force_direction}")

    # 휴장 직후 컨텍스트 — 한국 단독 휴장 다음날엔 EWY보다 아시아 지역 지수가 우선 시그널
    if briefing_type == "kospi" and analysis_data.get("post_holiday_catchup"):
        user_content += (
            "\n## ⚠️ 휴장 직후 컨텍스트 (post-holiday catch-up)\n"
            "어제는 한국 증시만 단독 휴장이었고 미국·아시아 주요 시장은 거래되었어요. "
            "이런 날은 EWY가 한국 갭 방향의 후행 지표가 될 수 있어요 "
            "(EWY는 미국 거래시간 sentiment를 반영하므로 한국 휴장과 무관하게 움직임).\n"
            "**우선순위 조정**:\n"
            "1. asia_regional(닛케이·항셍·상해·대만)이 모두 강세였다면 코스피 갭 상승 catch-up 가능성 우선 고려\n"
            "2. EWY 약세와 asia_regional 강세가 충돌하면 confidence를 보수적으로(50~60%대)로 설정\n"
            "3. reasons에 🌏 아시아 동조 흐름을 반드시 포함 (catch-up 효과 설명)\n"
        )
        print("[call_claude] Post-holiday catch-up context injected")

    # 코스피 근거 형식은 split 하나로 고정 — 3단 구조(§63)에서 형식별 본문은 화면에 나오지 않는다(2026-10-26).
    # 형식 로테이션·하단 심층 섹션 지시는 지웠다. analysis_format 값은 §34 형식↔본문 게이트가 계속 읽는다.
    chosen_format = "split" if briefing_type == "kospi" else None

    print(f"[call_claude] Calling Claude API (type={briefing_type}, date={date_str})")
    print(f"[call_claude] User message: ~{len(user_content)//4} tokens estimated")

    analysis = ask_claude(system_prompt, user_content)
    warn_semi_title(date_str, briefing_type, analysis)

    # 상승 모멘텀 종목(LLM 픽)은 코스피 2026-10-25·미국 2026-10-26에 뺐다 — 그 자리는 월봉 5개월선 안착 종목(결정론).
    # 프롬프트에서 지웠어도 모델이 습관처럼 내보내면 검증·렌더 어디에도 실리지 않게 여기서 버린다.
    if briefing_type in ("kospi", "us") and analysis.pop("stock_picks", None) is not None:
        print(f"[call_claude] {briefing_type} 응답의 stock_picks 무시(코너 제거됨)")

    # 브리핑 형식 강제 주입 — kospi 전용(US는 형식 없음)
    if chosen_format:
        analysis["analysis_format"] = chosen_format

    # 채점 기준 스탬프 — 코스피 예측은 시초가 방향이다(§57). 스냅샷·briefings.json·화면 라벨이 이 값을 따른다.
    if briefing_type == "kospi" and isinstance(analysis.get("prediction"), dict):
        from prediction_basis import OPEN as _BASIS_OPEN
        analysis["prediction"]["basis"] = _BASIS_OPEN

    # sector_focus가 채워졌으면(직접 선택 또는 us 폴백) 검증·보정 후 로테이션 이력 저장
    if briefing_type == "kospi" and analysis.get("sector_focus"):
        recent_keys = [
            h.get("sector_key")
            for h in load_sector_history("kospi")
            if h.get("date") != date_str
        ][:5]
        analysis["sector_focus"] = pick_sector(analysis.get("sector_focus"), recent_keys)
        save_sector_to_history("kospi", date_str, analysis["sector_focus"]["sector_key"])
        print(f"[call_claude] Sector focus → {analysis['sector_focus']['sector_key']}")

    return analysis


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def _save_todays_quote(date_str: str) -> None:
    """오늘 코스피 브리핑에 쓸 구루 명언을 하나 뽑아 quote_today.json에 저장한다.

    텔레그램(send_telegram.pick_quote)이 발송 직전 이 파일을 읽어 같은 명언을 쓴다
    — 웹·텔레그램이 같은 날 서로 다른 명언을 보여주지 않도록 뽑는 시점을 여기로 당긴다.
    실패해도 조용히 넘어간다(명언은 위로 카드의 부가 요소라 §0 실측 게이트 대상이 아님).
    """
    if not GURU_QUOTES_FILE.exists():
        return
    try:
        with open(GURU_QUOTES_FILE, encoding="utf-8") as f:
            quotes = json.load(f)
        if not quotes:
            return
        item = random.choice(quotes)
        with open(QUOTE_TODAY_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {"date": date_str, "quote": item["quote"], "author": item["author"]},
                f, ensure_ascii=False, indent=2,
            )
    except Exception:
        return


def render_outputs(briefing_type: str, date_str: str, analysis: dict, no_html: bool = False, force: bool = False) -> None:
    """교정된 analysis로 텔레그램 메시지(txt)와 HTML을 생성한다 (API 호출 없음).

    검증 게이트(validate_analysis) 이후에 호출돼야 교정값이 출력물에 반영된다.
    """
    if briefing_type == "kospi":
        _save_todays_quote(date_str)

    if briefing_type == "kospi-close":
        data_file = DATA_DIR / "latest_kospi_close.json"
        with open(data_file, encoding="utf-8") as f:
            market_data = json.load(f)
        save_closing_telegram_message(date_str, analysis, market_data)
        gen_type = "kospi-close"
    else:
        save_telegram_message(briefing_type, date_str, analysis)
        gen_type = briefing_type
        data_file = DATA_DIR / f"latest_{briefing_type}.json"

    if no_html:
        return
    html_script = BASE_DIR / "scripts" / "generate_html.py"
    cmd = [
        sys.executable, str(html_script),
        "--type", gen_type,
        "--data-file", str(data_file),
        "--date", date_str,
    ]
    if force:
        cmd.append("--force")
    print(f"[call_claude] Generating HTML: {' '.join(cmd)}")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("[call_claude] ERROR: HTML generation failed — aborting", file=sys.stderr)
        sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# API 호출 실패 알림
# ─────────────────────────────────────────────────────────────────────────────
# 2026-08-31 사고: 크레딧 소진으로 마감 브리핑이 죽었는데 아무에게도 알림이 가지
# 않았다. 잡은 failure로 끝났지만 GHA는 아무도 안 보고 있어서, 사용자가 몇 시간 뒤
# 직접 발견했다. 발행이 통째로 멈추는 실패는 반드시 사람에게 도달해야 한다(§32).
_API_FAIL_HINTS = (
    ("credit balance", "Anthropic 크레딧 소진 — Console → Plans & Billing에서 충전해야 합니다. "
                       "충전 전까지 모든 브리핑이 같은 이유로 실패합니다."),
    ("authentication", "ANTHROPIC_API_KEY 인증 실패 — 키가 만료·회수됐는지 확인하세요."),
    ("permission", "API 키 권한 부족 — 키 스코프를 확인하세요."),
    ("rate limit", "레이트 리밋 — 잠시 뒤 재실행하면 풀릴 수 있습니다."),
)


def alert_api_failure(briefing_type: str, date_str: str, err: Exception) -> None:
    """Claude API 호출 실패를 관리자 텔레그램으로 알린다. 절대 예외를 올리지 않는다."""
    try:
        text = str(err)
        low = text.lower()
        hint = next((h for k, h in _API_FAIL_HINTS if k in low), "")
        lines = [
            "🚨 브리핑 발행 실패 — Claude API 호출 오류",
            f"종류: {briefing_type} / {date_str}",
        ]
        if hint:
            lines.append(f"원인: {hint}")
        lines.append(f"오류: {text[:400]}")
        # 평문으로 보낸다 — 오류 문자열에 <> 가 섞여도 서식 때문에 알림이 죽지 않게(§37).
        from send_telegram import send_admin_alert
        send_admin_alert("\n".join(lines))
    except Exception as e:
        # 알림 실패가 원래 오류를 가리면 안 된다.
        print(f"[call_claude] 관리자 알림 실패: {e}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="Call Claude API")
    parser.add_argument("--type", choices=["kospi", "us", "kospi-close"], required=True)
    parser.add_argument("--date", default=None, help="Date string (YYYY-MM-DD)")
    parser.add_argument(
        "--no-html", action="store_true",
        help="Skip HTML generation (useful for testing)"
    )
    parser.add_argument(
        "--render", action="store_true",
        help="API 호출 없이 기존(교정된) analysis_*.json으로 텔레그램 txt·HTML만 재생성"
    )
    parser.add_argument(
        "--force-direction", default=None,
        help="prediction.direction 강제 (검증게이트 오버라이드 재생성용)",
    )
    parser.add_argument(
        "--force-refresh", action="store_true",
        help="같은 날짜에 이미 발행된 analysis_snapshot.json이 있어도 무시하고 최신 분석으로 강제 재생성 (의도적 정정 재실행용)",
    )
    args = parser.parse_args()

    date_str = args.date or datetime.now(KST).strftime("%Y-%m-%d")

    # ── 재렌더 모드: 검증 게이트 이후 교정된 analysis로 출력물만 재생성 ──
    if args.render:
        analysis_path = DATA_DIR / f"analysis_{args.type}.json"
        if not analysis_path.exists():
            print(f"[call_claude] ERROR: {analysis_path} 없음 — --render 불가", file=sys.stderr)
            sys.exit(1)
        with open(analysis_path, encoding="utf-8") as f:
            analysis = json.load(f)
        # validate 통과 후 교정된 analysis로 briefings.json 기록.
        # kospi-close는 prediction이 없다. 미국은 2026-07-14 탈퇴했다가 2026-11-03 다시 채점한다.
        if args.type in ("kospi", "us"):
            save_prediction_to_briefings(args.type, date_str, analysis)
        render_outputs(args.type, date_str, analysis, no_html=args.no_html, force=args.force_refresh)
        print(f"[call_claude] Render-only done (type={args.type})")
        return

    # ── KOSPI 마감 시황 흐름 ──
    if args.type == "kospi-close":
        try:
            analysis = call_claude_closing(date_str)
        except Exception as e:
            print(f"[call_claude] ERROR: {e}", file=sys.stderr)
            alert_api_failure("kospi-close", date_str, e)
            sys.exit(1)

        save_analysis("kospi-close", analysis)
        render_outputs("kospi-close", date_str, analysis, no_html=args.no_html, force=args.force_refresh)
        print(f"[call_claude] Done. market_title={analysis.get('market_title', '')}")
        return

    # ── 기존 kospi / us 흐름 ──
    try:
        analysis = call_claude(args.type, date_str, force_direction=args.force_direction)
    except Exception as e:
        print(f"[call_claude] ERROR calling Claude API: {e}", file=sys.stderr)
        alert_api_failure(args.type, date_str, e)
        sys.exit(1)

    save_analysis(args.type, analysis)
    render_outputs(args.type, date_str, analysis, no_html=args.no_html, force=args.force_refresh)

    print(f"[call_claude] Done. direction={analysis.get('prediction', {}).get('direction')}")


def call_claude_closing(date_str: str) -> dict:
    """KOSPI 마감 시황 분석을 Claude에게 요청한다."""
    data_file = DATA_DIR / "latest_kospi_close.json"
    if not data_file.exists():
        raise FileNotFoundError(f"마감 데이터 없음: {data_file}")
    with open(data_file, encoding="utf-8") as f:
        market_data = json.load(f)

    # investor_trading.net은 백만원 단위로 저장됨 → Claude 프롬프트용으로만 억원 변환
    import copy
    claude_data = copy.deepcopy(market_data)
    it = claude_data.get("investor_trading", {})
    if it:
        claude_data["investor_trading"] = _investor_to_eok(it)
    else:
        # 수급 데이터 미수집 시 Claude가 추정 수치를 생성하지 않도록 명시
        claude_data["_investor_trading_note"] = (
            "수급 데이터 미수집 — 타이틀·dek·brief_lines에서 외국인·기관·개인 수급 수치를 언급하거나 추정하지 말 것"
        )

    user_content = f"오늘 날짜: {date_str}\n\n"
    user_content += _title_variety_directive(date_str, "kospi-close")
    user_content += f"마감 데이터:\n{compact_json(claude_data)}\n"

    news_summary = load_news_summary("kospi-close")
    if news_summary:
        user_content += f"\n뉴스 요약:\n{compact_json(news_summary)}\n"

    chosen_format = FORMAT_POOL_CLOSE[0]   # 세 줄 요약 고정(2026-10-29)
    print(f"[call_claude] Selected format: {chosen_format}")

    print(f"[call_claude] Calling Claude for kospi-close (date={date_str})")
    print(f"[call_claude] User message: ~{len(user_content)//4} tokens estimated")

    analysis = ask_claude(KOSPI_CLOSE_SYSTEM_PROMPT, user_content)
    warn_semi_title(date_str, "kospi-close", analysis)
    analysis["analysis_format"] = chosen_format
    return analysis


if __name__ == "__main__":
    main()
