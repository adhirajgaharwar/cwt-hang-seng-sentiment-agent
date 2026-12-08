"""Command-line interface.

Usage:
  python3 -m sentiment_agent.cli --query "What is the sentiment on Alibaba (9988.HK) this week?"
  python3 -m sentiment_agent.cli --asset 9988.HK
  python3 -m sentiment_agent.cli --report            # rebuild visual report
  python3 -m sentiment_agent.cli --backtest 9988.HK  # out-of-sample validation
  python3 -m sentiment_agent.cli --list-assets
  python3 -m sentiment_agent.cli --query "..." --offline   # sample data only
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentiment_agent.aggregate import build_ticker_view  # noqa: E402
from sentiment_agent.config import ASSETS  # noqa: E402
from sentiment_agent.predict import backtest_price  # noqa: E402
from sentiment_agent.prices import get_price_history  # noqa: E402
from sentiment_agent.query import answer  # noqa: E402
from sentiment_agent.report import write_visual_report  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="Hang Seng sentiment agent (CLI)")
    parser.add_argument("--query", help="Natural-language question to answer")
    parser.add_argument("--asset", help="Ticker symbol, e.g. 9988.HK")
    parser.add_argument("--report", action="store_true", help="Rebuild the visual HTML report")
    parser.add_argument("--backtest", metavar="SYMBOL", help="Run the out-of-sample backtest for a ticker")
    parser.add_argument("--list-assets", action="store_true", help="List tracked assets")
    parser.add_argument("--offline", action="store_true", help="Use sample data only (no network)")
    parser.add_argument("--output", help="Write JSON output to this file")
    parser.add_argument("--days", type=int, default=10, help="Ingestion window in days (default 10)")
    args = parser.parse_args(argv)

    live = not args.offline
    result = None

    if args.list_assets:
        for symbol, asset in ASSETS.items():
            print(f"{symbol:12s} {asset['name']} ({asset['exchange']}, {asset['sector']})")
        return 0

    if args.backtest:
        bars, _meta, note = get_price_history(args.backtest)
        if not bars:
            print(f"No price data for {args.backtest}: {note}", file=sys.stderr)
            return 1
        result = {"ticker": args.backtest, "backtest": backtest_price(bars)}

    if args.asset:
        if args.asset not in ASSETS:
            print(f"Unknown asset {args.asset}. Use --list-assets.", file=sys.stderr)
            return 1
        result = build_ticker_view(args.asset, days=args.days, live=live)

    if args.query:
        result = answer(args.query, live=live)

    if args.report:
        out = Path(__file__).resolve().parent.parent / "outputs" / "visual_report.html"
        write_visual_report(str(out), live=live)
        print(f"Visual report written to {out}")
        if result is None:
            return 0

    if result is None:
        parser.print_help()
        return 0

    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
