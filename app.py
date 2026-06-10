from __future__ import annotations

import streamlit as st

from services import db_service
from services.config_service import load_config


st.set_page_config(page_title="个人量化交易系统 MVP", page_icon="📈", layout="wide")
db_service.init_db()
config = load_config()

st.title(config.get("app", {}).get("title", "个人量化交易系统 MVP"))

symbols = db_service.list_symbols()
results = db_service.list_backtest_results()
signals = db_service.list_latest_signal_batch()

col1, col2, col3, col4 = st.columns(4)
col1.metric("证券数量", len(symbols))
col2.metric("行情记录", int(symbols["rows"].sum()) if not symbols.empty else 0)
col3.metric("回测次数", len(results))

if not signals.empty:
    buy_count = int((signals["signal"] == "BUY").sum())
    sell_count = int((signals["signal"] == "SELL").sum())
    col4.metric("最新信号", f"买 {buy_count} / 卖 {sell_count}")
elif not results.empty:
    latest = results.iloc[0]
    col4.metric("最近回测收益", f"{latest['total_return']:.2%}")
else:
    col4.metric("最新信号", "-")

st.subheader("最新监控信号")
if signals.empty:
    st.info("还没有信号扫描记录。到“信号监控”页面点击扫描。")
else:
    signal_view = signals.copy()
    signal_view["signal"] = signal_view["signal"].map({"BUY": "买入", "SELL": "卖出", "HOLD": "持有"}).fillna(signal_view["signal"])
    signal_view = signal_view[["scan_time", "symbol", "name", "signal", "signal_date", "close", "reason"]]
    st.dataframe(signal_view, use_container_width=True, hide_index=True)

st.subheader("已导入证券")
if symbols.empty:
    st.info("还没有行情数据。先到“行情数据”页面导入 CSV 或用 AkShare 拉取。")
else:
    st.dataframe(symbols, use_container_width=True, hide_index=True)

st.subheader("最近回测")
if results.empty:
    st.info("还没有回测记录。导入数据后到“策略回测”页面运行双均线回测。")
else:
    view = results.head(10).copy()
    for column in ["total_return", "annual_return", "max_drawdown", "win_rate"]:
        view[column] = view[column].map(lambda value: f"{value:.2%}")
    st.dataframe(view, use_container_width=True, hide_index=True)
