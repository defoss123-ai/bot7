from __future__ import annotations

import statistics
import time
from typing import Dict, List, Optional

from bot.api import MexcFuturesClient
from bot.models import PairSettings


class FlipStrategy:
    def __init__(self, client: MexcFuturesClient):
        self.client = client
        self._last_signal: Dict[str, str] = {}
        self._last_signal_ts: Dict[str, float] = {}

    def get_market_data(self, symbol: str) -> List[dict]:
        raw = self.client.get_klines(symbol=symbol, interval="1m", limit=100)
        kline_data = raw.get("data", []) if isinstance(raw, dict) else []

        candles: List[dict] = []
        for item in kline_data:
            if isinstance(item, dict):
                open_p = item.get("open")
                high = item.get("high")
                low = item.get("low")
                close = item.get("close")
                volume = item.get("volume")
            elif isinstance(item, (list, tuple)) and len(item) >= 6:
                _, open_p, high, low, close, volume = item[:6]
            else:
                continue

            candles.append(
                {
                    "open": float(open_p),
                    "high": float(high),
                    "low": float(low),
                    "close": float(close),
                    "volume": float(volume),
                }
            )

        return candles

    def generate_signal(self, symbol: str, settings: PairSettings) -> Optional[str]:
        if not settings.enabled:
            return None

        candles = self.get_market_data(symbol)
        if len(candles) < 25:
            return None

        if self._is_flat_market(candles):
            return None

        if self._is_late_entry(candles[-1]):
            return None

        if self._has_large_spread(candles[-1]):
            return None

        impulse_ok = self._check_impulse(candles)
        breakout = self._check_breakout(candles)
        volume_ok = self._check_volume(candles)

        if not (impulse_ok and volume_ok):
            return None

        if breakout == "LONG" and self._can_emit_signal(symbol, "LONG"):
            self._register_signal(symbol, "LONG")
            return "LONG"

        if breakout == "SHORT" and self._can_emit_signal(symbol, "SHORT"):
            self._register_signal(symbol, "SHORT")
            return "SHORT"

        return None

    def _check_impulse(self, candles: List[dict]) -> bool:
        last = candles[-1]
        prev20 = candles[-21:-1]

        current_body = abs(last["close"] - last["open"])
        avg_body = statistics.mean(abs(c["close"] - c["open"]) for c in prev20)
        return avg_body > 0 and current_body > avg_body * 1.5

    def _check_breakout(self, candles: List[dict]) -> Optional[str]:
        last = candles[-1]
        prev20 = candles[-21:-1]

        local_high = max(c["high"] for c in prev20)
        local_low = min(c["low"] for c in prev20)

        if last["close"] > local_high:
            return "LONG"
        if last["close"] < local_low:
            return "SHORT"
        return None

    def _check_volume(self, candles: List[dict]) -> bool:
        last = candles[-1]
        prev20 = candles[-21:-1]
        avg_volume = statistics.mean(c["volume"] for c in prev20)
        return avg_volume > 0 and last["volume"] > avg_volume * 1.5

    def _is_flat_market(self, candles: List[dict]) -> bool:
        last3 = candles[-3:]
        body_sizes = [abs(c["close"] - c["open"]) for c in last3]
        avg_body3 = statistics.mean(body_sizes)

        prev20 = candles[-23:-3]
        avg_body20 = statistics.mean(abs(c["close"] - c["open"]) for c in prev20)
        return avg_body20 > 0 and avg_body3 < avg_body20 * 0.4

    def _is_late_entry(self, candle: dict) -> bool:
        if candle["open"] <= 0:
            return True
        move_pct = abs(candle["close"] - candle["open"]) / candle["open"] * 100
        return move_pct > 2.0

    def _has_large_spread(self, candle: dict) -> bool:
        if candle["close"] <= 0:
            return True
        spread_pct = (candle["high"] - candle["low"]) / candle["close"] * 100
        return spread_pct > 1.2

    def _can_emit_signal(self, symbol: str, signal: str) -> bool:
        symbol_key = symbol.upper()
        last_signal = self._last_signal.get(symbol_key)
        last_ts = self._last_signal_ts.get(symbol_key, 0)
        now = time.time()

        if last_signal == signal and (now - last_ts) < 120:
            return False
        return True

    def _register_signal(self, symbol: str, signal: str) -> None:
        symbol_key = symbol.upper()
        self._last_signal[symbol_key] = signal
        self._last_signal_ts[symbol_key] = time.time()
