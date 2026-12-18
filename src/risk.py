import math
from dataclasses import dataclass
from datetime import datetime, time

from .config import AppConfig


@dataclass(frozen=True)
class TradeIntent:
    symbol: str
    stop_loss_pips: float
    spread_pips: float
    pip_value_per_lot: float


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    lot_size: float
    reasons: tuple[str, ...]


def round_lot_size(
    lots: float,
    min_lot: float,
    max_lot: float,
    lot_step: float,
) -> float:
    if lots <= 0 or min_lot <= 0 or max_lot <= 0 or lot_step <= 0:
        raise ValueError("Lot constraints must be positive")
    lots = min(max(lots, min_lot), max_lot)
    steps = math.floor((lots - min_lot + 1e-9) / lot_step)
    return round(min_lot + steps * lot_step, 10)


def calculate_lot_size(
    equity: float,
    stop_loss_pips: float,
    pip_value_per_lot: float,
    risk_percent: float,
    min_lot: float = 0.01,
    max_lot: float = 100.0,
    lot_step: float = 0.01,
    mode: str = "risk_percent",
    fixed_lots: float = 0.01,
) -> float:
    if equity <= 0:
        raise ValueError("Equity must be positive")
    if mode == "fixed":
        raw_lots = fixed_lots
    else:
        if stop_loss_pips <= 0 or pip_value_per_lot <= 0:
            raise ValueError("Stop loss and pip value must be positive")
        if risk_percent <= 0:
            raise ValueError("Risk percent must be positive")
        risk_cash = equity * risk_percent / 100.0
        raw_lots = risk_cash / (stop_loss_pips * pip_value_per_lot)
    return round_lot_size(raw_lots, min_lot, max_lot, lot_step)


class RiskManager:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def calculate_lot_size(
        self,
        equity: float,
        stop_loss_pips: float,
        pip_value_per_lot: float,
        min_lot: float = 0.01,
        max_lot: float = 100.0,
        lot_step: float = 0.01,
    ) -> float:
        return calculate_lot_size(
            equity=equity,
            stop_loss_pips=stop_loss_pips,
            pip_value_per_lot=pip_value_per_lot,
            risk_percent=self.config.risk_percent_per_trade,
            min_lot=min_lot,
            max_lot=max_lot,
            lot_step=lot_step,
            mode=self.config.lot_sizing_mode,
            fixed_lots=self.config.fixed_lots,
        )

    def approve_trade(
        self,
        intent: TradeIntent,
        *,
        equity: float,
        open_positions: int,
        daily_pnl: float,
        starting_day_equity: float,
        now_utc: datetime,
        min_lot: float = 0.01,
        max_lot: float = 100.0,
        lot_step: float = 0.01,
    ) -> RiskDecision:
        reasons: list[str] = []
        if open_positions >= self.config.max_concurrent_trades:
            reasons.append("max_concurrent_trades")
        if intent.spread_pips > self.config.max_spread_pips:
            reasons.append("spread_above_limit")
        if starting_day_equity <= 0:
            reasons.append("invalid_starting_day_equity")
        elif (daily_pnl / starting_day_equity) * 100 <= -self.config.max_daily_drawdown_pct:
            reasons.append("daily_drawdown_limit")
        if not self.is_trading_session(now_utc):
            reasons.append("outside_trading_session")

        lot_size = self.calculate_lot_size(
            equity,
            intent.stop_loss_pips,
            intent.pip_value_per_lot,
            min_lot,
            max_lot,
            lot_step,
        )
        return RiskDecision(not reasons, lot_size, tuple(reasons))

    def is_trading_session(self, now_utc: datetime) -> bool:
        current = now_utc.time().replace(second=0, microsecond=0)
        for session in self.config.trading_sessions:
            start = _parse_time(session.start)
            end = _parse_time(session.end)
            if start <= end:
                if start <= current <= end:
                    return True
            elif current >= start or current <= end:
                return True
        return False


RiskGatekeeper = RiskManager


def _parse_time(value: str) -> time:
    hour, minute = (int(part) for part in value.split(":"))
    return time(hour=hour, minute=minute)
