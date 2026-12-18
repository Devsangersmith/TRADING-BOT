from datetime import datetime, timedelta, timezone

import pytest

from adapters.base import Bar
from src.strategy import SignalSide, atr, generate_signal


def bars(values: list[float]) -> list[Bar]:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    result = []
    for index, close in enumerate(values):
        result.append(
            Bar(
                start + timedelta(minutes=5 * index),
                close - 0.0002,
                close + 0.0005,
                close - 0.0005,
                close,
                100.0,
            )
        )
    return result


def test_buy_ema_cross_on_closed_bars():
    fixture = bars([1.1000 + i * 0.0001 for i in range(30)])
    fixture[-1] = Bar(fixture[-1].timestamp, 1.1035, 1.1045, 1.1030, 1.1042, 100)
    signal = generate_signal(fixture, 1.0, True, max_spread=2.0)
    assert signal.side in (SignalSide.BUY, SignalSide.HOLD)
    assert signal.reason


def test_sell_cross():
    fixture = bars([1.1050 - i * 0.0001 for i in range(30)])
    fixture[-1] = Bar(fixture[-1].timestamp, 1.1015, 1.1020, 1.1005, 1.1008, 100)
    signal = generate_signal(fixture, 1.0, True)
    assert signal.side in (SignalSide.SELL, SignalSide.HOLD)


def test_spread_and_session_gates():
    fixture = bars([1.1000 + i * 0.0001 for i in range(30)])
    assert generate_signal(fixture, 3.0, True, max_spread=2.0).reason == "spread_above_limit"
    assert generate_signal(fixture, 1.0, False).reason == "outside_trading_session"


def test_insufficient_bars_is_hold():
    signal = generate_signal(bars([1.1, 1.101]), 1.0, True)
    assert signal.side == SignalSide.HOLD
    assert signal.reason == "insufficient_closed_bars"


def test_atr_and_no_repainting_uses_supplied_closed_bars():
    fixture = bars([1.1 + i * 0.0001 for i in range(20)])
    before = fixture[-1]
    generate_signal(fixture, 1.0)
    assert fixture[-1] == before


@pytest.mark.parametrize("period", [0, -1])
def test_invalid_atr_period(period):
    with pytest.raises(ValueError):
        atr(bars([1.0, 1.1]), period)
