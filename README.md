# Hang Seng Sentiment Price Prediction Agent

**Adhiraj Gaharwar — TZURONI / CrowdWisdomTrading internship assessment**

A Python system that reads trader sentiment about Hang Seng (and Korea
Exchange) stocks from news and social posts in English, Chinese and Korean,
and predicts each asset's price at n+1. It runs with plain `python3` and no
paid keys.

## What I built

Four layers:

1. **Data Collection** (`sentiment_agent/fetchers.py`, `optional_apis.py`) —
   Yahoo Finance news + prices (live), Naver Finance mobile API for Korean
   quotes (live), plus attempted fetchers for Reddit, LIHKG, AAStocks,
   Xueqiu, Weibo, Naver discussion boards and Daum. Optional Apify and Exa
   clients run only when their free-tier keys are provided as environment
   variables.
2. **Processing & Analysis** (`sentiment.py`) — a multilingual rule-based
   keyword scorer (English, Chinese, Korean) that always works with no key,
   plus an optional Google Gemini free-tier blend when `GOOGLE_API_KEY` is
   set.
3. **Aggregation & Insights** (`aggregate.py`, `predict.py`) — per-ticker
   sentiment, direction, support/resistance, key topics, trend, and an n+1
   price forecast with walk-forward out-of-sample backtests.
4. **Presentation** (`cli.py`, `server.py`, `report.py`) — a CLI and a
   standard-library web UI, plus a visual HTML report that sorts tickers by
   social mentions / sentiment / direction per exchange.

## How to run

No installation needed — Python 3.10+ standard library only.

```bash
# Answer a question (JSON to stdout)
python3 -m sentiment_agent.cli --query "What is the sentiment on Alibaba (9988.HK) this week?"

# Full per-ticker view
python3 -m sentiment_agent.cli --asset 9988.HK

# Out-of-sample backtest for one ticker
python3 -m sentiment_agent.cli --backtest 9988.HK

# Rebuild the visual report
python3 -m sentiment_agent.cli --report

# Run everything and save outputs (3 example queries, all backtests, report)
python3 run_all.py

# Web UI (query box, example questions, JSON + source breakdown)
python3 -m sentiment_agent.server --port 8080
# then open http://localhost:8080

# Offline mode (sample data only, no network) — useful for testing
python3 -m sentiment_agent.cli --query "..." --offline

# Tests
python3 -m unittest discover -s tests -v
```

Optional environment variables (all free tiers, none required):

| Variable | Purpose |
|---|---|
| `GOOGLE_API_KEY` | Google Gemini free tier — LLM sentiment blend |
| `EXA_API_KEY` | Exa (exa.com) — news sentiment search |
| `APIFY_API_TOKEN` + `APIFY_ACTOR_ID` | Apify (apify.com) — social scraping actor |

## Assets covered

5 assets per exchange, as the brief asks:

| Exchange | Assets |
|---|---|
| HKG (Hong Kong) | Alibaba 9988.HK, Tencent 0700.HK, Meituan 3690.HK, Xiaomi 1810.HK, HSBC 0005.HK |
| KRX (Korea) | Samsung Electronics 005930.KS, SK hynix 000660.KS, Hyundai Motor 005380.KS |

## Data sources — what is live and what is not

Probed from this machine on 7 Dec 2026. I do not present sample data as
real data: every sample source is labelled "sample data" in the code, the
JSON output (`data_status: "sample"`), the web UI (orange SAMPLE DATA badge)
and this file.

| Source | Language | Status | Note |
|---|---|---|---|
| Yahoo Finance News (search API) | EN | **Live** | Real headlines, used in every query |
| Yahoo Finance chart API | — | **Live** | Real prices, 3 months of daily bars |
| Naver Finance mobile stock API | KO | **Live** | Real Korean quotes |
| Reddit (public JSON) | EN | Blocked → sample | HTTP 403 "Blocked" |
| LIHKG (api_v2) | ZH | Blocked → sample | HTTP 404, even with device headers |
| Xueqiu | ZH | Blocked → sample | Aliyun JavaScript WAF challenge page |
| Weibo | ZH | Blocked → sample | Login required |
| Naver Finance discussion boards (종목토론실) | KO | Blocked → sample | Page loads (HTTP 200) but posts render client-side; no post data in the HTML |
| Daum Finance forums | KO | Blocked → sample | JavaScript app, login required |
| AAStocks | EN | Attempted → sample | Page loads (HTTP 200); headline extraction found no matching headlines in the run, so sample fallback was used |
| Exa / Apify | EN | Not configured | No keys were provisioned for this build; the code uses them when `EXA_API_KEY` / `APIFY_API_TOKEN` + `APIFY_ACTOR_ID` are set |

