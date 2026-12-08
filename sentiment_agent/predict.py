"""Price prediction at n+1 with out-of-sample validation.

Model (an honest baseline, not a production predictor):
  * Features per day: 5-day momentum and 10-day momentum of the close.
  * Target: next-day return.
  * Fit: ordinary least squares (3 features: intercept, mom5, mom10),
    implemented in pure Python.
  * Forecast for n+1: regression prediction plus a small sentiment tilt.
    The tilt is a documented heuristic, NOT a fitted coefficient:
    tilt = sentiment_score * 0.002 (at most +/-0.2% of price), because
    the sentiment history available to this build is only the last 10 days
    (the assignment's ingestion window), which is too short to fit a
    sentiment coefficient responsibly.

Validation (walk-forward, out-of-sample):
  * Price baseline: for each of the last 12 trading days, train on all
    earlier bars in the 3-month window and predict that day. Report
    directional accuracy and mean absolute error.
  * Sentiment model: only if a daily sentiment series of >= 8 days exists
    (built from ingested news/sample posts grouped by day): fit a
    sentiment-only model on the first 70% of days, test on the rest.
    With the 10-day window this is a tiny held-out set and the report
    says so plainly, with the sample size n.
"""

import math

from .prices import get_price_history


def _solve_linear(matrix, vector):
    """Solve a small dense linear system by Gaussian elimination."""
    n = len(vector)
    aug = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-12:
            return None
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        aug[col] = [v / pivot for v in aug[col]]
        for row in range(n):
            if row != col and aug[row][col] != 0:
                factor = aug[row][col]
                aug[row] = [a - factor * b for a, b in zip(aug[row], aug[col])]
    return [aug[i][n] for i in range(n)]


def _ols(features, targets):
    """Ordinary least squares. features: list of feature vectors (without
    intercept - it is added here). Returns coefficient list or None."""
    if len(features) < len(features[0]) + 2:
        return None
    x = [[1.0] + list(f) for f in features]
    k = len(x[0])
    ata = [[sum(row[i] * row[j] for row in x) for j in range(k)] for i in range(k)]
    atb = [sum(row[i] * t for row, t in zip(x, targets)) for i in range(k)]
    return _solve_linear(ata, atb)


def _features_for_day(bars, i):
    """Momentum features for bar index i (needs 10 earlier bars)."""
    if i < 10:
        return None
    close = bars[i]["close"]
    mom5 = close / bars[i - 5]["close"] - 1.0
    mom10 = close / bars[i - 10]["close"] - 1.0
    return [mom5, mom10]


def _daily_returns(bars):
    return [bars[i + 1]["close"] / bars[i]["close"] - 1.0 for i in range(len(bars) - 1)]


def backtest_price(bars, held_out_days=12):
    """Walk-forward out-of-sample backtest on price features only.

    Returns metrics dict, or None if there is not enough history.
    """
    if not bars or len(bars) < 45:
        return None
    n = len(bars)
    test_start = max(11, n - held_out_days)
    errors = []
    correct_direction = 0
    tested = 0
    for t in range(test_start, n - 1):
        train_x = []
        train_y = []
        for i in range(10, t):
            feats = _features_for_day(bars, i)
            if feats is None:
                continue
            train_x.append(feats)
            train_y.append(bars[i + 1]["close"] / bars[i]["close"] - 1.0)
        coef = _ols(train_x, train_y)
        if coef is None:
            continue
        feats = _features_for_day(bars, t)
        if feats is None:
            continue
        pred = coef[0] + coef[1] * feats[0] + coef[2] * feats[1]
        actual = bars[t + 1]["close"] / bars[t]["close"] - 1.0
        errors.append(abs(pred - actual))
        if (pred >= 0) == (actual >= 0):
            correct_direction += 1
        tested += 1
    if tested == 0:
        return None
    return {
        "model": "momentum OLS (5-day and 10-day momentum -> next-day return)",
        "held_out_days": tested,
        "directional_accuracy": round(correct_direction / tested, 3),
        "mae_return": round(sum(errors) / len(errors), 5),
        "note": (
            "Out-of-sample walk-forward test on price features only. "
            "Sentiment is not part of this backtest because the sentiment "
            "history covers only the last 10 days."
        ),
    }


