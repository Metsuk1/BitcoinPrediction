import math

import numpy as np


class VolatilityError(RuntimeError):
    """Raised when volatility cannot be estimated."""


def estimate_next_volatility(close_prices: np.ndarray) -> tuple[float, str]:
    returns = compute_log_returns(close_prices)
    if len(returns) < 2:
        raise VolatilityError("At least two log returns are required")

    try:
        sigma = _garch_student_t_sigma(returns)
        if not math.isfinite(sigma) or sigma < 0:
            raise ValueError(f"Invalid GARCH sigma: {sigma}")
        return sigma, "garch_t"
    except Exception:
        sigma = rolling_std_fallback(returns)
        if not math.isfinite(sigma) or sigma < 0:
            raise VolatilityError("Fallback volatility estimate failed")
        return sigma, "rolling_std"


def compute_log_returns(close_prices: np.ndarray) -> np.ndarray:
    prices = np.asarray(close_prices, dtype=float)
    prices = prices[np.isfinite(prices)]
    prices = prices[prices > 0]
    if len(prices) < 2:
        return np.asarray([], dtype=float)
    return np.diff(np.log(prices))


def rolling_std_fallback(returns: np.ndarray, window: int = 30) -> float:
    recent_returns = returns[-window:]
    if len(recent_returns) < 2:
        return 0.0
    return float(np.std(recent_returns, ddof=1))


def _garch_student_t_sigma(returns: np.ndarray) -> float:
    from arch import arch_model

    scaled_returns = returns * 100.0
    model = arch_model(
        scaled_returns,
        vol="Garch",
        p=1,
        q=1,
        dist="t",
        rescale=False,
    )
    result = model.fit(disp="off")
    forecast = result.forecast(horizon=1)
    variance = float(forecast.variance.iloc[-1, 0])
    return math.sqrt(variance) / 100.0
