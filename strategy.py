"""
strategy.py - calculation engine of the Diversified Balanced Portfolio app.

2270 Financial Modelling (Nova SBE) - Group CP.

The five functions below (get_prices, get_rf, backtest, cumulative, perf_stats)
are copied WITHOUT CHANGES from the notebook CP_FM_backtest.ipynb
(Sections 2.1, 4 and 5.1), so the app and the notebook give identical numbers.
If a function changes in the notebook, paste the new version here.
"""

import numpy as np  # numerical tools
import pandas as pd  # monthly time series and tables
import yfinance as yf  # Yahoo Finance API

# ---------------------------------------------------------------------------
# Settings: identical to Section 1 of the notebook (team plan, Section 3.1)
# ---------------------------------------------------------------------------
START = "2005-01-01"  # first price month (returns start Feb 2005)
END = "2026-11-01"  # exclusive end date -> last price month = Oct 2026
TICKERS = ["SPY", "EFA", "AGG", "GLD"]  # the four portfolio ETFs
TARGET_W = {"SPY": 0.40, "EFA": 0.20, "AGG": 0.30, "GLD": 0.10}  # strategy target weights
BENCH_W = {"SPY": 0.60, "AGG": 0.40}  # 60/40 benchmark, monthly rebalanced, no costs
REBALANCE = "Q"  # quarterly rebalancing (M, Q, A or N)
TC = 0.001  # 10 bps per unit of one-way turnover
RF_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=TB3MS"  # FRED 3-month T-bill


# ---------------------------------------------------------------------------
# Data functions (notebook Section 2.1)
# ---------------------------------------------------------------------------
def get_prices(tickers, start, end):  # monthly adjusted closing prices from Yahoo Finance
    data = yf.download(tickers, start=start, end=end, interval="1mo",
                       auto_adjust=True, progress=False)  # download monthly bars; auto_adjust = split- and dividend-adjusted
    prices = data["Close"][tickers].copy()  # keep the adjusted close, columns in the order of TICKERS
    if prices.index.tz is not None:  # Yahoo sometimes returns time-zone-aware dates
        prices.index = prices.index.tz_localize(None)  # remove the time zone so dates match the FRED dates
    prices.index.name = "Date"  # clean index name for tables
    if prices.empty or prices.isna().all().any():  # a ticker came back empty (e.g. a Yahoo rate-limit error)
        raise RuntimeError("Yahoo Finance download incomplete: restart the session and run all again.")  # stop with a clear message
    return prices  # DataFrame: dates x tickers


def get_rf(index):  # monthly risk-free rate (decimal) on the dates of `index`
    fred = pd.read_csv(RF_URL, index_col=0, parse_dates=True)  # FRED CSV: first column = dates, second = TB3MS in annual %
    tb3ms = pd.to_numeric(fred.iloc[:, 0], errors="coerce")  # numbers only (FRED writes missing values as ".")
    rf_monthly = tb3ms / 100 / 12  # annual percent -> monthly decimal
    rf_monthly = rf_monthly.reindex(rf_monthly.index.union(index)).ffill(limit=1)  # if the last month is not yet published, carry the previous month forward (at most one month)
    rf_aligned = rf_monthly.reindex(index)  # keep exactly the return dates
    rf_aligned.name = "rf"  # series name
    if rf_aligned.isna().any():  # any month still missing?
        raise RuntimeError("Risk-free rate missing for some return months.")  # stop with a clear message
    return rf_aligned  # Series: monthly risk-free rate on the return dates

# ---------------------------------------------------------------------------
# Backtest engine (notebook Section 4)
# ---------------------------------------------------------------------------
def backtest(returns, target_w, rebalance="Q", tc=0.001):

    # Check the inputs
    valid_frequencies = {"M", "Q", "A", "N"}

    if rebalance not in valid_frequencies:
        raise ValueError("rebalance must be 'M', 'Q', 'A' or 'N'")

    if len(target_w) == 0:
        raise ValueError("target_w cannot be empty")

    if not set(target_w).issubset(returns.columns):
        raise ValueError("Every target asset must be a returns column")

    if not np.isclose(sum(target_w.values()), 1.0):
        raise ValueError("Target weights must sum to 1")

    if tc < 0:
        raise ValueError("tc must be non-negative")

    if not isinstance(returns.index, pd.DatetimeIndex):
        raise ValueError("Returns must have a DatetimeIndex")

    # Select assets and initialise portfolio weights
    asset_names = list(target_w.keys())
    asset_returns = returns[asset_names].copy()

    if asset_returns.empty or asset_returns.isna().any().any():
        raise ValueError("Returns contain missing values or are empty")

    if not np.isfinite(asset_returns.values).all():
        raise ValueError("Returns contain non-finite values")

    weights_target = np.array(list(target_w.values()))
    weights = weights_target.copy()

    # Create lists to store the monthly results
    gross_values = []
    net_values = []
    turnover_values = []

    # Run the monthly backtest
    for date, monthly_returns in asset_returns.iterrows():

        assert np.isclose(weights.sum(), 1.0)

        # Calculate the portfolio's gross return
        monthly_returns = monthly_returns.values
        gross_return = np.dot(weights, monthly_returns)

        # Calculate portfolio weights after market movements
        drifted_weights = (
            weights * (1.0 + monthly_returns) / (1.0 + gross_return)
        )

        # Determine whether the portfolio is rebalanced
        if rebalance == "M":
            is_rebalance_month = True

        elif rebalance == "Q":
            is_rebalance_month = date.month in [3, 6, 9, 12]

        elif rebalance == "A":
            is_rebalance_month = date.month == 12

        else:
            is_rebalance_month = False

        # Calculate turnover and update portfolio weights
        if is_rebalance_month:

            turnover = np.abs(weights_target - drifted_weights).sum()
            weights = weights_target.copy()

        else:

            turnover = 0.0
            weights = drifted_weights.copy()

        # Deduct transaction costs
        net_return = gross_return - tc * turnover

        # Store results
        gross_values.append(gross_return)
        net_values.append(net_return)
        turnover_values.append(turnover)

    # Create the results DataFrame
    results = pd.DataFrame(index=asset_returns.index)

    results["gross"] = gross_values
    results["net"] = net_values
    results["turnover"] = turnover_values

    return results


