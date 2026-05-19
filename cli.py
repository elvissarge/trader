"""
Forex Analyzer — Terminal Interface
Run: python cli.py [--pair EUR/USD] [--tf 1h] [--watch 60]
"""

import argparse
import sys
import time
import os
from engine import analyze, PAIR_MAP, TIMEFRAME_MAP, AnalysisResult, Signal

try:
    from colorama import init, Fore, Back, Style
    init(autoreset=True)
    COLOR = True
except ImportError:
    COLOR = False
    class _Dummy:
        def __getattr__(self, name): return ""
    Fore = Back = Style = _Dummy()


# ─── Color helpers ────────────────────────────────────────────────────────────
def c(text, color):
    return f"{color}{text}{Style.RESET_ALL}" if COLOR else text

def verdict_color(v):
    return {
        "BUY":     Fore.GREEN  + Style.BRIGHT,
        "SELL":    Fore.RED    + Style.BRIGHT,
        "WAIT":    Fore.YELLOW + Style.BRIGHT,
        "ABANDON": Fore.MAGENTA+ Style.BRIGHT,
    }.get(v, Fore.WHITE)

def dir_color(d):
    return {
        "BUY":     Fore.GREEN,
        "SELL":    Fore.RED,
        "NEUTRAL": Fore.YELLOW,
    }.get(d, Fore.WHITE)

def prob_color(p):
    if p >= 70: return Fore.GREEN  + Style.BRIGHT
    if p >= 55: return Fore.YELLOW + Style.BRIGHT
    return Fore.RED + Style.BRIGHT

def bar(pct, width=30, char="█", empty="░"):
    filled = int(pct / 100 * width)
    return char * filled + empty * (width - filled)


# ─── Rendering ────────────────────────────────────────────────────────────────
def render(result: AnalysisResult):
    os.system("cls" if os.name == "nt" else "clear")

    W = 72
    line = "─" * W

    print()
    print(c("╔" + "═" * W + "╗", Fore.CYAN))
    title = f"  FOREX ANALYSIS ENGINE  ·  {result.pair}  ·  {result.timeframe}  "
    print(c("║" + title.center(W) + "║", Fore.CYAN + Style.BRIGHT))
    print(c("╚" + "═" * W + "╝", Fore.CYAN))
    print(c(f"  Timestamp: {result.timestamp}", Fore.WHITE))
    print()

    # ── Price Block ──
    print(c(f"  CURRENT PRICE", Fore.CYAN + Style.BRIGHT))
    print(c("  " + line, Fore.CYAN))
    print(f"  Price : {c(str(result.current_price), Fore.WHITE + Style.BRIGHT)}")
    print(f"  Bid   : {result.bid}    Ask: {result.ask}    Spread: ~{result.spread_pips} pips")
    print(f"  ATR   : {result.atr}    Volatility: {c(result.volatility, Fore.YELLOW)}")
    print(f"  Trend : {c(result.trend, Fore.CYAN)}    Regime: {result.regime}")
    print()

    # ── Verdict Block ──
    vc = verdict_color(result.verdict)
    verdict_icons = {"BUY": "▲", "SELL": "▼", "WAIT": "◆", "ABANDON": "✕"}
    icon = verdict_icons.get(result.verdict, "?")

    print(c(f"  SIGNAL VERDICT", Fore.CYAN + Style.BRIGHT))
    print(c("  " + line, Fore.CYAN))
    print(f"  {c(icon + '  ' + result.verdict, vc)}  " +
          f"  Confidence: {c(f'{result.confidence:.1f}%', vc)}")
    print(f"  Probability of success : {c(f'{result.probability_success}%', prob_color(result.probability_success))}")

    # Confidence bar
    bull_bar_len = int(result.bullish_count / max(len(result.signals), 1) * 30)
    bear_bar_len = int(result.bearish_count / max(len(result.signals), 1) * 30)
    conf_bar = bar(result.confidence)
    print(f"  Confidence [{c(conf_bar, vc)}] {result.confidence:.1f}%")
    print()

    # Vote tally
    print(f"  Signals   ▲ BUY {c(str(result.bullish_count), Fore.GREEN)}  "
          f"▼ SELL {c(str(result.bearish_count), Fore.RED)}  "
          f"◆ NEUTRAL {c(str(result.neutral_count), Fore.YELLOW)}  "
          f"/ {len(result.signals)} total")
    print()

    # ── Trade Levels ──
    print(c(f"  TRADE LEVELS", Fore.CYAN + Style.BRIGHT))
    print(c("  " + line, Fore.CYAN))

    if result.verdict == "BUY":
        entry_label = "Entry (BUY)   "
        sl_desc = "Stop Loss     "
        tp_desc = "Take Profit   "
    elif result.verdict == "SELL":
        entry_label = "Entry (SELL)  "
        sl_desc = "Stop Loss     "
        tp_desc = "Take Profit   "
    else:
        entry_label = "Current Price "
        sl_desc = "Potential SL  "
        tp_desc = "Potential TP  "

    print(f"  {entry_label}: {c(str(result.current_price), Fore.WHITE + Style.BRIGHT)}")
    print(f"  {sl_desc}: {c(str(result.stop_loss), Fore.RED)}")
    print(f"  {tp_desc}: {c(str(result.take_profit), Fore.GREEN)}")
    print(f"  Risk/Reward  : {c(f'1:{result.risk_reward}', Fore.CYAN + Style.BRIGHT)}")
    print(f"  Support      : {result.support}")
    print(f"  Resistance   : {result.resistance}")
    print()

    # ── Signal Detail ──
    print(c(f"  INDICATOR BREAKDOWN", Fore.CYAN + Style.BRIGHT))
    print(c("  " + line, Fore.CYAN))
    for sig in result.signals:
        dc    = dir_color(sig.direction)
        arrow = {"BUY": "▲", "SELL": "▼", "NEUTRAL": "◆"}[sig.direction]
        str_bar = "▪" * int(sig.strength * 10) + "·" * (10 - int(sig.strength * 10))
        print(f"  {c(arrow, dc)} {sig.name:<14} [{c(str_bar, dc)}] {sig.strength*100:4.0f}%  {sig.description}")
    print()

    # ── Recommendation Summary ──
    print(c(f"  RECOMMENDATION", Fore.CYAN + Style.BRIGHT))
    print(c("  " + line, Fore.CYAN))
    _print_recommendation(result)
    print()
    print(c("  " + line, Fore.CYAN))


