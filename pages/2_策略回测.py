from __future__ import annotations

from datetime import date

import plotly.graph_objects as go
import streamlit as st

from services import db_service
from services.backtest_service import BacktestParams, run_ma_cross_backtest
from services.config_service import load_config


st.set_page_config(page_title="策略回测", layout="wide")
db_service.init_db()
config = load_config()
defaults = config.get("defaults", {})

st.title("策略回测")

symbols = db_service.list_symbols()
if symbols.empty:
    st.info("请先到“行情数据”页面导入或拉取数据。")
    st.stop()

with st.form("backtest_form"):
    symbol = st.selectbox("证券代码", symbols["symbol"].tolist())
    selected = symbols[symbols["symbol"] == symbol].iloc[0]
    col1, col2 = st.columns(2)
    start_date = col1.date_input("开始日期", value=date.fromisoformat(str(selected["start_date"])))
    end_date = col2.date_input("结束日期", value=date.fromisoformat(str(selected["end_date"])))

    col3, col4, col5 = st.columns(3)
    initial_cash = col3.number_input("初始资金", min_value=1000.0, value=float(defaults.get("initial_cash", 100000)), step=10000.0)
    commission_rate = col4.number_input("手续费率", min_value=0.0, max_value=0.01, value=float(defaults.get("commission_rate", 0.0003)), format="%.5f")
    position_pct = col5.number_input("买入仓位比例", min_value=0.1, max_value=1.0, value=float(defaults.get("position_pct", 0.95)), step=0.05)

    col6, col7 = st.columns(2)
    short_window = col6.number_input("短均线周期", min_value=1, value=int(defaults.get("short_window", 5)), step=1)
    long_window = col7.number_input("长均线周期", min_value=2, value=int(defaults.get("long_window", 20)), step=1)
    submitted = st.form_submit_button("运行回测")

if submitted:
    try:
        result = run_ma_cross_backtest(
            BacktestParams(
                symbol=symbol,
                start_date=start_date.isoformat(),
                end_date=end_date.isoformat(),
                initial_cash=initial_cash,
                commission_rate=commission_rate,
                position_pct=position_pct,
                short_window=int(short_window),
                long_window=int(long_window),
            )
        )
        result_id = db_service.save_backtest_result(result)
        st.success(f"回测完成，记录 ID：{result_id}")

        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("期末资金", f"{result['final_value']:,.2f}")
        col2.metric("总收益率", f"{result['total_return']:.2%}")
        col3.metric("年化收益率", f"{result['annual_return']:.2%}")
        col4.metric("最大回撤", f"{result['max_drawdown']:.2%}")
        col5.metric("胜率", f"{result['win_rate']:.2%}")

        equity = result["equity_curve"]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=equity["datetime"], y=equity["total_value"], name="总资产"))
        fig.update_layout(title="资金曲线", xaxis_title="日期", yaxis_title="资产")
        st.plotly_chart(fig, use_container_width=True)

        fig_dd = go.Figure()
        fig_dd.add_trace(go.Scatter(x=equity["datetime"], y=equity["drawdown"], name="回撤", fill="tozeroy"))
        fig_dd.update_layout(title="回撤曲线", xaxis_title="日期", yaxis_tickformat=".0%")
        st.plotly_chart(fig_dd, use_container_width=True)

        st.subheader("交易记录")
        trades = result["trades"]
        if trades.empty:
            st.info("本次回测没有产生完整买卖交易。")
        else:
            st.dataframe(trades, use_container_width=True, hide_index=True)
    except Exception as exc:
        st.error(f"回测失败：{exc}")
