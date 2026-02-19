from __future__ import annotations


def calculate_position_size(
    balance: float,
    risk_pct: float,
    entry_price: float,
    stop_price: float,
) -> float:
    price_delta = abs(entry_price - stop_price)
    if price_delta <= 0:
        raise Exception("entry_price and stop_price must differ")
    if balance <= 0:
        raise Exception("balance must be positive")
    if risk_pct <= 0:
        raise Exception("risk_pct must be positive")

    risk_amount = balance * risk_pct
    return risk_amount / price_delta


def round_to_step(value: float, step: float) -> float:
    if step <= 0:
        raise Exception("step must be positive")
    return round(value / step) * step


def calculate_tp_sl(
    entry_price: float,
    direction: str,
    tp_pct: float,
    sl_pct: float,
) -> tuple[float, float]:
    if entry_price <= 0:
        raise Exception("entry_price must be positive")

    normalized_direction = direction.upper()
    if normalized_direction == "LONG":
        tp_price = entry_price * (1 + tp_pct)
        sl_price = entry_price * (1 - sl_pct)
    elif normalized_direction == "SHORT":
        tp_price = entry_price * (1 - tp_pct)
        sl_price = entry_price * (1 + sl_pct)
    else:
        raise Exception("direction must be LONG or SHORT")

    return tp_price, sl_price
