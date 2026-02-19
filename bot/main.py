from __future__ import annotations

import threading
import time

from bot.api import MexcFuturesClient
from bot.config import BotConfig
from bot.database import DatabaseManager
from bot.interface import BotInterface
from bot.pair_manager import PairManager
from bot.strategy_flip import FlipStrategy
from bot.trader import Trader


def _has_open_position_for_symbol(client: MexcFuturesClient, symbol: str) -> bool:
    positions_data = client.get_positions()
    positions = positions_data.get("data", []) if isinstance(positions_data, dict) else []
    symbol_upper = symbol.upper()

    for item in positions:
        pos_symbol = str(item.get("symbol") or item.get("contract") or "").upper()
        vol = float(item.get("vol", item.get("holdVol", 0)) or 0)
        if pos_symbol == symbol_upper and vol > 0:
            return True
    return False


def _has_open_order_for_symbol(client: MexcFuturesClient, symbol: str) -> bool:
    orders_data = client.get_open_orders(symbol)
    orders = orders_data.get("data", []) if isinstance(orders_data, dict) else []
    return len(orders) > 0


def run_trading_loop(
    pair_manager: PairManager,
    strategy: FlipStrategy,
    trader: Trader,
    stop_event: threading.Event,
) -> None:
    while not stop_event.is_set():
        try:
            active_pairs = pair_manager.get_active_pairs()
        except Exception as exc:
            trader._log("ERROR", f"Failed to get active pairs: {exc}")
            time.sleep(2)
            continue

        for settings in active_pairs:
            if stop_event.is_set():
                break

            symbol = settings.symbol
            try:
                if _has_open_position_for_symbol(trader.client, symbol):
                    trader._log("INFO", f"{symbol}: open position already exists, skipping")
                    continue

                if _has_open_order_for_symbol(trader.client, symbol):
                    trader._log("INFO", f"{symbol}: open order already exists, skipping")
                    continue

                signal = strategy.generate_signal(symbol, settings)
                if signal is not None:
                    trader.open_position(symbol, signal, settings)
            except Exception as exc:
                trader._log("ERROR", f"{symbol}: trading loop error: {exc}")
            finally:
                # minimal per-symbol throttle to avoid too frequent API requests
                time.sleep(0.2)

        # base cycle delay
        time.sleep(10)


def main() -> None:
    stop_event = threading.Event()

    try:
        config = BotConfig.from_env()
        config.validate()

        db = DatabaseManager()
        db.log("INFO", "Bot startup initiated")

        client = MexcFuturesClient(
            api_key=config.api_key,
            api_secret=config.api_secret,
            base_url=config.base_url,
        )

        balance = client.check_connection()
        db.log("INFO", f"API connection established, balance={balance:.4f} USDT")

        pair_manager = PairManager(config=config, db=db)
        loaded_pairs = pair_manager.get_all_pairs()
        db.log("INFO", f"Loaded pairs from DB: {len(loaded_pairs)}")

        strategy = FlipStrategy(client=client)
        trader = Trader(client=client, config=config, db=db)
        interface = BotInterface(pair_manager=pair_manager, trader=trader)

        trading_thread = threading.Thread(
            target=run_trading_loop,
            kwargs={
                "pair_manager": pair_manager,
                "strategy": strategy,
                "trader": trader,
                "stop_event": stop_event,
            },
            daemon=True,
        )
        trading_thread.start()

        print("Bot started: interface is running in main thread, trading loop in background thread.")
        interface.run()
    except KeyboardInterrupt:
        print("KeyboardInterrupt received. Stopping bot gracefully...")
    except Exception as exc:
        print(f"[ERROR] Fatal startup/runtime error: {exc}")
    finally:
        stop_event.set()
        time.sleep(0.2)
        print("Bot stopped.")


if __name__ == "__main__":
    main()
