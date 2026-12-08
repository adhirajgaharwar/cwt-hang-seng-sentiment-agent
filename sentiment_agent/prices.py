"""Price ingestion and technical levels.

Prices come from the Yahoo Finance chart API (free, no key required).
Support / resistance are computed from the last 10 trading days:
  support    = lowest low of the window
  resistance = highest high of the window
  pivot      = (high + low + close) / 3 of the latest bar
"""

from .fetchers import fetch_yahoo_chart


def get_price_history(symbol, range_="3mo"):
    """Return (bars, meta, note). bars are oldest-first daily bars."""
    return fetch_yahoo_chart(symbol, range_=range_)


def current_price(symbol):
    """Return (price, currency, note) or (None, None, note)."""
    bars, meta, note = fetch_yahoo_chart(symbol, range_="5d")
    if not bars:
        return None, None, note
    price = meta.get("regularMarketPrice") or bars[-1]["close"]
    return price, meta.get("currency"), note


def support_resistance(bars, window=10):
    """Support / resistance / pivot from the last `window` bars."""
    if not bars:
        return None, None, None
    recent = bars[-window:]
    lows = [b["low"] for b in recent if b.get("low") is not None]
    highs = [b["high"] for b in recent if b.get("high") is not None]
    last = bars[-1]
    support = min(lows) if lows else None
    resistance = max(highs) if highs else None
    pivot = None
    if last.get("high") is not None and last.get("low") is not None:
        pivot = round((last["high"] + last["low"] + last["close"]) / 3.0, 2)
    return support, resistance, pivot


def momentum(bars, days):
    """Percentage change of the last close vs the close `days` bars ago."""
    if not bars or len(bars) <= days:
        return None
    old = bars[-1 - days]["close"]
    new = bars[-1]["close"]
    if not old:
        return None
    return round((new / old - 1.0) * 100.0, 2)
