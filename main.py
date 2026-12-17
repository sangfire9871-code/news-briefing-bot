"""Morning News Briefing Bot — CLI Entry Point."""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from collector import collect_news
from config import CATEGORY_ORDER, DEFAULT_MAX_AGE_HOURS, TOP_N_PER_CATEGORY
from exporter import export_html_dashboard, export_json, export_markdown


def _configure_console_utf8() -> None:
    """Ensure Korean characters print cleanly on Windows consoles."""
    if sys.platform == "win32":
        for stream_name in ("stdout", "stderr"):
            stream = getattr(sys, stream_name, None)
            if stream and hasattr(stream, "reconfigure"):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except Exception:
                    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="건설·기술(IT/AI)·경제 최신 뉴스 모니터링 및 모닝 브리핑 생성 봇"
    )
    parser.add_argument(
        "--hours",
        type=int,
        default=DEFAULT_MAX_AGE_HOURS,
        help=f"수집할 최신 기사 범위(시간, 기본값: {DEFAULT_MAX_AGE_HOURS})",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=TOP_N_PER_CATEGORY,
        help=f"카테고리별 상위 기사 수(기본값: {TOP_N_PER_CATEGORY})",
    )
    parser.add_argument(
        "--ignore-history",
        action="store_true",
        help="history.json 중복 필터를 무시하고 새로 수집합니다.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="history.json에 저장하지 않고 테스트 실행합니다.",
    )
    return parser.parse_args()


def main() -> int:
    _configure_console_utf8()
    args = parse_args()

    base_dir = Path(__file__).resolve().parent
    history_path = base_dir / "history.json"
    reports_dir = base_dir / "reports"
    data_path = base_dir / "data" / "latest.json"
    html_path = base_dir / "index.html"

    print("=" * 64)
    print("  Morning News Briefing Bot — RSS 뉴스 수집 시작")
    print("=" * 64)

    briefing = collect_news(
        history_path=history_path,
        max_age_hours=args.hours,
        top_n=args.top,
        ignore_history=args.ignore_history,
        save_to_history=not args.dry_run,
    )

    stats = briefing["stats"]
    print(
        f"[수집 완료] RSS {stats['feeds_ok']}/{stats['feeds_total']}개 정상 | "
        f"원본 {stats['raw_entries']}건 스캔 | "
        f"중복 제외 {stats['skipped_history']}건 | "
        f"24h 초과 제외 {stats['skipped_old']}건"
    )

    failed_feeds = [f for f in briefing["feed_stats"] if f["status"] != "ok"]
    if failed_feeds:
        print("[주의] 일부 RSS 피드 접속 실패:")
        for ff in failed_feeds:
            print(f"  - {ff['name']}: {ff['error']}")

    print("")
    for cat_key in CATEGORY_ORDER:
        cat = briefing["categories"][cat_key]
        articles = cat["articles"]
        print(f"▶ [{cat['name']}] 상위 {len(articles)}건")
        for art in articles:
            print(
                f"  {art['rank']}. ({art['importance_score']}점 | {art['source']}) {art['title']}"
            )
            for ln in art["summary_lines"]:
                print(f"     • {ln}")
        print("")

    json_file = export_json(briefing, data_path)
    md_file = export_markdown(briefing, reports_dir)
    html_file = export_html_dashboard(briefing, html_path, reports_dir)

    print("=" * 64)
    print(f"  Markdown 아카이브 : {md_file}")
    print(f"  웹 대시보드       : {html_file}")
    print(f"  JSON 스냅샷       : {json_file}")
    if not args.dry_run:
        print(f"  중복 방지 기록    : {history_path}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
