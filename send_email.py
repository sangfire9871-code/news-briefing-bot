"""Send daily morning news briefing email via SMTP (Gmail compatible)."""

from __future__ import annotations

import html
import json
import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List

from config import CATEGORY_ORDER

DEFAULT_DASHBOARD_URL = "https://sangfire9871-code.github.io/news-briefing-bot/"


def _configure_console_utf8() -> None:
    if sys.platform == "win32":
        for stream_name in ("stdout", "stderr"):
            stream = getattr(sys, stream_name, None)
            if stream and hasattr(stream, "reconfigure"):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except Exception:
                    pass


def _build_plain_text(briefing: Dict[str, Any], dashboard_url: str) -> str:
    lines: List[str] = [
        f"[모닝 뉴스 브리핑] {briefing['display_date']} ({briefing['updated_time']})",
        f"웹 대시보드: {dashboard_url}",
        "",
        "=== 분야별 핵심 TOP 1 ===",
    ]
    for cat_key in CATEGORY_ORDER:
        cat = briefing["categories"][cat_key]
        articles = cat.get("articles", [])
        if articles:
            top = articles[0]
            lines.append(f"- [{cat['name']}] {top['title']} ({top['source']})")
        else:
            lines.append(f"- [{cat['name']}] 신규 기사 없음")

    lines.append("")
    lines.append("=== 전체 선별 기사 (분야별 TOP 5) ===")
    for cat_key in CATEGORY_ORDER:
        cat = briefing["categories"][cat_key]
        lines.append(f"\n[{cat['badge_label']}]")
        for art in cat.get("articles", []):
            lines.append(f"{art['rank']}. {art['title']} ({art['source']})")
            for s in art.get("summary_lines", [])[:2]:
                lines.append(f"   • {s}")
            lines.append(f"   원문: {art['link']}")

    return "\n".join(lines)


