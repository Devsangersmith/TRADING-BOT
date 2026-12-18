from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _load_dotenv(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class BrokerConfig:
    provider: str = "mock"
    dry_run: bool = True
    allow_live_orders: bool = False


@dataclass(frozen=True)
class RiskConfig:
    risk_per_trade_pct: float = 0.5
    max_daily_drawdown_pct: float = 3.0
    max_concurrent_trades: int = 2
    min_lot: float = 0.01
    max_lot: float = 0.50


@dataclass(frozen=True)
class TradingSession:
    start: str
    end: str


@dataclass(frozen=True)
class TradingConfig:
    session_utc: TradingSession
    max_spread_points: int = 25
    max_slippage_points: int = 15
    idempotency_window_sec: int = 120


@dataclass(frozen=True)
class UIConfig:
    host: str = "127.0.0.1"
    port: int = 8001
    control_token: str = ""
    require_auth_for_controls: bool = True
    require_confirmation_for_live_toggle: bool = True


@dataclass(frozen=True)
class AppConfig:
    broker: BrokerConfig
    risk: RiskConfig
    trading: TradingConfig
    ui: UIConfig
    symbols: list[str]
    timeframe: str
    state_path: Path
    log_dir: Path
    log_level: str = "INFO"

    @property
    def risk_percent_per_trade(self) -> float:
        return self.risk.risk_per_trade_pct

    @property
    def max_daily_drawdown_pct(self) -> float:
        return self.risk.max_daily_drawdown_pct

    @property
    def max_concurrent_trades(self) -> int:
        return self.risk.max_concurrent_trades

    @property
    def max_spread_pips(self) -> float:
        return float(self.trading.max_spread_points) / 10.0

    @property
    def slippage_pips(self) -> float:
        return float(self.trading.max_slippage_points) / 10.0

    @property
    def trading_sessions(self) -> list[TradingSession]:
        return [self.trading.session_utc]

    @property
    def lot_sizing_mode(self) -> str:
        return "risk_percent"

    @property
    def fixed_lots(self) -> float:
        return self.risk.min_lot


def load_config(
    config_path: str | Path = "config.yaml",
    dotenv_path: str | Path = ".env",
) -> AppConfig:
    _load_dotenv(Path(dotenv_path))
    cfg_file = Path(config_path)
    raw: dict[str, Any] = {}
    if cfg_file.exists():
        raw = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {}

    broker_raw = raw.get("broker", {})
    risk_raw = raw.get("risk", {})
    trading_raw = raw.get("trading", {})
    logging_raw = raw.get("state_and_logging", {})
    ui_raw = raw.get("ui", {})

    configured_provider = broker_raw.get("provider", "mock")
    default_provider = "mock" if os.name != "nt" else "mt5"
    provider = os.getenv("BROKER_PROVIDER", configured_provider or default_provider).strip().lower()
    if provider not in {"mock", "mt5"}:
        raise ValueError(f"Unsupported BROKER_PROVIDER: {provider}")

    requested_dry_run = _parse_bool(os.getenv("DRY_RUN", broker_raw.get("dry_run", True)), True)
    allow_live_orders = _parse_bool(
        os.getenv("ALLOW_LIVE_ORDERS", broker_raw.get("allow_live_orders", False)), False
    )
    effective_dry_run = True if not allow_live_orders else requested_dry_run

    broker_cfg = BrokerConfig(provider, effective_dry_run, allow_live_orders)
    risk_cfg = RiskConfig(
        float(risk_raw.get("risk_per_trade_pct", 0.5)),
        float(risk_raw.get("max_daily_drawdown_pct", 3.0)),
        int(risk_raw.get("max_concurrent_trades", 2)),
        float(risk_raw.get("min_lot", 0.01)),
        float(risk_raw.get("max_lot", 0.50)),
    )
    session_raw = trading_raw.get("session_utc", {})
    trading_cfg = TradingConfig(
        TradingSession(str(session_raw.get("start", "07:00")), str(session_raw.get("end", "16:00"))),
        int(trading_raw.get("max_spread_points", 25)),
        int(trading_raw.get("max_slippage_points", 15)),
        int(trading_raw.get("idempotency_window_sec", 120)),
    )
    ui_cfg = UIConfig(
        os.getenv("UI_HOST", ui_raw.get("host", "127.0.0.1")),
        int(os.getenv("UI_PORT", ui_raw.get("port", 8001))),
        os.getenv("UI_CONTROL_TOKEN", "").strip(),
        _parse_bool(ui_raw.get("require_auth_for_controls", True), True),
        _parse_bool(ui_raw.get("require_confirmation_for_live_toggle", True), True),
    )
    return AppConfig(
        broker=broker_cfg,
        risk=risk_cfg,
        trading=trading_cfg,
        ui=ui_cfg,
        symbols=list(trading_raw.get("symbols", ["EURUSD", "XAUUSD"])),
        timeframe=str(trading_raw.get("timeframe", "M1")),
        state_path=Path(os.getenv("STATE_FILE", logging_raw.get("state_path", "logs/state.json"))),
        log_dir=Path(os.getenv("LOG_DIR", logging_raw.get("log_dir", "logs"))),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
