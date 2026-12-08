"""Smoke tests (offline, deterministic).

Run:  python3 -m unittest discover -s tests -v
from the project root. Network is not used: the tests run the pipeline in
offline mode, where blocked sources fall back to labelled sample data.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentiment_agent import sample_data  # noqa: E402
from sentiment_agent.aggregate import build_ticker_view  # noqa: E402
from sentiment_agent.config import ASSETS  # noqa: E402
from sentiment_agent.query import answer, parse_query  # noqa: E402
from sentiment_agent.sentiment import label_for_score, score_text  # noqa: E402

REQUIRED_KEYS = {
    "query", "sentiment", "confidence", "summary", "sources",
    "key_topics", "sentiment_trend",
}
SOURCE_KEYS = {"source", "sentiment", "weight", "sample_posts"}
LABELS = {
    "very_positive", "moderately_positive", "neutral",
    "moderately_negative", "very_negative",
}


class TestSentimentScorer(unittest.TestCase):
    def test_positive_text_scores_above_negative(self):
        pos, _, _ = score_text("Strong growth, record profit, shares surge on the beat.")
        neg, _, _ = score_text("Shares plunge on weak guidance, losses mount, downgrade.")
        self.assertGreater(pos, 0)
        self.assertLess(neg, 0)
        self.assertGreater(pos, neg)

    def test_chinese_keywords(self):
        score, _, _ = score_text("阿里巴巴云业务增长超预期，股价大涨。")
        self.assertGreater(score, 0)

    def test_korean_keywords(self):
        score, _, _ = score_text("삼성전자 실적 부진에 하락, 외국인 매도.")
        self.assertLess(score, 0)

    def test_labels(self):
        self.assertEqual(label_for_score(0.8), "very_positive")
        self.assertEqual(label_for_score(0.3), "moderately_positive")
        self.assertEqual(label_for_score(0.0), "neutral")
        self.assertEqual(label_for_score(-0.3), "moderately_negative")
        self.assertEqual(label_for_score(-0.8), "very_negative")


class TestQueryParsing(unittest.TestCase):
    def test_single_ticker_week(self):
        parsed = parse_query("What is the sentiment on Alibaba (9988.HK) this week?")
        self.assertEqual(parsed["kind"], "single")
        self.assertEqual(parsed["tickers"], ["9988.HK"])
        self.assertEqual(parsed["days"], 7)

    def test_compare_month(self):
        parsed = parse_query("Compare sentiment on Tencent vs. Alibaba over the past month")
        self.assertEqual(parsed["kind"], "compare")
        self.assertEqual(set(parsed["tickers"]), {"0700.HK", "9988.HK"})
        self.assertEqual(parsed["days"], 30)

    def test_sector_today(self):
        parsed = parse_query("What are traders saying about Hang Seng's tech sector today?")
        self.assertEqual(parsed["kind"], "sector")
        self.assertEqual(parsed["days"], 1)


class TestAnswerSchema(unittest.TestCase):
    def test_single_answer_offline(self):
        result = answer("What is the sentiment on Alibaba (9988.HK) this week?", live=False)
        self.assertTrue(REQUIRED_KEYS <= set(result))
        self.assertIn(result["sentiment"], LABELS)
        self.assertTrue(0.0 <= result["confidence"] <= 1.0)
        self.assertIsInstance(result["sources"], list)
        self.assertTrue(result["sources"])
        for src in result["sources"]:
            self.assertTrue(SOURCE_KEYS <= set(src))
            self.assertIn(src["sentiment"], LABELS)
        self.assertEqual(result["ticker"], "9988.HK")
        self.assertIn("prediction", result)
        json.dumps(result, ensure_ascii=False)  # must be JSON-serialisable

    def test_compare_answer_offline(self):
        result = answer("Compare sentiment on Tencent vs. Alibaba over the past month", live=False)
        self.assertIn("comparison", result)
        self.assertEqual(set(result["comparison"]), {"0700.HK", "9988.HK"})

    def test_sector_answer_offline(self):
        result = answer("What are traders saying about Hang Seng's tech sector today?", live=False)
        self.assertIn("tickers", result)
        self.assertEqual(len(result["tickers"]), 4)


class TestSampleData(unittest.TestCase):
    def test_sample_posts_are_labelled(self):
        posts = sample_data.sample_posts_for_asset("9988.HK", ASSETS["9988.HK"])
        self.assertTrue(posts)
        for post in posts:
            self.assertTrue(post["is_sample"])
            self.assertIn("(sample data)", post["source"])

    def test_sample_posts_are_deterministic(self):
        first = sample_data.sample_posts_for_asset("0700.HK", ASSETS["0700.HK"])
        second = sample_data.sample_posts_for_asset("0700.HK", ASSETS["0700.HK"])
        self.assertEqual(
            [p["text"] for p in first], [p["text"] for p in second]
        )

    def test_offline_ticker_view_marks_sample_sources(self):
        view = build_ticker_view("9988.HK", live=False)
        statuses = {s["data_status"] for s in view["sources"]}
        self.assertIn("sample", statuses)
        self.assertNotIn("live", statuses)


if __name__ == "__main__":
    unittest.main()
