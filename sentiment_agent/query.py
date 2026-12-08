"""Query parsing and answer building.

Understands the three example questions from the assignment workflow:
  "What is the sentiment on Alibaba (9988.HK) this week?"
  "Compare sentiment on Tencent vs. Alibaba over the past month"
  "What are traders saying about Hang Seng's tech sector today?"
plus any "<ticker>" / "compare A vs B" / "<sector>" phrasing.

The answer JSON keeps the fields the assignment workflow expects:
  query, sentiment, confidence, summary, sources[] (source, sentiment,
  weight, sample_posts), key_topics, sentiment_trend
and adds the per-ticker fields the brief asks for (ticker, asset name,
current price, direction, position, support / resistance, prediction).
"""

import re
from datetime import datetime, timezone

from .aggregate import _direction, build_ticker_view
from .config import ASSETS, DEFAULT_WINDOW_DAYS, HANG_SENG_TECH
from .sentiment import confidence, label_for_score

COMPARE_WORDS = [" vs ", " vs. ", " versus ", "compare ", "comparison "]


def _find_tickers(text):
    """Return asset symbols mentioned in the text, in config order."""
    lowered = text.lower()
    found = []
    for symbol, asset in ASSETS.items():
        haystacks = [asset["short"].lower(), asset["name"].lower(), symbol.lower()]
        haystacks += [k.lower() for k in asset["keywords"]]
        if any(h in lowered for h in haystacks if len(h) >= 3):
            found.append(symbol)
    return found


def _find_window_days(text):
    lowered = text.lower()
    if "today" in lowered:
        return 1
    if "past month" in lowered or "last month" in lowered or "month" in lowered:
        return 30
    if "week" in lowered:
        return 7
    if "10 days" in lowered or "ten days" in lowered:
        return 10
    match = re.search(r"(\d+)\s*days?", lowered)
    if match:
        return max(1, min(90, int(match.group(1))))
    return DEFAULT_WINDOW_DAYS


def parse_query(text):
    """Parse a natural-language query into {kind, tickers, days}."""
    lowered = text.lower()
    tickers = _find_tickers(text)
    days = _find_window_days(text)
    is_compare = any(w in lowered for w in COMPARE_WORDS) and len(tickers) >= 2
    is_sector = (
        "tech sector" in lowered
        or "hang seng tech" in lowered
        or "technology sector" in lowered
        or "hsi tech" in lowered
    )
    if is_compare:
        return {"kind": "compare", "tickers": tickers[:2], "days": days}
    if is_sector or not tickers:
        return {"kind": "sector", "tickers": list(HANG_SENG_TECH), "days": days}
    return {"kind": "single", "tickers": tickers[:1], "days": days}


def _sector_sources(views):
    """Merge per-ticker source breakdowns into one sector breakdown.

    Sources with the same base name (e.g. "Reddit" and
    "Reddit (sample data)") are merged into one row; data_status is the
    best of the merged rows (live > sample > unavailable).
    """
    _RANK = {"live": 2, "sample": 1, "unavailable": 0}
    merged = {}
    for view in views:
        for src in view["sources"]:
            key = src["source"].replace(" (sample data)", "")
            entry = merged.setdefault(
                key,
                {
                    "source": key,
                    "sentiment": "neutral",
                    "score": 0.0,
                    "weight": src["weight"],
                    "post_count": 0,
                    "data_status": "unavailable",
                    "note": src["note"],
                    "sample_posts": [],
                },
            )
            entry["post_count"] += src["post_count"]
            entry["sample_posts"].extend(src["sample_posts"][:2])
            entry["_weighted"] = entry.get("_weighted", 0.0) + src["weight"] * src["score"]
            entry["_weight"] = entry.get("_weight", 0.0) + src["weight"]
            if _RANK[src["data_status"]] > _RANK[entry["data_status"]]:
                entry["data_status"] = src["data_status"]
                entry["note"] = src["note"]
    out = []
    for entry in merged.values():
        weight = entry.pop("_weight", 0.0)
        weighted = entry.pop("_weighted", 0.0)
        entry["score"] = round(weighted / weight, 3) if weight else 0.0
        entry["sentiment"] = label_for_score(entry["score"])
        entry["sample_posts"] = entry["sample_posts"][:3]
        if entry["data_status"] == "sample":
            entry["source"] = entry["source"] + " (sample data)"
        out.append(entry)
    return out


