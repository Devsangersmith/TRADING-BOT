from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Optional, Sequence

from adapters.base import Bar


class SignalSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass(frozen=True)
class Signal:
    side: SignalSide
    entry: Optional[float]
    stop_loss: Optional[float]
    take_profit: Optional[float]
    reason: str


def ema(values: Sequence[float], period: int) -> list[float]:
    if period <= 0:
        raise ValueError("EMA period must be positive")
    if not values:
        return []
    multiplier = 2.0 / (period + 1)
    result: list[float] = [float(values[0])]
    for value in values[1:]:
        result.append((float(value) - result[-1]) * multiplier + result[-1])
    return result


def atr(bars: Sequence[Bar], period: int = 14) -> float:
    if period <= 0:
        raise ValueError("ATR period must be positive")
    if len(bars) < 2:
        return 0.0
    true_ranges: list[float] = []
    for index in range(1, len(bars)):
        previous_close = bars[index - 1].close
        current = bars[index]
        true_ranges.append(max(current.high - current.low, abs(current.high - previous_close), abs(current.low - previous_close)))
    if not true_ranges:
        return 0.0
    window = true_ranges[-period:]
    return sum(window) / len(window)


def generate_signal(
    bars: Iterable[Bar],
    current_spread: float,
    session_active: bool = True,
    *,
    max_spread: float = 2.0,
    fast_period: int = 9,
    slow_period: int = 21,
    atr_period: int = 14,
    atr_stop_multiplier: float = 1.5,
    risk_reward: float = 2.0,
    pip_size: float = 0.0001,
) -> Signal:
    closed_bars = list(bars)
    if current_spread < 0:
        raise ValueError("Spread cannot be negative")
    if not session_active:
        return Signal(SignalSide.HOLD, None, None, None, "outside_trading_session")
    if current_spread > max_spread:
        return Signal(SignalSide.HOLD, None, None, None, "spread_above_limit")
    if len(closed_bars) < max(slow_period + 2, atr_period + 2):
        return Signal(SignalSide.HOLD, None, None, None, "insufficient_closed_bars")

    closes = [bar.close for bar in closed_bars]
    fast = ema(closes, fast_period)
    slow = ema(closes, slow_period)
    fast_now, fast_previous = fast[-1], fast[-2]
    slow_now, slow_previous = slow[-1], slow[-2]
    atr_value = atr(closed_bars, atr_period)
    if atr_value <= pip_size:
        return Signal(SignalSide.HOLD, None, None, None, "atr_below_minimum")

    entry = closed_bars[-1].close
    crossed_up = fast_previous <= slow_previous and fast_now > slow_now
    crossed_down = fast_previous >= slow_previous and fast_now < slow_now
    if crossed_up:
        stop = entry - atr_stop_multiplier * atr_value
        tp = entry + risk_reward * (entry - stop)
        return Signal(SignalSide.BUY, entry, stop, tp, "ema_cross_up_closed_bar")
    if crossed_down:
        stop = entry + atr_stop_multiplier * atr_value
        tp = entry - risk_reward * (stop - entry)
        return Signal(SignalSide.SELL, entry, stop, tp, "ema_cross_down_closed_bar")
    return Signal(SignalSide.HOLD, entry, None, None, "no_closed_bar_ema_cross")

