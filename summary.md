# Hang Seng Sentiment Agent — summary

**Adhiraj Gaharwar — TZURONI / CrowdWisdomTrading internship assessment**

## Approach

I built a four-layer Python system (standard library only, no paid keys):
data collection, sentiment analysis, aggregation and presentation. It tracks
5 Hang Seng assets (Alibaba, Tencent, Meituan, Xiaomi, HSBC) and 5 Korea
Exchange assets (Samsung Electronics, SK hynix, Hyundai Motor, NAVER, LG
Energy Solution). Sentiment
comes from news and social posts in English, Chinese and Korean, scored by
a multilingual keyword engine with an optional Gemini free-tier blend.
Prices come from Yahoo Finance, and an n+1 price forecast is produced by a
small momentum model with a sentiment tilt, validated out-of-sample with a
walk-forward backtest. Answers are served through a CLI and a web UI, and a
visual HTML report sorts tickers by mentions, sentiment and direction per
exchange.

## Key findings (live run, 7 Dec 2026)

- **Live data works where it is free:** Yahoo Finance news headlines and
  price bars, and Naver's mobile quote API for Korean stocks, all return
  real data with no key. Alibaba was 84.55 HKD and Tencent 339.20 HKD.
- **Most social sources are blocked from a plain server:** Reddit returns
  HTTP 403, LIHKG returns HTTP 404 even with device headers, Xueqiu serves
  a JavaScript WAF challenge, Weibo needs a login, and Naver discussion
  boards render client-side with no post data in the HTML. I used
  clearly-labelled sample data for those sources instead of pretending the
  fetch worked — every sample source is marked "sample data" in the code,
  the JSON, the UI and the README.
- **Sentiment this week is neutral:** Alibaba neutral (score 0.14,
  confidence 77%, trend declining), Tencent vs Alibaba overall neutral
  (confidence 90%), Hang Seng Tech sector neutral (score 0.13). The live
  headlines mostly mention the tickers without taking a view, which is why
  the scores sit near zero.
- **The price model is honest, not impressive:** the momentum baseline's
  out-of-sample directional accuracy is 0.27–0.73 across the 10 assets
  (mostly near coin-flip), with mean absolute error of 1–5% per day. I
  report those numbers rather than tuning the model until it looks good,
  because a 10-day sentiment window cannot support a stronger claim.

## What I learned

- A sentiment pipeline is only as good as its data access: the hard part
  of this assignment was not the scoring, it was getting real posts out of
  forums that actively block scrapers. That is why the brief's Apify/Exa
  route matters — with free-tier keys the same code can pull real posts
  instead of sample data, and I built the integration points for that.
- Korean coverage is the differentiator, and it is also the hardest to get
  without a local session: Naver's discussion boards are the epicentre of
  Korean retail sentiment, but they do not serve post data to plain HTTP
  requests. The live Naver quote API at least gives real Korean prices.
- Small validation sets punish overclaiming: with 11 held-out days, a
  single lucky day moves accuracy by 9 points, so I report the sample size
  next to every metric.
