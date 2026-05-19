"""
Forex Analyzer — REST API Server
Run: python api_server.py
Endpoints:
  GET  /analyze?pair=EUR/USD&tf=1h
  GET  /pairs
  GET  /timeframes
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from engine import analyze, PAIR_MAP, TIMEFRAME_MAP

app = Flask(__name__)
CORS(app)


@app.route("/analyze")
def analyze_route():
    pair = request.args.get("pair", "EUR/USD").upper()
    tf   = request.args.get("tf", "1h").lower()

    try:
        result = analyze(pair, tf)
        return jsonify({
            "pair":               result.pair,
            "timeframe":          result.timeframe,
            "timestamp":          result.timestamp,
            "price": {
                "current":    result.current_price,
                "bid":        result.bid,
                "ask":        result.ask,
                "spread_pips": result.spread_pips,
                "atr":        result.atr,
            },
            "verdict":            result.verdict,
            "confidence":         result.confidence,
            "probability_success": result.probability_success,
            "risk_reward":        result.risk_reward,
            "levels": {
                "stop_loss":   result.stop_loss,
                "take_profit": result.take_profit,
                "support":     result.support,
                "resistance":  result.resistance,
            },
            "market": {
                "trend":      result.trend,
                "volatility": result.volatility,
                "regime":     result.regime,
            },
            "signal_summary": {
                "bullish": result.bullish_count,
                "bearish": result.bearish_count,
                "neutral": result.neutral_count,
                "total":   len(result.signals),
            },
            "signals": [
                {
                    "name":        s.name,
                    "direction":   s.direction,
                    "strength":    round(s.strength * 100, 1),
                    "value":       round(s.value, 6),
                    "description": s.description,
                }
                for s in result.signals
            ],
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/pairs")
def pairs_route():
    return jsonify(list(PAIR_MAP.keys()))


@app.route("/timeframes")
def timeframes_route():
    return jsonify(list(TIMEFRAME_MAP.keys()))


@app.route("/")
def index():
    return jsonify({
        "name": "Forex Analysis Engine API",
        "endpoints": [
            "GET /analyze?pair=EUR/USD&tf=1h",
            "GET /pairs",
            "GET /timeframes",
        ]
    })


if __name__ == "__main__":
    print("Forex Analysis API running on http://localhost:5000")
    app.run(debug=False, port=5000)
