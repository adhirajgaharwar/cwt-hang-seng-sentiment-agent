"""Configuration: assets, sources, weights and keyword lists.

Exchanges covered:
  HKG - Hong Kong Stock Exchange (Hang Seng), the primary exchange.
  KRX - Korea Exchange, the second exchange (Korean sources are the
        differentiator of this system: Naver Finance discussion boards,
        Daum forums, KakaoTalk/Telegram channels, Blind).
"""

# ---------------------------------------------------------------- assets
# Five assets per exchange, as the assignment asks for 5 assets in each
# exchange. Prices come from Yahoo Finance (free, no key required).
ASSETS = {
    "9988.HK": {
        "name": "Alibaba Group Holding Limited",
        "short": "Alibaba",
        "local_name": "阿里巴巴",
        "exchange": "HKG",
        "sector": "Technology",
        "keywords": ["alibaba", "baba", "9988", "aliyun", "taobao", "tmall", "阿里巴巴"],
    },
    "0700.HK": {
        "name": "Tencent Holdings Ltd",
        "short": "Tencent",
        "exchange": "HKG",
        "local_name": "腾讯",
        "sector": "Technology",
        "keywords": ["tencent", "0700", "wechat", "weixin", "qq", "腾讯"],
    },
    "3690.HK": {
        "name": "Meituan",
        "short": "Meituan",
        "local_name": "美团",
        "exchange": "HKG",
        "sector": "Technology",
        "keywords": ["meituan", "3690", "美团"],
    },
    "1810.HK": {
        "name": "Xiaomi Corporation",
        "short": "Xiaomi",
        "local_name": "小米",
        "exchange": "HKG",
        "sector": "Technology",
        "keywords": ["xiaomi", "1810", "redmi", "小米"],
    },
    "0005.HK": {
        "name": "HSBC Holdings plc",
        "short": "HSBC",
        "local_name": "汇丰",
        "exchange": "HKG",
        "sector": "Financials",
        "keywords": ["hsbc", "0005", "汇丰"],
    },
    "005930.KS": {
        "name": "Samsung Electronics Co., Ltd.",
        "short": "Samsung Electronics",
        "local_name": "삼성전자",
        "exchange": "KRX",
        "sector": "Technology",
        "keywords": ["samsung", "005930", "삼성전자", "삼성"],
    },
    "000660.KS": {
        "name": "SK hynix Inc.",
        "short": "SK hynix",
        "local_name": "SK하이닉스",
        "exchange": "KRX",
        "sector": "Technology",
        "keywords": ["sk hynix", "hynix", "000660", "하이닉스"],
    },
    "005380.KS": {
        "name": "Hyundai Motor Company",
        "short": "Hyundai Motor",
        "local_name": "현대차",
        "exchange": "KRX",
        "sector": "Consumer Cyclical",
        "keywords": ["hyundai motor", "hyundai", "005380", "현대차"],
    },
    "035420.KS": {
        "name": "NAVER Corporation",
        "short": "NAVER",
        "local_name": "네이버",
        "exchange": "KRX",
        "sector": "Technology",
        "keywords": ["naver", "035420", "네이버"],
    },
    "373220.KS": {
        "name": "LG Energy Solution, Ltd.",
        "short": "LG Energy Solution",
        "local_name": "LG에너지솔루션",
        "exchange": "KRX",
        "sector": "Technology",
        "keywords": ["lg energy solution", "lg energy", "373220", "LG에너지솔루션"],
    },
}

# Hang Seng Tech sector constituents tracked by this system.
HANG_SENG_TECH = ["9988.HK", "0700.HK", "3690.HK", "1810.HK"]

# Assets per exchange, in the order used by the visual report.
EXCHANGE_ASSETS = {
    "HKG": ["9988.HK", "0700.HK", "3690.HK", "1810.HK", "0005.HK"],
    "KRX": ["005930.KS", "000660.KS", "005380.KS", "035420.KS", "373220.KS"],
}

