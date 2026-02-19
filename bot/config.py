from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class BotConfig:
    api_key: str
    api_secret: str
    base_url: str
    default_leverage: int = 5
    max_risk_per_trade: float = 0.02
    max_open_positions: int = 3
    auto_cancel_seconds_default: int = 30

    @classmethod
    def from_env(cls) -> "BotConfig":
        load_dotenv()

        return cls(
            api_key=os.getenv("API_KEY", ""),
            api_secret=os.getenv("API_SECRET", ""),
            base_url=os.getenv("BASE_URL", "https://contract.mexc.com"),
            default_leverage=int(os.getenv("DEFAULT_LEVERAGE", "5")),
            max_risk_per_trade=float(os.getenv("MAX_RISK_PER_TRADE", "0.02")),
            max_open_positions=int(os.getenv("MAX_OPEN_POSITIONS", "3")),
            auto_cancel_seconds_default=int(os.getenv("AUTO_CANCEL_SECONDS_DEFAULT", "30")),
        )

    def validate(self) -> None:
        if not self.api_key or not self.api_secret:
            raise Exception("API_KEY and API_SECRET must be provided")
        if self.max_risk_per_trade > 0.03:
            raise Exception("MAX_RISK_PER_TRADE cannot exceed 0.03")
        if self.default_leverage > 20:
            raise Exception("DEFAULT_LEVERAGE cannot exceed 20")