def _build_html_body(briefing: Dict[str, Any], dashboard_url: str) -> str:
    esc = html.escape
    highlight_rows: List[str] = []
    category_blocks: List[str] = []

    badge_colors = {
        "construction": ("#c2410c", "#fff7ed"),
        "tech": ("#4338ca", "#eef2ff"),
        "economy": ("#047857", "#ecfdf5"),
    }

    for cat_key in CATEGORY_ORDER:
        cat = briefing["categories"][cat_key]
        fg, bg = badge_colors.get(cat_key, ("#1d4ed8", "#eff6ff"))
        articles = cat.get("articles", [])

        if articles:
            top = articles[0]
            highlight_rows.append(
                f"<tr>"
                f"<td style='padding:6px 0;vertical-align:top;width:64px;'>"
                f"<span style='display:inline-block;padding:2px 8px;border-radius:999px;"
                f"font-size:12px;font-weight:700;color:{fg};background:{bg};'>{esc(cat['name'])}</span>"
                f"</td>"
                f"<td style='padding:6px 0 6px 8px;font-size:14px;color:#111827;'>"
                f"<a href='{esc(top['link'])}' style='color:#111827;text-decoration:none;font-weight:600;'>"
                f"{esc(top['title'])}</a> "
                f"<span style='color:#6b7280;font-size:12px;'>({esc(top['source'])})</span>"
                f"</td></tr>"
            )

        cards_html: List[str] = []
        for art in articles:
            summary_items = "".join(
                f"<li style='margin:4px 0;color:#374151;font-size:13.5px;line-height:1.55;'>{esc(ln)}</li>"
                for ln in art.get("summary_lines", [])[:2]
            )
            cards_html.append(
                f"<div style='background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;"
                f"padding:14px 16px;margin-bottom:10px;'>"
                f"<div style='font-size:12px;color:#6b7280;margin-bottom:6px;'>"
                f"<strong style='color:{fg};'>TOP {art['rank']}</strong> · {esc(art['source'])} · {esc(art['published_display'])}"
                f"</div>"
                f"<a href='{esc(art['link'])}' style='display:block;font-size:15.5px;font-weight:700;"
                f"color:#111827;text-decoration:none;line-height:1.4;margin-bottom:8px;'>{esc(art['title'])}</a>"
                f"<ul style='margin:0;padding-left:18px;'>{summary_items}</ul>"
                f"</div>"
            )

        if not cards_html:
            cards_html.append("<p style='color:#6b7280;font-size:13px;'>최근 24시간 내 신규 기사가 없습니다.</p>")

        category_blocks.append(
            f"<h2 style='font-size:16px;font-weight:800;color:#111827;margin:24px 0 10px;"
            f"padding-bottom:6px;border-bottom:2px solid {fg};'>{esc(cat['badge_label'])}</h2>"
            + "".join(cards_html)
        )

    return f"""<!DOCTYPE html>
<html lang="ko">
<body style="margin:0;padding:0;background:#f3f4f6;font-family:-apple-system,BlinkMacSystemFont,'Malgun Gothic','Segoe UI',sans-serif;">
  <div style="max-width:680px;margin:24px auto;padding:0 14px;">
    <div style="background:linear-gradient(135deg,#1e3a8a,#2563eb);color:#ffffff;border-radius:16px;padding:22px 24px;margin-bottom:16px;">
      <div style="font-size:12px;font-weight:700;letter-spacing:0.06em;opacity:0.85;">DAILY MORNING BRIEFING</div>
      <h1 style="margin:6px 0 8px;font-size:22px;font-weight:800;">{esc(briefing['display_date'])} 모닝 브리핑</h1>
      <p style="margin:0 0 14px;font-size:13.5px;opacity:0.9;">
        건설 · 기술(IT/AI) · 경제 분야 최신 뉴스 {briefing['stats']['selected_total']}건 ({esc(briefing['updated_time'])})
      </p>
      <a href="{esc(dashboard_url)}" style="display:inline-block;background:#ffffff;color:#1d4ed8;font-size:13px;font-weight:700;padding:9px 16px;border-radius:8px;text-decoration:none;">
        웹 대시보드에서 보기 →
      </a>
    </div>

    <div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;padding:16px 18px;margin-bottom:16px;">
      <div style="font-size:13px;font-weight:800;color:#1d4ed8;margin-bottom:8px;">오늘의 분야별 핵심 이슈</div>
      <table style="width:100%;border-collapse:collapse;">
        {''.join(highlight_rows)}
      </table>
    </div>

    {''.join(category_blocks)}

    <p style="text-align:center;font-size:12px;color:#6b7280;margin:24px 0;">
      Morning News Briefing Bot · <a href="{esc(dashboard_url)}" style="color:#2563eb;">대시보드 바로가기</a>
    </p>
  </div>
</body>
</html>"""


def send_briefing_email(data_path: Path) -> int:
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    if not smtp_user or not smtp_pass:
        print("[알림 건너뜀] SMTP_USER 또는 SMTP_PASS 환경변수가 설정되지 않았습니다.")
        return 0

    if not data_path.exists():
        print(f"[오류] 브리핑 데이터 파일이 없습니다: {data_path}")
        return 1

    briefing = json.loads(data_path.read_text(encoding="utf-8"))
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    smtp_port = int(os.environ.get("SMTP_PORT", "465").strip() or "465")
    email_to_raw = os.environ.get("EMAIL_TO", "").strip() or smtp_user
    recipients = [addr.strip() for addr in email_to_raw.split(",") if addr.strip()]
    dashboard_url = os.environ.get("DASHBOARD_URL", DEFAULT_DASHBOARD_URL).strip() or DEFAULT_DASHBOARD_URL

    msg = EmailMessage()
    msg["Subject"] = f"[모닝 브리핑] {briefing['display_date']} 건설·기술·경제 핵심 뉴스"
    msg["From"] = f"Morning News Bot <{smtp_user}>"
    msg["To"] = ", ".join(recipients)
    msg.set_content(_build_plain_text(briefing, dashboard_url))
    msg.add_alternative(_build_html_body(briefing, dashboard_url), subtype="html")

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

    print(f"[이메일 발송 완료] 수신자: {', '.join(recipients)}")
    return 0


def main() -> int:
    _configure_console_utf8()
    base_dir = Path(__file__).resolve().parent
    return send_briefing_email(base_dir / "data" / "latest.json")


if __name__ == "__main__":
    raise SystemExit(main())
