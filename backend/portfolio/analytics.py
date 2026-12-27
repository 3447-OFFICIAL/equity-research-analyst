import numpy as np


def calculate_sharpe_ratio(returns: list[float], risk_free_rate: float = 0.04) -> float:
    """Calculate the annualized Sharpe Ratio given daily returns."""
    if not returns:
        return 0.0

    returns_array = np.array(returns, dtype=float)
    mean_return = np.mean(returns_array)
    std_dev = np.std(returns_array)

    if std_dev == 0:
        return 0.0

    annualized_return = mean_return * 252
    annualized_volatility = std_dev * np.sqrt(252)
    return float((annualized_return - risk_free_rate) / annualized_volatility)


def calculate_correlation_matrix(price_histories: dict[str, list[float]]) -> dict:
    """Calculate a Pearson correlation matrix for one or more assets."""
    tickers = list(price_histories.keys())
    if not tickers:
        return {}
    if len(tickers) == 1:
        ticker = tickers[0]
        return {ticker: {ticker: 1.0}}

    data_matrix = np.array([price_histories[t] for t in tickers], dtype=float)
    corr_matrix = np.atleast_2d(np.corrcoef(data_matrix))

    result: dict[str, dict[str, float]] = {}
    for i, t1 in enumerate(tickers):
        result[t1] = {}
        for j, t2 in enumerate(tickers):
            result[t1][t2] = float(corr_matrix[i, j])
    return result
