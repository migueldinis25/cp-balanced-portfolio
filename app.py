"""
app.py - Streamlit app for the Diversified Balanced Portfolio.

2270 Financial Modelling (Nova SBE) - Group CP.
Run locally:  pip install -r requirements.txt   then   streamlit run app.py

All calculations come from strategy.py, which holds the same functions as the
notebook, so the default settings reproduce Table 1 of the prospectus.
"""

import time  # pause between download attempts

import numpy as np  # numerical tools
import pandas as pd  # tables
import plotly.graph_objects as go  # interactive charts
import streamlit as st  # web app

import strategy as s  # notebook functions and settings

st.set_page_config(page_title="Diversified Balanced Portfolio", layout="wide")

COLORS = {"Strategy": "#1f3b73", "60/40": "#d9822b", "SPY": "#7a7a7a"}  # same colours as the prospectus figures
FREQ_LABELS = {"Q": "Quarterly (prospectus)", "M": "Monthly", "A": "Annual", "N": "Never (buy-and-hold)"}
DEFAULT_PCT = {t: int(round(100 * s.TARGET_W[t])) for t in s.TICKERS}  # 40 / 20 / 30 / 10
MONTHS = [d.strftime("%Y-%m") for d in
          pd.date_range(s.START, pd.Timestamp(s.END) - pd.offsets.MonthBegin(1), freq="MS")]  # "2005-01" ... "2026-10"


# ---------------------------------------------------------------------------
# Data: downloaded once through the APIs and cached for 24 hours
# ---------------------------------------------------------------------------
@st.cache_data(ttl=24 * 3600, show_spinner="Downloading prices from Yahoo Finance and the T-bill rate from FRED...")
def load_data():
    """Full-sample prices (Yahoo Finance) and risk-free rate (FRED), as in notebook Section 2."""
    last_error = None
    for attempt in range(3):  # Yahoo sometimes rate-limits cloud servers: try up to three times
        try:
            prices = s.get_prices(s.TICKERS, s.START, s.END)  # same call as the notebook
            break
        except Exception as e:  # empty or failed download
            last_error = e
            time.sleep(5 * (attempt + 1))  # wait 5, 10 seconds before trying again
    else:
        raise RuntimeError(f"Yahoo Finance download failed after 3 attempts: {last_error}")
    returns = prices.pct_change().dropna()  # full-sample monthly simple returns
    rf_full = s.get_rf(returns.index)  # risk-free rate on the full-sample return dates
    return prices, rf_full


@st.cache_data(show_spinner=False)
def compute(weights_tuple, rebalance, tc, start, end):
    """Run the strategy, the 60/40 and SPY for the chosen settings (cached per combination)."""
    prices, rf_full = load_data()
    target_w = dict(weights_tuple)  # back to a {ticker: weight} dict
    prices_sel = prices.loc[start:end]  # price months chosen by the user
    return s.run_all(prices_sel, rf_full, target_w, rebalance, tc)


# ---------------------------------------------------------------------------
# Sidebar: the assumptions the user can change
# ---------------------------------------------------------------------------
def reset_defaults():
    """Put every input back to the prospectus strategy."""
    for t in s.TICKERS:
        st.session_state[f"w_{t}"] = DEFAULT_PCT[t]
    st.session_state["freq"] = s.REBALANCE
    st.session_state["tc_bps"] = int(round(s.TC * 10000))
    st.session_state["start_m"] = MONTHS[0]
    st.session_state["end_m"] = MONTHS[-1]


if "freq" not in st.session_state:  # first visit: prospectus settings
    reset_defaults()

st.sidebar.header("Your assumptions")
st.sidebar.button("Reset to prospectus strategy", on_click=reset_defaults, width="stretch")

st.sidebar.subheader("1. Target weights (%)")
raw = {}
labels = {"SPY": "SPY - US equities", "EFA": "EFA - developed ex-US equities",
          "AGG": "AGG - US investment-grade bonds", "GLD": "GLD - gold"}
for t in s.TICKERS:
    raw[t] = st.sidebar.slider(labels[t], 0, 100, step=5, key=f"w_{t}")
total = sum(raw.values())
if total == 0:
    st.sidebar.error("At least one weight must be above 0%.")
    st.stop()
