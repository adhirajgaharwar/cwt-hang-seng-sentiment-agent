"""Run the full assignment pipeline end to end and save real outputs:

  * the 3 example queries -> outputs/query_*.json
  * out-of-sample backtest for all tracked assets -> outputs/backtest.json
  * visual report -> outputs/visual_report.html

Run:  python3 run_all.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sentiment_agent.config import ASSETS, EXCHANGE_ASSETS  # noqa: E402
from sentiment_agent.predict import backtest_price  # noqa: E402
from sentiment_agent.prices import get_price_history  # noqa: E402
from sentiment_agent.query import answer  # noqa: E402
from sentiment_agent.report import write_visual_report  # noqa: E402

BASE = Path(__file__).resolve().parent
OUT = BASE / "outputs"

EXAMPLE_QUERIES = [
    ("query_alibaba_week.json", "What is the sentiment on Alibaba (9988.HK) this week?"),
    ("query_tencent_vs_alibaba.json", "Compare sentiment on Tencent vs. Alibaba over the past month"),
    ("query_hang_seng_tech.json", "What are traders saying about Hang Seng's tech sector today?"),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, query in EXAMPLE_QUERIES:
        print(f"Answering: {query}")
        result = answer(query, live=True)
        path = OUT / filename
        path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  -> {path} (sentiment={result['sentiment']}, confidence={result['confidence']})")

    backtests = {}
    for exchange, symbols in EXCHANGE_ASSETS.items():
        for symbol in symbols:
            bars, _meta, note = get_price_history(symbol)
            if not bars:
                backtests[symbol] = {"error": note}
                print(f"Backtest {symbol}: no price data ({note})")
                continue
            metrics = backtest_price(bars)
            backtests[symbol] = metrics
            print(f"Backtest {symbol}: {metrics}")
    (OUT / "backtest.json").write_text(
        json.dumps(backtests, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    report_path = write_visual_report(str(OUT / "visual_report.html"), live=True)
    print(f"Visual report: {report_path}")
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
