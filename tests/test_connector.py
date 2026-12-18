from types import ModuleType, SimpleNamespace

from adapters.base import SymbolInfo, Tick
from adapters.mock import MockMT5Adapter
from src.connector import MT5Adapter
from adapters.base import Side
import os


def make_symbol_info(name: str = "EURUSD") -> SymbolInfo:
    return SymbolInfo(name, 5, 0.00001, 100_000, 1.0, 0.00001, 0.01, 100.0, 0.01, 10.0)


def test_mock_adapter_offline_bars_ticks_and_positions():
    bars = [
        SimpleNamespace(timestamp=None, open=1.0, high=1.1, low=0.9, close=1.05, volume=100),
    ]
    # Convert fixtures to the concrete dataclass via import.
    from adapters.base import Bar
    from datetime import datetime, timezone

    bars = [
        Bar(datetime(2025, 1, 1, tzinfo=timezone.utc), 1.0, 1.1, 0.9, 1.05, 100)
    ]
    tick = Tick(datetime(2025, 1, 1, tzinfo=timezone.utc), 1.049, 1.051, 1.050, 10)
    adapter = MockMT5Adapter(
        bars={"EURUSD": bars},
        ticks={"EURUSD": tick},
        symbol_info={"EURUSD": make_symbol_info()},
    )

    assert adapter.initialize()
    assert adapter.health_check()
    assert adapter.get_bars("EURUSD", "M5", 1)[0].close == 1.05
    assert adapter.get_tick("EURUSD").ask == 1.051
    assert adapter.get_symbol_info("EURUSD").name == "EURUSD"


def test_mt5_adapter_closed_bars_and_symbol_info_with_fake_module():
    mt5 = ModuleType("FakeMetaTrader5")
    mt5.TIMEFRAME_M5 = 5
    mt5.initialized = False

    def initialize(**kwargs):
        mt5.initialized = True
        return True

    def shutdown():
        mt5.initialized = False

    def terminal_info():
        return SimpleNamespace(connected=mt5.initialized)

    def symbol_info(symbol):
        return SimpleNamespace(
            digits=5,
            point=0.00001,
            trade_contract_size=100_000,
            trade_tick_value=1.0,
            trade_tick_size=0.00001,
            volume_min=0.01,
            volume_max=100.0,
            volume_step=0.01,
            spread=10,
        )

    def copy_rates_from_pos(symbol, timeframe, start, count):
        return [
            {"time": 1735689600 + i * 300, "open": 1 + i / 100, "high": 1.01 + i / 100,
             "low": 0.99 + i / 100, "close": 1.005 + i / 100, "tick_volume": 100 + i}
            for i in range(count)
        ]

    mt5.initialize = initialize
    mt5.shutdown = shutdown
    mt5.terminal_info = terminal_info
    mt5.symbol_info = symbol_info
    mt5.copy_rates_from_pos = copy_rates_from_pos

    adapter = MT5Adapter(login=123, password="secret", server="Demo", mt5_module=mt5)
    assert adapter.initialize()
    assert adapter.health_check()
    bars = adapter.get_bars("EURUSD", "M5", 2)
    assert len(bars) == 2
    assert bars[0].close == 1.005
    assert adapter.get_symbol_info("EURUSD").digits == 5


def test_mt5_adapter_reconnects_with_fake_module():
    mt5 = ModuleType("FakeMetaTrader5")
    mt5.initialized = False

    def initialize(**kwargs):
        mt5.initialized = True
        return True

    mt5.initialize = initialize
    mt5.shutdown = lambda: setattr(mt5, "initialized", False)
    mt5.terminal_info = lambda: SimpleNamespace(connected=mt5.initialized)

    adapter = MT5Adapter(mt5_module=mt5, reconnect_attempts=2, reconnect_delay_seconds=0)
    assert adapter.initialize()
    assert adapter.reconnect()
    assert adapter.health_check()


