"""
Forex Analysis Engine
Multi-indicator confluence system with probability scoring.
Data sources (tried in order):
  1. Stooq.com (free, no key)
  2. Alpha Vantage (free key, set AV_KEY env var)
  3. Demo mode (synthetic OHLCV — always works offline)
"""

import os
import io
import requests
import pandas as pd
import numpy as np
from ta.trend import MACD, EMAIndicator, SMAIndicator, ADXIndicator, IchimokuIndicator
from ta.momentum import RSIIndicator, StochasticOscillator, WilliamsRIndicator
from ta.volatility import BollingerBands, AverageTrueRange
from dataclasses import dataclass, field
from typing import Optional
import warnings
warnings.filterwarnings("ignore")

# ─── Constants ────────────────────────────────────────────────────────────────
TIMEFRAME_MAP = {
    "1m":  "1min",  "5m":  "5min",  "15m": "15min", "30m": "30min",
    "1h":  "60min", "4h":  "240min","1d":  "d",      "1w":  "w",
}

PAIR_MAP = {
    "EUR/USD": ("EURUSD",  "EUR", "USD"),
    "GBP/USD": ("GBPUSD",  "GBP", "USD"),
    "USD/JPY": ("USDJPY",  "USD", "JPY"),
    "AUD/USD": ("AUDUSD",  "AUD", "USD"),
    "USD/CAD": ("USDCAD",  "USD", "CAD"),
    "USD/CHF": ("USDCHF",  "USD", "CHF"),
    "NZD/USD": ("NZDUSD",  "NZD", "USD"),
    "EUR/GBP": ("EURGBP",  "EUR", "GBP"),
    "EUR/JPY": ("EURJPY",  "EUR", "JPY"),
    "GBP/JPY": ("GBPJPY",  "GBP", "JPY"),
    "USD/MXN": ("USDMXN",  "USD", "MXN"),
    "USD/ZAR": ("USDZAR",  "USD", "ZAR"),
    "USD/KES": ("USDKES",  "USD", "KES"),
    "XAU/USD": ("XAUUSD",  "XAU", "USD"),
    "XAG/USD": ("XAGUSD",  "XAG", "USD"),
}

DEMO_PRICES = {
    "EUR/USD": 1.0820, "GBP/USD": 1.2670, "USD/JPY": 156.50,
    "AUD/USD": 0.6520, "USD/CAD": 1.3640, "USD/CHF": 0.9060,
    "NZD/USD": 0.5980, "EUR/GBP": 0.8540, "EUR/JPY": 169.40,
    "GBP/JPY": 198.30, "USD/MXN": 17.20,  "USD/ZAR": 18.60,
    "USD/KES": 130.50, "XAU/USD": 2315.0, "XAG/USD": 27.40,
}


@dataclass
class Signal:
    name: str
    value: float
    direction: str       # "BUY" | "SELL" | "NEUTRAL"
    strength: float      # 0.0 – 1.0
    description: str


@dataclass
class AnalysisResult:
    pair: str
    timeframe: str
    current_price: float
    bid: float
    ask: float
    spread_pips: float
    verdict: str
    confidence: float
    probability_success: float
    risk_reward: float
    support: float
    resistance: float
    stop_loss: float
    take_profit: float
    atr: float
    signals: list = field(default_factory=list)
    bullish_count: int = 0
    bearish_count: int = 0
    neutral_count: int = 0
    trend: str = "SIDEWAYS"
    volatility: str = "NORMAL"
    regime: str = ""
    timestamp: str = ""
    data_source: str = ""
    error: Optional[str] = None