def cumulative(r):

    # Calculate cumulative growth of one
    growth = (1.0 + r).cumprod()

    # Add the initial investment value
    starting_date = r.index[0] - pd.offsets.MonthBegin(1)

    starting_value = pd.Series(
        [1.0],
        index=[starting_date],
        name=r.name
    )

    return pd.concat([starting_value, growth])

# ---------------------------------------------------------------------------
# Performance measures (notebook Section 5.1)
# ---------------------------------------------------------------------------
def perf_stats(port, bench, rf):  # performance measures for one monthly return series
    assert port.index.equals(bench.index), "port and bench must share the same dates"  # same dates as the benchmark
    assert port.index.equals(rf.index), "port and rf must share the same dates"  # same dates as the risk-free rate
    ex_p = port - rf  # monthly excess return of the portfolio
    ex_b = bench - rf  # monthly excess return of the benchmark
    ann_ret = 12 * port.mean()  # annualized return: 12 x mean monthly net return
    ann_vol = np.sqrt(12) * port.std()  # annualized volatility: sqrt(12) x monthly std
    sharpe = (12 * ex_p.mean()) / (np.sqrt(12) * ex_p.std())  # Sharpe ratio on excess returns
    beta = ex_p.cov(ex_b) / ex_b.var()  # beta = cov / var of excess returns (not annualized)
    alpha_m = ex_p.mean() - beta * ex_b.mean()  # monthly alpha
    alpha_ann = 12 * alpha_m  # annualized alpha
    eps = ex_p - alpha_m - beta * ex_b  # regression residuals
    te = np.sqrt(12) * eps.std()  # annualized volatility of the residuals
    ir = alpha_ann / te if te > 1e-12 else np.nan  # information ratio (n/a when residuals are zero, e.g. 60/40 vs itself)
    values = np.concatenate([[1.0], (1 + port.values).cumprod()])  # growth of 1, including the starting 1
    hwm = np.maximum.accumulate(values)  # high-water mark: highest value so far
    max_dd = ((hwm - values) / hwm).max()  # maximum drawdown (positive number = loss from peak)
    cagr = values[-1] ** (12 / len(port)) - 1  # compound annual growth rate
    return pd.Series({"Ann. return": ann_ret, "Ann. volatility": ann_vol, "Sharpe": sharpe,
                      "Beta": beta, "Alpha (ann.)": alpha_ann, "Information ratio": ir,
                      "Max drawdown": max_dd, "CAGR": cagr})  # one labelled Series, as in the spec

# ---------------------------------------------------------------------------
# Helpers used only by the app (they only call the functions above)
# ---------------------------------------------------------------------------
def run_all(prices, rf_full, target_w, rebalance, tc):
    """Strategy, 60/40 and SPY on one price table, exactly as in notebook Sections 2.3, 4.2 and 5.2.

    rf_full = get_rf(...) on the full-sample return dates; it is downloaded once and
    cut to the selected period here, which gives the same values as calling get_rf again.
    """
    returns = prices.pct_change().dropna()  # monthly simple returns (notebook Section 2.3)
    rf = rf_full.reindex(returns.index)  # monthly risk-free rate on the same dates
    assert returns.index.equals(rf.index)  # aligned month by month
    strategy_bt = backtest(returns, target_w, rebalance=rebalance, tc=tc)  # user's strategy
    benchmark_bt = backtest(returns[["SPY", "AGG"]], BENCH_W, rebalance="M", tc=0.0)  # 60/40, monthly, no costs
    spy_bt = backtest(returns[["SPY"]], {"SPY": 1.0}, rebalance="N", tc=0.0)  # 100% SPY
    bench = benchmark_bt["net"]  # benchmark for beta, alpha and IR
    series = {"Strategy": strategy_bt["net"], "60/40": benchmark_bt["net"], "SPY": spy_bt["net"]}
    table = pd.DataFrame({name: perf_stats(r, bench, rf) for name, r in series.items()})  # Table 1 layout
    growth = pd.concat([cumulative(r) for r in series.values()], axis=1, keys=list(series.keys()))  # growth of 1
    return {"returns": returns, "rf": rf, "strategy_bt": strategy_bt, "table": table, "growth": growth}


def format_table(table):
    """Text version of the performance table, same formats as Table 1 of the prospectus."""
    pct_rows = ["Ann. return", "Ann. volatility", "Alpha (ann.)", "Max drawdown", "CAGR"]  # shown in %
    out = table.astype(object).copy()
    for row in table.index:
        for col in table.columns:
            v = table.loc[row, col]
            if pd.isna(v):
                out.loc[row, col] = "n/a"  # IR of the 60/40 against itself
            elif row in pct_rows:
                out.loc[row, col] = f"{round(100 * v, 2) + 0.0:.2f}%"
            else:
                out.loc[row, col] = f"{v:.2f}"
    return out
