from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import List

from bot.models import PairSettings


class DatabaseManager:
    def __init__(self, db_path: str = "bot.db"):
        self.db_path = db_path
        self._create_tables()

    def _create_tables(self) -> None:
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS pairs (
                        symbol TEXT PRIMARY KEY,
                        leverage INTEGER,
                        take_profit_pct REAL,
                        stop_loss_pct REAL,
                        auto_cancel_seconds INTEGER,
                        enabled INTEGER
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS trades (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        symbol TEXT,
                        direction TEXT,
                        entry_price REAL,
                        quantity REAL,
                        timestamp TEXT,
                        status TEXT
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        level TEXT,
                        message TEXT,
                        timestamp TEXT
                    )
                    """
                )
                conn.commit()
        except Exception as exc:
            print(f"[ERROR] DB table creation failed: {exc}")

    def save_pair(self, settings: PairSettings) -> None:
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO pairs
                    (symbol, leverage, take_profit_pct, stop_loss_pct, auto_cancel_seconds, enabled)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        settings.symbol.upper(),
                        settings.leverage,
                        settings.take_profit_pct,
                        settings.stop_loss_pct,
                        settings.auto_cancel_seconds,
                        1 if settings.enabled else 0,
                    ),
                )
                conn.commit()
        except Exception as exc:
            print(f"[ERROR] DB save_pair failed: {exc}")

    def delete_pair(self, symbol: str) -> None:
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("DELETE FROM pairs WHERE symbol = ?", (symbol.upper(),))
                conn.commit()
        except Exception as exc:
            print(f"[ERROR] DB delete_pair failed: {exc}")

    def load_pairs(self) -> List[PairSettings]:
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT symbol, leverage, take_profit_pct, stop_loss_pct, auto_cancel_seconds, enabled
                    FROM pairs
                    """
                )
                rows = cursor.fetchall()

            pairs: List[PairSettings] = []
            for row in rows:
                pairs.append(
                    PairSettings(
                        symbol=str(row[0]).upper(),
                        leverage=int(row[1]),
                        take_profit_pct=float(row[2]),
                        stop_loss_pct=float(row[3]),
                        auto_cancel_seconds=int(row[4]),
                        enabled=bool(row[5]),
                    )
                )
            return pairs
        except Exception as exc:
            print(f"[ERROR] DB load_pairs failed: {exc}")
            return []

    def log(self, level: str, message: str) -> None:
        normalized = level.upper().strip()
        if normalized not in {"INFO", "WARNING", "ERROR"}:
            normalized = "INFO"

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "INSERT INTO logs (level, message, timestamp) VALUES (?, ?, ?)",
                    (normalized, message, datetime.utcnow().isoformat()),
                )
                conn.commit()
        except Exception as exc:
            print(f"[ERROR] DB log failed: {exc}")

    def save_trade(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        quantity: float,
        status: str,
    ) -> None:
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO trades (symbol, direction, entry_price, quantity, timestamp, status)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        symbol.upper(),
                        direction.upper(),
                        float(entry_price),
                        float(quantity),
                        datetime.utcnow().isoformat(),
                        status,
                    ),
                )
                conn.commit()
        except Exception as exc:
            print(f"[ERROR] DB save_trade failed: {exc}")

    def update_trade_status(self, trade_id: int, status: str) -> None:
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("UPDATE trades SET status = ? WHERE id = ?", (status, int(trade_id)))
                conn.commit()
        except Exception as exc:
            print(f"[ERROR] DB update_trade_status failed: {exc}")
