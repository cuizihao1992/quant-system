from __future__ import annotations

import json

import streamlit as st

from services import db_service
from services.config_service import load_config
from services.signal_service import SignalScanParams, scan_ma_cross_signals


st.set_page_config(page_title="信号监控", layout="wide")
db_service.init_db()
config = load_config()
defaults = config.get("defaults", {})

st.title("信号监控")
st.caption("当前版本按日线数据扫描双均线信号，只提醒，不自动交易。")

symbols = db_service.list_symbols()
if symbols.empty:
    st.info("请先到“行情数据”页面导入或拉取数据。")
    st.stop()

with st.form("signal_scan_form"):
    selected_symbols = st.multiselect(
        "监控标的",
        symbols["symbol"].tolist(),
        default=symbols["symbol"].tolist(),
        help="默认扫描所有已导入标的。个人使用建议先维护 5 到 50 个自选标的。",
    )
    col1, col2, col3 = st.columns(3)
    short_window = col1.number_input("短均线周期", min_value=1, value=int(defaults.get("short_window", 5)), step=1)
    long_window = col2.number_input("长均线周期", min_value=2, value=int(defaults.get("long_window", 20)), step=1)
    lookback_days = col3.number_input("分析最近交易日数量", min_value=30, max_value=1000, value=250, step=10)
    submitted = st.form_submit_button("扫描信号")

if submitted:
    if not selected_symbols:
        st.error("请至少选择一个标的。")
    elif short_window >= long_window:
        st.error("短均线周期必须小于长均线周期。")
    else:
        try:
            scan = scan_ma_cross_signals(
                SignalScanParams(
                    short_window=int(short_window),
                    long_window=int(long_window),
                    lookback_days=int(lookback_days),
                ),
                symbols=selected_symbols,
            )
            st.success(f"扫描完成：{len(scan)} 个标的。")
        except Exception as exc:
            st.error(f"扫描失败：{exc}")

latest = db_service.list_latest_signal_batch()
st.subheader("最新扫描结果")

if latest.empty:
    st.info("还没有信号扫描记录。点击上方“扫描信号”生成第一批信号。")
else:
    display = latest.copy()
    display["signal"] = display["signal"].map({"BUY": "买入", "SELL": "卖出", "HOLD": "持有"}).fillna(display["signal"])
    display["close"] = display["close"].map(lambda value: f"{value:.3f}")
    display["ma_short"] = display["ma_short"].map(lambda value: "-" if value is None else f"{value:.3f}")
    display["ma_long"] = display["ma_long"].map(lambda value: "-" if value is None else f"{value:.3f}")
    display = display[
        ["scan_time", "symbol", "name", "signal", "signal_date", "close", "ma_short", "ma_long", "reason"]
    ]
    st.dataframe(display, use_container_width=True, hide_index=True)

    buy_count = int((latest["signal"] == "BUY").sum())
    sell_count = int((latest["signal"] == "SELL").sum())
    hold_count = int((latest["signal"] == "HOLD").sum())
    col1, col2, col3 = st.columns(3)
    col1.metric("买入信号", buy_count)
    col2.metric("卖出信号", sell_count)
    col3.metric("持有", hold_count)

st.subheader("历史扫描记录")
history = db_service.list_signal_results(limit=200)
if history.empty:
    st.info("暂无历史扫描记录。")
else:
    history_display = history.copy()
    history_display["signal"] = history_display["signal"].map({"BUY": "买入", "SELL": "卖出", "HOLD": "持有"}).fillna(history_display["signal"])
    history_display["params"] = history_display["params_json"].map(lambda raw: json.loads(raw))
    st.dataframe(
        history_display[
            ["id", "scan_time", "symbol", "name", "signal", "signal_date", "close", "reason", "params"]
        ],
        use_container_width=True,
        hide_index=True,
    )