def _print_recommendation(r: AnalysisResult):
    if r.verdict == "BUY":
        print(f"  {c('▲ BUY SIGNAL', Fore.GREEN + Style.BRIGHT)}")
        print(f"  Consider LONG entry at {r.current_price}.")
        print(f"  Place Stop Loss at {r.stop_loss} ({r.atr * 1.5:.5f} below entry).")
        print(f"  Target Take Profit at {r.take_profit} — R:R = 1:{r.risk_reward}.")
        if r.probability_success >= 65:
            print(f"  {c('✓ Setup quality: GOOD', Fore.GREEN)} ({r.probability_success}% estimated success)")
        elif r.probability_success >= 50:
            print(f"  {c('⚠ Setup quality: MODERATE', Fore.YELLOW)} ({r.probability_success}% estimated success)")
        else:
            print(f"  {c('✕ Setup quality: WEAK', Fore.RED)} — wait for better confluence.")

    elif r.verdict == "SELL":
        print(f"  {c('▼ SELL SIGNAL', Fore.RED + Style.BRIGHT)}")
        print(f"  Consider SHORT entry at {r.current_price}.")
        print(f"  Place Stop Loss at {r.stop_loss} ({r.atr * 1.5:.5f} above entry).")
        print(f"  Target Take Profit at {r.take_profit} — R:R = 1:{r.risk_reward}.")
        if r.probability_success >= 65:
            print(f"  {c('✓ Setup quality: GOOD', Fore.GREEN)} ({r.probability_success}% estimated success)")
        elif r.probability_success >= 50:
            print(f"  {c('⚠ Setup quality: MODERATE', Fore.YELLOW)} ({r.probability_success}% estimated success)")
        else:
            print(f"  {c('✕ Setup quality: WEAK', Fore.RED)} — wait for better confluence.")

    elif r.verdict == "WAIT":
        print(f"  {c('◆ WAIT — No Clear Signal', Fore.YELLOW + Style.BRIGHT)}")
        print(f"  Market is ranging or signals are conflicting.")
        print(f"  Bullish signals: {r.bullish_count} | Bearish signals: {r.bearish_count}")
        print(f"  Wait for stronger directional confluence before entering.")

    elif r.verdict == "ABANDON":
        print(f"  {c('✕ ABANDON — Do Not Trade', Fore.MAGENTA + Style.BRIGHT)}")
        print(f"  Signals are contradictory, volatility is extremely low,")
        print(f"  or market conditions are unfavorable. Avoid this setup.")


# ─── CLI Entry ────────────────────────────────────────────────────────────────
def main():
    pairs_list = list(PAIR_MAP.keys())
    tfs_list   = list(TIMEFRAME_MAP.keys())

    parser = argparse.ArgumentParser(
        description="Forex Analysis Engine — live multi-indicator confluence analyzer",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog=f"Pairs: {', '.join(pairs_list)}\nTimeframes: {', '.join(tfs_list)}"
    )
    parser.add_argument("--pair", "-p", default="EUR/USD",
                        help="Currency pair (default: EUR/USD)")
    parser.add_argument("--tf", "-t", default="1h",
                        help="Timeframe (default: 1h)")
    parser.add_argument("--watch", "-w", type=int, default=0,
                        help="Watch mode: refresh every N seconds (0 = once)")
    parser.add_argument("--list", "-l", action="store_true",
                        help="List supported pairs and timeframes")
    args = parser.parse_args()

    if args.list:
        print("\nSupported pairs:")
        for p in pairs_list:
            print(f"  {p}")
        print("\nSupported timeframes:")
        for tf in tfs_list:
            print(f"  {tf}")
        sys.exit(0)

    pair = args.pair.upper()
    tf   = args.tf.lower()

    def run_once():
        try:
            print(f"\n  Fetching data for {pair} [{tf}]...", end="\r")
            result = analyze(pair, tf)
            render(result)
        except Exception as e:
            print(f"\n  ERROR: {e}")
            sys.exit(1)

    if args.watch > 0:
        print(f"  Watch mode: refreshing every {args.watch}s. Press Ctrl+C to stop.")
        try:
            while True:
                run_once()
                print(f"  Next update in {args.watch}s... (Ctrl+C to quit)")
                time.sleep(args.watch)
        except KeyboardInterrupt:
            print("\n  Exiting watch mode.")
    else:
        run_once()


if __name__ == "__main__":
    main()
