from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from services import db_service


st.set_page_config(page_title="回测记录", layout="wide")
db_service.init_db()

st.title("回测记录")

results = db_service.list_backtest_results()
if results.empty:
    st.info("暂无回测记录。")
    st.stop()

display = results.copy()
for column in ["total_return", "annual_return", "max_drawdown", "win_rate"]:
    display[column] = display[column].map(lambda value: f"{value:.2%}")
st.dataframe(display, use_container_width=True, hide_index=True)

result_id = st.selectbox("查看详情", results["id"].tolist())
record = db_service.get_backtest_result(int(result_id))
if record:
    st.subheader(f"{record['strategy_name']} - {record['symbol']}")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("期末资金", f"{record['final_value']:,.2f}")
    col2.metric("总收益率", f"{record['total_return']:.2%}")
    col3.metric("最大回撤", f"{record['max_drawdown']:.2%}")
    col4.metric("交易次数", int(record["trade_count"]))

    equity = record["equity_curve"]
    if not equity.empty:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=equity["datetime"], y=equity["total_value"], name="总资产"))
        fig.update_layout(title="资金曲线", xaxis_title="日期", yaxis_title="资产")
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("交易记录")
    trades = record["trades"]
    if trades.empty:
        st.info("无交易记录。")
    else:
        st.dataframe(trades, use_container_width=True, hide_index=True)