target_w = {t: raw[t] / total for t in s.TICKERS}  # normalised so the weights sum to 100%
if total != 100:
    st.sidebar.caption("Weights rescaled to sum to 100%: " +
                       " · ".join(f"{t} {100 * w:.1f}%" for t, w in target_w.items()))

st.sidebar.subheader("2. Rebalancing and costs")
rebalance = st.sidebar.selectbox("Rebalancing frequency", list(FREQ_LABELS), format_func=FREQ_LABELS.get, key="freq")
tc_bps = st.sidebar.number_input("Transaction cost (bps per unit traded)", 0, 200, step=5, key="tc_bps")
tc = tc_bps / 10000

st.sidebar.subheader("3. Sample period (price months)")
fmt = lambda m: pd.Timestamp(m + "-01").strftime("%b %Y")  # "2005-01" -> "Jan 2005"
start_s = st.sidebar.selectbox("First price month", MONTHS, format_func=fmt, key="start_m")
end_s = st.sidebar.selectbox("Last price month", MONTHS, format_func=fmt, key="end_m")
start, end = pd.Timestamp(start_s + "-01"), pd.Timestamp(end_s + "-01")  # first and last price month
if MONTHS.index(end_s) - MONTHS.index(start_s) < 24:
    st.sidebar.error("Choose a period of at least 24 months (returns start one month after the first price month).")
    st.stop()

is_default = (all(raw[t] == DEFAULT_PCT[t] for t in s.TICKERS) and rebalance == s.REBALANCE
              and tc_bps == round(s.TC * 10000) and start_s == MONTHS[0] and end_s == MONTHS[-1])

# ---------------------------------------------------------------------------
# Calculations
# ---------------------------------------------------------------------------
try:
    res = compute(tuple(target_w.items()), rebalance, tc, start, end)
except Exception as e:
    st.error(f"Data could not be downloaded right now ({e}). Please reload the page in a minute.")
    st.stop()

table, growth, returns, sbt = res["table"], res["growth"], res["returns"], res["strategy_bt"]
years = len(returns) / 12

# ---------------------------------------------------------------------------
# Main page
# ---------------------------------------------------------------------------
st.title("Diversified Balanced Portfolio")
st.markdown(
    "Interactive companion to the investor prospectus (2270 Financial Modelling, Nova SBE, group CP). "
    "Change the assumptions in the sidebar and compare the portfolio with the **60/40 benchmark** "
    "(60% SPY, 40% AGG, monthly rebalanced, no costs) and with **SPY** (100% US equities)."
)
if is_default:
    st.success("Prospectus settings (40/20/30/10, quarterly, 10 bps, Feb 2005 - Oct 2026): "
               "the numbers below equal Table 1 of the prospectus.")
else:
    st.info("Your own settings. Click *Reset to prospectus strategy* in the sidebar to return to the prospectus case.")

st.caption(f"Monthly returns {returns.index[0]:%b %Y} - {returns.index[-1]:%b %Y} "
           f"({len(returns)} observations). Weights: " +
           " · ".join(f"{t} {100 * w:.1f}%" for t, w in target_w.items()) +
           f" · rebalancing: {FREQ_LABELS[rebalance].split(' (')[0].lower()} · costs: {tc_bps} bps")

c1, c2, c3, c4 = st.columns(4)
c1.metric("1 invested grew to (strategy)", f"{growth['Strategy'].iloc[-1]:.2f}",
          f"{growth['Strategy'].iloc[-1] - growth['60/40'].iloc[-1]:+.2f} vs 60/40")
c2.metric("Sharpe ratio (strategy)", f"{table.loc['Sharpe', 'Strategy']:.2f}",
          f"{table.loc['Sharpe', 'Strategy'] - table.loc['Sharpe', '60/40']:+.2f} vs 60/40")
c3.metric("Annualized volatility", f"{100 * table.loc['Ann. volatility', 'Strategy']:.2f}%",
          f"{100 * (table.loc['Ann. volatility', 'Strategy'] - table.loc['Ann. volatility', '60/40']):+.2f} pp vs 60/40",
          delta_color="inverse")
c4.metric("Maximum drawdown", f"{100 * table.loc['Max drawdown', 'Strategy']:.2f}%",
          f"{100 * (table.loc['Max drawdown', 'Strategy'] - table.loc['Max drawdown', '60/40']):+.2f} pp vs 60/40",
          delta_color="inverse")

