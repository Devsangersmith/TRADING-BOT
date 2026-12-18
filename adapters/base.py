from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Optional


@dataclass(frozen=True)
class Bar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class Tick:
    timestamp: datetime
    bid: float
    ask: float
    last: float
    volume: float


@dataclass(frozen=True)
class SymbolInfo:
    name: str
    digits: int
    point: float
    contract_size: float
    tick_value: float
    tick_size: float
    min_lot: float
    max_lot: float
    lot_step: float
    spread: float


@dataclass(frozen=True)
class Position:
    ticket: int
    symbol: str
    side: str
    volume: float
    open_price: float
    sl: float
    tp: float


@dataclass(frozen=True)
class AccountInfo:
    balance: float
    equity: float
    currency: str


@dataclass(frozen=True)
class OrderResult:
    accepted: bool
    ticket: Optional[int] = None
    reason: str = ""
    raw: Optional[Any] = None


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class DataFeed(ABC):
    @abstractmethod
    def initialize(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def shutdown(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def health_check(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def reconnect(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        raise NotImplementedError

    @abstractmethod
    def get_bars(self, symbol: str, timeframe: str, count: int) -> list[Bar]:
        """Return oldest-to-newest closed bars."""

    @abstractmethod
    def get_tick(self, symbol: str) -> Tick:
        raise NotImplementedError


class BrokerAdapter(DataFeed):
    @abstractmethod
    def get_account_info(self) -> AccountInfo:
        raise NotImplementedError

    @abstractmethod
    def get_positions(self, symbol: Optional[str] = None) -> list[Position]:
        raise NotImplementedError

    @abstractmethod
    def place_market_order(
        self,
        symbol: str,
        side: Side,
        volume: float,
        sl: float,
        tp: float,
        comment: str = "",
    ) -> OrderResult:
        raise NotImplementedError

    @abstractmethod
    def close_position(self, ticket: int, volume: Optional[float] = None) -> OrderResult:
        raise NotImplementedError

    @abstractmethod
    def modify_position(self, ticket: int, sl: float, tp: float) -> OrderResult:
        raise NotImplementedError


# Backwards-compatible name for the pre-Module-2 broker interface.
MT5Adapter = BrokerAdapter