def backtest_sentiment(daily_sentiment, bars):
    """Tiny sentiment backtest, only when >= 8 days of daily sentiment exist.

    daily_sentiment: list of (date, score) oldest first, aligned to the
    last len(daily_sentiment) bars. Fits sentiment -> next-day return on
    the first 70% of days and tests on the rest.
    """
    if not daily_sentiment or len(daily_sentiment) < 8 or not bars:
        return None
    closes = {b["date"]: b["close"] for b in bars if b.get("date")}
    rows = []
    for i in range(len(daily_sentiment) - 1):
        date, score = daily_sentiment[i]
        next_date = daily_sentiment[i + 1][0]
        if date in closes and next_date in closes and closes[date]:
            rows.append((score, closes[next_date] / closes[date] - 1.0))
    if len(rows) < 8:
        return None
    split = int(len(rows) * 0.7)
    train, test = rows[:split], rows[split:]
    if len(test) == 0:
        return None
    mean_x = sum(r[0] for r in train) / len(train)
    mean_y = sum(r[1] for r in train) / len(train)
    denom = sum((r[0] - mean_x) ** 2 for r in train)
    slope = sum((r[0] - mean_x) * (r[1] - mean_y) for r in train) / denom if denom else 0.0
    intercept = mean_y - slope * mean_x
    errors = []
    correct = 0
    for score, actual in test:
        pred = intercept + slope * score
        errors.append(abs(pred - actual))
        if (pred >= 0) == (actual >= 0):
            correct += 1
    return {
        "model": "sentiment-only linear model (daily sentiment -> next-day return)",
        "held_out_days": len(test),
        "directional_accuracy": round(correct / len(test), 3),
        "mae_return": round(sum(errors) / len(errors), 5),
        "note": (
            "Very small held-out set (10-day ingestion window). "
            "Treat as a demonstration, not evidence the model works."
        ),
    }


def forecast_next_day(symbol, sentiment_score, bars=None):
    """Predict the price at n+1 for one ticker.

    Returns a dict with predicted price, predicted change %, the model
    used, and both backtests (when computable).
    """
    if bars is None:
        bars, _meta, _note = get_price_history(symbol)
    if not bars:
        return {
            "predicted_price": None,
            "predicted_change_pct": None,
            "model": "no price data available",
            "backtest_price": None,
            "backtest_sentiment": None,
        }
    last_close = bars[-1]["close"]
    feats = _features_for_day(bars, len(bars) - 1)
    train_x, train_y = [], []
    for i in range(10, len(bars) - 1):
        f = _features_for_day(bars, i)
        if f is None:
            continue
        train_x.append(f)
        train_y.append(bars[i + 1]["close"] / bars[i]["close"] - 1.0)
    coef = _ols(train_x, train_y)
    if coef is not None and feats is not None:
        pred_return = coef[0] + coef[1] * feats[0] + coef[2] * feats[1]
        model = "momentum OLS + sentiment tilt"
    else:
        pred_return = 0.0
        model = "last-price baseline (not enough history to fit)"
    # Documented heuristic tilt: sentiment nudges the forecast by at most
    # +/-0.2%. It is not a fitted coefficient.
    tilt = max(-0.002, min(0.002, sentiment_score * 0.002))
    pred_return = pred_return + tilt
    predicted_price = round(last_close * (1.0 + pred_return), 2)
    return {
        "predicted_price": predicted_price,
        "predicted_change_pct": round(pred_return * 100.0, 2),
        "model": model + "; sentiment tilt (heuristic, max +/-0.2%)",
        "backtest_price": backtest_price(bars),
        "backtest_sentiment": None,  # filled by the caller when a series exists
    }