# ------------------------------------------------------- sentiment sources
# Weight of each source in the aggregate score (normalised over the sources
# that actually returned posts for a query). "status" is what probing from
# this machine found; see README for the full limitations table.
SOURCES = {
    "Yahoo Finance News": {"weight": 0.30, "language": "en"},
    "Reddit": {"weight": 0.20, "language": "en"},
    "LIHKG": {"weight": 0.20, "language": "zh"},
    "AAStocks": {"weight": 0.15, "language": "en"},
    "Naver Finance": {"weight": 0.15, "language": "ko"},
    "Xueqiu": {"weight": 0.15, "language": "zh"},
    "Weibo": {"weight": 0.10, "language": "zh"},
    "Daum": {"weight": 0.10, "language": "ko"},
    "Exa": {"weight": 0.25, "language": "en"},
    "Apify": {"weight": 0.25, "language": "en"},
}

# Which sources are attempted for each exchange (the assignment asks for at
# least 2 different sources per exchange).
EXCHANGE_SOURCES = {
    "HKG": ["Yahoo Finance News", "Reddit", "LIHKG", "AAStocks", "Xueqiu"],
    "KRX": ["Yahoo Finance News", "Naver Finance", "Daum"],
}

# ------------------------------------------------------------- keywords
# Multilingual keyword lists for the rule-based sentiment scorer.
POSITIVE_WORDS = {
    "en": [
        "rally", "surge", "jump", "gain", "gains", "beat", "beats", "strong",
        "growth", "profit", "bullish", "upgrade", "buy", "outperform",
        "record", "rebound", "recovery", "soar", "soars", "optimism",
        "positive", "rising", "rise", "higher", "boost", "boosts",
        "breakthrough", "demand", "expansion", "buyback", "upbeat",
        "beat expectations", "better than expected", "raised guidance",
    ],
    "zh": [
        "上涨", "利好", "看涨", "增长", "盈利", "强劲", "反弹", "突破",
        "买入", "增持", "乐观", "回升", "创新高", "大涨", "涨停",
        "业绩好", "超预期", "回购", "向好",
    ],
    "ko": [
        "상승", "호재", "강세", "성장", "이익", "실적", "반등", "돌파",
        "매수", "목표가", "상향", "낙관", "급등", "신고가", "호실적",
        "기대", "매수세",
    ],
}

NEGATIVE_WORDS = {
    "en": [
        "fall", "falls", "drop", "drops", "plunge", "slump", "decline",
        "declines", "loss", "losses", "bearish", "downgrade", "sell",
        "miss", "misses", "weak", "weakness", "risk", "risks", "crash",
        "tumble", "tumbles", "slide", "slides", "cut", "cuts", "warning",
        "probe", "investigation", "tariff", "tariffs", "slowdown",
        "disappointing", "fear", "fears", "selloff", "sell-off", "dip",
        "missed guidance", "worse than expected", "lowered guidance",
    ],
    "zh": [
        "下跌", "利空", "看跌", "下滑", "亏损", "疲软", "暴跌", "大跌",
        "跌停", "卖出", "减持", "悲观", "风险", "监管", "处罚",
        "业绩差", "低于预期", "抛售", "承压", "观望",
    ],
    "ko": [
        "하락", "악재", "약세", "손실", "부진", "급락", "폭락", "매도",
        "하향", "비관", "리스크", "규제", "실적부진", "우려", "조정",
        "관망", "매도세",
    ],
}

# Topic vocabulary used to extract key topics from post text.
TOPICS = [
    "earnings", "cloud", "AI", "chip", "HBM", "tariff", "regulation",
    "buyback", "guidance", "demand", "supply", "rate cut", "antitrust",
    "EV", "semiconductor", "memory", "dividend", "revenue", "profit",
    "growth", "stimulus", "export", "subsidy", "layoffs",
]

# Sentiment label thresholds on the aggregate score (-1 .. 1).
LABEL_BANDS = [
    (0.45, "very_positive"),
    (0.15, "moderately_positive"),
    (-0.15, "neutral"),
    (-0.45, "moderately_negative"),
    (-1.01, "very_negative"),
]

DEFAULT_WINDOW_DAYS = 10  # the assignment asks for the last 10 days
