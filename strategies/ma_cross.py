from __future__ import annotations

import pandas as pd


def add_signals(data: pd.DataFrame, short_window: int, long_window: int) -> pd.DataFrame:
    if short_window <= 0 or long_window <= 0:
        raise ValueError("均线周期必须大于 0")
    if short_window >= long_window:
        raise ValueError("短均线周期必须小于长均线周期")

    df = data.copy()
    df["ma_short"] = df["close"].rolling(short_window).mean()
    df["ma_long"] = df["close"].rolling(long_window).mean()
    df["signal"] = 0
    ready = df["ma_long"].notna()
    df.loc[ready & (df["ma_short"] > df["ma_long"]), "signal"] = 1
    df["prev_signal"] = df["signal"].shift(1).fillna(0)
    df["buy_signal"] = (df["signal"] == 1) & (df["prev_signal"] == 0)
    df["sell_signal"] = (df["signal"] == 0) & (df["prev_signal"] == 1)
    return df
