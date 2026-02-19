from __future__ import annotations

import warnings
from typing import Dict, List, Optional

from bot.config import BotConfig
from bot.database import DatabaseManager
from bot.models import PairSettings


class PairManager:
    def __init__(self, config: BotConfig, db: Optional[DatabaseManager] = None):
        self.config = config
        self.db = db
        self.pairs: Dict[str, PairSettings] = {}
        self._load_pairs_from_db()

    def add_pair(self, settings: PairSettings) -> None:
        symbol = settings.symbol.upper()
        if self.pair_exists(symbol):
            raise Exception(f"Pair {symbol} already exists")

        validated = self._validated_settings(settings)
        self.pairs[symbol] = validated
        if self.db:
            self.db.save_pair(validated)

    def remove_pair(self, symbol: str) -> None:
        normalized = symbol.upper()
        if not self.pair_exists(normalized):
            raise Exception(f"Pair {normalized} does not exist")
        del self.pairs[normalized]
        if self.db:
            self.db.delete_pair(normalized)

    def enable_pair(self, symbol: str) -> None:
        pair = self.get_pair(symbol)
        pair.enabled = True
        if self.db:
            self.db.save_pair(pair)

    def disable_pair(self, symbol: str) -> None:
        pair = self.get_pair(symbol)
        pair.enabled = False
        if self.db:
            self.db.save_pair(pair)

    def update_strategy(
        self,
        symbol: str,
        leverage: Optional[int] = None,
        tp_pct: Optional[float] = None,
        sl_pct: Optional[float] = None,
        auto_cancel_seconds: Optional[int] = None,
    ) -> None:
        current = self.get_pair(symbol)
        candidate = PairSettings(
            symbol=current.symbol,
            leverage=leverage if leverage is not None else current.leverage,
            take_profit_pct=tp_pct if tp_pct is not None else current.take_profit_pct,
            stop_loss_pct=sl_pct if sl_pct is not None else current.stop_loss_pct,
            auto_cancel_seconds=(
                auto_cancel_seconds
                if auto_cancel_seconds is not None
                else current.auto_cancel_seconds
            ),
            enabled=current.enabled,
        )

        updated = self._validated_settings(candidate)
        self.pairs[current.symbol] = updated
        if self.db:
            self.db.save_pair(updated)

    def get_pair(self, symbol: str) -> PairSettings:
        normalized = symbol.upper()
        if normalized not in self.pairs:
            raise Exception(f"Pair {normalized} does not exist")
        return self.pairs[normalized]

    def get_active_pairs(self) -> List[PairSettings]:
        return [pair for pair in self.pairs.values() if pair.enabled]

    def get_all_pairs(self) -> List[PairSettings]:
        return list(self.pairs.values())

    def pair_exists(self, symbol: str) -> bool:
        return symbol.upper() in self.pairs

    def validate_risk_for_small_account(self, balance: float) -> None:
        if balance <= 0:
            raise Exception("Balance must be positive")

        for pair in self.pairs.values():
            if balance < 20:
                if pair.leverage > 5:
                    raise Exception(
                        f"{pair.symbol}: leverage {pair.leverage} exceeds max 5 for balance < 20 USDT"
                    )
                if pair.stop_loss_pct > 1.5:
                    raise Exception(
                        f"{pair.symbol}: stop loss {pair.stop_loss_pct}% exceeds max 1.5% for balance < 20 USDT"
                    )
            elif balance < 50:
                if pair.leverage > 10:
                    raise Exception(
                        f"{pair.symbol}: leverage {pair.leverage} exceeds max 10 for balance < 50 USDT"
                    )
                if pair.stop_loss_pct > 2:
                    raise Exception(
                        f"{pair.symbol}: stop loss {pair.stop_loss_pct}% exceeds max 2% for balance < 50 USDT"
                    )

    def _load_pairs_from_db(self) -> None:
        if not self.db:
            return

        loaded_pairs = self.db.load_pairs()
        for settings in loaded_pairs:
            try:
                validated = self._validated_settings(settings)
                self.pairs[validated.symbol] = validated
            except Exception as exc:
                self.db.log("WARNING", f"Skipped invalid pair from DB ({settings.symbol}): {exc}")

    def _validated_settings(self, settings: PairSettings) -> PairSettings:
        symbol = settings.symbol.upper()
        if settings.leverage > 20:
            raise Exception("Leverage cannot exceed 20")
        if not (0.1 <= settings.take_profit_pct <= 5):
            raise Exception("take_profit_pct must be in 0.1-5 (%) range")
        if not (0.1 <= settings.stop_loss_pct <= 3):
            raise Exception("stop_loss_pct must be in 0.1-3 (%) range")
        if settings.auto_cancel_seconds < 5:
            raise Exception("auto_cancel_seconds must be at least 5")

        default_lev = getattr(self.config, "default_leverage", None)
        if default_lev is None:
            default_lev = getattr(self.config, "DEFAULT_LEVERAGE", 5)

        if settings.leverage > default_lev * 2:
            warnings.warn(
                f"{symbol}: leverage {settings.leverage} is above 2x default leverage ({default_lev})",
                stacklevel=2,
            )

        return PairSettings(
            symbol=symbol,
            leverage=settings.leverage,
            take_profit_pct=settings.take_profit_pct,
            stop_loss_pct=settings.stop_loss_pct,
            auto_cancel_seconds=settings.auto_cancel_seconds,
            enabled=settings.enabled,
        )
