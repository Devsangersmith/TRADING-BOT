from datetime import datetime, timedelta, timezone

from adapters.base import AccountInfo, Bar, SymbolInfo, Tick
from adapters.mock import MockMT5Adapter
from src.main import BotLoop


def test_bot_loop_writes_startup_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STATE_FILE", str(tmp_path / "logs" / "state.json"))
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    now = datetime.now(timezone.utc)
    fixture = [
        Bar(now - timedelta(minutes=index), 1, 1.01, 0.99, 1.005, 100)
        for index in range(100, 0, -1)
    ]
    info = SymbolInfo("EURUSD", 5, 0.00001, 100000, 1, 0.00001, 0.01, 100, 0.01, 10)
    tick = Tick(now, 1.0049, 1.0051, 1.005, 1)
    adapter = MockMT5Adapter(
        bars={"EURUSD": fixture, "XAUUSD": fixture},
        ticks={"EURUSD": tick, "XAUUSD": tick},
        symbol_info={"EURUSD": info, "XAUUSD": info},
        account=AccountInfo(10000, 10000, "USD"),
    )
    adapter.initialize()
    loop = BotLoop(adapter, dry_run=True)
    assert (tmp_path / "logs" / "state.json").exists()
    state = loop.state_store.load()
    assert "dry_run" in state
    assert "connection" in state
