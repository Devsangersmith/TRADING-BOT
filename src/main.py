import argparse
import os
import signal
import time
from datetime import datetime, timezone
from datetime import timedelta
from dataclasses import replace

from adapters.base import AccountInfo, Bar, BrokerAdapter, SymbolInfo, Tick
from adapters.mock import MockMT5Adapter
from src.config import load_config
from src.executor import Executor
from src.logger import setup_logger
from src.risk import RiskManager
from src.state import StateStore
from src.strategy import generate_signal
from src.connector import MT5Adapter


class BotLoop:
    def __init__(
        self,
        adapter: BrokerAdapter,
        poll_seconds: float = 5.0,
        dry_run: bool = True,
        config=None,
    ) -> None:
        self.adapter = adapter
        self.config = config or load_config()
        self.risk = RiskManager(self.config)
        self.state_store = StateStore(self.config.state_path)
        self.executor = Executor(adapter, self.risk, dry_run=dry_run, state_store=self.state_store)
        self.poll_seconds = poll_seconds
        self.running = True
        self.logger = setup_logger()
        self.day = datetime.now(timezone.utc).date()
        self.starting_day_equity = adapter.get_account_info().equity
        self.daily_pnl = 0.0
        self.write_snapshot("startup")

    def write_snapshot(self, reason: str) -> None:
        now = datetime.now(timezone.utc)
        equity = self.adapter.get_account_info().equity
        drawdown = max(0.0, (self.starting_day_equity - equity) / self.starting_day_equity * 100) if self.starting_day_equity else 0.0
        state = self.state_store.load()
        state.update({
            "dry_run": self.executor.dry_run,
            "connection": bool(self.adapter.health_check()),
            "utc_session": self.risk.is_trading_session(now),
            "drawdown_pct": drawdown,
            "positions": [position.__dict__ for position in self.adapter.get_positions()],
            "last_signal_or_rejection": state.get("last_action", reason),
            "reason": reason,
        })
        self.state_store.write(state)

    def stop(self, *_: object) -> None:
        self.running = False

    def run(self, once: bool = False) -> None:
        signal.signal(signal.SIGINT, self.stop)
        signal.signal(signal.SIGTERM, self.stop)
        while self.running:
            now = datetime.now(timezone.utc)
            if now.date() != self.day:
                self.day = now.date()
                self.starting_day_equity = self.adapter.get_account_info().equity
                self.daily_pnl = 0.0
            try:
                for symbol in self.config.symbols:
                    bars = self.adapter.get_bars(symbol, self.config.timeframe, 100)
                    tick = self.adapter.get_tick(symbol)
                    pip = 10 * self.adapter.get_symbol_info(symbol).point
                    spread = (tick.ask - tick.bid) / pip
                    in_session = self.risk.is_trading_session(now)
                    strategy_signal = generate_signal(
                        bars,
                        spread,
                        in_session,
                        max_spread=self.config.max_spread_pips,
                    )
                    if strategy_signal.side.value != "HOLD":
                        self.executor.execute(
                            strategy_signal,
                            symbol=symbol,
                            timeframe=self.config.timeframe,
                            bar_time=bars[-1].timestamp,
                            equity=self.adapter.get_account_info().equity,
                            starting_day_equity=self.starting_day_equity,
                            daily_pnl=self.daily_pnl,
                            spread_pips=spread,
                            now_utc=now,
                        )
                self.logger.info("heartbeat", extra={"connection_health": self.adapter.health_check()})
                self.write_snapshot("cycle")
            except Exception as exc:
                self.logger.exception("poll_cycle_failed", extra={"error": str(exc)})
                self.write_snapshot("poll_cycle_failed")
            if once:
                break
            time.sleep(self.poll_seconds)
        self.logger.info("shutdown_complete")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--mock", action="store_true", help="Run with an offline synthetic fixture")
    parser.add_argument("--once", action="store_true", help="Run one bounded cycle")
    return parser.parse_args()


def build_adapter(config=None) -> BrokerAdapter:
    config = config or load_config()
    provider = config.broker.provider
    if provider == "mock":
        now = datetime.now(timezone.utc)
        fixture_bars = []
        close = 1.1000
        for index in range(100):
            close += 0.00008
            fixture_bars.append(
                Bar(
                    now - timedelta(minutes=5 * (99 - index)),
                    close - 0.0002,
                    close + 0.0003,
                    close - 0.0003,
                    close,
                    100.0,
                )
            )
        symbol_info = SymbolInfo(
            "EURUSD", 5, 0.00001, 100000.0, 1.0, 0.00001,
            0.01, 100.0, 0.01, 10.0,
        )
        tick = Tick(now, close - 0.00005, close + 0.00005, close, 1.0)
        adapter = MockMT5Adapter(
            bars={symbol: fixture_bars for symbol in config.symbols},
            ticks={symbol: tick for symbol in config.symbols},
            symbol_info={symbol: symbol_info for symbol in config.symbols},
            account=AccountInfo(10000.0, 10000.0, "USD"),
        )
        adapter.initialize()
        return adapter
    if provider == "mt5":
        adapter = MT5Adapter(
            login=int(os.environ["MT5_LOGIN"]) if os.getenv("MT5_LOGIN") else None,
            password=os.getenv("MT5_PASSWORD"),
            server=os.getenv("MT5_SERVER"),
            path=os.getenv("MT5_TERMINAL_PATH"),
        )
        if not adapter.initialize():
            raise RuntimeError("MT5 initialization failed")
        return adapter
    raise RuntimeError(f"Unsupported broker provider: {provider}")


def main() -> None:
    args = parse_args()
    config = load_config()
    if args.mock:
        mock_config = replace(config, broker=replace(config.broker, provider="mock"))
        adapter = build_adapter(mock_config)
        loop_config = mock_config
    else:
        adapter = build_adapter(config)
        loop_config = config
    loop = BotLoop(
        adapter,
        poll_seconds=args.poll_seconds,
        dry_run=loop_config.broker.dry_run,
        config=loop_config,
    )
    loop.run(once=args.once)


if __name__ == "__main__":
    main()
