# Forex Analysis Engine

A robust, multi-indicator confluence forex analyzer that gives real-time BUY / SELL / WAIT / ABANDON signals with probability of success, risk/reward calculation, and full indicator breakdown.

---

## Features

- **10 technical indicators** with weighted confluence scoring:
  - EMA Stack (9/21/50/200)
  - MACD with crossover detection
  - RSI (14)
  - Stochastic Oscillator
  - Bollinger Bands (%B)
  - ADX (trend strength)
  - Ichimoku Cloud
  - Williams %R
  - EMA 200 macro bias
  - Candlestick patterns (Engulfing, Hammer, Shooting Star, Doji)

- **4-state verdict engine**: BUY / SELL / WAIT / ABANDON
- **Probability of success** (heuristic model: confluence + R:R + trend strength)
- **ATR-based stop loss & take profit** with risk/reward ratio
- **Support & resistance detection** via swing pivots
- **Market regime analysis**: trend, volatility, ADX, BB width
- **Watch mode**: continuous refresh at any interval
- **REST API**: programmatic/web access via Flask

---

## Supported Pairs

| Pair      | Description             |
|-----------|-------------------------|
| EUR/USD   | Euro / US Dollar        |
| GBP/USD   | Pound / US Dollar       |
| USD/JPY   | Dollar / Japanese Yen   |
| AUD/USD   | Australian Dollar / USD |
| USD/CAD   | Dollar / Canadian Dollar|
| USD/CHF   | Dollar / Swiss Franc    |
| NZD/USD   | NZ Dollar / USD         |
| EUR/GBP   | Euro / Pound            |
| EUR/JPY   | Euro / Yen              |
| GBP/JPY   | Pound / Yen             |
| USD/MXN   | Dollar / Mexican Peso   |
| USD/ZAR   | Dollar / South African Rand |
| USD/KES   | Dollar / Kenyan Shilling |
| XAU/USD   | Gold / USD              |
| XAG/USD   | Silver / USD            |

## Supported Timeframes

`1m` `5m` `15m` `30m` `1h` `4h` `1d` `1w`

---

## Installation

```bash
pip install -r requirements.txt
```

---

## Usage

### CLI — Single Analysis
```bash
python cli.py --pair EUR/USD --tf 1h
python cli.py --pair GBP/JPY --tf 4h
python cli.py --pair XAU/USD --tf 1d
```

### CLI — Watch Mode (auto-refresh)
```bash
# Refresh every 60 seconds
python cli.py --pair EUR/USD --tf 1h --watch 60

# Refresh every 5 minutes
python cli.py --pair USD/JPY --tf 15m --watch 300
```

### CLI — List Pairs & Timeframes
```bash
python cli.py --list
```

### REST API
```bash
# Start the server
python api_server.py

# Query
curl "http://localhost:5000/analyze?pair=EUR/USD&tf=1h"
curl "http://localhost:5000/pairs"
curl "http://localhost:5000/timeframes"
```

### Python — Direct Library Use
```python
from engine import analyze

result = analyze("EUR/USD", "1h")
print(result.verdict)            # BUY / SELL / WAIT / ABANDON
print(result.probability_success)# e.g. 67.5
print(result.risk_reward)        # e.g. 2.0
print(result.stop_loss)
print(result.take_profit)

for sig in result.signals:
    print(sig.name, sig.direction, sig.strength)
```

---

## Signal Logic

### Verdict Decision Tree
1. Compute weighted bull/bear score from all signals
2. Calculate `bias_diff = |bull% - bear%|`
3. If `bias_diff < 0.10` → **ABANDON**
4. If `bias_diff < 0.20` or ranging market (ADX < 20) → **WAIT**
5. If ATR extremely low → **ABANDON**
6. Otherwise → **BUY** or **SELL** based on dominant side

### Probability Model
```
base       = confidence / 100
rr_adj     = (RR - 1) × 0.02   [capped at 0.08]
adx_adj    = (ADX - 20) × 0.003 [capped at 0.10]
confluence = (aligned_signals - 5) × 0.01
probability = clamp(base + rr_adj + adx_adj + confluence, 0.30, 0.90)
```

### Risk Levels
- **Stop Loss** = `price ± 1.5 × ATR`
- **Take Profit** = `price ∓ 3.0 × ATR`
- **Risk/Reward** = `|TP - entry| / |SL - entry|` (target: ≥ 2.0)

---

## Disclaimer

This tool is for **educational and research purposes only**. Forex trading carries significant risk of loss. This analyzer does not constitute financial advice. Always use proper risk management and consult a licensed financial advisor before trading.

Data source: Yahoo Finance (15-min delayed for most forex pairs).
