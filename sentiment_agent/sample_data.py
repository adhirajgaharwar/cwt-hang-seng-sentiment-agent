"""Clearly-labelled SAMPLE data.

Every post produced by this module is sample data, not real scraped data.
It is used ONLY as a fallback when a live source is genuinely inaccessible
from this machine (Reddit returns HTTP 403, LIHKG returns HTTP 404,
Xueqiu is behind a JavaScript WAF challenge, Weibo needs a login,
Naver discussion boards render client-side with no post data in the HTML).

Every sample post carries "is_sample": True, its "source" field is suffixed
with "(sample data)", and the UI / JSON output marks the whole source as
"sample" so sample data is never presented as real data.

The text is deterministic (seeded) so repeated runs give the same output.
Timestamps are spread over the last 10 days relative to the run time, which
is the ingestion window the assignment asks for.
"""

import random
from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------- templates
# (language, source, text template). {name} is the asset's local name,
# {short} is its short English name.
_TEMPLATES = [
    ("en", "Reddit", "{short} cloud revenue beat expectations this quarter. AI demand is real and the backlog keeps growing. Holding."),
    ("en", "Reddit", "Every rally in {short} gets sold. Not touching it until it holds above the recent high for a week."),
    ("en", "Reddit", "{short} buyback is finally big enough to matter. Slowly accumulating on dips."),
    ("en", "Reddit", "Trimmed some {short} after the pop. Valuation looks fair now, waiting for the next earnings to decide."),
    ("en", "Reddit", "The {short} earnings call sounded confident on margins. Cautiously optimistic here."),
    ("en", "Reddit", "Weak guidance from {short} again. The street wanted more and the stock is paying for it."),
    ("en", "Reddit", "{short} is cheap on paper but sentiment is dead. Dead money until something changes."),
    ("en", "Reddit", "Good quarter for {short}, bad tape overall. The stock fell with the market anyway."),
    ("en", "AAStocks", "{short} shares rose after the broker upgraded the stock, citing stronger demand and a better margin outlook."),
    ("en", "AAStocks", "Analysts cut their target price on {short} after the latest results missed expectations."),
    ("zh", "LIHKG", "{name}云业务增长超预期，AI订单排满了，继续持有。"),
    ("zh", "LIHKG", "大盘拖累，{name}跟跌，短期先观望。"),
    ("zh", "LIHKG", "{name}回购力度不错，逢低慢慢吸。"),
    ("zh", "LIHKG", "{name}业绩不及预期，短期承压。"),
    ("zh", "LIHKG", "外资在买{name}，但散户还在抛，分歧很大。"),
    ("zh", "LIHKG", "{name}估值已经很低了，左侧慢慢布局。"),
    ("zh", "Xueqiu", "{name}三季度利润增长超预期，云计算是最大亮点。"),
    ("zh", "Xueqiu", "监管风险还在，{name}短期难有大行情。"),
    ("ko", "Naver Finance", "{name} HBM 수주 소식에 강세, 목표가 상향 조정 나왔다."),
    ("ko", "Naver Finance", "외국인 매도에 {name} 조정 중, 단기 관망."),
    ("ko", "Naver Finance", "{name} 실적 기대감에 매수세 유입, 반등 시도."),
    ("ko", "Naver Finance", "{name} 목표가 하향 소식에 약세, 조심해야 한다."),
    ("ko", "Naver Finance", "{name} 배당 매력 부각, 장기 보유 관점."),
    ("ko", "Daum", "{name} 실적 발표 앞두고 관망세, 방향성 불확실."),
    ("ko", "Daum", "{name} 신제품 기대감에 상승, 거래량도 늘었다."),
]

# Which sample sources apply to each exchange.
_EXCHANGE_SAMPLE_SOURCES = {
    "HKG": ["Reddit", "LIHKG", "AAStocks", "Xueqiu"],
    "KRX": ["Naver Finance", "Daum"],
}


def sample_posts_for_asset(symbol, asset, count_per_source=4, seed=42):
    """Return a list of labelled sample posts for one asset.

    Deterministic: the same (symbol, seed) always gives the same posts.
    """
    rng = random.Random(f"{seed}:{symbol}")
    now = datetime.now(timezone.utc)
    posts = []
    sources = _EXCHANGE_SAMPLE_SOURCES.get(asset["exchange"], ["Reddit"])
    for source in sources:
        pool = [t for t in _TEMPLATES if t[1] == source]
        if not pool:
            continue
        rng.shuffle(pool)
        for lang, _src, template in pool[:count_per_source]:
            days_ago = rng.randint(0, 9)
            hours_ago = rng.randint(0, 23)
            ts = now - timedelta(days=days_ago, hours=hours_ago)
            text = template.format(name=asset["local_name"], short=asset["short"])
            posts.append(
                {
                    "text": text,
                    "author": f"sample_user_{rng.randint(100, 999)}",
                    "timestamp": ts.isoformat().replace("+00:00", "Z"),
                    "likes": rng.randint(3, 420),
                    "reposts": rng.randint(0, 60),
                    "views": rng.randint(50, 5000),
                    "source": f"{source} (sample data)",
                    "language": lang,
                    "is_sample": True,
                }
            )
    posts.sort(key=lambda p: p["timestamp"], reverse=True)
    return posts


def sample_posts_for_sources(symbol, asset, sources, count_per_source=4, seed=42):
    """Sample posts restricted to the given source names (for fallback use)."""
    all_posts = sample_posts_for_asset(symbol, asset, count_per_source, seed)
    wanted = {f"{s} (sample data)" for s in sources}
    return [p for p in all_posts if p["source"] in wanted]
