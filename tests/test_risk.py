from datetime import datetime, timezone

from src.config import load_config
from src.risk import RiskManager, TradeIntent


def test_risk_percent_lot_sizing():
    config = load_config()
    manager = RiskManager(config)

    lots = manager.calculate_lot_size(
        equity=10_000,
        stop_loss_pips=20,
        pip_value_per_lot=10,
        min_lot=0.01,
        max_lot=10,
        lot_step=0.01,
    )

    assert lots == 0.25


def test_daily_drawdown_halts_trade():
    config = load_config()
    manager = RiskManager(config)
    intent = TradeIntent("EURUSD", 20, 1.0, 10)

    decision = manager.approve_trade(
        intent,
        equity=9_700,
        open_positions=0,
        daily_pnl=-300,
        starting_day_equity=10_000,
        now_utc=datetime(2025, 1, 1, 8, 0, tzinfo=timezone.utc),
    )

    assert not decision.approved
    assert "daily_drawdown_limit" in decision.reasons


def test_spread_above_limit_is_rejected():
    config = load_config()
    manager = RiskManager(config)
    intent = TradeIntent("EURUSD", 20, config.max_spread_pips + 0.1, 10)

    decision = manager.approve_trade(
        intent,
        equity=10_000,
        open_positions=0,
        daily_pnl=0,
        starting_day_equity=10_000,
        now_utc=datetime(2025, 1, 1, 8, 0, tzinfo=timezone.utc),
    )

    assert not decision.approved
    assert "spread_above_limit" in decision.reasons


def test_session_filter_accepts_and_rejects_utc_windows():
    config = load_config()
    manager = RiskManager(config)

    assert manager.is_trading_session(datetime(2025, 1, 1, 8, 30, tzinfo=timezone.utc))
    assert not manager.is_trading_session(datetime(2025, 1, 1, 18, 0, tzinfo=timezone.utc))


def test_concurrent_position_limit():
    config = load_config()
    manager = RiskManager(config)
    intent = TradeIntent("EURUSD", 20, 1.0, 10)

    decision = manager.approve_trade(
        intent,
        equity=10_000,
        open_positions=config.max_concurrent_trades,
        daily_pnl=0,
        starting_day_equity=10_000,
        now_utc=datetime(2025, 1, 1, 8, 0, tzinfo=timezone.utc),
    )

    assert not decision.approved
    assert "max_concurrent_trades" in decision.reasons
