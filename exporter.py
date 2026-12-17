"""Export collected news briefings to daily Markdown archives and a modern single-page HTML dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from config import CATEGORY_ORDER


def export_json(briefing: Dict[str, Any], output_path: Path) -> Path:
    """Save structured briefing data as JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(briefing, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_path


def export_markdown(briefing: Dict[str, Any], reports_dir: Path) -> Path:
    """Write daily briefing archive to reports/YYYY-MM-DD.md."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    md_path = reports_dir / f"{briefing['date_str']}.md"

    stats = briefing["stats"]
    lines: List[str] = [
        f"# 모닝 뉴스 브리핑 — {briefing['display_date']}",
        "",
        f"> **업데이트**: {briefing['updated_time']} · "
        f"**수집 범위**: 최근 {briefing['max_age_hours']}시간 · "
        f"**총 선별 기사**: {stats['selected_total']}건 "
        f"(건설 {stats['by_category'].get('construction', 0)} · "
        f"기술 {stats['by_category'].get('tech', 0)} · "
        f"경제 {stats['by_category'].get('economy', 0)})",
        "",
        "---",
        "",
    ]

    for cat_key in CATEGORY_ORDER:
        cat_data = briefing["categories"][cat_key]
        articles = cat_data["articles"]
        lines.append(f"## {cat_data['badge_label']} ({len(articles)}건)")
        lines.append(f"*{cat_data['description']}*")
        lines.append("")

        if not articles:
            lines.append("- 최근 24시간 내 신규 수집된 기사가 없습니다.")
            lines.append("")
            continue

        for art in articles:
            kw_badges = " ".join(f"`#{kw}`" for kw in art["matched_keywords"])
            lines.append(f"### {art['rank']}. [{art['title']}]({art['link']})")
            lines.append(
                f"- **언론사**: {art['source']} | "
                f"**발행**: {art['published_display']} (KST) | "
                f"**중요도**: {art['importance_score']}점 | "
                f"**키워드**: {kw_badges}"
            )
            for s_idx, s_line in enumerate(art["summary_lines"][:2], start=1):
                lines.append(f"  - **요약 {s_idx}**: {s_line}")
            lines.append("")

        lines.append("---")
        lines.append("")

    lines.append(
        f"_Generated automatically by Morning News Briefing Bot · "
        f"RSS 피드 {stats['feeds_ok']}/{stats['feeds_total']}개 정상 수집_"
    )
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path


def export_html_dashboard(
    briefing: Dict[str, Any],
    output_path: Path,
    reports_dir: Path,
) -> Path:
    """Generate a modern single-page HTML dashboard (index.html) with category tabs and embedded data."""
    archive_dates: List[str] = []
    if reports_dir.exists():
        archive_dates = sorted(
            [p.stem for p in reports_dir.glob("*.md") if p.is_file()],
            reverse=True,
        )[:14]

    payload = {
        **briefing,
        "archive_dates": archive_dates,
    }
    # Escape closing script tags safely inside JSON block
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    html_content = _HTML_TEMPLATE.replace("__BRIEFING_JSON__", safe_json).replace(
        "__PAGE_TITLE__",
        f"모닝 브리핑 | {briefing['display_date']}",
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_content, encoding="utf-8")
    return output_path


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__PAGE_TITLE__</title>
  <link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin />
  <link
    rel="stylesheet"
    href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css"
  />
  <style>
    :root {
      --bg: #f6f7f9;
      --bg-elevated: #ffffff;
      --bg-subtle: #eef1f5;
      --text-primary: #111827;
      --text-secondary: #4b5563;
      --text-muted: #6b7280;
      --border: #e5e7eb;
      --border-hover: #cbd5e1;
      --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04);
      --shadow-md: 0 8px 24px rgba(15, 23, 42, 0.06);
      --accent: #1d4ed8;
      --accent-soft: #eff6ff;

      --cat-construction: #c2410c;
      --cat-construction-bg: #fff7ed;
      --cat-construction-border: #fed7aa;

      --cat-tech: #4338ca;
      --cat-tech-bg: #eef2ff;
      --cat-tech-border: #c7d2fe;

      --cat-economy: #047857;
      --cat-economy-bg: #ecfdf5;
      --cat-economy-border: #a7f3d0;

      --radius-lg: 16px;
      --radius-md: 12px;
      --radius-pill: 999px;
      --header-bg: rgba(246, 247, 249, 0.86);
    }

    [data-theme="dark"] {
      --bg: #0b0f17;
      --bg-elevated: #131a26;
      --bg-subtle: #1b2434;
      --text-primary: #f3f4f6;
      --text-secondary: #cbd5e1;
      --text-muted: #94a3b8;
      --border: #232f44;
      --border-hover: #364766;
      --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.3);
      --shadow-md: 0 10px 28px rgba(0, 0, 0, 0.4);
      --accent: #60a5fa;
      --accent-soft: rgba(59, 130, 246, 0.14);

      --cat-construction: #fb923c;
      --cat-construction-bg: rgba(251, 146, 60, 0.14);
      --cat-construction-border: rgba(251, 146, 60, 0.3);

      --cat-tech: #818cf8;
      --cat-tech-bg: rgba(129, 140, 248, 0.14);
      --cat-tech-border: rgba(129, 140, 248, 0.3);

      --cat-economy: #34d399;
      --cat-economy-bg: rgba(52, 211, 153, 0.14);
      --cat-economy-border: rgba(52, 211, 153, 0.3);

      --header-bg: rgba(11, 15, 23, 0.86);
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    body {
      font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont,
        "Malgun Gothic", "Apple SD Gothic Neo", "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text-primary);
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
      min-height: 100vh;
    }

    .topbar {
      position: sticky;
      top: 0;
      z-index: 30;
      backdrop-filter: blur(12px);
      background: var(--header-bg);
      border-bottom: 1px solid var(--border);
    }

    .topbar-inner {
      max-width: 1180px;
      margin: 0 auto;
      padding: 14px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
    }

    .brand-mark {
      width: 36px;
      height: 36px;
      border-radius: 10px;
      background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 55%, #0ea5e9 100%);
      color: #ffffff;
      display: grid;
      place-items: center;
      font-weight: 800;
      font-size: 16px;
      letter-spacing: -0.02em;
      box-shadow: 0 4px 12px rgba(37, 99, 235, 0.28);
      flex-shrink: 0;
    }

    .brand-title {
      font-size: 16px;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: var(--text-primary);
      line-height: 1.25;
    }

    .brand-sub {
      font-size: 12px;
      color: var(--text-muted);
    }

    .topbar-actions {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .live-pill {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 6px 12px;
      border-radius: var(--radius-pill);
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      font-size: 12px;
      font-weight: 600;
      color: var(--text-secondary);
      white-space: nowrap;
    }

    .live-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.18);
    }

    .theme-btn {
      width: 36px;
      height: 36px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-primary);
      cursor: pointer;
      display: grid;
      place-items: center;
      font-size: 16px;
      transition: border-color 0.15s ease, transform 0.15s ease;
    }

    .theme-btn:hover {
      border-color: var(--border-hover);
      transform: translateY(-1px);
    }

    .container {
      max-width: 1180px;
      margin: 0 auto;
      padding: 28px 20px 64px;
    }

    /* Hero summary banner */
    .hero {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      justify-content: space-between;
      gap: 20px;
      margin-bottom: 24px;
    }

    .hero-eyebrow {
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--accent);
      margin-bottom: 6px;
    }

    .hero h1 {
      font-size: clamp(24px, 3vw, 32px);
      font-weight: 800;
      letter-spacing: -0.03em;
      line-height: 1.2;
      color: var(--text-primary);
    }

    .hero-desc {
      margin-top: 8px;
      font-size: 14px;
      color: var(--text-secondary);
    }

    .kpi-strip {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }

    .kpi-card {
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      padding: 10px 16px;
      min-width: 108px;
      box-shadow: var(--shadow-sm);
    }

    .kpi-label {
      font-size: 11px;
      font-weight: 600;
      color: var(--text-muted);
    }

    .kpi-value {
      font-size: 20px;
      font-weight: 800;
      letter-spacing: -0.02em;
      color: var(--text-primary);
      margin-top: 2px;
    }

    /* Controls bar: tabs + search */
    .controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      margin-bottom: 22px;
      padding: 12px;
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      box-shadow: var(--shadow-sm);
    }

    .tabs {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .tab-btn {
      appearance: none;
      border: 1px solid transparent;
      background: transparent;
      color: var(--text-secondary);
      font-family: inherit;
      font-size: 14px;
      font-weight: 600;
      padding: 8px 16px;
      border-radius: 10px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      transition: all 0.16s ease;
    }

    .tab-btn:hover {
      background: var(--bg-subtle);
      color: var(--text-primary);
    }

    .tab-btn.active {
      background: var(--text-primary);
      color: var(--bg-elevated);
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.14);
    }

    .tab-count {
      font-size: 12px;
      font-weight: 700;
      padding: 1px 7px;
      border-radius: var(--radius-pill);
      background: var(--bg-subtle);
      color: var(--text-secondary);
    }

    .tab-btn.active .tab-count {
      background: rgba(255, 255, 255, 0.2);
      color: inherit;
    }

    .search-box {
      position: relative;
      min-width: 240px;
      flex: 0 1 300px;
    }

    .search-box input {
      width: 100%;
      padding: 9px 14px 9px 36px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text-primary);
      font-family: inherit;
      font-size: 13.5px;
      outline: none;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }

    .search-box input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px var(--accent-soft);
    }

    .search-icon {
      position: absolute;
      left: 12px;
      top: 50%;
      transform: translateY(-50%);
      color: var(--text-muted);
      font-size: 14px;
      pointer-events: none;
    }

    /* Section header for "All" grouped or single tab */
    .category-banner {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px;
      margin: 8px 0 16px;
      padding: 0 2px;
    }

    .category-banner-title {
      font-size: 15px;
      font-weight: 700;
      color: var(--text-primary);
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .category-banner-desc {
      font-size: 13px;
      color: var(--text-muted);
    }

    /* Cards grid */
    .cards-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
    }

    @media (max-width: 860px) {
      .cards-grid {
        grid-template-columns: 1fr;
      }
    }

    .news-card {
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 20px 22px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      box-shadow: var(--shadow-sm);
      transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
    }

    .news-card:hover {
      transform: translateY(-2px);
      box-shadow: var(--shadow-md);
      border-color: var(--border-hover);
    }

    .card-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }

    .card-badges {
      display: flex;
      align-items: center;
      gap: 7px;
    }

    .cat-badge {
      font-size: 11.5px;
      font-weight: 700;
      padding: 3px 10px;
      border-radius: var(--radius-pill);
      border: 1px solid transparent;
    }

    .cat-badge.construction {
      color: var(--cat-construction);
      background: var(--cat-construction-bg);
      border-color: var(--cat-construction-border);
    }

    .cat-badge.tech {
      color: var(--cat-tech);
      background: var(--cat-tech-bg);
      border-color: var(--cat-tech-border);
    }

    .cat-badge.economy {
      color: var(--cat-economy);
      background: var(--cat-economy-bg);
      border-color: var(--cat-economy-border);
    }

    .rank-badge {
      font-size: 11px;
      font-weight: 700;
      color: var(--text-muted);
      background: var(--bg-subtle);
      padding: 3px 8px;
      border-radius: 6px;
    }

    .score-pill {
      font-size: 11.5px;
      font-weight: 600;
      color: var(--text-muted);
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }

    .card-title-link {
      text-decoration: none;
      color: var(--text-primary);
      font-size: 17px;
      font-weight: 700;
      line-height: 1.42;
      letter-spacing: -0.02em;
      transition: color 0.15s ease;
      display: block;
    }

    .card-title-link:hover {
      color: var(--accent);
    }

    .summary-box {
      background: var(--bg);
      border-radius: var(--radius-md);
      padding: 13px 15px;
      border-left: 3px solid var(--border-hover);
      display: flex;
      flex-direction: column;
      gap: 7px;
    }

    .news-card[data-cat="construction"] .summary-box {
      border-left-color: var(--cat-construction);
    }

    .news-card[data-cat="tech"] .summary-box {
      border-left-color: var(--cat-tech);
    }

    .news-card[data-cat="economy"] .summary-box {
      border-left-color: var(--cat-economy);
    }

    .summary-line {
      font-size: 13.8px;
      color: var(--text-secondary);
      line-height: 1.56;
      display: flex;
      gap: 8px;
      align-items: flex-start;
    }

    .summary-bullet {
      color: var(--text-muted);
      font-weight: 700;
      flex-shrink: 0;
      line-height: 1.56;
    }

    .card-footer {
      margin-top: auto;
      padding-top: 8px;
      border-top: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }

    .meta-left {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      font-size: 12px;
      color: var(--text-muted);
    }

    .source-name {
      font-weight: 700;
      color: var(--text-secondary);
    }

    .kw-chip {
      font-size: 11px;
      font-weight: 600;
      padding: 2px 7px;
      border-radius: 6px;
      background: var(--bg-subtle);
      color: var(--text-secondary);
    }

    .read-link {
      font-size: 12.5px;
      font-weight: 700;
      color: var(--accent);
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 4px;
      white-space: nowrap;
    }

    .read-link:hover {
      text-decoration: underline;
    }

    .empty-state {
      grid-column: 1 / -1;
      text-align: center;
      padding: 56px 20px;
      background: var(--bg-elevated);
      border: 1px dashed var(--border-hover);
      border-radius: var(--radius-lg);
      color: var(--text-muted);
    }

    .footer {
      margin-top: 40px;
      padding-top: 20px;
      border-top: 1px solid var(--border);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      font-size: 12.5px;
      color: var(--text-muted);
    }

    .archive-pills {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }

    .archive-pill {
      padding: 3px 9px;
      border-radius: 6px;
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      color: var(--text-secondary);
      text-decoration: none;
      font-size: 12px;
      font-weight: 600;
    }

    .archive-pill:hover {
      border-color: var(--accent);
      color: var(--accent);
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <div class="brand-mark">MB</div>
        <div>
          <div class="brand-title">Morning News Briefing</div>
          <div class="brand-sub">건설 · 기술(IT/AI) · 경제 데일리 모니터링 대시보드</div>
        </div>
      </div>
      <div class="topbar-actions">
        <div class="live-pill">
          <span class="live-dot"></span>
          <span id="updated-time">업데이트 확인 중</span>
        </div>
        <button class="theme-btn" id="theme-toggle" type="button" title="라이트/다크 모드 전환" aria-label="테마 전환">
          🌙
        </button>
      </div>
    </div>
  </header>

  <main class="container">
    <section class="hero">
      <div>
        <div class="hero-eyebrow">Daily Executive Digest</div>
        <h1 id="briefing-date">오늘의 핵심 브리핑</h1>
        <p class="hero-desc" id="briefing-subtitle">
          최근 24시간 이내 주요 언론사 및 구글 뉴스 RSS에서 선별한 분야별 핵심 TOP 5 뉴스입니다.
        </p>
      </div>
      <div class="kpi-strip" id="kpi-strip"></div>
    </section>

    <section class="controls" aria-label="카테고리 필터 및 검색">
      <div class="tabs" role="tablist" id="category-tabs"></div>
      <div class="search-box">
        <span class="search-icon">🔍</span>
        <input
          type="search"
          id="search-input"
          placeholder="제목, 요약, 키워드, 언론사 검색…"
          aria-label="기사 검색"
        />
      </div>
    </section>

    <div class="category-banner" id="category-banner"></div>
    <section class="cards-grid" id="cards-grid" aria-live="polite"></section>

    <footer class="footer">
      <div id="footer-meta"></div>
      <div class="archive-pills" id="archive-pills"></div>
    </footer>
  </main>

  <script id="briefing-data" type="application/json">__BRIEFING_JSON__</script>
  <script>
    (function () {
      const data = JSON.parse(document.getElementById("briefing-data").textContent);
      const CATEGORY_ORDER = ["construction", "tech", "economy"];

      let activeTab = "all";
      let searchQuery = "";

      // Theme persistence
      const rootEl = document.documentElement;
      const themeBtn = document.getElementById("theme-toggle");
      const savedTheme = localStorage.getItem("briefing-theme");
      if (savedTheme === "dark" || savedTheme === "light") {
        rootEl.setAttribute("data-theme", savedTheme);
      }
      function syncThemeIcon() {
        const isDark = rootEl.getAttribute("data-theme") === "dark";
        themeBtn.textContent = isDark ? "☀️" : "🌙";
      }
      syncThemeIcon();
      themeBtn.addEventListener("click", () => {
        const next = rootEl.getAttribute("data-theme") === "dark" ? "light" : "dark";
        rootEl.setAttribute("data-theme", next);
        localStorage.setItem("briefing-theme", next);
        syncThemeIcon();
      });

      // Flatten all articles while preserving category order and rank
      function getAllArticles() {
        const list = [];
        for (const key of CATEGORY_ORDER) {
          const cat = data.categories[key];
          if (!cat) continue;
          for (const art of cat.articles || []) {
            list.push(art);
          }
        }
        return list;
      }

      function formatRelativeTime(isoStr, fallback) {
        const dt = new Date(isoStr);
        if (Number.isNaN(dt.getTime())) return fallback;
        const diffMin = Math.max(1, Math.floor((Date.now() - dt.getTime()) / 60000));
        if (diffMin < 60) return `${diffMin}분 전`;
        const diffHr = Math.floor(diffMin / 60);
        if (diffHr < 24) return `${diffHr}시간 전`;
        return fallback;
      }

      function escapeHtml(str) {
        return String(str || "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }

      // Header & KPIs
      document.getElementById("briefing-date").textContent = `${data.display_date} 모닝 브리핑`;
      document.getElementById("updated-time").textContent = `${data.date_str} · ${data.updated_time}`;
      document.getElementById("briefing-subtitle").textContent =
        `최근 ${data.max_age_hours}시간 내 발행된 기사 중 분야별 중요도 상위 5건(총 ${data.stats.selected_total}건)을 중복 제거 후 2줄 요약했습니다.`;

      const kpiStrip = document.getElementById("kpi-strip");
      const kpis = [
        { label: "선별 기사", value: `${data.stats.selected_total}건` },
        { label: "스캔 RSS", value: `${data.stats.feeds_ok}/${data.stats.feeds_total}` },
        { label: "중복 차단", value: `${data.stats.skipped_history}건` },
      ];
      kpiStrip.innerHTML = kpis
        .map(
          (k) => `
          <div class="kpi-card">
            <div class="kpi-label">${escapeHtml(k.label)}</div>
            <div class="kpi-value">${escapeHtml(k.value)}</div>
          </div>`
        )
        .join("");

      // Render Category Tabs
      const tabsEl = document.getElementById("category-tabs");
      const tabDefs = [
        { key: "all", label: "전체", count: data.stats.selected_total },
        ...CATEGORY_ORDER.map((k) => ({
          key: k,
          label: data.categories[k].name,
          count: (data.categories[k].articles || []).length,
        })),
      ];

      function renderTabs() {
        tabsEl.innerHTML = tabDefs
          .map(
            (t) => `
            <button
              type="button"
              role="tab"
              aria-selected="${activeTab === t.key}"
              class="tab-btn ${activeTab === t.key ? "active" : ""}"
              data-tab="${t.key}"
            >
              <span>${escapeHtml(t.label)}</span>
              <span class="tab-count">${t.count}</span>
            </button>`
          )
          .join("");

        tabsEl.querySelectorAll(".tab-btn").forEach((btn) => {
          btn.addEventListener("click", () => {
            activeTab = btn.getAttribute("data-tab");
            renderTabs();
            renderCards();
          });
        });
      }

      // Render Cards
      const bannerEl = document.getElementById("category-banner");
      const gridEl = document.getElementById("cards-grid");

      function renderCards() {
        const baseArticles =
          activeTab === "all"
            ? getAllArticles()
            : (data.categories[activeTab]?.articles || []);

        const q = searchQuery.trim().toLowerCase();
        const filtered = q
          ? baseArticles.filter((art) => {
              const haystack = [
                art.title,
                art.source,
                art.category_name,
                ...(art.matched_keywords || []),
                ...(art.summary_lines || []),
              ]
                .join(" ")
                .toLowerCase();
              return haystack.includes(q);
            })
          : baseArticles;

        if (activeTab === "all") {
          bannerEl.innerHTML = `
            <div class="category-banner-title">전체 분야 핵심 브리핑 (${filtered.length}건)</div>
            <div class="category-banner-desc">건설 · 기술(IT/AI) · 경제 분야별 중요도 상위 기사</div>
          `;
        } else {
          const cat = data.categories[activeTab];
          bannerEl.innerHTML = `
            <div class="category-banner-title">${escapeHtml(cat.badge_label)} (${filtered.length}건)</div>
            <div class="category-banner-desc">${escapeHtml(cat.description)}</div>
          `;
        }

        if (!filtered.length) {
          gridEl.innerHTML = `
            <div class="empty-state">
              <p style="font-size:15px;font-weight:700;margin-bottom:6px;">표시할 기사가 없습니다</p>
              <p style="font-size:13px;">검색어를 지우거나 다른 카테고리 탭을 선택해 보세요.</p>
            </div>
          `;
          return;
        }

        gridEl.innerHTML = filtered
          .map((art) => {
            const relTime = formatRelativeTime(art.published_at, art.published_display);
            const kwHtml = (art.matched_keywords || [])
              .slice(0, 3)
              .map((kw) => `<span class="kw-chip">#${escapeHtml(kw)}</span>`)
              .join("");

            const summaryHtml = (art.summary_lines || [])
              .slice(0, 2)
              .map(
                (line) => `
                <div class="summary-line">
                  <span class="summary-bullet">•</span>
                  <span>${escapeHtml(line)}</span>
                </div>`
              )
              .join("");

            return `
              <article class="news-card" data-cat="${escapeHtml(art.category)}">
                <div class="card-top">
                  <div class="card-badges">
                    <span class="cat-badge ${escapeHtml(art.category)}">${escapeHtml(art.category_name)}</span>
                    <span class="rank-badge">TOP ${art.rank}</span>
                  </div>
                  <div class="score-pill" title="키워드·보도량·언론사·최신성 기반 중요도">
                    중요도 ${escapeHtml(art.importance_score)} · ${escapeHtml(relTime)}
                  </div>
                </div>

                <a
                  class="card-title-link"
                  href="${escapeHtml(art.link)}"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  ${escapeHtml(art.title)}
                </a>

                <div class="summary-box">
                  ${summaryHtml}
                </div>

                <div class="card-footer">
                  <div class="meta-left">
                    <span class="source-name">${escapeHtml(art.source)}</span>
                    <span>·</span>
                    <span>${escapeHtml(art.published_display)}</span>
                    ${kwHtml}
                  </div>
                  <a
                    class="read-link"
                    href="${escapeHtml(art.link)}"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    원문 보기 ↗
                  </a>
                </div>
              </article>
            `;
          })
          .join("");
      }

      document.getElementById("search-input").addEventListener("input", (e) => {
        searchQuery = e.target.value;
        renderCards();
      });

      // Footer & archive links
      document.getElementById("footer-meta").textContent =
        `아카이브 저장 경로: reports/${data.date_str}.md · 중복 방지 저장소: history.json`;

      const archiveEl = document.getElementById("archive-pills");
      const archives = data.archive_dates || [];
      if (archives.length) {
        archiveEl.innerHTML =
          `<span style="margin-right:4px;">마크다운 아카이브:</span>` +
          archives
            .map(
              (d) =>
                `<a class="archive-pill" href="reports/${escapeHtml(d)}.md" target="_blank" rel="noopener noreferrer">${escapeHtml(d)}</a>`
            )
            .join("");
      }

      renderTabs();
      renderCards();
    })();
  </script>
</body>
</html>
"""
