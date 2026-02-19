from __future__ import annotations

from typing import Optional

from bot.config import BotConfig
from bot.models import PairSettings
from bot.pair_manager import PairManager
from bot.trader import Trader


class BotInterface:
    _config_type = BotConfig

    def __init__(self, pair_manager: PairManager, trader: Trader):
        self.pair_manager = pair_manager
        self.trader = trader

    def run(self) -> None:
        while True:
            try:
                self._print_menu()
                choice = input("Select an option: ").strip()

                if choice == "1":
                    self._add_pair()
                elif choice == "2":
                    self._remove_pair()
                elif choice == "3":
                    self._show_pairs()
                elif choice == "4":
                    self._enable_pair()
                elif choice == "5":
                    self._disable_pair()
                elif choice == "6":
                    self._update_strategy()
                elif choice == "7":
                    self._show_balance()
                elif choice == "8":
                    self._show_positions()
                elif choice == "9":
                    print("Exit selected. Bye!")
                    return
                else:
                    print("Invalid option. Please choose 1-9.")
            except Exception as exc:
                print(f"[ERROR] Menu action failed: {exc}")

    @staticmethod
    def _print_menu() -> None:
        print("\n=== Bot Menu ===")
        print("1. Add pair")
        print("2. Remove pair")
        print("3. Show pairs")
        print("4. Enable pair")
        print("5. Disable pair")
        print("6. Update strategy")
        print("7. Show balance")
        print("8. Show open positions")
        print("9. Exit")

    def _add_pair(self) -> None:
        try:
            symbol = input("Symbol (e.g. BTCUSDT): ").strip().upper()
            leverage = self._read_int("Leverage: ")
            tp_pct = self._read_float("Take profit % (e.g. 1.2): ")
            sl_pct = self._read_float("Stop loss % (e.g. 0.8): ")
            auto_cancel_seconds = self._read_int("Auto-cancel seconds: ")

            settings = PairSettings(
                symbol=symbol,
                leverage=leverage,
                take_profit_pct=tp_pct,
                stop_loss_pct=sl_pct,
                auto_cancel_seconds=auto_cancel_seconds,
                enabled=True,
            )
            self.pair_manager.add_pair(settings)
            print(f"[INFO] Pair {symbol} added.")
        except Exception as exc:
            print(f"[ERROR] Failed to add pair: {exc}")

    def _remove_pair(self) -> None:
        try:
            symbol = input("Symbol to remove: ").strip().upper()
            self.pair_manager.remove_pair(symbol)
            print(f"[INFO] Pair {symbol} removed.")
        except Exception as exc:
            print(f"[ERROR] Failed to remove pair: {exc}")

    def _enable_pair(self) -> None:
        try:
            symbol = input("Symbol to enable: ").strip().upper()
            self.pair_manager.enable_pair(symbol)
            print(f"[INFO] Pair {symbol} enabled.")
        except Exception as exc:
            print(f"[ERROR] Failed to enable pair: {exc}")

    def _disable_pair(self) -> None:
        try:
            symbol = input("Symbol to disable: ").strip().upper()
            self.pair_manager.disable_pair(symbol)
            print(f"[INFO] Pair {symbol} disabled.")
        except Exception as exc:
            print(f"[ERROR] Failed to disable pair: {exc}")

    def _update_strategy(self) -> None:
        try:
            symbol = input("Symbol to update: ").strip().upper()
            if not self.pair_manager.pair_exists(symbol):
                print(f"[ERROR] Pair {symbol} does not exist.")
                return

            print("Leave any field empty to keep current value.")
            leverage = self._read_optional_int("New leverage: ")
            tp_pct = self._read_optional_float("New take profit %: ")
            sl_pct = self._read_optional_float("New stop loss %: ")
            auto_cancel_seconds = self._read_optional_int("New auto-cancel seconds: ")

            self.pair_manager.update_strategy(
                symbol=symbol,
                leverage=leverage,
                tp_pct=tp_pct,
                sl_pct=sl_pct,
                auto_cancel_seconds=auto_cancel_seconds,
            )
            print(f"[INFO] Strategy for {symbol} updated.")
        except Exception as exc:
            print(f"[ERROR] Failed to update strategy: {exc}")

    def _show_pairs(self) -> None:
        try:
            pairs = self.pair_manager.get_all_pairs()
            if not pairs:
                print("No pairs configured.")
                return

            print("\nConfigured pairs:")
            for p in pairs:
                state = "enabled" if p.enabled else "disabled"
                print(
                    f"- {p.symbol} | lev={p.leverage} | TP={p.take_profit_pct}% | "
                    f"SL={p.stop_loss_pct}% | auto_cancel={p.auto_cancel_seconds}s | {state}"
                )
        except Exception as exc:
            print(f"[ERROR] Failed to show pairs: {exc}")

    def _show_balance(self) -> None:
        try:
            balance = self.trader.client.get_balance()
            print("Balance response:")
            print(balance)
        except Exception as exc:
            print(f"[ERROR] Failed to load balance: {exc}")

    def _show_positions(self) -> None:
        try:
            positions = self.trader.client.get_positions()
            print("Open positions response:")
            print(positions)
        except Exception as exc:
            print(f"[ERROR] Failed to load positions: {exc}")

    @staticmethod
    def _read_int(prompt: str) -> int:
        while True:
            value = input(prompt).strip()
            try:
                return int(value)
            except ValueError:
                print("Please enter a valid integer.")

    @staticmethod
    def _read_float(prompt: str) -> float:
        while True:
            value = input(prompt).strip().replace(",", ".")
            try:
                return float(value)
            except ValueError:
                print("Please enter a valid number.")

    @staticmethod
    def _read_optional_int(prompt: str) -> Optional[int]:
        while True:
            value = input(prompt).strip()
            if value == "":
                return None
            try:
                return int(value)
            except ValueError:
                print("Please enter a valid integer or leave empty.")

    @staticmethod
    def _read_optional_float(prompt: str) -> Optional[float]:
        while True:
            value = input(prompt).strip().replace(",", ".")
            if value == "":
                return None
            try:
                return float(value)
            except ValueError:
                print("Please enter a valid number or leave empty.")
