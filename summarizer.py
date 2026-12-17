"""Korean 2-line news summarizer with HTML cleaning and optional article snippet enrichment."""

from __future__ import annotations

import html
import os
import re
from typing import List, Optional, Tuple
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from config import ARTICLE_FETCH_TIMEOUT_SECONDS, CATEGORIES, USER_AGENT


# Patterns commonly found at the beginning/end of Korean news articles
_BOILERPLATE_PATTERNS = [
    r"^\[[^\]]{1,30}\]\s*",  # [서울=연합뉴스], [단독], [속보] etc.
    r"^\([^)]{1,30}\)\s*",   # (서울=뉴스1) etc.
    r"[가-힣]{2,4}\s*기자\s*=\s*",
    r"[가-힣]{2,4}\s*특파원\s*=\s*",
    r"[가-힣]{2,4}\s*인턴기자\s*=\s*",
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
    r"무단\s*전재\s*및\s*재배포\s*금지.*",
    r"저작권자\s*ⓒ.*",
    r"ⓒ\s*[^\s]+.*",
    r"사진\s*=\s*[^.\n]+",
    r"그래픽\s*=\s*[^.\n]+",
    r"자료\s*=\s*[^.\n]+",
]

_SENTENCE_SPLIT_RE = re.compile(
    r"(?<=[.!?다요음함])\s+(?=[가-힣A-Za-z0-9\"'‘“(\[])|(?<=\.)\s+"
)


def strip_html(raw_text: str) -> str:
    """Convert raw HTML summary into normalized plain text."""
    if not raw_text:
        return ""
    soup = BeautifulSoup(raw_text, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "img", "figure", "table"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_korean_news_text(text: str) -> str:
    """Remove common Korean wire headers, bylines, emails, and copyright boilerplate."""
    if not text:
        return ""
    cleaned = html.unescape(text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    for pattern in _BOILERPLATE_PATTERNS:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def extract_google_news_related(raw_html: str, main_title: str) -> List[str]:
    """Extract distinct related headlines embedded inside Google News RSS descriptions."""
    if not raw_html or "<li" not in raw_html.lower():
        return []
    soup = BeautifulSoup(raw_html, "html.parser")
    related: List[str] = []
    norm_main = re.sub(r"\W+", "", main_title.lower())
    for a_tag in soup.find_all("a"):
        txt = re.sub(r"\s+", " ", a_tag.get_text(" ", strip=True)).strip()
        if not txt or len(txt) < 12:
            continue
        norm_txt = re.sub(r"\W+", "", txt.lower())
        if norm_txt == norm_main or norm_txt in norm_main or norm_main in norm_txt:
            continue
        if txt not in related:
            related.append(txt)
    return related[:3]


def fetch_article_lead(url: str) -> str:
    """Fetch meta description and opening paragraphs from a direct publisher article URL."""
    if not url:
        return ""
    host = urlparse(url).netloc.lower()
    # Skip Google News redirect pages (often JS/consent gated)
    if "news.google.com" in host:
        return ""
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "ko-KR,ko;q=0.9"},
            timeout=ARTICLE_FETCH_TIMEOUT_SECONDS,
        )
        if resp.status_code != 200 or not resp.text:
            return ""
        # Ensure proper encoding for Korean sites
        if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "latin-1"):
            resp.encoding = resp.apparent_encoding or "utf-8"

        soup = BeautifulSoup(resp.text, "html.parser")

        candidates: List[str] = []
        for meta_sel in (
            {"property": "og:description"},
            {"name": "description"},
            {"name": "twitter:description"},
        ):
            tag = soup.find("meta", attrs=meta_sel)
            if tag and tag.get("content"):
                content = clean_korean_news_text(tag["content"])
                if len(content) >= 25:
                    candidates.append(content)

        # Also inspect opening paragraphs in article containers
        article_root = (
            soup.find("article")
            or soup.find(id=re.compile(r"(article|news|content|body)", re.I))
            or soup.find(class_=re.compile(r"(article[_-]?body|article[_-]?txt|news[_-]?cnt|view[_-]?con)", re.I))
        )
        paragraphs: List[str] = []
        if article_root:
            for p in article_root.find_all("p"):
                txt = clean_korean_news_text(p.get_text(" ", strip=True))
                if 28 <= len(txt) <= 320 and any(ch in txt for ch in ("다.", "요.", "음.", "전망", "밝혔", "했다", "됐다")):
                    paragraphs.append(txt)
                if len(paragraphs) >= 3:
                    break

        combined_parts: List[str] = []
        if candidates:
            combined_parts.append(candidates[0])
        for p in paragraphs:
            if not any(p[:30] in existing for existing in combined_parts):
                combined_parts.append(p)

        return " ".join(combined_parts).strip()
    except Exception:
        return ""


