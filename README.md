# Trading Bot

Offline `mock` and native Windows `mt5` broker paths. `MetaTrader5` is imported lazily and is only required on Windows.

## Codespaces / offline

```bash
cd /workspaces/TRADING-BOT
python -m pip install -r requirements.txt
cp .env.example .env
python -m pytest -q
BROKER_PROVIDER=mock DRY_RUN=true ALLOW_LIVE_ORDERS=false python -m src.main --mock --once
python ui/api.py
```

Open `http://127.0.0.1:8001/`. The dashboard reads `logs/state.json` and `logs/bot.log`.

## Windows PC / VPS with native MT5

1. Install MetaTrader 5 and log in to the same demo account used by the mobile app.
2. Install Python 3.11+, create a terminal profile if needed, and install dependencies:

```powershell
python -m pip install -r requirements.txt
```

3. Configure `.env`:

```text
BROKER_PROVIDER=mt5
MT5_LOGIN=<account-number>
MT5_PASSWORD=<password>
MT5_SERVER=<broker-server>
DRY_RUN=true
ALLOW_LIVE_ORDERS=false
```

4. Start in dry-run mode:

```powershell
.\run_windows.ps1
```

The launcher loads `.env`, verifies the native `MetaTrader5` package and required MT5
values, and runs one bounded cycle. Linux/Codespaces cannot initialize the official
native MT5 package; use the mock path there.

Only set both `DRY_RUN=false` and `ALLOW_LIVE_ORDERS=true` after demo verification. The adapter and executor keep live/demo orders blocked unless both explicit unlock flags are set.

## Tests

```bash
cd /workspaces/TRADING-BOT && python -m pytest -q
```