# Figure 1: cumulative performance
st.subheader("Cumulative performance (growth of 1)")
log_scale = st.checkbox("Logarithmic scale", value=False)
fig = go.Figure()
names = {"Strategy": "Strategy (net of costs)", "60/40": "60/40 benchmark", "SPY": "SPY (100% equities)"}
for col in growth.columns:
    fig.add_trace(go.Scatter(x=growth.index, y=growth[col], name=names[col],
                             line=dict(color=COLORS[col], width=2.4 if col == "Strategy" else 1.6,
                                       dash="dash" if col == "SPY" else "solid")))
fig.update_layout(yaxis_title="Portfolio value (start = 1)", yaxis_type="log" if log_scale else "linear",
                  hovermode="x unified", height=430, margin=dict(l=10, r=10, t=10, b=10),
                  legend=dict(orientation="h", y=1.08))
st.plotly_chart(fig, width="stretch")

# Table 1: performance measures
left, right = st.columns([3, 2])
with left:
    st.subheader("Performance measures")
    st.dataframe(s.format_table(table), width="stretch")
    st.caption("Strategy net of transaction costs. Beta, alpha and information ratio measured against the 60/40; "
               "the information ratio of the 60/40 against itself is undefined (n/a). Beta is not annualized.")
with right:
    st.subheader("Trading and costs (strategy)")
    annual_turnover = sbt["turnover"].sum() / years
    cost_drag = 12 * (sbt["gross"] - sbt["net"]).mean()
    st.metric("Annual turnover", f"{100 * annual_turnover:.1f}% of the portfolio")
    st.metric("Return lost to transaction costs", f"{100 * cost_drag:.2f} pp per year")
    st.caption("Turnover = sum of |target weight - drifted weight| at each rebalancing date, per year. "
               "Cost = transaction cost × turnover, deducted in the rebalancing month.")

# Figure 2: drawdowns
st.subheader("Drawdowns: loss from the previous peak")
dd = (growth.cummax() - growth) / growth.cummax()
fig2 = go.Figure()
fig2.add_trace(go.Scatter(x=dd.index, y=-100 * dd["Strategy"], name="Strategy (net of costs)", fill="tozeroy",
                          line=dict(color=COLORS["Strategy"], width=1)))
fig2.add_trace(go.Scatter(x=dd.index, y=-100 * dd["60/40"], name="60/40 benchmark",
                          line=dict(color=COLORS["60/40"], width=1.5)))
fig2.update_layout(yaxis_title="Drawdown (%)", hovermode="x unified", height=320,
                   margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=1.12))
st.plotly_chart(fig2, width="stretch")

with st.expander("Calculation assumptions (identical to the notebook and prospectus)"):
    st.markdown(
        """
- **Data:** monthly prices from Yahoo Finance (`yfinance`, `auto_adjust=True`: adjusted for splits and dividends);
  risk-free rate = 3-month US Treasury bill (FRED series TB3MS), converted to a monthly decimal (TB3MS / 100 / 12).
- **Returns:** monthly simple returns; the portfolio return is the weighted sum of the ETF returns with the weights
  held at the start of the month (no look-ahead). Weights drift with prices and are reset to target at the end of
  each rebalancing month (Mar/Jun/Sep/Dec for quarterly, Dec for annual, every month for monthly, never for buy-and-hold).
- **Costs:** transaction cost × turnover in each rebalancing month. The 60/40 benchmark is rebalanced monthly with no costs.
- **Measures:** annualized return = 12 × mean monthly return; volatility = √12 × standard deviation;
  Sharpe = 12 × mean(r − rf) / (√12 × std(r − rf)); beta = cov(r − rf, r_B − rf) / var(r_B − rf), not annualized;
  alpha = 12 × [mean(r − rf) − β × mean(r_B − rf)]; information ratio = alpha / (√12 × std of the residuals);
  maximum drawdown = largest fall from a previous peak; CAGR = (final value)^(12/T) − 1.
- **Not modelled:** taxes, custody and advisory fees, currency effects for euro investors.
        """
    )

st.caption("Source: Yahoo Finance, FRED; own calculations. Past performance is not a reliable indicator of future "
           "results. Educational project, not investment advice.")