def _split_korean_sentences(text: str) -> List[str]:
    """Split Korean text into clean sentences, filtering truncated or table-like fragments."""
    if not text:
        return []
    raw_chunks = re.split(r"(?<=[.!?])\s+|\n+", text)
    sentences: List[str] = []
    for chunk in raw_chunks:
        chunk = clean_korean_news_text(chunk)
        if not chunk:
            continue
        # Drop RSS-truncated trailing fragments (e.g. "피스앤파..") or table headers
        if chunk.endswith("..") or "항목 내용" in chunk:
            continue
        if len(chunk) > 150:
            sub_chunks = re.split(r"(?<=다\.)\s*|(?<=요\.)\s*", chunk)
            for sc in sub_chunks:
                sc = sc.strip()
                if len(sc) >= 20 and not sc.endswith(".."):
                    sentences.append(sc)
        elif len(chunk) >= 20:
            sentences.append(chunk)
    return sentences


def _text_overlap_ratio(a: str, b: str) -> float:
    """Compute token/trigram overlap ratio between two Korean strings."""
    a_clean = re.sub(r"[^가-힣A-Za-z0-9]", "", a.lower())
    b_clean = re.sub(r"[^가-힣A-Za-z0-9]", "", b.lower())
    if not a_clean or not b_clean:
        return 0.0
    if a_clean in b_clean or b_clean in a_clean:
        return 0.95
    a_ngrams = {a_clean[i : i + 2] for i in range(max(1, len(a_clean) - 1))}
    b_ngrams = {b_clean[i : i + 2] for i in range(max(1, len(b_clean) - 1))}
    inter = len(a_ngrams & b_ngrams)
    denom = min(len(a_ngrams), len(b_ngrams))
    return inter / denom if denom else 0.0


def _polish_line(line: str, max_len: int = 115) -> str:
    """Ensure a summary line is concise, clean, and properly punctuated."""
    line = re.sub(r"\s+", " ", line).strip()
    line = line.strip("·•-–— ")
    if len(line) > max_len:
        cut = line[: max_len - 1]
        # Prefer cutting at a clause or word boundary
        last_space = cut.rfind(" ")
        if last_space > max_len * 0.65:
            cut = cut[:last_space]
        cut = cut.rstrip(",.;:· ")
        line = cut + "…"
    if line and line[-1] not in (".", "!", "?", "…", "다"):
        line += "."
    elif line.endswith("다"):
        line += "."
    return line


def _score_sentence(sentence: str, idx: int, category_key: str, title: str) -> float:
    """Score a candidate sentence for extractive 2-line summarization."""
    score = 0.0
    cat = CATEGORIES.get(category_key)
    lower_s = sentence.lower()

    # Position score: opening sentences carry lead facts
    if idx == 0:
        score += 3.0
    elif idx == 1:
        score += 2.2
    elif idx == 2:
        score += 1.4

    # Keyword relevance
    if cat:
        for kw in cat.keywords:
            if kw.lower() in lower_s:
                score += 2.5
        for aliases in cat.aliases.values():
            for alias in aliases:
                if alias.lower() in lower_s:
                    score += 1.0

    # Factual density (numbers, percentages, units)
    if re.search(r"\d+(?:\.\d+)?\s*(?:%|조|억|만|원|달러|bp|포인트|배|년|월)", sentence):
        score += 2.0

    # Length sweet spot
    if 35 <= len(sentence) <= 125:
        score += 1.8
    elif len(sentence) < 22:
        score -= 1.5

    # Penalize sentences that merely duplicate the title verbatim
    overlap = _text_overlap_ratio(sentence, title)
    if overlap > 0.85:
        score -= 4.0

    return score