def _aggregate_views(views):
    """Combine per-ticker views into one aggregate sentiment."""
    total_posts = sum(v["post_count"] for v in views)
    if total_posts == 0:
        return 0.0, 0.0
    weighted = sum(v["score"] * v["post_count"] for v in views)
    score = round(weighted / total_posts, 3)
    source_scores = []
    for view in views:
        source_scores.extend(
            s["score"] for s in view["sources"] if s["post_count"] > 0
        )
    return score, confidence(total_posts, source_scores)


def answer(query_text, live=True):
    """Answer a query. Returns a JSON-serialisable dict."""
    parsed = parse_query(query_text)
    days = parsed["days"]
    views = [build_ticker_view(sym, days=days, live=live) for sym in parsed["tickers"]]
    score, conf = _aggregate_views(views)
    label = label_for_score(score)
    sources = _sector_sources(views) if len(views) > 1 else views[0]["sources"]
    topics = []
    for view in views:
        for topic in view["key_topics"]:
            if topic not in topics:
                topics.append(topic)
    trends = [v["sentiment_trend"] for v in views if v["sentiment_trend"] != "insufficient_data"]
    if not trends:
        trend = "insufficient_data"
    elif all(t == "improving" for t in trends):
        trend = "improving"
    elif all(t == "declining" for t in trends):
        trend = "declining"
    else:
        trend = "stable"

    live_note = "; ".join(v["data_note"] for v in views)
    if parsed["kind"] == "single":
        view = views[0]
        summary = view["summary"]
    elif parsed["kind"] == "compare":
        a, b = views[0], views[1]
        better = a if a["score"] >= b["score"] else b
        summary = (
            f"Over the last {days} days, {better['asset_name']} has the more "
            f"positive sentiment ({better['sentiment']}, score {better['score']:.2f}) "
            f"vs {a['asset_name'] if better is b else b['asset_name']} "
            f"({(b if better is a else a)['sentiment']}, "
            f"score {(b if better is a else a)['score']:.2f}). Overall sentiment "
            f"across both is {label} (confidence {conf:.0%})."
        )
    else:
        names = ", ".join(v["asset_name"] for v in views)
        summary = (
            f"Hang Seng Tech sector sentiment is {label} (score {score:.2f}, "
            f"confidence {conf:.0%}) from {sum(v['post_count'] for v in views)} "
            f"posts across {names} over the last {days} day(s). "
            f"Trend: {trend}."
        )

    result = {
        "query": query_text,
        "sentiment": label,
        "confidence": conf,
        "summary": summary,
        "sources": sources,
        "key_topics": topics[:5],
        "sentiment_trend": trend,
        "window_days": days,
        "data_note": live_note,
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "model_note": (
            "Rule-based multilingual keyword sentiment"
            + (" + Gemini LLM blend (GOOGLE_API_KEY set)" if _llm_on() else " (no LLM key set)")
            + "; n+1 price forecast is a momentum OLS baseline plus a small "
            "sentiment tilt (see README for validation limits)."
        ),
    }
    if parsed["kind"] == "single":
        view = views[0]
        result.update(
            {
                "ticker": view["ticker"],
                "asset_name": view["asset_name"],
                "exchange": view["exchange"],
                "current_price": view["current_price"],
                "currency": view["currency"],
                "direction": view["direction"],
                "position": view["position"],
                "support": view["support"],
                "resistance": view["resistance"],
                "pivot": view["pivot"],
                "momentum_5d_pct": view["momentum_5d_pct"],
                "momentum_10d_pct": view["momentum_10d_pct"],
                "prediction": view["prediction"],
            }
        )
    elif parsed["kind"] == "compare":
        result["comparison"] = {
            view["ticker"]: {
                "asset_name": view["asset_name"],
                "sentiment": view["sentiment"],
                "score": view["score"],
                "confidence": view["confidence"],
                "direction": view["direction"],
                "current_price": view["current_price"],
                "predicted_price_next_day": view["prediction"].get("predicted_price"),
                "predicted_change_pct": view["prediction"].get("predicted_change_pct"),
                "support": view["support"],
                "resistance": view["resistance"],
            }
            for view in views
        }
    else:
        result["tickers"] = [
            {
                "ticker": view["ticker"],
                "asset_name": view["asset_name"],
                "sentiment": view["sentiment"],
                "score": view["score"],
                "direction": view["direction"],
                "current_price": view["current_price"],
                "predicted_price_next_day": view["prediction"].get("predicted_price"),
                "post_count": view["post_count"],
            }
            for view in views
        ]
    return result


def _llm_on():
    from .sentiment import gemini_available

    return gemini_available()
