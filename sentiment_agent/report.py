"""Visual report: tickers sorted by social mentions / sentiment / direction
per exchange, as the brief asks for ("generate report sorting tickers by
social mentions / sentiment score and direction per each exchange -
visual report!").

The report is a single self-contained HTML file with no external assets.
"""

from datetime import datetime, timezone

from .aggregate import build_ticker_view
from .config import EXCHANGE_ASSETS

_ARROW = {"up": "&#9650; up", "down": "&#9660; down", "neutral": "&#9644; neutral"}


def _badge(status):
    if status == "live":
        return '<span class="live">LIVE</span>'
    if status == "sample":
        return '<span class="sample">SAMPLE DATA</span>'
    return '<span class="na">UNAVAILABLE</span>'


def _sentiment_bar(score):
    pct = int((score + 1) / 2 * 100)
    colour = "#2e7d32" if score >= 0.15 else ("#c62828" if score <= -0.15 else "#757575")
    return (
        f'<div class="bar"><div class="fill" style="width:{pct}%;background:{colour}"></div></div>'
        f'<span>{score:+.2f}</span>'
    )


def build_visual_report(live=True):
    """Build the full visual report HTML for all tracked assets."""
    sections = []
    for exchange, symbols in EXCHANGE_ASSETS.items():
        views = [build_ticker_view(sym, live=live) for sym in symbols]
        views.sort(key=lambda v: (-v["post_count"], -v["score"]))
        rows = []
        for v in views:
            pred = v["prediction"] or {}
            rows.append(
                "<tr>"
                f"<td><b>{v['ticker']}</b><br>{v['asset_name']}</td>"
                f"<td>{v['current_price'] if v['current_price'] is not None else 'n/a'}"
                f" {v['currency'] or ''}</td>"
                f"<td>{v['post_count']}</td>"
                f"<td>{_sentiment_bar(v['score'])}<br>{v['sentiment']}</td>"
                f"<td>{_ARROW.get(v['direction'], v['direction'])}</td>"
                f"<td>{pred.get('predicted_price') or 'n/a'}"
                f" ({pred.get('predicted_change_pct') if pred.get('predicted_change_pct') is not None else 'n/a'}%)</td>"
                f"<td>{v['support'] or 'n/a'} / {v['resistance'] or 'n/a'}</td>"
                f"<td>{' '.join(_badge(s['data_status']) for s in v['sources'] if s['post_count'] > 0)}</td>"
                "</tr>"
            )
        sections.append(
            f"<h2>{exchange} - {'Hong Kong Stock Exchange' if exchange == 'HKG' else 'Korea Exchange'}</h2>"
            "<table><tr><th>Ticker</th><th>Price</th><th>Mentions</th>"
            "<th>Sentiment</th><th>Direction</th><th>Predicted n+1</th>"
            "<th>Support / Resistance</th><th>Data</th></tr>"
            + "".join(rows)
            + "</table>"
        )
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Hang Seng Sentiment Report</title>
<style>
body{{font-family:system-ui,Arial,sans-serif;max-width:1000px;margin:2em auto;padding:0 1em;color:#222}}
table{{border-collapse:collapse;width:100%;margin-bottom:2em}}
th,td{{border:1px solid #ccc;padding:8px;text-align:left;font-size:14px}}
th{{background:#f0f0f0}}
.bar{{width:120px;height:10px;background:#eee;display:inline-block;vertical-align:middle}}
.fill{{height:10px}}
.live{{background:#2e7d32;color:#fff;padding:1px 6px;border-radius:3px;font-size:11px}}
.sample{{background:#ef6c00;color:#fff;padding:1px 6px;border-radius:3px;font-size:11px}}
.na{{background:#757575;color:#fff;padding:1px 6px;border-radius:3px;font-size:11px}}
.note{{background:#fff8e1;border:1px solid #ffe082;padding:10px;margin-bottom:1.5em}}
</style></head><body>
<h1>Hang Seng Sentiment Report</h1>
<p>Generated {generated}. Tickers sorted by social mentions, then sentiment score.</p>
<div class="note"><b>How to read this:</b> Mentions = social posts + news headlines
ingested in the last 10 days. Sentiment is the weighted score across sources
(-1 very negative to +1 very positive). Predicted n+1 is a momentum-baseline
forecast with a small sentiment tilt (see README for validation limits).
<span class="sample">SAMPLE DATA</span> means the live source is blocked from this
machine and clearly-labelled sample posts were used instead; those rows do not
represent real trader posts.</div>
{''.join(sections)}
<p><i>Sources: Yahoo Finance News (live), Reddit, LIHKG, AAStocks, Xueqiu,
Naver Finance, Daum. Prices: Yahoo Finance. Sentiment: rule-based
multilingual keyword scorer (optional Gemini LLM blend when GOOGLE_API_KEY
is set). Full limitations in README.md.</i></p>
</body></html>"""


def write_visual_report(path, live=True):
    html = build_visual_report(live=live)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return path
