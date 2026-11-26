import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime

st.set_page_config(page_title="Institutional Edge PRO | NSE Scanner", layout="wide")

DEFAULT_SYMBOLS = [
    "RELIANCE.NS","HDFCBANK.NS","ICICIBANK.NS","SBIN.NS","INFY.NS",
    "TCS.NS","BHARTIARTL.NS","ITC.NS","LT.NS","AXISBANK.NS",
    "KOTAKBANK.NS","HINDUNILVR.NS","BAJFINANCE.NS","MARUTI.NS","SUNPHARMA.NS",
    "TATAMOTORS.NS","NTPC.NS","POWERGRID.NS","ONGC.NS","TATASTEEL.NS",
    "JSWSTEEL.NS","M&M.NS","ADANIENT.NS","ADANIPORTS.NS","COALINDIA.NS",
    "WIPRO.NS","HCLTECH.NS","TECHM.NS","ULTRACEMCO.NS","ASIANPAINT.NS",
    "GRASIM.NS","HINDALCO.NS","CIPLA.NS","DRREDDY.NS","APOLLOHOSP.NS",
    "DIVISLAB.NS","TITAN.NS","TRENT.NS","BEL.NS","HAL.NS",
    "BAJAJFINSV.NS","INDUSINDBK.NS","EICHERMOT.NS","HEROMOTOCO.NS","TATACONSUM.NS",
    "SBILIFE.NS","HDFCLIFE.NS","BRITANNIA.NS","NESTLEIND.NS","BPCL.NS"
]

st.title("INSTITUTIONAL EDGE PRO — NSE Pre-Breakout & Smart Money Scanner")
st.caption("Research scanner using public OHLCV data. Signals are hypotheses, not proof of institutional orders or guaranteed trade recommendations.")

with st.sidebar:
    st.header("Scanner settings")
    universe_choice = st.radio("Universe", ["NIFTY 50 starter list", "Upload my watchlist"])
    uploaded = st.file_uploader("Watchlist CSV (column: symbol)", type=["csv"]) if universe_choice == "Upload my watchlist" else None
    interval_label = st.selectbox("Data interval", ["15m", "30m", "60m", "1d"], index=3)
    period = st.selectbox("Lookback period", ["1mo", "3mo", "6mo", "1y", "2y"], index=2)
    near_pct = st.slider("Near support/resistance (%)", 0.3, 5.0, 1.5, 0.1)
    min_score = st.slider("Minimum opportunity score", 30, 90, 60, 5)
    max_symbols = st.number_input("Maximum symbols to scan", min_value=5, max_value=500, value=50, step=5)
    run_scan = st.button("Run market scan", type="primary")

def load_symbols():
    if universe_choice == "Upload my watchlist" and uploaded is not None:
        df = pd.read_csv(uploaded)
        col = "symbol" if "symbol" in df.columns else df.columns[0]
        syms = df[col].dropna().astype(str).str.strip().tolist()
        return [s if s.endswith(".NS") else s + ".NS" for s in syms]
    return DEFAULT_SYMBOLS[:int(max_symbols)]

def fetch_history(symbol, period, interval):
    try:
        df = yf.download(symbol, period=period, interval=interval, auto_adjust=True, progress=False, threads=False)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        required = {"Open","High","Low","Close","Volume"}
        if not required.issubset(set(df.columns)):
            return None
        df = df[list(required)].copy()
        df = df.dropna()
        return df if len(df) >= 40 else None
    except Exception:
        return None

