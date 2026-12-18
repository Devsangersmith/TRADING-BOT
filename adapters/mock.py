from datetime import datetime, timezone
from typing import Iterable, Optional

from .base import (
    AccountInfo,
    Bar,
    BrokerAdapter,
    OrderResult,
    Position,
    Side,
    SymbolInfo,
    Tick,
)


class MockMT5Adapter(BrokerAdapter):
    def __init__(
        self,
        bars: Optional[dict[str, Iterable[Bar]]] = None,
        ticks: Optional[dict[str, Tick]] = None,
        symbol_info: Optional[dict[str, SymbolInfo]] = None,
        account: Optional[AccountInfo] = None,
    ) -> None:
        self._bars = {symbol: list(values) for symbol, values in (bars or {}).items()}
        self._ticks = dict(ticks or {})
        self._symbol_info = dict(symbol_info or {})
        self._account = account or AccountInfo(10_000.0, 10_000.0, "USD")
        self._positions: dict[int, Position] = {}
        self._initialized = False
        self._healthy = True
        self._next_ticket = 1

    def initialize(self) -> bool:
        self._initialized = True
        self._healthy = True
        return True

    def shutdown(self) -> None:
        self._initialized = False

    def health_check(self) -> bool:
        return self._initialized and self._healthy

    def set_healthy(self, healthy: bool) -> None:
        self._healthy = healthy

    def reconnect(self) -> bool:
        self._initialized = True
        self._healthy = True
        return True

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        if symbol not in self._symbol_info:
            raise KeyError(f"Unknown mock symbol: {symbol}")
        return self._symbol_info[symbol]

    def get_bars(self, symbol: str, timeframe: str, count: int) -> list[Bar]:
        if count <= 0:
            raise ValueError("count must be positive")
        if symbol not in self._bars:
            raise KeyError(f"No mock bars for {symbol}")
        return list(self._bars[symbol][-count:])

    def get_tick(self, symbol: str) -> Tick:
        if symbol not in self._ticks:
            raise KeyError(f"No mock tick for {symbol}")
        return self._ticks[symbol]

    def get_account_info(self) -> AccountInfo:
        return self._account

    def set_account_info(self, account: AccountInfo) -> None:
        self._account = account

    def get_positions(self, symbol: Optional[str] = None) -> list[Position]:
        positions = list(self._positions.values())
        return [position for position in positions if symbol is None or position.symbol == symbol]

    def place_market_order(
        self,
        symbol: str,
        side: Side,
        volume: float,
        sl: float,
        tp: float,
        comment: str = "",
    ) -> OrderResult:
        ticket = self._next_ticket
        self._next_ticket += 1
        tick = self.get_tick(symbol)
        open_price = tick.ask if side == Side.BUY else tick.bid
        self._positions[ticket] = Position(ticket, symbol, side.value, volume, open_price, sl, tp)
        return OrderResult(True, ticket=ticket)

    def close_position(self, ticket: int, volume: Optional[float] = None) -> OrderResult:
        position = self._positions.get(ticket)
        if position is None:
            return OrderResult(False, reason=f"Position {ticket} not found")
        if volume is None or volume >= position.volume:
            del self._positions[ticket]
        else:
            self._positions[ticket] = Position(
                ticket,
                position.symbol,
                position.side,
                position.volume - volume,
                position.open_price,
                position.sl,
                position.tp,
            )
        return OrderResult(True, ticket=ticket)

    def modify_position(self, ticket: int, sl: float, tp: float) -> OrderResult:
        position = self._positions.get(ticket)
        if position is None:
            return OrderResult(False, reason=f"Position {ticket} not found")
        self._positions[ticket] = Position(
            ticket,
            position.symbol,
            position.side,
            position.volume,
            position.open_price,
            sl,
            tp,
        )
        return OrderResult(True, ticket=ticket)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
