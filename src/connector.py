import importlib
import os
import time
from datetime import datetime, timezone
from types import ModuleType
from typing import Optional

from adapters.base import (
    AccountInfo,
    Bar,
    BrokerAdapter,
    OrderResult,
    Position,
    Side,
    SymbolInfo,
    Tick,
)


class MT5ConnectionError(RuntimeError):
    pass


class MT5Adapter(BrokerAdapter):
    """Thin MetaTrader 5 wrapper. The MT5 package is imported lazily."""

    def __init__(
        self,
        *,
        login: Optional[int] = None,
        password: Optional[str] = None,
        server: Optional[str] = None,
        path: Optional[str] = None,
        mt5_module: Optional[ModuleType] = None,
        reconnect_attempts: int = 3,
        reconnect_delay_seconds: float = 1.0,
    ) -> None:
        self.login = login if login is not None else _env_int("MT5_LOGIN")
        self.password = password if password is not None else os.getenv("MT5_PASSWORD")
        self.server = server if server is not None else os.getenv("MT5_SERVER")
        self.path = path
        self.reconnect_attempts = reconnect_attempts
        self.reconnect_delay_seconds = reconnect_delay_seconds
        self._mt5: Optional[ModuleType] = mt5_module

    @property
    def mt5(self) -> ModuleType:
        if self._mt5 is None:
            try:
                self._mt5 = importlib.import_module("MetaTrader5")
            except (ImportError, OSError) as exc:
                raise MT5ConnectionError(
                    "MetaTrader5 is unavailable; use a Windows host and install "
                    "MetaTrader5 there"
                ) from exc
        return self._mt5

    def initialize(self) -> bool:
        kwargs: dict[str, object] = {}
        if self.path:
            kwargs["path"] = self.path
        if self.login is not None:
            kwargs["login"] = self.login
        if self.password:
            kwargs["password"] = self.password
        if self.server:
            kwargs["server"] = self.server
        result = self.mt5.initialize(**kwargs)
        return bool(result)

    def shutdown(self) -> None:
        self.mt5.shutdown()

    def health_check(self) -> bool:
        terminal = self.mt5.terminal_info()
        if terminal is None:
            return False
        connected = getattr(terminal, "connected", True)
        return bool(connected)

    def reconnect(self) -> bool:
        for attempt in range(self.reconnect_attempts):
            self.shutdown()
            if self.initialize() and self.health_check():
                return True
            if attempt + 1 < self.reconnect_attempts:
                time.sleep(self.reconnect_delay_seconds)
        return False

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        info = self._require(self.mt5.symbol_info(symbol), f"symbol info for {symbol}")
        return SymbolInfo(
            name=symbol,
            digits=int(info.digits),
            point=float(info.point),
            contract_size=float(info.trade_contract_size),
            tick_value=float(info.trade_tick_value),
            tick_size=float(info.trade_tick_size),
            min_lot=float(info.volume_min),
            max_lot=float(info.volume_max),
            lot_step=float(info.volume_step),
            spread=float(getattr(info, "spread", 0.0)),
        )

    def get_bars(self, symbol: str, timeframe: str, count: int) -> list[Bar]:
        if count <= 0:
            raise ValueError("count must be positive")
        period = self._timeframe(timeframe)
        rates = self._require(
            self.mt5.copy_rates_from_pos(symbol, period, 0, count + 1),
            f"OHLCV for {symbol}",
        )
        closed = list(rates[:-1])[-count:]
        return [
            Bar(
                timestamp=datetime.fromtimestamp(int(row["time"]), tz=timezone.utc),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row["tick_volume"]),
            )
            for row in closed
        ]

    def get_tick(self, symbol: str) -> Tick:
        tick = self._require(self.mt5.symbol_info_tick(symbol), f"tick for {symbol}")
        timestamp = getattr(tick, "time_msc", getattr(tick, "time", 0))
        if timestamp > 10**12:
            timestamp /= 1000
        return Tick(
            timestamp=datetime.fromtimestamp(int(timestamp), tz=timezone.utc),
            bid=float(tick.bid),
            ask=float(tick.ask),
            last=float(tick.last),
            volume=float(tick.volume),
        )

    def get_account_info(self) -> AccountInfo:
        info = self._require(self.mt5.account_info(), "account info")
        return AccountInfo(float(info.balance), float(info.equity), str(info.currency))

    def get_positions(self, symbol: Optional[str] = None) -> list[Position]:
        positions = (
            self.mt5.positions_get(symbol=symbol)
            if symbol
            else self.mt5.positions_get()
        )
        if positions is None:
            positions = ()
        return [
            Position(
                int(position.ticket),
                str(position.symbol),
                "BUY" if int(position.type) == int(self.mt5.POSITION_TYPE_BUY) else "SELL",
                float(position.volume),
                float(position.price_open),
                float(position.sl),
                float(position.tp),
            )
            for position in positions
        ]

    def place_market_order(
        self,
        symbol: str,
        side: Side,
        volume: float,
        sl: float,
        tp: float,
        comment: str = "",
    ) -> OrderResult:
        from os import getenv

        dry_run = getenv("DRY_RUN", "true").lower() in ("1", "true", "yes")
        allow_live = getenv("ALLOW_LIVE_ORDERS", "false").lower() in ("1", "true", "yes")
        if dry_run or not allow_live:
            return OrderResult(False, reason="blocked_by_dry_run")
        tick = self.mt5.symbol_info_tick(symbol)
        if tick is None:
            return OrderResult(False, reason=f"No tick for {symbol}")
        order_type = (
            self.mt5.ORDER_TYPE_BUY
            if side == Side.BUY
            else self.mt5.ORDER_TYPE_SELL
        )
        price = tick.ask if side == Side.BUY else tick.bid
        request = {
            "action": self.mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 20,
            "magic": 0,
            "comment": comment,
            "type_time": self.mt5.ORDER_TIME_GTC,
            "type_filling": self.mt5.ORDER_FILLING_IOC,
        }
        result = self.mt5.order_send(request)
        accepted = bool(result and int(result.retcode) in (self.mt5.TRADE_RETCODE_DONE, self.mt5.TRADE_RETCODE_DONE_PARTIAL))
        return OrderResult(accepted, getattr(result, "order", None), getattr(result, "comment", ""), result)

    def close_position(self, ticket: int, volume: Optional[float] = None) -> OrderResult:
        positions = self.mt5.positions_get(ticket=ticket)
        if not positions:
            return OrderResult(False, reason=f"Position {ticket} not found")
        position = positions[0]
        side = Side.SELL if int(position.type) == int(self.mt5.POSITION_TYPE_BUY) else Side.BUY
        tick = self.mt5.symbol_info_tick(position.symbol)
        if tick is None:
            return OrderResult(False, reason=f"No tick for {position.symbol}")
        request = {
            "action": self.mt5.TRADE_ACTION_DEAL,
            "symbol": position.symbol,
            "volume": volume if volume is not None else float(position.volume),
            "type": self.mt5.ORDER_TYPE_SELL if side == Side.SELL else self.mt5.ORDER_TYPE_BUY,
            "position": ticket,
            "price": tick.bid if side == Side.SELL else tick.ask,
            "deviation": 20,
            "type_time": self.mt5.ORDER_TIME_GTC,
            "type_filling": self.mt5.ORDER_FILLING_IOC,
        }
        result = self.mt5.order_send(request)
        accepted = bool(result and int(result.retcode) in (self.mt5.TRADE_RETCODE_DONE, self.mt5.TRADE_RETCODE_DONE_PARTIAL))
        return OrderResult(accepted, getattr(result, "order", None), getattr(result, "comment", ""), result)

    def modify_position(self, ticket: int, sl: float, tp: float) -> OrderResult:
        request = {
            "action": self.mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "sl": sl,
            "tp": tp,
        }
        result = self.mt5.order_send(request)
        accepted = bool(result and int(result.retcode) == self.mt5.TRADE_RETCODE_DONE)
        return OrderResult(accepted, getattr(result, "order", None), getattr(result, "comment", ""), result)

    def _timeframe(self, timeframe: str) -> int:
        key = timeframe.upper()
        name = f"TIMEFRAME_{key}"
        if not hasattr(self.mt5, name):
            raise ValueError(f"Unsupported timeframe: {timeframe}")
        return int(getattr(self.mt5, name))

    @staticmethod
    def _require(value: object, description: str) -> object:
        if value is None:
            raise MT5ConnectionError(f"MT5 returned no {description}")
        return value


def _env_int(name: str) -> Optional[int]:
    value = os.getenv(name)
    return int(value) if value else None
