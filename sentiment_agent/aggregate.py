"""Layer 3 - Aggregation & Insights.

Collects posts per asset from every source for its exchange, scores them,
and aggregates into one per-ticker view:
  ticker, asset name, current price, sentiment, direction, position,
  support / resistance, n+1 price prediction with backtests, per-source
  breakdown, key topics and sentiment trend.

Data honesty: every source in the output carries "data_status":
"live" (fetched just now) or "sample" (clearly-labelled sample data used
because the live source is inaccessible). The top-level "data_note" says
in plain words which sources are live and which are sample.
"""

from datetime import datetime, timedelta, timezone

from . import fetchers, optional_apis, sample_data
from .config import (
    ASSETS,
    DEFAULT_WINDOW_DAYS,
    EXCHANGE_ASSETS,
    EXCHANGE_SOURCES,
    HANG_SENG_TECH,
    SOURCES,
    TOPICS,
)
from .predict import backtest_sentiment, forecast_next_day
from .prices import momentum, support_resistance
from .sentiment import (
    blend_scores,
    confidence,
    gemini_available,
    gemini_score_posts,
    label_for_score,
    score_posts,
)

# How many sample posts to use per blocked source.
SAMPLE_PER_SOURCE = 4


def _within_window(post, days):
    ts = post.get("timestamp")
    if not ts:
        return True  # undated posts are kept but excluded from trend math
    try:
        when = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return True
    return when >= datetime.now(timezone.utc) - timedelta(days=days)


def _score_with_optional_llm(posts):
    """Rule-based scores, blended with Gemini scores when a key is set."""
    scored, _mean = score_posts(posts)
    rule_scores = [p["score"] for p in scored]
    if gemini_available():
        llm = gemini_score_posts(posts)
        if llm:
            blended = blend_scores(rule_scores, llm)
            for post, score in zip(scored, blended):
                post["score"] = score
                post["llm_scored"] = True
    return scored