# ─── Data Sources ──────────────────────────────────────────────────────────────
def fetch_stooq(pair: str, timeframe: str) -> pd.DataFrame:
    sym   = PAIR_MAP[pair][0].lower()
    itype = TIMEFRAME_MAP.get(timeframe, "d")
    # Stooq uses i=d/w for daily/weekly, i=5 for 5min etc.
    i = itype.replace("min","").replace("60","60")
    url = f"https://stooq.com/q/d/l/?s={sym}&i={i}"
    r = requests.get(url, timeout=12, headers={"User-Agent":"Mozilla/5.0"})
    r.raise_for_status()
    if not r.text.strip() or "No data" in r.text:
        raise ValueError("Empty response from Stooq")
    df = pd.read_csv(io.StringIO(r.text))
    if df.empty or len(df) < 5:
        raise ValueError("Stooq returned too few rows")
    df.columns = [c.strip() for c in df.columns]
    # Stooq column names: Date, Open, High, Low, Close, Volume (sometimes)
    df = df.rename(columns={"Date":"Date","Open":"Open","High":"High",
                             "Low":"Low","Close":"Close","Volume":"Volume"})
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    if "Volume" not in df.columns:
        df["Volume"] = 0.0
    for c in ["Open","High","Low","Close"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["Open","High","Low","Close"])


def fetch_alpha_vantage(pair: str, timeframe: str) -> pd.DataFrame:
    key = os.environ.get("AV_KEY", "")
    if not key:
        raise ValueError("AV_KEY env var not set")
    _, from_sym, to_sym = PAIR_MAP[pair]
    tf_map = {"1m":"1min","5m":"5min","15m":"15min","30m":"30min","1h":"60min"}
    if timeframe in tf_map:
        params = dict(function="FX_INTRADAY", from_symbol=from_sym,
                      to_symbol=to_sym, interval=tf_map[timeframe],
                      outputsize="full", apikey=key)
        key_name = f"Time Series FX ({tf_map[timeframe]})"
    else:
        fn = "FX_DAILY" if timeframe == "1d" else "FX_WEEKLY"
        params = dict(function=fn, from_symbol=from_sym,
                      to_symbol=to_sym, outputsize="full", apikey=key)
        key_name = "Time Series FX (Daily)" if timeframe=="1d" else "Weekly Time Series FX"
    r = requests.get("https://www.alphavantage.co/query", params=params, timeout=15)
    data = r.json()
    if key_name not in data:
        raise ValueError(f"AV key error or rate limit: {list(data.keys())}")
    rows = [{"Date": dt,
             "Open":  float(v["1. open"]), "High":  float(v["2. high"]),
             "Low":   float(v["3. low"]),  "Close": float(v["4. close"]),
             "Volume": 0.0}
            for dt, v in data[key_name].items()]
    df = pd.DataFrame(rows)
    df["Date"] = pd.to_datetime(df["Date"])
    return df.set_index("Date").sort_index().dropna()


def _synthetic_ohlcv(pair: str, n: int = 350) -> pd.DataFrame:
    """Reproducible synthetic OHLCV seeded on pair name for consistency."""
    seed = sum(ord(c) for c in pair)
    rng  = np.random.default_rng(seed)
    base = DEMO_PRICES.get(pair, 1.0)
    # Keep returns in reasonable range regardless of price magnitude
    daily_vol = 0.0025          # 0.25% per bar — sensible for all FX pairs
    trend = rng.choice([-1, 0, 0, 1])
    rets  = rng.normal(trend * 0.0001, daily_vol, n)
    rets  = np.clip(rets, -0.02, 0.02)   # hard cap: no single bar > 2%
    prices= base * np.cumprod(1 + rets)

    hw = np.abs(rng.normal(0, daily_vol * 0.6, n))
    lw = np.abs(rng.normal(0, daily_vol * 0.6, n))
    highs  = prices + prices * hw
    lows   = prices - prices * lw
    opens  = np.concatenate([[base], prices[:-1]])
    volume = rng.integers(500, 50000, n).astype(float)

    idx = pd.date_range(end=pd.Timestamp.utcnow().floor("h"), periods=n, freq="1h")
    return pd.DataFrame({"Open": opens, "High": highs, "Low": lows,
                         "Close": prices, "Volume": volume}, index=idx)


