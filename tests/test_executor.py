from datetime import datetime, timezone

from adapters.base import AccountInfo, SymbolInfo, Tick
from adapters.mock import MockMT5Adapter
from src.config import load_config
from src.executor import Executor
from src.risk import RiskManager
from src.state import StateStore
from src.strategy import Signal, SignalSide


def fixture_adapter():
    info = SymbolInfo("EURUSD", 5, 0.00001, 100000, 1.0, 0.00001, 0.01, 100, 0.01, 10)
    tick = Tick(datetime(2025, 1, 1, 8, tzinfo=timezone.utc), 1.09996, 1.10004, 1.1000, 10)
    return MockMT5Adapter(
        ticks={"EURUSD": tick},
        symbol_info={"EURUSD": info},
        account=AccountInfo(10000, 10000, "USD"),
    )


def buy_signal() -> Signal:
    return Signal(SignalSide.BUY, 1.1000, 1.0990, 1.1020, "test")


def test_dry_run_skips_broker_and_updates_state(tmp_path):
    adapter = fixture_adapter()
    adapter.initialize()
    executor = Executor(
        adapter,
        RiskManager(load_config()),
        dry_run=True,
        state_store=StateStore(tmp_path / "state.json"),
    )
    result = executor.execute(
        buy_signal(),
        symbol="EURUSD",
        timeframe="M5",
        bar_time="2025-01-01T08:00:00Z",
        equity=10000,
        starting_day_equity=10000,
        now_utc=datetime(2025, 1, 1, 8, tzinfo=timezone.utc),
    )
    assert result["reason"] == "dry_run_order_skipped"
    assert adapter.get_positions() == []
    assert (tmp_path / "state.json").exists()


def test_idempotency_deduplicates_same_bar(tmp_path):
    adapter = fixture_adapter()
    executor = Executor(
        adapter,
        RiskManager(load_config()),
        dry_run=True,
        state_store=StateStore(tmp_path / "state.json"),
    )
    kwargs = dict(
        symbol="EURUSD",
        timeframe="M5",
        bar_time="2025-01-01T08:00:00Z",
        equity=10000,
        starting_day_equity=10000,
        now_utc=datetime(2025, 1, 1, 8, tzinfo=timezone.utc),
    )
    executor.execute(buy_signal(), **kwargs)
    result = executor.execute(buy_signal(), **kwargs)
    assert result["reason"] == "duplicate_bar_order"


def test_risk_rejection_is_recorded(tmp_path):
    adapter = fixture_adapter()
    executor = Executor(
        adapter,
        RiskManager(load_config()),
        dry_run=True,
        state_store=StateStore(tmp_path / "state.json"),
    )
    result = executor.execute(
        buy_signal(),
        symbol="EURUSD",
        timeframe="M5",
        bar_time="2025-01-01T18:00:00Z",
        equity=10000,
        starting_day_equity=10000,
        now_utc=datetime(2025, 1, 1, 18, tzinfo=timezone.utc),
    )
    assert "outside_trading_session" in result["reason"]


def test_live_mock_order_is_placed_when_not_dry(tmp_path):
    adapter = fixture_adapter()
    executor = Executor(
        adapter,
        RiskManager(load_config()),
        dry_run=False,
        state_store=StateStore(tmp_path / "state.json"),
    )
    result = executor.execute(
        buy_signal(),
        symbol="EURUSD",
        timeframe="M5",
        bar_time="2025-01-01T08:05:00Z",
        equity=10000,
        starting_day_equity=10000,
        now_utc=datetime(2025, 1, 1, 8, 5, tzinfo=timezone.utc),
    )
    assert result["success"]
    assert len(adapter.get_positions()) == 1
