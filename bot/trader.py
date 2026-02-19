from __future__ import annotations

import threading
import time
from typing import Any, Optional

from bot.api import MexcFuturesClient
from bot.config import BotConfig
from bot.database import DatabaseManager
from bot.models import PairSettings
from bot.utils import calculate_position_size, calculate_tp_sl, round_to_step


class Trader:
    def __init__(
        self,
        client: MexcFuturesClient,
        config: BotConfig,
        db: Optional[DatabaseManager] = None,
    ):
        self.client = client
        self.config = config
        self.db = db

    def open_position(self, symbol: str, direction: str, settings: PairSettings) -> Optional[dict[str, Any]]:
        symbol = symbol.upper()
        direction = direction.upper()

        if direction not in {"LONG", "SHORT"}:
            self._log("ERROR", f"Invalid direction for {symbol}: {direction}")
            return None

        try:
            balance = self._get_usdt_balance()
            self._log("INFO", f"Balance check for {symbol}: {balance:.4f} USDT")

            if balance < 10:
                self._log("ERROR", f"{symbol}: balance < 10 USDT, trade skipped")
                return None

            allowed_risk = self._effective_risk_limit(balance)
            if self.config.max_risk_per_trade > allowed_risk:
                self._log(
                    "ERROR",
                    f"{symbol}: configured risk {self.config.max_risk_per_trade:.4f} exceeds "
                    f"allowed {allowed_risk:.4f} for current balance",
                )
                return None

            if not self._check_open_positions_limit():
                self._log("ERROR", f"{symbol}: max open positions limit reached")
                return None

            if settings.leverage > 20:
                self._log("ERROR", f"{symbol}: leverage {settings.leverage} > 20")
                return None

            if not self._check_small_account_leverage(balance, settings.leverage):
                return None

            candle = self._get_last_candle(symbol)
            if candle is None:
                return None

            if self._is_late_candle(candle):
                self._log("ERROR", f"{symbol}: current candle moved >2%, late entry skipped")
                return None

            if self._has_large_spread(candle):
                self._log("ERROR", f"{symbol}: spread is too large, trade skipped")
                return None

            entry_price = float(candle["close"])
            tp_price, sl_price = calculate_tp_sl(
                entry_price=entry_price,
                direction=direction,
                tp_pct=settings.take_profit_pct / 100,
                sl_pct=settings.stop_loss_pct / 100,
            )

            risk_pct = min(self.config.max_risk_per_trade, allowed_risk)
            position_size = calculate_position_size(
                balance=balance,
                risk_pct=risk_pct,
                entry_price=entry_price,
                stop_price=sl_price,
            )
            position_size = round_to_step(position_size, 1)

            if position_size <= 0:
                self._log("ERROR", f"{symbol}: calculated position size too small")
                return None

            self._log(
                "INFO",
                f"Open {direction} {symbol}: entry={entry_price:.6f}, size={position_size}, "
                f"tp={tp_price:.6f}, sl={sl_price:.6f}",
            )

            self.client.set_leverage(symbol=symbol, leverage=settings.leverage)

            limit_price = self._limit_price_for_direction(entry_price, direction)
            side = self._order_side(direction)
            order = self.client.place_order(
                symbol=symbol,
                side=side,
                order_type="LIMIT",
                quantity=position_size,
                price=limit_price,
            )

            if self.db:
                self.db.save_trade(symbol, direction, limit_price, float(position_size), "ORDER_PLACED")

            order_id = self._extract_order_id(order)
            if not order_id:
                self._log("ERROR", f"{symbol}: failed to extract order_id from response: {order}")
                return None

            self._log("INFO", f"{symbol}: limit order placed, order_id={order_id}, price={limit_price:.6f}")
            self._start_auto_cancel(symbol=symbol, order_id=order_id, seconds=settings.auto_cancel_seconds)

            if self._wait_for_fill(symbol, order_id, settings.auto_cancel_seconds):
                self._log("INFO", f"{symbol}: order {order_id} filled, placing TP/SL")
                if self.db:
                    self.db.save_trade(symbol, direction, limit_price, float(position_size), "FILLED")
                self._place_tp_sl(symbol, direction, position_size, tp_price, sl_price)
            else:
                self._log("INFO", f"{symbol}: order {order_id} not filled yet, TP/SL deferred")

            return order
        except Exception as exc:
            self._log("ERROR", f"open_position failed for {symbol}: {exc}")
            return None

    def _start_auto_cancel(self, symbol: str, order_id: str, seconds: int) -> None:
        def worker() -> None:
            try:
                time.sleep(seconds)
                open_orders = self.client.get_open_orders(symbol)
                if self._is_order_open(open_orders, order_id):
                    self.client.cancel_order(symbol=symbol, order_id=order_id)
                    self._log("INFO", f"{symbol}: auto-cancelled stale order {order_id}")
                    if self.db:
                        self.db.save_trade(symbol, "UNKNOWN", 0.0, 0.0, f"CANCELED:{order_id}")
            except Exception as exc:
                self._log("ERROR", f"auto-cancel failed for {symbol}/{order_id}: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _wait_for_fill(self, symbol: str, order_id: str, timeout_s: int) -> bool:
        deadline = time.time() + max(timeout_s, 1)
        while time.time() < deadline:
            try:
                open_orders = self.client.get_open_orders(symbol)
                if not self._is_order_open(open_orders, order_id):
                    return True
            except Exception as exc:
                self._log("ERROR", f"fill-check failed for {symbol}/{order_id}: {exc}")
            time.sleep(2)
        return False

    def _place_tp_sl(
        self,
        symbol: str,
        direction: str,
        quantity: float,
        tp_price: float,
        sl_price: float,
    ) -> None:
        close_side = "SELL" if direction == "LONG" else "BUY"

        try:
            self.client.place_order(
                symbol=symbol,
                side=close_side,
                order_type="TAKE_PROFIT_MARKET",
                quantity=quantity,
                stop_price=tp_price,
            )
            self._log("INFO", f"{symbol}: TP placed at {tp_price:.6f}")
        except Exception as exc:
            self._log("ERROR", f"{symbol}: failed to place TP: {exc}")

        try:
            self.client.place_order(
                symbol=symbol,
                side=close_side,
                order_type="STOP_MARKET",
                quantity=quantity,
                stop_price=sl_price,
            )
            self._log("INFO", f"{symbol}: SL placed at {sl_price:.6f}")
        except Exception as exc:
            self._log("ERROR", f"{symbol}: failed to place SL: {exc}")

    def _get_usdt_balance(self) -> float:
        balance_data = self.client.get_balance()
        data = balance_data.get("data") if isinstance(balance_data, dict) else None

        if isinstance(data, list):
            for item in data:
                currency = str(item.get("currency", "")).upper()
                if currency == "USDT":
                    return float(item.get("availableBalance") or item.get("available") or 0)
        if isinstance(data, dict):
            return float(data.get("availableBalance") or data.get("available") or 0)
        return 0.0

    def _check_open_positions_limit(self) -> bool:
        positions_data = self.client.get_positions()
        positions = positions_data.get("data", []) if isinstance(positions_data, dict) else []
        open_positions = [p for p in positions if float(p.get("vol", p.get("holdVol", 0)) or 0) > 0]
        return len(open_positions) < self.config.max_open_positions

    def _effective_risk_limit(self, balance: float) -> float:
        if balance < 20:
            return min(self.config.max_risk_per_trade, 0.01)
        if balance < 50:
            return min(self.config.max_risk_per_trade, 0.015)
        return min(self.config.max_risk_per_trade, 0.02)

    def _check_small_account_leverage(self, balance: float, leverage: int) -> bool:
        if balance < 20 and leverage > 5:
            self._log("ERROR", f"Leverage {leverage} exceeds max 5 for balance < 20 USDT")
            return False
        if balance < 50 and leverage > 10:
            self._log("ERROR", f"Leverage {leverage} exceeds max 10 for balance < 50 USDT")
            return False
        return True

    def _get_last_candle(self, symbol: str) -> Optional[dict[str, float]]:
        klines = self.client.get_klines(symbol=symbol, interval="1m", limit=2)
        data = klines.get("data", []) if isinstance(klines, dict) else []
        if not data:
            self._log("ERROR", f"{symbol}: empty kline data")
            return None

        last = data[-1]
        if isinstance(last, dict):
            return {
                "open": float(last.get("open")),
                "high": float(last.get("high")),
                "low": float(last.get("low")),
                "close": float(last.get("close")),
            }

        if isinstance(last, (list, tuple)) and len(last) >= 5:
            _, open_p, high, low, close = last[:5]
            return {
                "open": float(open_p),
                "high": float(high),
                "low": float(low),
                "close": float(close),
            }

        self._log("ERROR", f"{symbol}: unsupported kline format")
        return None

    def _log(self, level: str, message: str) -> None:
        print(f"[{level}] {message}")
        if self.db:
            self.db.log(level, message)

    @staticmethod
    def _is_late_candle(candle: dict[str, float]) -> bool:
        if candle["open"] <= 0:
            return True
        move_pct = abs(candle["close"] - candle["open"]) / candle["open"] * 100
        return move_pct > 2

    @staticmethod
    def _has_large_spread(candle: dict[str, float]) -> bool:
        if candle["close"] <= 0:
            return True
        spread_pct = (candle["high"] - candle["low"]) / candle["close"] * 100
        return spread_pct > 1.2

    @staticmethod
    def _order_side(direction: str) -> str:
        return "BUY" if direction == "LONG" else "SELL"

    @staticmethod
    def _limit_price_for_direction(current_price: float, direction: str) -> float:
        if direction == "LONG":
            return current_price * (1 - 0.0005)
        return current_price * (1 + 0.0005)

    @staticmethod
    def _extract_order_id(order: dict[str, Any]) -> Optional[str]:
        if not isinstance(order, dict):
            return None
        data = order.get("data")
        if isinstance(data, dict):
            value = data.get("orderId") or data.get("order_id") or data.get("id")
            return str(value) if value is not None else None
        value = order.get("orderId") or order.get("order_id") or order.get("id")
        return str(value) if value is not None else None

    @staticmethod
    def _is_order_open(open_orders: dict[str, Any], order_id: str) -> bool:
        data = open_orders.get("data") if isinstance(open_orders, dict) else None
        if isinstance(data, list):
            for item in data:
                oid = str(item.get("orderId") or item.get("order_id") or item.get("id") or "")
                if oid == str(order_id):
                    status = str(item.get("state") or item.get("status") or "").upper()
                    if status in {"FILLED", "CANCELED", "CANCELLED"}:
                        return False
                    return True
        return False
