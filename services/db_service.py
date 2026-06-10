from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pandas as pd

from services.config_service import load_config, project_path


def get_db_path() -> Path:
    config = load_config()
    db_path = config.get("database", {}).get("path", "db/quant.db")
    path = project_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS symbols (
                symbol TEXT PRIMARY KEY,
                name TEXT,
                asset_type TEXT NOT NULL,
                source TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS market_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                datetime TEXT NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL,
                amount REAL,
                UNIQUE(symbol, datetime)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS backtest_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                strategy_name TEXT NOT NULL,
                symbol TEXT NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                initial_cash REAL NOT NULL,
                final_value REAL NOT NULL,
                total_return REAL NOT NULL,
                annual_return REAL NOT NULL,
                max_drawdown REAL NOT NULL,
                trade_count INTEGER NOT NULL,
                win_rate REAL NOT NULL,
                params_json TEXT NOT NULL,
                equity_curve_json TEXT NOT NULL,
                trades_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS signal_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_time TEXT DEFAULT CURRENT_TIMESTAMP,
                strategy_name TEXT NOT NULL,
                symbol TEXT NOT NULL,
                name TEXT,
                signal TEXT NOT NULL,
                signal_date TEXT NOT NULL,
                close REAL NOT NULL,
                ma_short REAL,
                ma_long REAL,
                reason TEXT NOT NULL,
                params_json TEXT NOT NULL
            )
            """
        )


def upsert_symbol(symbol: str, name: str, asset_type: str, source: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO symbols(symbol, name, asset_type, source)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                name = excluded.name,
                asset_type = excluded.asset_type,
                source = excluded.source,
                updated_at = CURRENT_TIMESTAMP
            """,
            (symbol, name, asset_type, source),
        )


def save_market_data(symbol: str, data: pd.DataFrame) -> int:
    rows = data[["datetime", "open", "high", "low", "close", "volume", "amount"]].to_dict("records")
    with connect() as conn:
        before = conn.total_changes
        conn.executemany(
            """
            INSERT INTO market_data(symbol, datetime, open, high, low, close, volume, amount)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol, datetime) DO UPDATE SET
                open = excluded.open,
                high = excluded.high,
                low = excluded.low,
                close = excluded.close,
                volume = excluded.volume,
                amount = excluded.amount
            """,
            [
                (
                    symbol,
                    str(row["datetime"]),
                    float(row["open"]),
                    float(row["high"]),
                    float(row["low"]),
                    float(row["close"]),
                    float(row["volume"]),
                    None if pd.isna(row["amount"]) else float(row["amount"]),
                )
                for row in rows
            ],
        )
        return conn.total_changes - before


def list_symbols() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            """
            SELECT
                s.symbol,
                s.name,
                s.asset_type,
                s.source,
                COUNT(m.id) AS rows,
                MIN(m.datetime) AS start_date,
                MAX(m.datetime) AS end_date
            FROM symbols s
            LEFT JOIN market_data m ON m.symbol = s.symbol
            GROUP BY s.symbol, s.name, s.asset_type, s.source
            ORDER BY s.symbol
            """,
            conn,
        )


def load_market_data(symbol: str, start_date: str | None = None, end_date: str | None = None) -> pd.DataFrame:
    query = "SELECT datetime, open, high, low, close, volume, amount FROM market_data WHERE symbol = ?"
    params: list[str] = [symbol]
    if start_date:
        query += " AND datetime >= ?"
        params.append(start_date)
    if end_date:
        query += " AND datetime <= ?"
        params.append(end_date)
    query += " ORDER BY datetime"
    with connect() as conn:
        df = pd.read_sql_query(query, conn, params=params)
    if not df.empty:
        df["datetime"] = pd.to_datetime(df["datetime"])
    return df


def delete_symbol_data(symbol: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM market_data WHERE symbol = ?", (symbol,))
        conn.execute("DELETE FROM symbols WHERE symbol = ?", (symbol,))


def save_backtest_result(result: dict) -> int:
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO backtest_results(
                strategy_name, symbol, start_date, end_date, initial_cash, final_value,
                total_return, annual_return, max_drawdown, trade_count, win_rate,
                params_json, equity_curve_json, trades_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result["strategy_name"],
                result["symbol"],
                result["start_date"],
                result["end_date"],
                result["initial_cash"],
                result["final_value"],
                result["total_return"],
                result["annual_return"],
                result["max_drawdown"],
                result["trade_count"],
                result["win_rate"],
                json.dumps(result["params"], ensure_ascii=False),
                result["equity_curve"].to_json(orient="records", force_ascii=False, date_format="iso"),
                result["trades"].to_json(orient="records", force_ascii=False, date_format="iso"),
            ),
        )
        return int(cursor.lastrowid)


def list_backtest_results() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            """
            SELECT id, created_at, strategy_name, symbol, start_date, end_date,
                   initial_cash, final_value, total_return, annual_return,
                   max_drawdown, trade_count, win_rate, params_json
            FROM backtest_results
            ORDER BY id DESC
            """,
            conn,
        )


def get_backtest_result(result_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM backtest_results WHERE id = ?", (result_id,)).fetchone()
    if row is None:
        return None
    record = dict(row)
    record["params"] = json.loads(record["params_json"])
    record["equity_curve"] = pd.read_json(record["equity_curve_json"], orient="records")
    record["trades"] = pd.read_json(record["trades_json"], orient="records")
    return record


def save_signal_results(results: list[dict]) -> int:
    if not results:
        return 0
    with connect() as conn:
        before = conn.total_changes
        conn.executemany(
            """
            INSERT INTO signal_results(
                scan_time, strategy_name, symbol, name, signal, signal_date,
                close, ma_short, ma_long, reason, params_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    row["scan_time"],
                    row["strategy_name"],
                    row["symbol"],
                    row.get("name"),
                    row["signal"],
                    row["signal_date"],
                    row["close"],
                    row.get("ma_short"),
                    row.get("ma_long"),
                    row["reason"],
                    json.dumps(row["params"], ensure_ascii=False),
                )
                for row in results
            ],
        )
        return conn.total_changes - before


def list_signal_results(limit: int = 200) -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            """
            SELECT id, scan_time, strategy_name, symbol, name, signal, signal_date,
                   close, ma_short, ma_long, reason, params_json
            FROM signal_results
            ORDER BY id DESC
            LIMIT ?
            """,
            conn,
            params=(limit,),
        )


def list_latest_signal_batch() -> pd.DataFrame:
    with connect() as conn:
        latest = conn.execute("SELECT MAX(scan_time) AS scan_time FROM signal_results").fetchone()
        if latest is None or latest["scan_time"] is None:
            return pd.DataFrame()
        return pd.read_sql_query(
            """
            SELECT id, scan_time, strategy_name, symbol, name, signal, signal_date,
                   close, ma_short, ma_long, reason, params_json
            FROM signal_results
            WHERE scan_time = ?
            ORDER BY
                CASE signal WHEN 'BUY' THEN 1 WHEN 'SELL' THEN 2 ELSE 3 END,
                symbol
            """,
            conn,
            params=(latest["scan_time"],),
        )