def _topics_from_posts(posts, top_n=5):
    counts = {}
    for post in posts:
        text = post.get("text", "").lower()
        for topic in TOPICS:
            if topic.lower() in text:
                counts[topic] = counts.get(topic, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [topic for topic, _ in ranked[:top_n]]


def _trend_from_posts(posts):
    """Compare mean score of the newer half vs the older half of posts."""
    dated = []
    for post in posts:
        ts = post.get("timestamp")
        if not ts:
            continue
        try:
            when = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            continue
        dated.append((when, post["score"]))
    if len(dated) < 4:
        return "insufficient_data"
    dated.sort()
    half = len(dated) // 2
    old_mean = sum(s for _, s in dated[:half]) / half
    new_mean = sum(s for _, s in dated[half:]) / (len(dated) - half)
    diff = new_mean - old_mean
    if diff > 0.10:
        return "improving"
    if diff < -0.10:
        return "declining"
    return "stable"


def _daily_sentiment_series(scored_posts):
    """Daily mean sentiment, oldest first: [(date, mean_score)]."""
    by_day = {}
    for post in scored_posts:
        ts = post.get("timestamp")
        if not ts:
            continue
        try:
            day = datetime.fromisoformat(ts.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            continue
        by_day.setdefault(day, []).append(post["score"])
    return sorted(
        (day, round(sum(v) / len(v), 3)) for day, v in by_day.items()
    )


def collect_posts_for_asset(symbol, days=DEFAULT_WINDOW_DAYS, live=True):
    """Fetch posts for one asset from all its exchange's sources.

    Returns (sources, all_scored_posts) where sources is the per-source
    breakdown for the JSON output.
    """
    asset = ASSETS[symbol]
    exchange = asset["exchange"]
    query = asset["short"]
    sources_out = []
    all_posts = []

    def _add_source(name, fetch_fn, sample_source=None):
        posts, status, note = None, "unavailable", ""
        if live:
            try:
                posts, status, note = fetch_fn()
            except Exception as exc:  # noqa: BLE001 - never crash on a source
                posts, status, note = None, "unavailable", f"fetch error: {exc}"
        if status == "live" and posts:
            kept = [p for p in posts if _within_window(p, days)]
            scored = _score_with_optional_llm(kept)
            mean = sum(p["score"] for p in scored) / len(scored) if scored else 0.0
            sources_out.append(
                {
                    "source": name,
                    "sentiment": label_for_score(mean),
                    "score": round(mean, 3),
                    "weight": SOURCES[name]["weight"],
                    "post_count": len(scored),
                    "data_status": "live",
                    "note": note,
                    "sample_posts": [
                        {
                            "text": p["text"][:280],
                            "author": p.get("author"),
                            "timestamp": p.get("timestamp"),
                            "score": p["score"],
                        }
                        for p in scored[:3]
                    ],
                }
            )
            all_posts.extend(scored)
            return
        # Live fetch failed (or live mode off): clearly-labelled sample data.
        sample = []
        if sample_source:
            sample = sample_data.sample_posts_for_sources(
                symbol, asset, [sample_source], SAMPLE_PER_SOURCE
            )
            sample = [p for p in sample if _within_window(p, days)]
        if sample:
            scored = _score_with_optional_llm(sample)
            mean = sum(p["score"] for p in scored) / len(scored)
            sources_out.append(
                {
                    "source": f"{name} (sample data)",
                    "sentiment": label_for_score(mean),
                    "score": round(mean, 3),
                    "weight": SOURCES[name]["weight"],
                    "post_count": len(scored),
                    "data_status": "sample",
                    "note": f"Live source unavailable ({note}). Showing clearly-labelled sample data instead.",
                    "sample_posts": [
                        {
                            "text": p["text"][:280],
                            "author": p.get("author"),
                            "timestamp": p.get("timestamp"),
                            "score": p["score"],
                            "is_sample": True,
                        }
                        for p in scored[:3]
                    ],
                }
            )
            all_posts.extend(scored)
        else:
            sources_out.append(
                {
                    "source": name,
                    "sentiment": "neutral",
                    "score": 0.0,
                    "weight": SOURCES[name]["weight"],
                    "post_count": 0,
                    "data_status": "unavailable",
                    "note": note or "No data and no sample fallback for this source.",
                    "sample_posts": [],
                }
            )

    if exchange == "HKG":
        _add_source(
            "Yahoo Finance News",
            lambda: fetchers.fetch_yahoo_news(query, count=8),
        )
        _add_source(
            "Reddit",
            lambda: fetchers.fetch_reddit(query, subreddit="stocks"),
            sample_source="Reddit",
        )
        _add_source(
            "LIHKG",
            lambda: fetchers.fetch_lihkg(query),
            sample_source="LIHKG",
        )
        _add_source(
            "AAStocks",
            lambda: fetchers.fetch_aastocks(query),
            sample_source="AAStocks",
        )
        _add_source(
            "Xueqiu",
            lambda: fetchers.fetch_xueqiu(query),
            sample_source="Xueqiu",
        )
    else:  # KRX
        _add_source(
            "Yahoo Finance News",
            lambda: fetchers.fetch_yahoo_news(query, count=8),
        )
        _add_source(
            "Naver Finance",
            lambda: fetchers.fetch_naver_board(symbol.split(".")[0]),
            sample_source="Naver Finance",
        )
        _add_source(
            "Daum",
            lambda: fetchers.fetch_daum(symbol.split(".")[0]),
            sample_source="Daum",
        )

    # Optional services, only when the candidate configured keys.
    if live and optional_apis.exa_configured():
        _add_source("Exa", lambda: optional_apis.fetch_exa_news(query, count=5))
    if live and optional_apis.apify_configured():
        _add_source("Apify", lambda: optional_apis.fetch_apify_posts(query, count=5))

    return sources_out, all_posts


def _aggregate_score(sources):
    """Weighted mean of per-source scores, normalised over sources with posts."""
    total_weight = 0.0
    weighted = 0.0
    for src in sources:
        if src["post_count"] > 0:
            total_weight += src["weight"]
            weighted += src["weight"] * src["score"]
    if total_weight == 0:
        return 0.0
    return round(weighted / total_weight, 3)


def _direction(score):
    if score >= 0.15:
        return "up"
    if score <= -0.15:
        return "down"
    return "neutral"


def build_ticker_view(symbol, days=DEFAULT_WINDOW_DAYS, live=True, bars=None):
    """Full per-ticker view: sentiment + price + prediction."""
    asset = ASSETS[symbol]
    sources, posts = collect_posts_for_asset(symbol, days=days, live=live)
    score = _aggregate_score(sources)
    label = label_for_score(score)
    source_scores = [s["score"] for s in sources if s["post_count"] > 0]
    conf = confidence(len(posts), source_scores)
    live_sources = [s["source"] for s in sources if s["data_status"] == "live"]
    sample_sources = [s["source"] for s in sources if s["data_status"] == "sample"]
    data_note = (
        f"Live data from: {', '.join(live_sources) if live_sources else 'none'}. "
        f"Sample data (clearly labelled, used because the live source is blocked) from: "
        f"{', '.join(sample_sources) if sample_sources else 'none'}."
    )

    price, currency, meta = None, None, None
    if bars is None and live:
        from .prices import get_price_history

        bars, meta, _note = get_price_history(symbol)
    support, resistance, pivot = (None, None, None)
    mom5 = mom10 = None
    if bars:
        support, resistance, pivot = support_resistance(bars)
        mom5 = momentum(bars, 5)
        mom10 = momentum(bars, 10)
        price = bars[-1]["close"]
        if meta:
            price = meta.get("regularMarketPrice") or price
            currency = meta.get("currency")

    prediction = forecast_next_day(symbol, score, bars=bars) if bars else {
        "predicted_price": None,
        "predicted_change_pct": None,
        "model": "no price data available",
        "backtest_price": None,
        "backtest_sentiment": None,
    }
    if prediction.get("backtest_sentiment") is None and bars:
        series = _daily_sentiment_series(posts)
        prediction["backtest_sentiment"] = backtest_sentiment(series, bars)

    summary = (
        f"Sentiment on {asset['name']} ({symbol}) is {label} "
        f"(score {score:.2f}, confidence {conf:.0%}) from {len(posts)} posts "
        f"across {len([s for s in sources if s['post_count'] > 0])} sources over "
        f"the last {days} days. Trend: {_trend_from_posts(posts)}. "
        + (
            f"Current price {price} {currency or ''}. "
            if price is not None
            else "No live price available. "
        )
        + (
            f"Predicted price at n+1: {prediction['predicted_price']} "
            f"({prediction['predicted_change_pct']:+.2f}%)."
            if prediction.get("predicted_price") is not None
            else "No price prediction available."
        )
    )

    return {
        "ticker": symbol,
        "asset_name": asset["name"],
        "exchange": asset["exchange"],
        "sector": asset["sector"],
        "sentiment": label,
        "score": score,
        "confidence": conf,
        "direction": _direction(score),
        "position": "none",
        "current_price": price,
        "currency": currency,
        "support": support,
        "resistance": resistance,
        "pivot": pivot,
        "momentum_5d_pct": mom5,
        "momentum_10d_pct": mom10,
        "prediction": prediction,
        "summary": summary,
        "sources": sources,
        "key_topics": _topics_from_posts(posts),
        "sentiment_trend": _trend_from_posts(posts),
        "data_note": data_note,
        "post_count": len(posts),
    }
