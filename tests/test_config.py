from pathlib import Path

import pytest

from src.config import load_config


def write_config(path: Path, provider: str = "mock", dry_run: bool = True) -> Path:
    path.write_text(
        f"""
broker:
  provider: {provider}
  dry_run: {str(dry_run).lower()}
  allow_live_orders: false
trading:
  symbols: [EURUSD]
  timeframe: M1
  session_utc:
    start: "07:00"
    end: "16:00"
risk:
  risk_per_trade_pct: 0.5
  max_daily_drawdown_pct: 3.0
  max_concurrent_trades: 2
state_and_logging:
  state_path: logs/state.json
  log_dir: logs
ui:
  host: 127.0.0.1
  port: 8001
""",
        encoding="utf-8",
    )
    return path


def clear(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "BROKER_PROVIDER", "DRY_RUN", "ALLOW_LIVE_ORDERS",
        "MT5_LOGIN", "MT5_PASSWORD", "MT5_SERVER", "UI_HOST",
        "UI_PORT", "UI_CONTROL_TOKEN", "STATE_FILE", "LOG_DIR", "LOG_LEVEL",
    ):
        monkeypatch.delenv(key, raising=False)


def test_dotenv_and_process_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clear(monkeypatch)
    cfg = write_config(tmp_path / "config.yaml", provider="mock")
    dotenv = tmp_path / ".env"
    dotenv.write_text("BROKER_PROVIDER=mt5\nUI_PORT=8099\n", encoding="utf-8")
    monkeypatch.setenv("BROKER_PROVIDER", "mock")

    loaded = load_config(cfg, dotenv)

    assert loaded.broker.provider == "mock"
    assert loaded.ui.port == 8099


@pytest.mark.parametrize("provider", ["binance", "", "MT5_CLOUD"])
def test_invalid_or_removed_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    clear(monkeypatch)
    cfg = write_config(tmp_path / "config.yaml")
    monkeypatch.setenv("BROKER_PROVIDER", provider)
    with pytest.raises(ValueError, match="Unsupported BROKER_PROVIDER"):
        load_config(cfg, tmp_path / ".env")


def test_dry_run_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clear(monkeypatch)
    cfg = write_config(tmp_path / "config.yaml", dry_run=False)
    monkeypatch.setenv("DRY_RUN", "false")
    monkeypatch.setenv("ALLOW_LIVE_ORDERS", "false")
    loaded = load_config(cfg, tmp_path / ".env")
    assert loaded.broker.allow_live_orders is False
    assert loaded.broker.dry_run is True


def test_both_flags_unlock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clear(monkeypatch)
    cfg = write_config(tmp_path / "config.yaml")
    monkeypatch.setenv("DRY_RUN", "false")
    monkeypatch.setenv("ALLOW_LIVE_ORDERS", "true")
    loaded = load_config(cfg, tmp_path / ".env")
    assert loaded.broker.allow_live_orders is True
    assert loaded.broker.dry_run is False
