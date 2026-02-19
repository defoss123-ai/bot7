from dataclasses import dataclass


@dataclass
class PairSettings:
    symbol: str
    leverage: int
    take_profit_pct: float
    stop_loss_pct: float
    auto_cancel_seconds: int
    enabled: bool = True
