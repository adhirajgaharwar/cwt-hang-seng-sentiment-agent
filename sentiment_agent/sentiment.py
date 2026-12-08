"""Layer 2 - Processing & Analysis: sentiment scoring.

Two layers:
  1. Rule-based multilingual keyword scorer - always available, no key.
     English, Chinese and Korean keyword lists (see config.py). A post's
     score is (positive hits - negative hits) / (positive + negative + 2),
     which keeps single-keyword posts from scoring at the extremes.
  2. Optional LLM layer - Google Gemini free tier, only when the
     GOOGLE_API_KEY environment variable is set. The LLM scores the same
     posts and the two scores are averaged. Without a key the rule-based
     score is used alone and nothing fails.
"""

import json
import math
import os
import re
import urllib.error
import urllib.request

from .config import LABEL_BANDS, NEGATIVE_WORDS, POSITIVE_WORDS


def _count_hits(text, words):
    """Count keyword occurrences. English matches whole words,
    Chinese/Korean match substrings (no word boundaries in those scripts)."""
    lowered = text.lower()
    hits = 0
    for word in words:
        if word.isascii():
            hits += len(re.findall(r"\b" + re.escape(word.lower()) + r"\b", lowered))
        else:
            hits += text.count(word)
    return hits


def score_text(text, language="en"):
    """Score one post. Returns (score, positive_hits, negative_hits)."""
    if not text:
        return 0.0, 0, 0
    pos = 0
    neg = 0
    for lang, words in POSITIVE_WORDS.items():
        pos += _count_hits(text, words)
    for lang, words in NEGATIVE_WORDS.items():
        neg += _count_hits(text, words)
    score = (pos - neg) / (pos + neg + 2.0)
    return score, pos, neg


def label_for_score(score):
    """Map an aggregate score (-1..1) to a sentiment label."""
    for threshold, label in LABEL_BANDS:
        if score >= threshold:
            return label
    return "very_negative"


def score_posts(posts):
    """Score a list of posts. Returns per-post scores and the mean score."""
    scored = []
    for post in posts:
        score, pos, neg = score_text(post.get("text", ""), post.get("language", "en"))
        scored.append({**post, "score": round(score, 3), "pos_hits": pos, "neg_hits": neg})
    mean = sum(p["score"] for p in scored) / len(scored) if scored else 0.0
    return scored, mean


def confidence(n_posts, source_scores):
    """Confidence 0..1 from post count and cross-source agreement.

    More posts and more agreement between sources raise confidence.
    With no posts the confidence is 0.
    """
    if n_posts == 0 or not source_scores:
        return 0.0
    count_part = 0.30 * min(n_posts, 20) / 20.0
    if len(source_scores) > 1:
        mean = sum(source_scores) / len(source_scores)
        variance = sum((s - mean) ** 2 for s in source_scores) / len(source_scores)
        agreement_part = 0.30 * max(0.0, 1.0 - math.sqrt(variance) * 2.0)
    else:
        agreement_part = 0.15
    value = 0.35 + count_part + agreement_part
    return round(min(0.95, max(0.35, value)), 2)


# ------------------------------------------------------------ optional LLM
GEMINI_MODEL = "gemini-1.5-flash"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)


def gemini_available():
    return bool(os.environ.get("GOOGLE_API_KEY"))


def gemini_score_posts(posts, api_key=None):
    """Ask Gemini (free tier) to score posts. Returns a list of scores
    aligned with `posts`, or None if no key is set or the call fails.

    The LLM is an optional refinement: the rule-based score is always
    computed first and is used alone when this returns None.
    """
    api_key = api_key or os.environ.get("GOOGLE_API_KEY")
    if not api_key or not posts:
        return None
    numbered = "\n".join(f"{i + 1}. {p.get('text', '')[:300]}" for i, p in enumerate(posts))
    prompt = (
        "Score the sentiment of each numbered market post about a stock. "
        "Return ONLY a JSON array of numbers between -1 (very negative) and "
        "1 (very positive), one number per post, in order.\n\n" + numbered
    )
    payload = json.dumps(
        {"contents": [{"parts": [{"text": prompt}]}]}
    ).encode("utf-8")
    req = urllib.request.Request(
        GEMINI_URL + "?key=" + api_key,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        match = re.search(r"\[[\s\S]*?\]", text)
        scores = json.loads(match.group(0)) if match else json.loads(text)
        scores = [max(-1.0, min(1.0, float(s))) for s in scores]
        if len(scores) != len(posts):
            return None
        return scores
    except Exception:  # noqa: BLE001 - LLM is optional; any failure falls back
        return None


def blend_scores(rule_scores, llm_scores):
    """Average rule-based and LLM scores when both exist."""
    if not llm_scores or len(llm_scores) != len(rule_scores):
        return rule_scores
    return [round((r + l) / 2.0, 3) for r, l in zip(rule_scores, llm_scores)]
