"""Configuration for the Korean Morning News Briefing Bot."""

from dataclasses import dataclass, field
from typing import Dict, List
from urllib.parse import quote_plus


@dataclass(frozen=True)
class CategoryConfig:
    key: str
    name: str
    badge_label: str
    description: str
    keywords: List[str]
    aliases: Dict[str, List[str]] = field(default_factory=dict)
    google_queries: List[str] = field(default_factory=list)


CATEGORIES: Dict[str, CategoryConfig] = {
    "construction": CategoryConfig(
        key="construction",
        name="건설",
        badge_label="건설 · 부동산",
        description="부동산 시장, 건설사 실적·수주, 스마트건설 및 인프라 동향",
        keywords=["부동산", "건설사", "수주", "스마트건설", "인프라"],
        aliases={
            "부동산": ["아파트", "분양", "재건축", "재개발", "주택시장", "전세", "청약"],
            "건설사": ["건설업계", "현대건설", "삼성물산", "대우건설", "GS건설", "DL이앤씨", "포스코이앤씨"],
            "수주": ["해외수주", "도시정비", "플랜트", "시공권"],
            "스마트건설": ["BIM", "모듈러", "프롭테크", "건설자동화"],
            "인프라": ["SOC", "철도", "도로", "공항", "항만", "GTX"],
        },
        google_queries=[
            "부동산 OR 건설사 OR \"건설 수주\" OR 해외건설 when:1d",
            "스마트건설 OR \"건설 인프라\" OR 재건축 OR SOC when:1d",
        ],
    ),
    "tech": CategoryConfig(
        key="tech",
        name="기술",
        badge_label="기술 · IT/AI",
        description="인공지능(AI), 반도체, 로보틱스, 디지털트윈 및 스타트업 생태계",
        keywords=["AI", "반도체", "로봇", "디지털트윈", "스타트업"],
        aliases={
            "AI": ["인공지능", "생성형AI", "LLM", "에이전트", "오픈AI", "엔비디아", "구글", "제미나이"],
            "반도체": ["HBM", "파운드리", "메모리", "삼성전자", "SK하이닉스", "TSMC", "칩"],
            "로봇": ["휴머노이드", "로보틱스", "자율주행", "피지컬AI"],
            "디지털트윈": ["가상공장", "시뮬레이션", "스마트팩토리", "3D트윈"],
            "스타트업": ["벤처", "유니콘", "시리즈A", "시리즈B", "투자유치", "액셀러레이터"],
        },
        google_queries=[
            "AI OR 반도체 OR 로봇 when:1d",
            "디지털트윈 OR 스타트업 IT when:1d",
        ],
    ),
    "economy": CategoryConfig(
        key="economy",
        name="경제",
        badge_label="경제 · 금융",
        description="기준금리, 환율, 거시경제 지표, 투자 흐름 및 한국은행 통화정책",
        keywords=["금리", "환율", "거시경제", "투자", "한국은행"],
        aliases={
            "금리": ["기준금리", "국채금리", "연준", "FOMC", "금통위", "통화정책"],
            "환율": ["원달러", "달러", "외환시장", "엔화", "강달러", "약달러"],
            "거시경제": ["물가", "인플레이션", "GDP", "성장률", "수출", "경기", "고용"],
            "투자": ["증시", "코스피", "코스닥", "ETF", "외국인", "기관투자", "채권", "펀드"],
            "한국은행": ["한은", "이창용", "금융통화위원회"],
        },
        google_queries=[
            "금리 OR 환율 OR 한국은행 when:1d",
            "거시경제 OR 투자 증시 경제 when:1d",
        ],
    ),
}

CATEGORY_ORDER = ["construction", "tech", "economy"]


def build_google_news_rss_url(query: str) -> str:
    encoded = quote_plus(query)
    return f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"


