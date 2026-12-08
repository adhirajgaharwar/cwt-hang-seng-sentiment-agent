"""Layer 1 - Data Collection.

Every fetcher returns (posts, status, note) where status is one of:
  "live"        - real data fetched from the source just now
  "unavailable" - the source could not be reached; the caller may fall back
                  to clearly-labelled sample data (see sample_data.py)

Nothing here invents data. A failed fetch returns no posts and an honest
note explaining why. Live sources verified from this machine on 7 Dec 2026:
  Yahoo Finance search API (news) and chart API (prices) - live
  Naver Finance mobile stock API (Korean quotes) - live
Blocked / unusable from this machine:
  Reddit public JSON - HTTP 403 Blocked
  LIHKG api_v2 - HTTP 404 even with device headers
  Xueqiu - Aliyun JavaScript WAF challenge page
  Weibo - login required
  Naver discussion board - page loads but posts render client-side;
  no post data is present in the HTML
  Daum forums - JavaScript app, not fetchable with plain HTTP
  AAStocks - page loads; headline parsing is best-effort
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from functools import lru_cache

UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
TIMEOUT = 12


def http_get(url, headers=None, timeout=TIMEOUT):
    """GET a URL. Returns (status, content_type, body_bytes).

    Raises urllib.error.HTTPError / URLError on failure.
    """
    req = urllib.request.Request(
        url,
        headers=headers or {"User-Agent": UA, "Accept": "*/*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.headers.get("Content-Type", ""), resp.read()


def http_get_json(url, headers=None, timeout=TIMEOUT):
    status, _ctype, body = http_get(url, headers, timeout)
    return status, json.loads(body.decode("utf-8", "replace"))


def _iso_from_epoch(epoch_seconds):
    try:
        return datetime.fromtimestamp(int(epoch_seconds), tz=timezone.utc).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError, OSError):
        return None


# ------------------------------------------------------------------ Yahoo
@lru_cache(maxsize=64)
def fetch_yahoo_news(query, count=8):
    """Recent news headlines for a query via the Yahoo Finance search API.

    Free, no key. Returns live news posts (headline as text).
    Results are cached for the lifetime of the process so repeated
    queries for the same asset do not hammer the API.
    """
    url = (
        "https://query2.finance.yahoo.com/v1/finance/search?q="
        + urllib.parse.quote(query)
        + f"&newsCount={count}&quotesCount=0"
    )
    try:
        _status, data = http_get_json(url)
    except Exception as exc:  # noqa: BLE001 - report, don't crash
        return None, "unavailable", f"Yahoo Finance news request failed: {exc}"
    posts = []
    for item in data.get("news", [])[:count]:
        ts = _iso_from_epoch(item.get("providerPublishTime"))
        posts.append(
            {
                "text": item.get("title", ""),
                "author": item.get("publisher", "Yahoo Finance"),
                "timestamp": ts,
                "url": item.get("link", ""),
                "likes": 0,
                "reposts": 0,
                "views": 0,
                "source": "Yahoo Finance News",
                "language": "en",
                "is_sample": False,
            }
        )
    if not posts:
        return None, "unavailable", "Yahoo Finance returned no news for this query."
    return posts, "live", f"{len(posts)} live headlines from Yahoo Finance."


@lru_cache(maxsize=64)
def fetch_yahoo_chart(symbol, range_="3mo", interval="1d"):
    """Daily price bars + current price from the Yahoo Finance chart API.

    Free, no key. Returns (bars, meta, note) or (None, None, note).
    bars: [{date, open, high, low, close, volume}] oldest first.
    Results are cached for the lifetime of the process.
    """
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        f"?range={range_}&interval={interval}"
    )
    try:
        _status, data = http_get_json(url)
    except Exception as exc:  # noqa: BLE001
        return None, None, f"Yahoo Finance chart request failed: {exc}"
    try:
        result = data["chart"]["result"][0]
    except (KeyError, IndexError, TypeError):
        return None, None, f"Yahoo Finance has no chart data for {symbol}."
    meta = result.get("meta", {})
    quote = result.get("indicators", {}).get("quote", [{}])[0]
    timestamps = result.get("timestamp", [])
    bars = []
    for i, ts in enumerate(timestamps):
        try:
            close = quote["close"][i]
        except (IndexError, TypeError):
            continue
        if close is None:
            continue
        bars.append(
            {
                "date": _iso_from_epoch(ts)[:10] if ts else None,
                "open": quote["open"][i],
                "high": quote["high"][i],
                "low": quote["low"][i],
                "close": close,
                "volume": quote["volume"][i],
            }
        )
    if not bars:
        return None, None, f"Yahoo Finance returned empty bars for {symbol}."
    return bars, meta, f"{len(bars)} daily bars for {symbol}."


# ----------------------------------------------------------------- Reddit
def fetch_reddit(query, subreddit="stocks"):
    """Reddit search JSON (public endpoint, no key).

    Blocked from this machine: Reddit returns HTTP 403 "Blocked".
    """
    url = (
        f"https://old.reddit.com/r/{subreddit}/search.json?"
        f"q={urllib.parse.quote(query)}&restrict_sr=1&limit=5&sort=new"
    )
    try:
        _status, data = http_get_json(url)
    except urllib.error.HTTPError as exc:
        return None, "unavailable", f"Reddit returned HTTP {exc.code} (blocked)."
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Reddit request failed: {exc}"
    posts = []
    for child in data.get("data", {}).get("children", []):
        d = child.get("data", {})
        posts.append(
            {
                "text": f"{d.get('title', '')} {d.get('selftext', '')}".strip(),
                "author": d.get("author", "reddit"),
                "timestamp": _iso_from_epoch(d.get("created_utc")),
                "likes": d.get("score", 0),
                "reposts": d.get("num_comments", 0),
                "views": 0,
                "source": "Reddit",
                "language": "en",
                "is_sample": False,
            }
        )
    if not posts:
        return None, "unavailable", "Reddit returned no posts."
    return posts, "live", f"{len(posts)} live posts from r/{subreddit}."


# ------------------------------------------------------------------ LIHKG
def fetch_lihkg(query):
    """LIHKG search API (Hong Kong retail forum).

    Blocked from this machine: api_v2 returns HTTP 404 "oops", even with
    LIHKG device headers.
    """
    headers = {
        "User-Agent": "LIHKG Android",
        "X-LI-DEVICE": str(uuid.uuid4()),
        "X-LI-DEVICE-TYPE": "android",
        "Accept": "application/json",
    }
    url = (
        "https://lihkg.com/api_v2/thread/search?q="
        + urllib.parse.quote(query)
        + "&page=1&count=5"
    )
    try:
        _status, _data = http_get_json(url, headers=headers)
    except urllib.error.HTTPError as exc:
        return None, "unavailable", f"LIHKG API returned HTTP {exc.code}."
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"LIHKG request failed: {exc}"
    return None, "unavailable", "LIHKG returned no usable post data."


# ----------------------------------------------------------------- Xueqiu
def fetch_xueqiu(query):
    """Xueqiu (Chinese investor community) stock search.

    Blocked from this machine: Xueqiu serves an Aliyun JavaScript WAF
    challenge page to programmatic requests.
    """
    url = (
        "https://xueqiu.com/stock/search.json?code="
        + urllib.parse.quote(query)
        + "&size=3"
    )
    try:
        _status, _data = http_get_json(url)
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Xueqiu request failed (WAF challenge): {exc}"
    return None, "unavailable", "Xueqiu returned no usable data."


# ------------------------------------------------------------------ Weibo
def fetch_weibo(query):
    """Weibo hot search / post search.

    Unavailable: Weibo requires a logged-in session (cookies) for search.
    """
    url = "https://weibo.com/ajax/side/hotSearch"
    try:
        _status, _data = http_get_json(url)
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Weibo request failed (login required): {exc}"
    return None, "unavailable", "Weibo search needs a logged-in session."


# --------------------------------------------------- Naver Finance (KR)
def fetch_naver_board(code):
    """Naver Finance stock discussion board (종목토론실).

    The board page loads (HTTP 200) but the discussion posts render
    client-side; no post data is present in the HTML, so posts cannot be
    extracted with plain HTTP from this machine.
    """
    url = f"https://finance.naver.com/item/board.naver?code={code}"
    try:
        _status, _ctype, body = http_get(url)
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Naver board request failed: {exc}"
    html = body.decode("utf-8", "replace")
    if "__NEXT_DATA__" in html or "discussion" in html.lower():
        return None, "unavailable", "Naver board HTML has no extractable post data."
    return (
        None,
        "unavailable",
        "Naver board page loads but posts render client-side (no post data in HTML).",
    )


def fetch_naver_quote(code):
    """Live Korean quote via the Naver Finance mobile stock API.

    Free, no key. Returns (quote_dict, status, note).
    """
    url = f"https://m.stock.naver.com/api/stock/{code}/integration"
    try:
        _status, data = http_get_json(url)
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Naver quote API failed: {exc}"
    infos = {item.get("code"): item.get("value") for item in data.get("totalInfos", [])}
    quote = {
        "code": code,
        "name": data.get("stockName"),
        "last_close": infos.get("lastClosePrice"),
        "open": infos.get("openPrice"),
        "high": infos.get("highPrice"),
        "low": infos.get("lowPrice"),
    }
    return quote, "live", "Live quote from Naver Finance mobile API."


# ---------------------------------------------------------------- AAStocks
def fetch_aastocks(query):
    """AAStocks latest news headlines (best-effort HTML parse).

    The page loads; headlines are extracted with a simple regex. If the
    page layout changes and no headlines are found, this reports
    unavailable instead of inventing data.
    """
    url = "https://www.aastocks.com/en/stocks/news/aafn-latest.aspx"
    try:
        _status, _ctype, body = http_get(url)
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"AAStocks request failed: {exc}"
    html = body.decode("utf-8", "replace")
    candidates = re.findall(r'>([^<>]{25,140})<', html)
    query_words = [w for w in re.split(r"\W+", query.lower()) if len(w) > 2]
    posts = []
    seen = set()
    for text in candidates:
        low = text.lower()
        if any(w in low for w in query_words) and text not in seen:
            seen.add(text)
            posts.append(
                {
                    "text": text.strip(),
                    "author": "AAStocks",
                    "timestamp": None,
                    "likes": 0,
                    "reposts": 0,
                    "views": 0,
                    "source": "AAStocks",
                    "language": "en",
                    "is_sample": False,
                }
            )
        if len(posts) >= 5:
            break
    if not posts:
        return None, "unavailable", "AAStocks page loaded but no matching headlines found."
    return posts, "live", f"{len(posts)} live headlines from AAStocks."


# -------------------------------------------------------------------- Daum
def fetch_daum(code):
    """Daum Finance forums (Korean retail discussion).

    Not fetchable with plain HTTP: Daum Finance is a JavaScript app and its
    discussion boards need a logged-in session. Sample fallback applies.
    """
    return (
        None,
        "unavailable",
        "Daum Finance forums are a JavaScript app and need a login; not fetchable with plain HTTP.",
    )
