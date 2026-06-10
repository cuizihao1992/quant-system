from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from services import db_service
from strategies.ma_cross import add_signals


@dataclass(frozen=True)
class BacktestParams:
    symbol: str
    start_date: str
    end_date: str
    initial_cash: float
    commission_rate: float
    position_pct: float
    short_window: int
    long_window: int


def run_ma_cross_backtest(params: BacktestParams) -> dict:
    data = db_service.load_market_data(params.symbol, params.start_date, params.end_date)
    if len(data) < params.long_window + 2:
        raise ValueError("行情数据太少，无法完成当前均线参数的回测")

    data = add_signals(data, params.short_window, params.long_window)
    cash = float(params.initial_cash)
    shares = 0
    position_cost = 0.0
    open_trade: dict | None = None
    equity_rows = []
    trades = []

    for row in data.itertuples(index=False):
        date = pd.to_datetime(row.datetime)
        price = float(row.close)

        if bool(row.buy_signal) and shares == 0:
            invest_cash = cash * params.position_pct
            buy_shares = int(invest_cash // (price * (1 + params.commission_rate)))
            if buy_shares > 0:
                gross = buy_shares * price
                fee = gross * params.commission_rate
                cash -= gross + fee
                shares = buy_shares
                position_cost = gross + fee
                open_trade = {
                    "buy_date": date,
                    "buy_price": price,
                    "quantity": buy_shares,
                    "buy_fee": fee,
                }

        elif bool(row.sell_signal) and shares > 0:
            gross = shares * price
            fee = gross * params.commission_rate
            cash += gross - fee
            pnl = gross - fee - position_cost
            if open_trade:
                trades.append(
                    {
                        **open_trade,
                        "sell_date": date,
                        "sell_price": price,
                        "sell_fee": fee,
                        "pnl": pnl,
                        "return_pct": pnl / position_cost if position_cost else 0.0,
                    }
                )
            shares = 0
            position_cost = 0.0
            open_trade = None

        market_value = shares * price
        total_value = cash + market_value
        equity_rows.append(
            {
                "datetime": date,
                "close": price,
                "cash": cash,
                "position_value": market_value,
                "total_value": total_value,
                "ma_short": None if pd.isna(row.ma_short) else float(row.ma_short),
                "ma_long": None if pd.isna(row.ma_long) else float(row.ma_long),
            }
        )

    equity_curve = pd.DataFrame(equity_rows)
    trades_df = pd.DataFrame(trades)
    final_value = float(equity_curve["total_value"].iloc[-1])
    total_return = final_value / params.initial_cash - 1

    days = max((equity_curve["datetime"].iloc[-1] - equity_curve["datetime"].iloc[0]).days, 1)
    annual_return = (1 + total_return) ** (365 / days) - 1
    running_max = equity_curve["total_value"].cummax()
    drawdown = equity_curve["total_value"] / running_max - 1
    equity_curve["drawdown"] = drawdown
    max_drawdown = float(drawdown.min())

    trade_count = len(trades_df)
    win_rate = float((trades_df["pnl"] > 0).mean()) if trade_count else 0.0

    return {
        "strategy_name": "双均线策略",
        "symbol": params.symbol,
        "start_date": params.start_date,
        "end_date": params.end_date,
        "initial_cash": float(params.initial_cash),
        "final_value": final_value,
        "total_return": float(total_return),
        "annual_return": float(annual_return),
        "max_drawdown": max_drawdown,
        "trade_count": trade_count,
        "win_rate": win_rate,
        "params": {
            "short_window": params.short_window,
            "long_window": params.long_window,
            "commission_rate": params.commission_rate,
            "position_pct": params.position_pct,
        },
        "equity_curve": equity_curve,
        "trades": trades_df,
    }