# Direct Korean media RSS feeds (verified HTTP 200, richer descriptions + direct links)
DIRECT_RSS_FEEDS = [
    # 매일경제 (Maeil Business Newspaper)
    {"name": "매일경제 부동산", "url": "https://www.mk.co.kr/rss/50300009/", "source": "매일경제", "hint": "construction"},
    {"name": "매일경제 경제", "url": "https://www.mk.co.kr/rss/30100041/", "source": "매일경제", "hint": "economy"},
    {"name": "매일경제 기업·경영", "url": "https://www.mk.co.kr/rss/50100032/", "source": "매일경제", "hint": None},
    {"name": "매일경제 헤드라인", "url": "https://www.mk.co.kr/rss/30000001/", "source": "매일경제", "hint": None},
    # 연합뉴스 (Yonhap News Agency)
    {"name": "연합뉴스 경제", "url": "https://www.yna.co.kr/rss/economy.xml", "source": "연합뉴스", "hint": "economy"},
    {"name": "연합뉴스 산업", "url": "https://www.yna.co.kr/rss/industry.xml", "source": "연합뉴스", "hint": None},
    {"name": "연합뉴스 증권/마켓", "url": "https://www.yna.co.kr/rss/market.xml", "source": "연합뉴스", "hint": "economy"},
    # 조선일보 · 동아일보 · SBS (주요 종합 경제/부동산/산업)
    {"name": "조선일보 경제", "url": "https://www.chosun.com/arc/outboundfeeds/rss/category/economy/?outputType=xml", "source": "조선일보", "hint": None},
    {"name": "동아일보 경제", "url": "https://rss.donga.com/economy.xml", "source": "동아일보", "hint": None},
    {"name": "SBS 경제", "url": "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=02&plink=RSSREADER", "source": "SBS", "hint": "economy"},
    # 전자신문 (ETNews - Tech/AI/Semiconductor/Robotics)
    {"name": "전자신문 속보", "url": "https://rss.etnews.com/Section901.xml", "source": "전자신문", "hint": "tech"},
    {"name": "전자신문 인기기사", "url": "https://rss.etnews.com/Section902.xml", "source": "전자신문", "hint": "tech"},
]

# Contextual domain guard terms for construction (prevents shipbuilding/IT contracts matching "수주"/"인프라")
CONSTRUCTION_CONTEXT_TERMS = [
    "건설", "부동산", "아파트", "주택", "분양", "재건축", "재개발", "정비사업",
    "시공", "토목", "건축", "플랜트", "국토", "철도", "도로", "교량", "공항",
    "항만", "도시", "신도시", "전세", "매매", "청약", "GTX", "SOC", "BIM",
    "모듈러", "프롭테크", "단지", "입주", "공사", "현대건설", "삼성물산",
    "대우건설", "GS건설", "DL이앤씨", "포스코이앤씨", "HDC현대산업개발",
]

# Major Korean economic/tech/daily press outlets for importance weighting
MAJOR_OUTLETS = {
    "매일경제": 10,
    "한국경제": 10,
    "연합뉴스": 10,
    "서울경제": 9,
    "조선비즈": 9,
    "머니투데이": 9,
    "이데일리": 9,
    "전자신문": 9,
    "파이낸셜뉴스": 8,
    "헤럴드경제": 8,
    "아시아경제": 8,
    "뉴스1": 8,
    "뉴시스": 8,
    "조선일보": 8,
    "중앙일보": 8,
    "동아일보": 8,
    "한겨레": 8,
    "경향신문": 8,
    "한국경제TV": 8,
    "SBS Biz": 8,
    "디지털타임스": 8,
    "지디넷코리아": 8,
    "블로터": 7,
    "AI타임스": 8,
    "대한경제": 8,
    "건설경제": 8,
}

DEFAULT_MAX_AGE_HOURS = 24
TOP_N_PER_CATEGORY = 5
REQUEST_TIMEOUT_SECONDS = 10
ARTICLE_FETCH_TIMEOUT_SECONDS = 4
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
