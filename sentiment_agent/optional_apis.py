"""Optional paid-service integrations: Apify and Exa.

Both are used ONLY when the candidate provides their own free-tier keys
through environment variables:

  EXA_API_KEY       - Exa (exa.com) key for news sentiment search
  APIFY_API_TOKEN   - Apify (apify.com) token for social scraping
  APIFY_ACTOR_ID    - Apify actor to run, e.g. an actor from the Apify Store

No keys were provisioned for this build, so these integrations are dormant
and the pipeline runs entirely on the free public endpoints in
fetchers.py plus clearly-labelled sample data. Nothing here invents a key,
a token or an actor ID: if the variables are not set, the functions below
report "not_configured" and the pipeline continues without them.
"""

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .fetchers import http_get_json

EXA_API_URL = "https://api.exa.ai/search"
APIFY_API_BASE = "https://api.apify.com/v2"


def exa_configured():
    return bool(os.environ.get("EXA_API_KEY"))


def apify_configured():
    return bool(os.environ.get("APIFY_API_TOKEN")) and bool(
        os.environ.get("APIFY_ACTOR_ID")
    )


def _iso_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch_exa_news(query, count=5):
    """Recent news for a query via Exa search. Requires EXA_API_KEY."""
    api_key = os.environ.get("EXA_API_KEY")
    if not api_key:
        return None, "not_configured", "EXA_API_KEY is not set; Exa is disabled."
    payload = json.dumps(
        {
            "query": query,
            "numResults": count,
            "type": "news",
            "useAutoprompt": True,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        EXA_API_URL,
        data=payload,
        headers={"x-api-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return None, "unavailable", f"Exa API returned HTTP {exc.code}."
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Exa request failed: {exc}"
    posts = []
    for item in data.get("results", [])[:count]:
        posts.append(
            {
                "text": item.get("title", ""),
                "author": item.get("author") or "Exa",
                "timestamp": item.get("publishedDate") or _iso_now(),
                "url": item.get("url", ""),
                "likes": 0,
                "reposts": 0,
                "views": 0,
                "source": "Exa",
                "language": "en",
                "is_sample": False,
            }
        )
    if not posts:
        return None, "unavailable", "Exa returned no results."
    return posts, "live", f"{len(posts)} live results from Exa."


def fetch_apify_posts(query, actor_id=None, count=5):
    """Social posts via an Apify actor. Requires APIFY_API_TOKEN and
    APIFY_ACTOR_ID (or actor_id passed in). Runs the actor synchronously
    and reads its default dataset.

    The actor is expected to accept {"search": query} style input and
    return items with text-like fields. Because actors differ, items are
    normalised best-effort from common field names.
    """
    token = os.environ.get("APIFY_API_TOKEN")
    actor = actor_id or os.environ.get("APIFY_ACTOR_ID")
    if not token or not actor:
        return (
            None,
            "not_configured",
            "APIFY_API_TOKEN / APIFY_ACTOR_ID not set; Apify is disabled.",
        )
    run_url = (
        f"{APIFY_API_BASE}/acts/{actor}/runs?token={token}&waitForFinish=120"
    )
    # Actors differ in input shape: the Reddit scraper takes "searches" /
    # "maxItems", others take "search" / "maxResults". Send both forms;
    # actors ignore unknown fields.
    payload = json.dumps(
        {
            "search": query,
            "searches": [query],
            "maxResults": count,
            "maxItems": count,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        run_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=150) as resp:
            run = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Apify run failed: {exc}"
    dataset_id = run.get("data", {}).get("defaultDatasetId")
    if not dataset_id:
        return None, "unavailable", "Apify run produced no dataset."
    try:
        _status, items = http_get_json(
            f"{APIFY_API_BASE}/datasets/{dataset_id}/items?token={token}&limit={count}"
        )
    except Exception as exc:  # noqa: BLE001
        return None, "unavailable", f"Apify dataset read failed: {exc}"
    posts = []
    for item in items[:count]:
        text = (
            item.get("text") or item.get("title") or item.get("content") or ""
        ).strip()
        if not text:
            continue
        posts.append(
            {
                "text": text,
                "author": item.get("author") or item.get("username") or "Apify",
                "timestamp": item.get("timestamp") or item.get("createdAt") or _iso_now(),
                "likes": item.get("likes", 0) or 0,
                "reposts": item.get("reposts", 0) or 0,
                "views": item.get("views", 0) or 0,
                "source": "Apify",
                "language": "en",
                "is_sample": False,
            }
        )
    if not posts:
        return None, "unavailable", "Apify actor returned no usable items."
    return posts, "live", f"{len(posts)} live posts from Apify actor {actor}."
