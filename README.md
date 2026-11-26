# INSTITUTIONAL EDGE PRO — Python Scanner (Prototype)

## Run locally
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Run:
   `pip install -r requirements.txt`
4. Run:
   `streamlit run app.py`

## Use
- Choose the starter NIFTY 50 watchlist or upload a CSV with a `symbol` column.
- Symbols can be entered as `RELIANCE` or `RELIANCE.NS`.
- Choose interval and lookback, then click **Run market scan**.
- Download the resulting CSV.

## Important
This is a research prototype, not an execution system. Yahoo Finance data may be delayed, incomplete, rate-limited or unavailable. It does not observe institutional orders, dark pools, true bid/ask delta, or broker TWAP/VWAP algorithms. The scores are heuristic confluence scores, not probabilities. Trade levels are indicative and need chart validation.

For production NSE live data, replace `fetch_history()` with a licensed broker/exchange data adapter and implement rate limits, reconnects, symbol mapping, session handling and audit logs.
