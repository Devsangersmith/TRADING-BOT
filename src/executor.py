import os
import time
import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

from adapters.base import BrokerAdapter, Side
from .risk import RiskManager, TradeIntent
from .state import StateStore
from .strategy import Signal, SignalSide


TRANSIENT_RESULT_MARKERS = ("timeout", "transient", "requote", "busy", "rate")


class Executor:
    def __init__(
        self,
        adapter: BrokerAdapter,
        risk_manager: RiskManager,
        *,
        dry_run: Optional[bool] = None,
        state_store: Optional[StateStore] = None,
        retries: int = 3,
        backoff_seconds: float = 0.25,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.adapter = adapter
        self.risk_manager = risk_manager
        if dry_run is None:
            dry_run = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes")
        self.dry_run = dry_run
        self.state_store = state_store or StateStore()
        self.retries = retries
        self.backoff_seconds = backoff_seconds
        self.sleep = sleep
        self._seen_keys: set[str] = set()

    def idempotency_key(
        self, symbol: str, timeframe: str, bar_time: datetime | str, side: SignalSide | str
    ) -> str:
        return f"{symbol}:{timeframe}:{bar_time}:{str(side)}"

    def execute(
        self,
        signal: Signal,
        *,
        symbol: str,
        timeframe: str,
        bar_time: datetime | str,
        equity: float,
        starting_day_equity: float,
        daily_pnl: float = 0.0,
        spread_pips: Optional[float] = None,
        now_utc: Optional[datetime] = None,
    ) -> dict[str, object]:
        now_utc = now_utc or datetime.now(timezone.utc)
        correlation_id = uuid.uuid4().hex
        if signal.side == SignalSide.HOLD or signal.entry is None or signal.stop_loss is None:
            return self._record(correlation_id, False, "hold_or_incomplete_signal", symbol)

        key = self.idempotency_key(symbol, timeframe, bar_time, signal.side)
        if key in self._seen_keys:
            return self._record(correlation_id, False, "duplicate_bar_order", symbol)

        symbol_info = self.adapter.get_symbol_info(symbol)
        tick = self.adapter.get_tick(symbol)
        actual_spread = spread_pips
        if actual_spread is None:
            pip = 10 * symbol_info.point if symbol_info.digits in (3, 5) else symbol_info.point
            actual_spread = (tick.ask - tick.bid) / pip

        pip = 10 * symbol_info.point if symbol_info.digits in (3, 5) else symbol_info.point
        stop_pips = abs(signal.entry - signal.stop_loss) / pip
        pip_value = symbol_info.tick_value * (pip / symbol_info.tick_size)
        intent = TradeIntent(symbol, stop_pips, actual_spread, pip_value)
        decision = self.risk_manager.approve_trade(
            intent,
            equity=equity,
            open_positions=len(self.adapter.get_positions(symbol)),
            daily_pnl=daily_pnl,
            starting_day_equity=starting_day_equity,
            now_utc=now_utc,
            min_lot=symbol_info.min_lot,
            max_lot=symbol_info.max_lot,
            lot_step=symbol_info.lot_step,
        )
        if not decision.approved:
            return self._record(correlation_id, False, "|".join(decision.reasons), symbol)

        distance = tick.ask - signal.entry if signal.side == SignalSide.BUY else signal.entry - tick.bid
        slippage_pips = abs(distance) / pip
        if slippage_pips > self.risk_manager.config.slippage_pips:
            return self._record(correlation_id, False, "slippage_above_limit", symbol)

        self._seen_keys.add(key)
        if self.dry_run:
            return self._record(
                correlation_id, True, "dry_run_order_skipped", symbol, lot_size=decision.lot_size
            )

        side = Side.BUY if signal.side == SignalSide.BUY else Side.SELL
        result = self._place_with_retry(symbol, side, decision.lot_size, signal.stop_loss, signal.take_profit or 0.0)
        if not result.accepted:
            return self._record(correlation_id, False, result.reason or "broker_rejected", symbol)
        return self._record(correlation_id, True, "order_accepted", symbol, ticket=result.ticket)

    def _place_with_retry(self, symbol: str, side: Side, volume: float, sl: float, tp: float):
        last_result = None
        for attempt in range(self.retries):
            last_result = self.adapter.place_market_order(symbol, side, volume, sl, tp)
            if last_result.accepted:
                return last_result
            reason = (last_result.reason or "").lower()
            if not any(marker in reason for marker in TRANSIENT_RESULT_MARKERS):
                return last_result
            if attempt + 1 < self.retries:
                self.sleep(self.backoff_seconds * (2 ** attempt))
        return last_result

    def _record(
        self,
        correlation_id: str,
        success: bool,
        reason: str,
        symbol: str,
        **extra: object,
    ) -> dict[str, object]:
        state = self.state_store.load()
        state.update(
            {
                "dry_run": self.dry_run,
                "connection_health": bool(self.adapter.health_check()),
                "active_positions": [position.__dict__ for position in self.adapter.get_positions()],
                "last_rejection_reason": "" if success else reason,
                "last_action": reason,
                "correlation_id": correlation_id,
                "symbol": symbol,
            }
        )
        state.update(extra)
        self.state_store.write(state)
        return {"success": success, "reason": reason, "correlation_id": correlation_id, **extra}
