"""RSS news collector, 24h filter, deduplicator, importance ranker, and history manager."""

from __future__ import annotations

import calendar
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import feedparser
import requests
from dateutil import parser as date_parser

from config import (
    CATEGORIES,
    CATEGORY_ORDER,
    CONSTRUCTION_CONTEXT_TERMS,
    DEFAULT_MAX_AGE_HOURS,
    DIRECT_RSS_FEEDS,
    MAJOR_OUTLETS,
    REQUEST_TIMEOUT_SECONDS,
    TOP_N_PER_CATEGORY,
    USER_AGENT,
    build_google_news_rss_url,
)
from summarizer import strip_html, summarize_two_lines

KST = timezone(timedelta(hours=9))

_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "oc",
    "ref",
    "from",
}


@dataclass
class NewsArticle:
    title: str
    link: str
    normalized_link: str
    source: str
    category: str
    category_name: str
    published_at: datetime
    raw_summary: str
    matched_keywords: List[str] = field(default_factory=list)
    importance_score: float = 0.0
    cluster_count: int = 1
    is_direct_feed: bool = False
    summary_lines: List[str] = field(default_factory=list)
    rank: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rank": self.rank,
            "title": self.title,
            "link": self.link,
            "source": self.source,
            "category": self.category,
            "category_name": self.category_name,
            "published_at": self.published_at.astimezone(KST).isoformat(),
            "published_display": self.published_at.astimezone(KST).strftime("%Y-%m-%d %H:%M"),
            "matched_keywords": self.matched_keywords,
            "importance_score": round(self.importance_score, 1),
            "cluster_count": self.cluster_count,
            "summary_lines": self.summary_lines,
        }