def fetch_data(pair: str, timeframe: str) -> tuple:
    errors = []
    # 1. Stooq
    try:
        df = fetch_stooq(pair, timeframe)
        if len(df) >= 80:
            return df, "Stooq"
        errors.append("Stooq: too few rows")
    except Exception as e:
        errors.append(f"Stooq: {e}")

    # 2. Alpha Vantage
    try:
        df = fetch_alpha_vantage(pair, timeframe)
        if len(df) >= 80:
            return df, "Alpha Vantage"
        errors.append("AlphaVantage: too few rows")
    except Exception as e:
        errors.append(f"AlphaVantage: {e}")

    # 3. Demo fallback
    print(f"\n  [INFO] Using synthetic demo data. ({' | '.join(errors)})")
    return _synthetic_ohlcv(pair, 350), "DEMO (synthetic — set AV_KEY for live data)"


# ─── Indicators ────────────────────────────────────────────────────────────────
def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    close, high, low = df["Close"], df["High"], df["Low"]
    vol = df.get("Volume", pd.Series(np.ones(len(df)), index=df.index))

    df["ema9"]   = EMAIndicator(close,   9).ema_indicator()
    df["ema21"]  = EMAIndicator(close,  21).ema_indicator()
    df["ema50"]  = EMAIndicator(close,  50).ema_indicator()
    df["ema200"] = EMAIndicator(close, 200).ema_indicator()

    mc = MACD(close, 26, 12, 9)
    df["macd"]        = mc.macd()
    df["macd_signal"] = mc.macd_signal()
    df["macd_hist"]   = mc.macd_diff()

    df["rsi"]     = RSIIndicator(close, 14).rsi()
    st            = StochasticOscillator(high, low, close, 14, 3)
    df["stoch_k"] = st.stoch()
    df["stoch_d"] = st.stoch_signal()
    df["williams"]= WilliamsRIndicator(high, low, close, 14).williams_r()

    bb = BollingerBands(close, 20, 2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_mid"]   = bb.bollinger_mavg()
    df["bb_width"] = bb.bollinger_wband()
    df["bb_pct"]   = bb.bollinger_pband()

    df["atr"] = AverageTrueRange(high, low, close, 14).average_true_range()

    try:
        ax = ADXIndicator(high, low, close, 14)
        df["adx"]     = ax.adx()
        df["adx_pos"] = ax.adx_pos()
        df["adx_neg"] = ax.adx_neg()
    except Exception:
        df["adx"] = df["adx_pos"] = df["adx_neg"] = 25.0

    try:
        ich = IchimokuIndicator(high, low, 9, 26, 52)
        df["ich_conv"]  = ich.ichimoku_conversion_line()
        df["ich_base"]  = ich.ichimoku_base_line()
        df["ich_spana"] = ich.ichimoku_a()
        df["ich_spanb"] = ich.ichimoku_b()
    except Exception:
        for c_ in ["ich_conv","ich_base","ich_spana","ich_spanb"]:
            df[c_] = close

    if float(vol.sum()) > len(vol):
        from ta.volume import OnBalanceVolumeIndicator
        df["obv"]     = OnBalanceVolumeIndicator(close, vol).on_balance_volume()
        df["obv_ema"] = EMAIndicator(df["obv"], 20).ema_indicator()

    # Candle patterns
    body = abs(df["Close"] - df["Open"])
    lw   = df[["Open","Close"]].min(axis=1) - df["Low"]
    hw   = df["High"] - df[["Open","Close"]].max(axis=1)
    rng_ = df["High"] - df["Low"]
    prev_bear = df["Close"].shift(1) < df["Open"].shift(1)
    prev_bull = df["Close"].shift(1) > df["Open"].shift(1)
    curr_bull = df["Close"] > df["Open"]
    curr_bear = df["Close"] < df["Open"]

    df["bullish_engulf"] = (prev_bear & curr_bull &
        (df["Open"]  < df["Close"].shift(1)) &
        (df["Close"] > df["Open"].shift(1))).astype(int)
    df["bearish_engulf"] = (prev_bull & curr_bear &
        (df["Open"]  > df["Close"].shift(1)) &
        (df["Close"] < df["Open"].shift(1))).astype(int)
    df["hammer"]        = ((lw > 2*body) & (hw < body*0.3)).astype(int)
    df["shooting_star"] = ((hw > 2*body) & (lw < body*0.3)).astype(int)
    df["doji"]          = (body < rng_*0.1).astype(int)

    return df.dropna()


# ─── Support / Resistance ──────────────────────────────────────────────────────
def find_sr_levels(df: pd.DataFrame, window: int = 20):
    highs = df["High"].rolling(window, center=True).max()
    lows  = df["Low"].rolling(window, center=True).min()
    r_lvls = sorted(df["High"][df["High"] == highs].dropna().unique(), reverse=True)
    s_lvls = sorted(df["Low"][df["Low"] == lows].dropna().unique())
    cur = float(df["Close"].iloc[-1])
    resistance = next((r for r in r_lvls if r > cur), cur * 1.002)
    support    = next((s for s in s_lvls if s < cur), cur * 0.998)
    return round(float(support), 6), round(float(resistance), 6)


# ─── Signals ───────────────────────────────────────────────────────────────────
def _sig(name, val, direction, strength, desc):
    return Signal(name=name, value=float(val), direction=direction,
                  strength=strength, description=desc)

def generate_signals(df: pd.DataFrame):
    signals = []
    r, r2 = df.iloc[-1], df.iloc[-2]
    close = float(r["Close"])

    # EMA Stack
    eb = r["ema9"] > r["ema21"] > r["ema50"]
    ee = r["ema9"] < r["ema21"] < r["ema50"]
    s = 0.70 if (r["ema50"] > r["ema200"] if eb else r["ema50"] < r["ema200"]) else 0.50
    if eb:   signals.append(_sig("EMA Stack",  r["ema21"], "BUY",     s,    "EMA 9>21>50 — bullish alignment"))
    elif ee: signals.append(_sig("EMA Stack",  r["ema21"], "SELL",    s,    "EMA 9<21<50 — bearish alignment"))
    else:    signals.append(_sig("EMA Stack",  r["ema21"], "NEUTRAL", 0.30, "EMAs mixed — no clear trend"))

    # MACD
    xu = r["macd"] > r["macd_signal"] and r2["macd"] <= r2["macd_signal"]
    xd = r["macd"] < r["macd_signal"] and r2["macd"] >= r2["macd_signal"]
    if xu:                              signals.append(_sig("MACD", r["macd"], "BUY",  0.85, "Fresh bullish MACD cross"))
    elif xd:                            signals.append(_sig("MACD", r["macd"], "SELL", 0.85, "Fresh bearish MACD cross"))
    elif r["macd"] > r["macd_signal"]: signals.append(_sig("MACD", r["macd"], "BUY",  0.55, "MACD above signal"))
    else:                               signals.append(_sig("MACD", r["macd"], "SELL", 0.55, "MACD below signal"))

    # RSI
    rsi = float(r["rsi"])
    if rsi < 30:        signals.append(_sig("RSI", rsi, "BUY",     0.80, f"RSI {rsi:.1f} — oversold"))
    elif rsi < 40:      signals.append(_sig("RSI", rsi, "BUY",     0.55, f"RSI {rsi:.1f} — near oversold"))
    elif rsi > 70:      signals.append(_sig("RSI", rsi, "SELL",    0.80, f"RSI {rsi:.1f} — overbought"))
    elif rsi > 60:      signals.append(_sig("RSI", rsi, "SELL",    0.55, f"RSI {rsi:.1f} — near overbought"))
    else:               signals.append(_sig("RSI", rsi, "NEUTRAL", 0.30, f"RSI {rsi:.1f} — neutral"))

    # Stochastic
    sk, sd = float(r["stoch_k"]), float(r["stoch_d"])
    if sk < 20 and sk > sd:   signals.append(_sig("Stochastic", sk, "BUY",     0.80, f"K={sk:.0f} oversold + K>D"))
    elif sk > 80 and sk < sd: signals.append(_sig("Stochastic", sk, "SELL",    0.80, f"K={sk:.0f} overbought + K<D"))
    elif sk < 20:             signals.append(_sig("Stochastic", sk, "BUY",     0.60, f"K={sk:.0f} oversold"))
    elif sk > 80:             signals.append(_sig("Stochastic", sk, "SELL",    0.60, f"K={sk:.0f} overbought"))
    else:                     signals.append(_sig("Stochastic", sk, "NEUTRAL", 0.30, f"K={sk:.0f} neutral"))

    # Bollinger
    bp = float(r["bb_pct"])
    if bp < 0.05:          signals.append(_sig("Bollinger", bp, "BUY",     0.75, "Near/below lower band"))
    elif bp > 0.95:        signals.append(_sig("Bollinger", bp, "SELL",    0.75, "Near/above upper band"))
    elif 0.45 < bp < 0.55: signals.append(_sig("Bollinger", bp, "NEUTRAL", 0.30, "At BB midline"))
    else:
        signals.append(_sig("Bollinger", bp, "BUY" if bp<0.5 else "SELL", 0.40, f"BB%B={bp:.2f}"))

    # ADX
    adx, ap, an = float(r["adx"]), float(r["adx_pos"]), float(r["adx_neg"])
    if adx > 25:
        d = "BUY" if ap > an else "SELL"
        signals.append(_sig("ADX", adx, d, min(adx/50,1.0),
                            f"ADX {adx:.1f} {'up' if ap>an else 'down'}trend"))
    else:
        signals.append(_sig("ADX", adx, "NEUTRAL", 0.30, f"ADX {adx:.1f} — ranging"))

    # Ichimoku
    sa, sb = float(r["ich_spana"]), float(r["ich_spanb"])
    above = close > max(sa, sb)
    below = close < min(sa, sb)
    cb = r["ich_conv"] > r["ich_base"]
    if above and cb:       signals.append(_sig("Ichimoku", close, "BUY",     0.80, "Above cloud, Tenkan>Kijun"))
    elif below and not cb: signals.append(_sig("Ichimoku", close, "SELL",    0.80, "Below cloud, Tenkan<Kijun"))
    else:                  signals.append(_sig("Ichimoku", close, "NEUTRAL", 0.40, "Inside cloud — indecision"))

    # Candle patterns
    if r["bullish_engulf"]: signals.append(_sig("Pattern", close, "BUY",     0.75, "Bullish Engulfing"))
    if r["bearish_engulf"]: signals.append(_sig("Pattern", close, "SELL",    0.75, "Bearish Engulfing"))
    if r["hammer"]:         signals.append(_sig("Pattern", close, "BUY",     0.65, "Hammer — reversal signal"))
    if r["shooting_star"]:  signals.append(_sig("Pattern", close, "SELL",    0.65, "Shooting Star — reversal signal"))
    if r["doji"]:           signals.append(_sig("Pattern", close, "NEUTRAL", 0.50, "Doji — indecision"))

    # EMA 200 macro bias
    if close > r["ema200"]: signals.append(_sig("EMA200", r["ema200"], "BUY",  0.65, "Price above EMA200 — macro bull"))
    else:                   signals.append(_sig("EMA200", r["ema200"], "SELL", 0.65, "Price below EMA200 — macro bear"))

    # Williams %R
    wr = float(r["williams"])
    if wr < -80:   signals.append(_sig("Williams%R", wr, "BUY",     0.72, f"W%R {wr:.1f} extremely oversold"))
    elif wr > -20: signals.append(_sig("Williams%R", wr, "SELL",    0.72, f"W%R {wr:.1f} extremely overbought"))
    else:          signals.append(_sig("Williams%R", wr, "NEUTRAL", 0.30, f"W%R {wr:.1f} neutral"))

    return signals


# ─── Verdict ───────────────────────────────────────────────────────────────────
def compute_verdict(signals, adx, bb_width, atr_pct):
    bull = sum(s.strength for s in signals if s.direction == "BUY")
    bear = sum(s.strength for s in signals if s.direction == "SELL")
    bias = abs(bull - bear) / (bull + bear + 1e-9)
    tf   = min(adx / 40, 1.0)
    raw  = bias * 100 * (0.7 + 0.3 * tf)

    if atr_pct < 0.0005:                          return "ABANDON", 20.0
    if bias < 0.10:                               return "ABANDON", raw
    if bias < 0.20 or (adx < 20 and bb_width < 0.5): return "WAIT", raw
    return ("BUY" if bull > bear else "SELL"), round(min(raw, 95.0), 1)


def estimate_probability(confidence, rr, adx, aligned):
    b   = confidence / 100.0
    rr_ = min((rr-1)*0.02, 0.08) if rr > 1 else -0.05
    a_  = min((adx-20)*0.003, 0.10) if adx > 20 else -0.05
    c_  = min((aligned-5)*0.01, 0.08)
    return round(max(0.30, min(0.90, b + rr_ + a_ + c_)) * 100, 1)


def compute_risk_levels(df, verdict, atr):
    p  = float(df["Close"].iloc[-1])
    sl = p - atr*1.5 if verdict == "BUY" else p + atr*1.5
    tp = p + atr*3.0 if verdict == "BUY" else p - atr*3.0
    rr = abs(tp-p) / max(abs(sl-p), 1e-9)
    return round(sl,6), round(tp,6), round(rr,2)


# ─── Public API ────────────────────────────────────────────────────────────────
def analyze(pair: str, timeframe: str) -> AnalysisResult:
    from datetime import datetime

    # Normalize pair
    pair = pair.upper().replace("-","/")
    if pair not in PAIR_MAP:
        # try matching without slash
        for k in PAIR_MAP:
            if pair.replace("/","") == k.replace("/",""):
                pair = k; break

    if pair not in PAIR_MAP:
        raise ValueError(f"Unknown pair '{pair}'. Available: {list(PAIR_MAP.keys())}")
    if timeframe not in TIMEFRAME_MAP:
        raise ValueError(f"Unknown timeframe '{timeframe}'. Available: {list(TIMEFRAME_MAP.keys())}")

    df, source = fetch_data(pair, timeframe)
    df = compute_indicators(df)

    r      = df.iloc[-1]
    close  = float(r["Close"])
    atr    = float(r["atr"])
    adx    = float(r["adx"])

    signals = generate_signals(df)
    verdict, confidence = compute_verdict(signals, adx, float(r["bb_width"]), atr/close)
    sl, tp, rr = compute_risk_levels(df, verdict, atr)
    support, resistance = find_sr_levels(df)

    aligned = [s for s in signals if s.direction == verdict]
    prob    = estimate_probability(confidence, rr, adx, len(aligned))

    bn = sum(1 for s in signals if s.direction=="BUY")
    en = sum(1 for s in signals if s.direction=="SELL")
    nn = sum(1 for s in signals if s.direction=="NEUTRAL")

    e9, e21, e50 = float(r["ema9"]), float(r["ema21"]), float(r["ema50"])
    trend = ("UPTREND" if e9>e21>e50 else "DOWNTREND" if e9<e21<e50 else "SIDEWAYS")

    atr_p = atr / close
    vol_label = "HIGH" if atr_p > 0.008 else "NORMAL" if atr_p > 0.003 else "LOW"
    spread = round(atr * 0.01 * 10000, 1)

    return AnalysisResult(
        pair=pair, timeframe=timeframe,
        current_price=round(close, 6),
        bid=round(close - atr*0.001, 6),
        ask=round(close + atr*0.001, 6),
        spread_pips=spread,
        verdict=verdict, confidence=confidence,
        probability_success=prob, risk_reward=rr,
        support=support, resistance=resistance,
        stop_loss=sl, take_profit=tp, atr=round(atr,6),
        signals=signals,
        bullish_count=bn, bearish_count=en, neutral_count=nn,
        trend=trend, volatility=vol_label,
        regime=f"ADX={adx:.1f} | BB_Width={r['bb_width']:.4f}",
        timestamp=datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        data_source=source,
    )
