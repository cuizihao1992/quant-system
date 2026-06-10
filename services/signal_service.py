from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from services import db_service
from strategies.ma_cross import add_signals


@dataclass(frozen=True)
class SignalScanParams:
    short_window: int
    long_window: int
    lookback_days: int = 250


def _format_signal(signal: str) -> str:
    return {"BUY": "买入", "SELL": "卖出", "HOLD": "持有"}[signal]


def scan_ma_cross_signals(params: SignalScanParams, symbols: list[str] | None = None) -> pd.DataFrame:
    symbol_rows = db_service.list_symbols()
    if symbol_rows.empty:
        return pd.DataFrame()

    if symbols:
        symbol_rows = symbol_rows[symbol_rows["symbol"].isin(symbols)]

    scan_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    results: list[dict] = []

    for symbol_row in symbol_rows.itertuples(index=False):
        data = db_service.load_market_data(symbol_row.symbol)
        if len(data) < params.long_window + 2:
            continue

        recent = data.tail(max(params.lookback_days, params.long_window + 2)).copy()
        signals = add_signals(recent, params.short_window, params.long_window)
        latest = signals.iloc[-1]

        if bool(latest["buy_signal"]):
            signal = "BUY"
            reason = f"{params.short_window}日均线上穿{params.long_window}日均线"
        elif bool(latest["sell_signal"]):
            signal = "SELL"
            reason = f"{params.short_window}日均线下穿{params.long_window}日均线"
        else:
            signal = "HOLD"
            reason = "无新的均线交叉信号"

        results.append(
            {
                "scan_time": scan_time,
                "strategy_name": "双均线策略",
                "symbol": symbol_row.symbol,
                "name": symbol_row.name,
                "signal": signal,
                "signal_label": _format_signal(signal),
                "signal_date": pd.to_datetime(latest["datetime"]).strftime("%Y-%m-%d"),
                "close": float(latest["close"]),
                "ma_short": None if pd.isna(latest["ma_short"]) else float(latest["ma_short"]),
                "ma_long": None if pd.isna(latest["ma_long"]) else float(latest["ma_long"]),
                "reason": reason,
                "params": {
                    "short_window": params.short_window,
                    "long_window": params.long_window,
                    "lookback_days": params.lookback_days,
                },
            }
        )

    db_service.save_signal_results(results)
    return pd.DataFrame(results)