def normalize_url(url: str) -> str:
    """Normalize article URL for stable deduplication in history.json."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/")
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    query = urlencode(sorted(query_pairs))
    return urlunparse((scheme, netloc, path, "", query, ""))


def load_history(history_path: Path) -> Dict[str, Any]:
    """Load previously collected article links from history.json."""
    if not history_path.exists():
        return {"updated_at": None, "links": {}}
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("links"), dict):
            return data
        # Support legacy list format if encountered
        if isinstance(data, list):
            return {"updated_at": None, "links": {u: {} for u in data if isinstance(u, str)}}
    except Exception:
        pass
    return {"updated_at": None, "links": {}}


def save_history(history_path: Path, history: Dict[str, Any], new_articles: List[NewsArticle]) -> None:
    """Persist newly collected article links to history.json."""
    now_iso = datetime.now(KST).isoformat()
    links = history.setdefault("links", {})
    for art in new_articles:
        entry = {
            "title": art.title,
            "category": art.category,
            "source": art.source,
            "published_at": art.published_at.astimezone(KST).isoformat(),
            "collected_at": now_iso,
            "original_link": art.link,
        }
        links[art.normalized_link] = entry
        if art.link != art.normalized_link:
            links[art.link] = entry

    history["updated_at"] = now_iso
    history["total_count"] = len(links)
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(
        json.dumps(history, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _parse_entry_datetime(entry: Any) -> Optional[datetime]:
    """Extract publication datetime in KST from a feedparser entry."""
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        struct_t = entry.get(attr)
        if struct_t:
            try:
                ts = calendar.timegm(struct_t)
                return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(KST)
            except Exception:
                pass

    for attr in ("published", "updated", "pubDate", "dc_date"):
        val = entry.get(attr)
        if val:
            try:
                dt = date_parser.parse(val)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=KST)
                return dt.astimezone(KST)
            except Exception:
                pass
    return None


def _extract_source_and_clean_title(entry: Any, default_source: str, is_google: bool) -> Tuple[str, str]:
    """Extract media outlet name and strip trailing source label from title."""
    raw_title = (entry.get("title") or "").strip()
    source = default_source

    if is_google:
        src_obj = entry.get("source")
        if isinstance(src_obj, dict) and src_obj.get("title"):
            source = str(src_obj["title"]).strip()
        elif " - " in raw_title:
            parts = raw_title.rsplit(" - ", 1)
            if 1 <= len(parts[1].strip()) <= 25:
                raw_title, source = parts[0].strip(), parts[1].strip()

    # Strip duplicate trailing " - 언론사"
    if source and raw_title.endswith(f" - {source}"):
        raw_title = raw_title[: -(len(source) + 3)].strip()

    raw_title = re.sub(r"\s+", " ", raw_title).strip()
    return source or "주요 언론", raw_title


def _fetch_single_feed(feed_spec: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]], Optional[str]]:
    """Fetch and parse a single RSS feed URL."""
    url = feed_spec["url"]
    name = feed_spec["name"]
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "ko-KR,ko;q=0.9"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)
        entries = list(parsed.entries or [])
        return name, entries, None
    except Exception as exc:
        return name, [], str(exc)


def _match_category_keywords(
    title: str,
    summary_text: str,
    feed_hint: Optional[str],
) -> Optional[Tuple[str, List[str], float]]:
    """Classify an article into the best matching category and return (cat_key, matched_keywords, keyword_score)."""
    title_low = title.lower()
    summary_low = summary_text.lower()

    best_cat: Optional[str] = None
    best_score = 0.0
    best_keywords: List[str] = []

    for cat_key in CATEGORY_ORDER:
        cat = CATEGORIES[cat_key]
        score = 0.0
        matched_primary: List[str] = []

        for kw in cat.keywords:
            kw_low = kw.lower()
            # Word-boundary guard for short ASCII keywords like "AI"
            if kw_low == "ai":
                in_title = bool(re.search(r"(?<![a-z0-9])ai(?![a-z0-9])", title_low)) or ("인공지능" in title_low)
                in_summary = bool(re.search(r"(?<![a-z0-9])ai(?![a-z0-9])", summary_low)) or ("인공지능" in summary_low)
            else:
                in_title = kw_low in title_low
                in_summary = kw_low in summary_low

            if in_title:
                score += 18.0
                if kw not in matched_primary:
                    matched_primary.append(kw)
            elif in_summary:
                score += 9.0
                if kw not in matched_primary:
                    matched_primary.append(kw)

            # Check supporting aliases for this keyword
            for alias in cat.aliases.get(kw, []):
                al_low = alias.lower()
                if al_low in title_low:
                    score += 7.0
                    if kw not in matched_primary:
                        matched_primary.append(kw)
                elif al_low in summary_low:
                    score += 3.0

        # Domain guard for construction: prevent IT/shipbuilding "수주"/"인프라" false positives
        if cat_key == "construction" and matched_primary:
            ambiguous_only = all(k in ("수주", "인프라") for k in matched_primary)
            if ambiguous_only:
                combined_text = f"{title_low} {summary_low}"
                has_construction_ctx = any(
                    term.lower() in combined_text for term in CONSTRUCTION_CONTEXT_TERMS
                )
                if not has_construction_ctx:
                    continue

        # Small contextual bonus if the article came from that category's dedicated feed
        if score > 0 and feed_hint == cat_key:
            score += 4.0

        # Multi-keyword breadth bonus
        if len(matched_primary) >= 2:
            score += 6.0 * (len(matched_primary) - 1)

        if score > best_score and matched_primary:
            best_score = score
            best_cat = cat_key
            best_keywords = matched_primary

    if not best_cat or best_score < 7.0:
        return None
    return best_cat, best_keywords, best_score


def _title_tokens(title: str) -> Set[str]:
    """Extract normalized Korean/English tokens for near-duplicate clustering."""
    cleaned = re.sub(r"[^가-힣A-Za-z0-9\s]", " ", title.lower())
    tokens = {tok for tok in cleaned.split() if len(tok) >= 2}
    # Also add character bigrams for Korean compound nouns
    compact = re.sub(r"\s+", "", cleaned)
    bigrams = {compact[i : i + 2] for i in range(max(0, len(compact) - 1))}
    return tokens | bigrams


def _titles_are_similar(title_a: str, title_b: str, threshold: float = 0.40) -> bool:
    """Return True if two headlines cover essentially the same story."""
    tok_a = _title_tokens(title_a)
    tok_b = _title_tokens(title_b)
    if not tok_a or not tok_b:
        return False
    inter = len(tok_a & tok_b)
    union = len(tok_a | tok_b)
    jaccard = inter / union if union else 0.0
    containment = inter / min(len(tok_a), len(tok_b))
    if jaccard >= threshold or containment >= 0.60:
        return True

    # Detect same-event articles sharing a specific numeric figure (e.g., "1344.8원" vs "1,344.8원") + topic term
    nums_a = {n.replace(",", "").replace(" ", "") for n in re.findall(r"\d[\d,.]*\s*(?:원|달러|조|억|%|bp|포인트)", title_a)}
    nums_b = {n.replace(",", "").replace(" ", "") for n in re.findall(r"\d[\d,.]*\s*(?:원|달러|조|억|%|bp|포인트)", title_b)}
    if nums_a and nums_b and (nums_a & nums_b):
        words_a = {w for w in re.findall(r"[가-힣]{2,}", title_a)}
        words_b = {w for w in re.findall(r"[가-힣]{2,}", title_b)}
        if words_a & words_b:
            return True

    return False


def _compute_importance_score(
    keyword_score: float,
    source: str,
    published_at: datetime,
    now_kst: datetime,
    cluster_count: int,
    related_count: int,
    is_direct_feed: bool,
    summary_len: int,
) -> float:
    """Compute a normalized 0-100 importance score for ranking."""
    # 1. Keyword relevance (max ~45)
    kw_part = min(45.0, keyword_score * 1.15)

    # 2. Topic coverage / multi-outlet buzz (max ~22)
    buzz_signals = max(0, cluster_count - 1) + min(3, related_count)
    buzz_part = min(22.0, buzz_signals * 6.5)

    # 3. Major outlet credibility (max 10)
    outlet_part = float(MAJOR_OUTLETS.get(source, 5))

    # 4. Freshness within 24h window (max 15)
    age_hours = max(0.0, (now_kst - published_at).total_seconds() / 3600.0)
    freshness_part = max(0.0, 15.0 * (1.0 - min(age_hours, 24.0) / 24.0))

    # 5. Summary richness / direct feed tie-breaker (max 12)
    richness_part = (8.0 if is_direct_feed else 0.0) + (4.0 if summary_len >= 70 else 0.0)

    total = kw_part + buzz_part + outlet_part + freshness_part + richness_part
    return min(99.5, round(total, 1))


def collect_news(
    history_path: Path,
    max_age_hours: int = DEFAULT_MAX_AGE_HOURS,
    top_n: int = TOP_N_PER_CATEGORY,
    ignore_history: bool = False,
    save_to_history: bool = True,
) -> Dict[str, Any]:
    """Fetch RSS feeds, filter to recent 24h, deduplicate, rank Top N per category, and summarize."""
    now_kst = datetime.now(KST)
    cutoff = now_kst - timedelta(hours=max_age_hours)

    history = load_history(history_path)
    seen_history_links: Set[str] = set() if ignore_history else set(history.get("links", {}).keys())

    # Assemble all feed definitions: direct major media feeds + Google News KR keyword feeds
    feed_specs: List[Dict[str, Any]] = []
    for f in DIRECT_RSS_FEEDS:
        feed_specs.append({**f, "is_google": False})

    for cat_key in CATEGORY_ORDER:
        cat = CATEGORIES[cat_key]
        for idx, query in enumerate(cat.google_queries, start=1):
            feed_specs.append(
                {
                    "name": f"Google 뉴스 ({cat.name} #{idx})",
                    "url": build_google_news_rss_url(query),
                    "source": "Google 뉴스",
                    "hint": cat_key,
                    "is_google": True,
                }
            )

    raw_items: List[Tuple[Dict[str, Any], Any]] = []
    feed_stats: List[Dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=10) as pool:
        future_map = {pool.submit(_fetch_single_feed, spec): spec for spec in feed_specs}
        for future in as_completed(future_map):
            spec = future_map[future]
            name, entries, error = future.result()
            feed_stats.append(
                {
                    "name": name,
                    "count": len(entries),
                    "status": "error" if error else "ok",
                    "error": error,
                }
            )
            for entry in entries:
                raw_items.append((spec, entry))

    candidates_by_cat: Dict[str, List[Tuple[NewsArticle, float, int]]] = {
        cat_key: [] for cat_key in CATEGORY_ORDER
    }
    seen_run_links: Set[str] = set()
    skipped_history = 0
    skipped_old = 0

    for spec, entry in raw_items:
        link = (entry.get("link") or "").strip()
        if not link:
            continue
        norm_link = normalize_url(link)
        if norm_link in seen_history_links or link in seen_history_links:
            skipped_history += 1
            continue
        if norm_link in seen_run_links:
            continue

        published_at = _parse_entry_datetime(entry)
        if not published_at or published_at < cutoff:
            skipped_old += 1
            continue
        # Guard against future timestamps skewed by feed timezone quirks
        if published_at > now_kst + timedelta(minutes=30):
            published_at = now_kst

        source, clean_title = _extract_source_and_clean_title(
            entry, spec["source"], spec["is_google"]
        )
        if not clean_title or len(clean_title) < 6:
            continue

        raw_summary = entry.get("summary") or entry.get("description") or ""
        plain_summary = strip_html(raw_summary)

        classification = _match_category_keywords(clean_title, plain_summary, spec.get("hint"))
        if not classification:
            continue

        cat_key, matched_keywords, kw_score = classification
        seen_run_links.add(norm_link)

        # Count related coverage items in Google News RSS descriptions
        related_count = raw_summary.lower().count("<li") if spec["is_google"] else 0

        article = NewsArticle(
            title=clean_title,
            link=link,
            normalized_link=norm_link,
            source=source,
            category=cat_key,
            category_name=CATEGORIES[cat_key].name,
            published_at=published_at,
            raw_summary=raw_summary,
            matched_keywords=matched_keywords,
            is_direct_feed=not spec["is_google"],
        )
        candidates_by_cat[cat_key].append((article, kw_score, related_count))

    # Cluster near-duplicate stories within each category, score, and select Top N
    selected_by_cat: Dict[str, List[NewsArticle]] = {}
    all_selected: List[NewsArticle] = []

    for cat_key in CATEGORY_ORDER:
        items = candidates_by_cat[cat_key]
        # Prefer direct feeds & higher keyword scores when forming clusters
        items.sort(
            key=lambda x: (
                x[0].is_direct_feed,
                len(strip_html(x[0].raw_summary)) >= 60,
                x[1],
                x[0].published_at,
            ),
            reverse=True,
        )

        clusters: List[Dict[str, Any]] = []
        for art, kw_score, rel_count in items:
            merged = False
            for cl in clusters:
                if _titles_are_similar(art.title, cl["rep"].title):
                    cl["count"] += 1
                    cl["kw_score"] = max(cl["kw_score"], kw_score)
                    cl["rel_count"] = max(cl["rel_count"], rel_count)
                    for kw in art.matched_keywords:
                        if kw not in cl["rep"].matched_keywords:
                            cl["rep"].matched_keywords.append(kw)
                    merged = True
                    break
            if not merged:
                clusters.append(
                    {
                        "rep": art,
                        "kw_score": kw_score,
                        "rel_count": rel_count,
                        "count": 1,
                    }
                )

        ranked_articles: List[NewsArticle] = []
        for cl in clusters:
            art: NewsArticle = cl["rep"]
            art.cluster_count = cl["count"]
            art.importance_score = _compute_importance_score(
                keyword_score=cl["kw_score"],
                source=art.source,
                published_at=art.published_at,
                now_kst=now_kst,
                cluster_count=cl["count"],
                related_count=cl["rel_count"],
                is_direct_feed=art.is_direct_feed,
                summary_len=len(strip_html(art.raw_summary)),
            )
            ranked_articles.append(art)

        ranked_articles.sort(
            key=lambda a: (a.importance_score, a.published_at),
            reverse=True,
        )
        top_articles = ranked_articles[:top_n]
        for idx, art in enumerate(top_articles, start=1):
            art.rank = idx

        selected_by_cat[cat_key] = top_articles
        all_selected.extend(top_articles)

    # Generate 2-line Korean summaries concurrently for the selected Top 15
    def _summarize_article(art: NewsArticle) -> None:
        line1, line2 = summarize_two_lines(
            title=art.title,
            raw_summary=art.raw_summary,
            url=art.link,
            category_key=art.category,
            source=art.source,
            matched_keywords=art.matched_keywords,
            allow_fetch=True,
        )
        art.summary_lines = [line1, line2]

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_summarize_article, art) for art in all_selected]
        for f in as_completed(futures):
            f.result()

    if save_to_history and all_selected:
        save_history(history_path, history, all_selected)

    return {
        "generated_at": now_kst.isoformat(),
        "date_str": now_kst.strftime("%Y-%m-%d"),
        "display_date": _format_korean_date(now_kst),
        "updated_time": now_kst.strftime("%H:%M KST"),
        "max_age_hours": max_age_hours,
        "stats": {
            "feeds_total": len(feed_stats),
            "feeds_ok": sum(1 for f in feed_stats if f["status"] == "ok"),
            "raw_entries": len(raw_items),
            "skipped_history": skipped_history,
            "skipped_old": skipped_old,
            "selected_total": len(all_selected),
            "by_category": {k: len(selected_by_cat[k]) for k in CATEGORY_ORDER},
        },
        "feed_stats": feed_stats,
        "categories": {
            cat_key: {
                "key": cat_key,
                "name": CATEGORIES[cat_key].name,
                "badge_label": CATEGORIES[cat_key].badge_label,
                "description": CATEGORIES[cat_key].description,
                "keywords": CATEGORIES[cat_key].keywords,
                "articles": [a.to_dict() for a in selected_by_cat[cat_key]],
            }
            for cat_key in CATEGORY_ORDER
        },
    }


def _format_korean_date(dt: datetime) -> str:
    weekdays = ["월", "화", "수", "목", "금", "토", "일"]
    wd = weekdays[dt.weekday()]
    return f"{dt.year}년 {dt.month}월 {dt.day}일 ({wd})"