def _try_llm_two_line_summary(
    title: str,
    body_text: str,
    category_name: str,
    source: str,
) -> Optional[Tuple[str, str]]:
    """Optional LLM hook if GEMINI_API_KEY is configured in environment."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={api_key}"
        )
        prompt = (
            f"다음은 [{category_name}] 분야의 한국어 뉴스 기사({source})입니다.\n"
            f"제목: {title}\n"
            f"내용: {body_text[:1200]}\n\n"
            "위 기사의 핵심 내용을 정확히 한국어 2줄로 요약하세요.\n"
            "- 각 줄은 45~95자 내외의 완결된 한국어 문장으로 작성하세요.\n"
            "- 불릿 기호나 번호 없이 정확히 2줄만 출력하세요."
        )
        resp = requests.post(
            endpoint,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=8,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        lines = [ln.lstrip("-•*1234567890. ").strip() for ln in text.splitlines() if ln.strip()]
        if len(lines) >= 2:
            return (_polish_line(lines[0]), _polish_line(lines[1]))
    except Exception:
        return None
    return None


def summarize_two_lines(
    title: str,
    raw_summary: str,
    url: str,
    category_key: str,
    source: str,
    matched_keywords: List[str],
    allow_fetch: bool = True,
) -> Tuple[str, str]:
    """Produce a clean, non-redundant 2-line Korean summary for a news article."""
    cat = CATEGORIES[category_key]
    clean_title = clean_korean_news_text(title)
    # Remove trailing " - 언론사명" that Google News appends to titles
    clean_title = re.sub(r"\s*[-|]\s*" + re.escape(source) + r"$", "", clean_title).strip()

    related_headlines = extract_google_news_related(raw_summary, clean_title)
    plain_summary = clean_korean_news_text(strip_html(raw_summary))

    # Remove trailing source name if RSS summary is just "Title Source"
    if plain_summary.endswith(source):
        plain_summary = plain_summary[: -len(source)].strip()

    # Check if RSS summary is short, truncated (ends with ".."), or duplicates the title
    summary_is_thin = (
        len(plain_summary) < 85
        or plain_summary.endswith("..")
        or plain_summary.endswith("…")
        or _text_overlap_ratio(plain_summary, clean_title) > 0.80
    )

    enriched_text = plain_summary
    if summary_is_thin and allow_fetch:
        fetched = fetch_article_lead(url)
        if fetched and len(fetched) >= 50:
            enriched_text = fetched

    # Optional Gemini API summarization when user has GEMINI_API_KEY set
    if enriched_text and len(enriched_text) >= 40:
        llm_result = _try_llm_two_line_summary(clean_title, enriched_text, cat.name, source)
        if llm_result:
            return llm_result

    # Local extractive Korean 2-line summarizer
    sentences = _split_korean_sentences(enriched_text)
    scored = [
        (_score_sentence(s, idx, category_key, clean_title), idx, s)
        for idx, s in enumerate(sentences)
    ]
    # Keep only sentences meaningfully distinct from the title
    informative = [item for item in scored if _text_overlap_ratio(item[2], clean_title) < 0.88]
    informative.sort(key=lambda x: x[0], reverse=True)

    selected: List[Tuple[int, str]] = []
    for _, idx, sent in informative:
        if all(_text_overlap_ratio(sent, prev_s) < 0.65 for _, prev_s in selected):
            selected.append((idx, sent))
        if len(selected) == 2:
            break

    # Preserve original reading order for flow
    selected.sort(key=lambda x: x[0])

    if len(selected) >= 2:
        return (_polish_line(selected[0][1]), _polish_line(selected[1][1]))

    kw_text = "·".join(matched_keywords[:3]) if matched_keywords else cat.name

    if len(selected) == 1:
        # Use title context as Line 1 and the informative extracted sentence as Line 2
        line1 = _polish_line(f"{clean_title} 관련 주요 동향이 보도됐다")
        line2 = _polish_line(selected[0][1])
        if _text_overlap_ratio(line1, line2) > 0.72:
            line1 = line2
            line2 = _polish_line(
                f"{source} 보도 기준 '{kw_text}' 분야의 핵심 현안으로 시장과 업계의 주목을 받고 있다"
            )
        return (line1, line2)

    # Fallback when RSS only provided headline (e.g., Google News redirect without snippet)
    line1 = _polish_line(f"{source} 보도에 따르면 {clean_title} 소식이 전해졌다")
    if related_headlines:
        rel_clean = re.sub(r"\s*[-|]\s*[가-힣A-Za-z0-9\s]+$", "", related_headlines[0]).strip()
        line2 = _polish_line(f"관련 후속 보도로 '{rel_clean}' 등 '{kw_text}' 이슈 논의가 확산되고 있다")
    else:
        line2 = _polish_line(
            f"'{kw_text}' 키워드와 직결된 최신 {cat.name} 동향으로 원문에서 세부 수치와 배경을 확인할 수 있다"
        )
    return (line1, line2)
