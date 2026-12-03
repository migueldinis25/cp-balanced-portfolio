# Diversified Balanced Portfolio — interactive backtest app

Companion app to the investor prospectus of **group CP** for *2270 Financial Modelling* (Nova SBE, 2026).

**Live app:** https://cp-balanced-portfolio.streamlit.app

The app backtests the Diversified Balanced Portfolio (40% SPY, 20% EFA, 30% AGG, 10% GLD, quarterly rebalancing, 10 bps transaction costs) against a 60/40 benchmark (60% SPY, 40% AGG, monthly rebalanced, no costs) and SPY, on monthly data from February 2005 to October 2026.

## What you can change

| Assumption | Options |
|---|---|
| Target weights of SPY, EFA, AGG, GLD | 0–100% each in 5% steps, rescaled to sum to 100% |
| Rebalancing frequency | Monthly, quarterly, annual, never (buy-and-hold) |
| Transaction cost | 0–200 bps per unit of turnover |
| Sample period | Any window of at least 24 months between January 2005 and October 2026 |

The app shows the growth of 1 for the strategy, the 60/40 and SPY (all starting at 1), the performance table (annualized return, volatility, Sharpe ratio, beta, annualized alpha, information ratio, maximum drawdown, CAGR), annual turnover, the return lost to transaction costs and a drawdown chart. **With the default settings it reproduces Table 1 of the prospectus.**

## Files

| File | Content |
|---|---|
| `app.py` | Streamlit interface (inputs, charts, tables) |
| `strategy.py` | Calculation engine: `get_prices`, `get_rf`, `backtest`, `cumulative`, `perf_stats`, copied unchanged from the notebook |
| `requirements.txt` | Python packages |

## Data

- Prices: Yahoo Finance through the `yfinance` API, monthly bars, `auto_adjust=True` (split- and dividend-adjusted).
- Risk-free rate: FRED series TB3MS (3-month Treasury bill), converted to a monthly decimal.
- No data files: everything is downloaded when the app starts and cached for 24 hours.

## Run locally

```bash
git clone https://github.com/migueldinis25/cp-balanced-portfolio.git
cd cp-balanced-portfolio
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. Python 3.10 or newer.

## Deploy on Streamlit Community Cloud

1. Sign in at https://share.streamlit.io with GitHub.
2. **Create app → Deploy a public app from GitHub**: choose this repository, branch `main`, main file `app.py`.
3. Click **Deploy**. Streamlit installs `requirements.txt` and publishes the app.

If Yahoo Finance is temporarily rate-limited, the app retries three times; reload the page after a minute if it still shows an error.

## Consistency with the notebook

`strategy.py` holds the same functions as the notebook `CP_FM_backtest.ipynb`. Section 7 of the notebook downloads `strategy.py` from this repository and checks that it reproduces Table 1 exactly.

*Educational project. Past performance is not a reliable indicator of future results; not investment advice.*