def calc_indicators(df, benchmark_close=None):
    x = df.copy()
    c, h, l, o, v = x["Close"], x["High"], x["Low"], x["Open"], x["Volume"]
    x["ema20"] = c.ewm(span=20, adjust=False).mean()
    x["ema50"] = c.ewm(span=50, adjust=False).mean()
    x["atr"] = pd.concat([(h-l), (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1).rolling(14).mean()
    x["vol_avg"] = v.rolling(20).mean()
    x["rvol"] = v / x["vol_avg"].replace(0, np.nan)
    x["resistance"] = h.shift(1).rolling(20).max()
    x["support"] = l.shift(1).rolling(20).min()
    x["range_pct"] = (x["resistance"] - x["support"]) / c * 100
    x["atr_pct"] = x["atr"] / c * 100
    x["atr_pct_avg"] = x["atr_pct"].rolling(20).mean()
    # Candle-location signed volume is a proxy, not true bid/ask delta.
    spread = (h-l).replace(0, np.nan)
    clv = ((c-l) - (h-c)) / spread
    x["signed_vol"] = (clv.fillna(0) * v)
    x["flow_proxy"] = x["signed_vol"].rolling(10).sum()
    x["flow_proxy_avg"] = x["flow_proxy"].rolling(20).mean()
    # Simple money flow index.
    tp = (h+l+c)/3
    raw_mf = tp * v
    pos = raw_mf.where(tp > tp.shift(), 0).rolling(14).sum()
    neg = raw_mf.where(tp < tp.shift(), 0).rolling(14).sum()
    ratio = pos / neg.replace(0, np.nan)
    x["mfi"] = 100 - (100 / (1 + ratio))
    x["mfi"] = x["mfi"].fillna(50)
    x["obv"] = (np.sign(c.diff()).fillna(0) * v).cumsum()
    x["obv_ema"] = x["obv"].ewm(span=20, adjust=False).mean()
    x["prior_high"] = h.shift(1).rolling(20).max()
    x["prior_low"] = l.shift(1).rolling(20).min()
    x["benchmark_rs"] = np.nan
    if benchmark_close is not None and len(benchmark_close) > 20:
        aligned = pd.concat([c.pct_change(20).rename("stock"), benchmark_close.reindex(c.index).ffill().pct_change(20).rename("bench")], axis=1)
        x["benchmark_rs"] = aligned["stock"] - aligned["bench"]
    return x

def scan_one(symbol, period, interval, near_pct):
    raw = fetch_history(symbol, period, interval)
    if raw is None:
        return None
    bench = fetch_history("^NSEI", period, interval)
    bench_close = bench["Close"] if bench is not None else None
    x = calc_indicators(raw, bench_close)
    r = x.iloc[-1]
    p = x.iloc[-2]
    if pd.isna(r["atr"]) or pd.isna(r["resistance"]) or pd.isna(r["support"]):
        return None
    price = float(r["Close"])
    atr = float(r["atr"])
    resistance = float(r["resistance"])
    support = float(r["support"])
    rvol = float(r["rvol"]) if pd.notna(r["rvol"]) else 0.0
    near_res = price <= resistance and (resistance-price)/price*100 <= near_pct
    near_sup = price >= support and (price-support)/price*100 <= near_pct
    breakout = price > resistance
    breakdown = price < support
    bull_sweep = float(r["Low"]) < support and price > support
    bear_sweep = float(r["High"]) > resistance and price < resistance
    # Pre-breakout compression: ATR% below its recent average and price close to range edge.
    compression = pd.notna(r["atr_pct_avg"]) and r["atr_pct"] < r["atr_pct_avg"] * 0.85
    bull_trend = r["ema20"] > r["ema50"]
    bear_trend = r["ema20"] < r["ema50"]
    positive_flow = r["flow_proxy"] > r["flow_proxy_avg"] and r["mfi"] > 50 and r["obv"] > r["obv_ema"]
    negative_flow = r["flow_proxy"] < r["flow_proxy_avg"] and r["mfi"] < 50 and r["obv"] < r["obv_ema"]
    rs = float(r["benchmark_rs"]) if pd.notna(r["benchmark_rs"]) else 0.0
    # Score each side independently. Max theoretical score 100.
    bull = 0
    bull += 20 if bull_sweep else 0
    bull += 15 if near_res else 0
    bull += 10 if breakout else 0
    bull += 10 if compression else 0
    bull += 15 if rvol >= 1.5 else (8 if rvol >= 1.2 else 0)
    bull += 10 if bull_trend else 0
    bull += 10 if positive_flow else 0
    bull += 10 if rs > 0 else 0
    bear = 0
    bear += 20 if bear_sweep else 0
    bear += 15 if near_sup else 0
    bear += 10 if breakdown else 0
    bear += 10 if compression else 0
    bear += 15 if rvol >= 1.5 else (8 if rvol >= 1.2 else 0)
    bear += 10 if bear_trend else 0
    bear += 10 if negative_flow else 0
    bear += 10 if rs < 0 else 0
    direction = "WATCH"
    setup = "No clear setup"
    score = max(bull, bear)
    if bull > bear and (near_res or breakout or bull_sweep):
        direction = "BULLISH"
        setup = "Pre-breakout" if near_res and compression else ("Breakout" if breakout else "Sell-side sweep reclaim")
    elif bear > bull and (near_sup or breakdown or bear_sweep):
        direction = "BEARISH"
        setup = "Pre-breakdown" if near_sup and compression else ("Breakdown" if breakdown else "Buy-side sweep rejection")
    # ATR-based indicative plan. Actual order entry should wait for chart confirmation.
    if direction == "BULLISH":
        entry = price
        sl = min(float(r["Low"]), support) - 0.25*atr
        risk = max(entry-sl, 0.01)
        t1, t2, t3 = entry+risk, entry+2*risk, entry+3*risk
    elif direction == "BEARISH":
        entry = price
        sl = max(float(r["High"]), resistance) + 0.25*atr
        risk = max(sl-entry, 0.01)
        t1, t2, t3 = entry-risk, entry-2*risk, entry-3*risk
    else:
        entry = sl = t1 = t2 = t3 = np.nan
    return {
        "Symbol": symbol.replace(".NS",""),
        "Direction": direction,
        "Setup": setup,
        "Score": int(score),
        "Close": round(price,2),
        "Rel Vol": round(rvol,2),
        "Near Level": "Resistance" if near_res else ("Support" if near_sup else "—"),
        "Compression": "Yes" if compression else "No",
        "Flow Proxy": "Positive" if positive_flow else ("Negative" if negative_flow else "Mixed"),
        "RS vs NIFTY": round(rs*100,2),
        "Entry*": round(entry,2) if pd.notna(entry) else np.nan,
        "Stop*": round(sl,2) if pd.notna(sl) else np.nan,
        "T1*": round(t1,2) if pd.notna(t1) else np.nan,
        "T2*": round(t2,2) if pd.notna(t2) else np.nan,
        "T3*": round(t3,2) if pd.notna(t3) else np.nan,
        "Updated": str(x.index[-1])
    }

if run_scan:
    symbols = load_symbols()
    st.info(f"Scanning {len(symbols)} symbols. Public Yahoo Finance data can be delayed, incomplete, rate-limited, or unavailable for some intervals.")
    rows = []
    progress = st.progress(0)
    status = st.empty()
    for i, sym in enumerate(symbols):
        status.write(f"Scanning {sym} ({i+1}/{len(symbols)})")
        result = scan_one(sym, period, interval_label, near_pct)
        if result:
            rows.append(result)
        progress.progress((i+1)/len(symbols))
    status.empty()
    progress.empty()
    if rows:
        result_df = pd.DataFrame(rows).sort_values(["Score","Rel Vol"], ascending=False)
        filtered = result_df[result_df["Score"] >= min_score]
        st.subheader("Highest-scoring opportunities")
        c1,c2,c3 = st.columns(3)
        c1.metric("Symbols scanned", len(symbols))
        c2.metric("Usable data", len(result_df))
        c3.metric("Setups above threshold", len(filtered))
        st.dataframe(filtered, use_container_width=True, hide_index=True)
        st.download_button("Download scan CSV", filtered.to_csv(index=False).encode("utf-8"), "institutional_edge_scan.csv", "text/csv")
        st.subheader("Full scan")
        st.dataframe(result_df, use_container_width=True, hide_index=True)
        st.caption("*Indicative planning levels from latest available candle, not executable live orders. Confirm liquidity, spread, market structure and risk before trading.")
    else:
        st.warning("No usable results returned. Try a longer lookback, a different interval, or a smaller watchlist.")

st.divider()
st.markdown("""
**Interpretation and limitations**
- A high score is a confluence ranking, not a win probability.
- "Flow Proxy" uses candle location and volume; it is not true exchange bid/ask delta or an institutional order feed.
- Accumulation/distribution and liquidity events are inferred from public OHLCV data. The scanner cannot see dark pools, hidden orders, or proprietary TWAP/VWAP executions.
- The default universe is a starter watchlist, not a guaranteed current constituents file. Upload a current watchlist CSV for your preferred universe.
- Yahoo Finance data is for prototyping and research, not a dependable NSE real-time execution feed. A broker/exchange-authorized data API is needed for production live scanning.
""")