Korean coverage: Naver Finance is the critical differentiator the brief
asks for. I verified the Naver board page loads but its discussion posts are
not in the HTML (they load client-side), so I use the live Naver mobile
quote API for Korean prices and clearly-labelled sample posts for the
discussion-board text, and I document exactly why. With an Apify token, the
`fetch_apify_posts` path can run a Naver/Reddit actor instead — see
`sentiment_agent/optional_apis.py`.

## Sentiment engine

Rule-based keyword scoring in English, Chinese and Korean. A post scores
`(positive hits − negative hits) / (positive + negative + 2)`. Per-source
scores are combined with fixed source weights. Labels: very_positive,
moderately_positive, neutral, moderately_negative, very_negative.
Confidence (0–1) grows with post count and cross-source agreement.

When `GOOGLE_API_KEY` is set, Gemini 1.5 Flash scores the same posts and the
two scores are averaged; without a key the rule-based score is used alone.

## Price prediction at n+1

The forecast is a **baseline, not a production model**, and I say so in the
output itself. Features are 5-day and 10-day price momentum; the target is
the next-day return; the fit is ordinary least squares in pure Python. The
forecast adds a small sentiment tilt (at most ±0.2%) — a documented
heuristic, not a fitted coefficient, because the sentiment history covers
only the last 10 days (the brief's ingestion window), which is too short to
fit a sentiment coefficient responsibly.

Out-of-sample validation (walk-forward, last 11 trading days, 3-month window):

| Ticker | Directional accuracy | MAE (return) |
|---|---|---|
| 9988.HK Alibaba | 0.545 | 0.0207 |
| 0700.HK Tencent | 0.545 | 0.0169 |
| 3690.HK Meituan | 0.364 | 0.0317 |
| 1810.HK Xiaomi | 0.364 | 0.0244 |
| 0005.HK HSBC | 0.545 | 0.0112 |
| 005930.KS Samsung | 0.364 | 0.0409 |
| 000660.KS SK hynix | 0.273 | 0.0534 |
| 005380.KS Hyundai | 0.727 | 0.0397 |

Mostly near coin-flip accuracy — the honest result for a two-feature
momentum baseline. The sentiment-only backtest is reported only when at
least 8 days of daily sentiment exist; with the 10-day window it is usually
not computable, and the output says so instead of inventing a number.

## Example queries — real outputs (7 Dec 2026)

Saved in `outputs/`:

1. **"What is the sentiment on Alibaba (9988.HK) this week?"** →
   `query_alibaba_week.json` — neutral (score 0.14, confidence 77%),
   16 posts from 5 sources, trend declining. Price 84.55 HKD, support
   80.95 / resistance 89.30, predicted n+1: 82.86 (−2.00%).
2. **"Compare sentiment on Tencent vs. Alibaba over the past month"** →
   `query_tencent_vs_alibaba.json` — overall neutral (confidence 90%);
   Alibaba 0.04 vs Tencent 0.02. Tencent 339.20 HKD, predicted 335.25
   (−1.17%).
3. **"What are traders saying about Hang Seng's tech sector today?"** →
   `query_hang_seng_tech.json` — neutral (score 0.13, confidence 62%),
   12 posts across Alibaba, Tencent, Meituan, Xiaomi.

Answer JSON fields: `query`, `sentiment`, `confidence`, `summary`,
`sources[]` (`source`, `sentiment`, `weight`, `sample_posts`, plus
`data_status` and `post_count`), `key_topics`, `sentiment_trend`, plus
`ticker`, `asset_name`, `current_price`, `direction`, `position`,
`support`, `resistance`, `prediction` (with both backtests).

## Limitations (read before judging the results)

- Most social sources are blocked from this machine (see the table above),
  so much of the social sentiment is clearly-labelled sample data. Only
  Yahoo Finance news is live social/news text. The system is built so that
  swapping in real Apify/Exa keys changes nothing else.
- The n+1 model is a simple momentum baseline; its out-of-sample accuracy
  is near coin-flip (see the table). I do not claim it predicts prices.
- News headlines are a thin proxy for trader sentiment; headlines often
  mention a ticker without expressing a view (they score neutral).
- The 10-day ingestion window means the sentiment trend and the
  sentiment-only backtest have very few data points.
- Support/resistance are 10-day high/low levels, not analyst levels.

## Submission checklist

- [ ] Push this folder to a GitHub/GitLab repository and add the link here.
- [ ] If Apify/Exa free-tier keys are provisioned, set `APIFY_API_TOKEN`,
      `APIFY_ACTOR_ID` and `EXA_API_KEY`, re-run `python3 run_all.py`, and
      list the tokens and actor IDs used (the brief asks for them so the
      pipeline can be reproduced). No keys were available for this build.
- [ ] Email the repository link + tokens to gilad@crowdwisdomtrading.com
      by 12 Dec 2026.
