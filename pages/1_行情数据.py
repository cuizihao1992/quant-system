from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from services import data_service, db_service


st.set_page_config(page_title="行情数据", layout="wide")
db_service.init_db()

st.title("行情数据")

tab_csv, tab_akshare, tab_list = st.tabs(["CSV 导入", "AkShare 拉取", "数据列表"])

with tab_csv:
    st.subheader("导入本地 CSV")
    with st.form("csv_import_form"):
        symbol = st.text_input("证券代码", placeholder="例如 510300 或 600519")
        name = st.text_input("证券名称", placeholder="例如 沪深300ETF")
        asset_type_label = st.selectbox("品种类型", ["ETF", "股票"])
        uploaded = st.file_uploader("CSV 文件", type=["csv"])
        submitted = st.form_submit_button("导入")

    if submitted:
        if not symbol or uploaded is None:
            st.error("请填写证券代码并上传 CSV 文件。")
        else:
            try:
                summary = data_service.import_csv(
                    symbol=symbol,
                    name=name,
                    asset_type="etf" if asset_type_label == "ETF" else "stock",
                    file_content=uploaded.getvalue(),
                )
                st.success(
                    f"导入成功：{summary.symbol}，{summary.rows} 行，"
                    f"{summary.start_date} 至 {summary.end_date}"
                )
            except Exception as exc:
                st.error(f"导入失败：{exc}")

    st.caption("CSV 字段支持：datetime,open,high,low,close,volume，也兼容 AkShare 常见中文列名。")

with tab_akshare:
    st.subheader("从 AkShare 拉取日线")
    with st.form("akshare_fetch_form"):
        symbol = st.text_input("证券代码", placeholder="例如 ETF 510300，股票 600519", key="ak_symbol")
        name = st.text_input("证券名称", placeholder="可不填", key="ak_name")
        asset_type_label = st.selectbox("品种类型", ["ETF", "股票"], key="ak_asset_type")
        source_label = st.selectbox("数据源", ["新浪", "东方财富"], help="东方财富支持更完整的 ETF 复权参数，但网络不稳定时可切换新浪。")
        col1, col2, col3 = st.columns(3)
        start_date = col1.date_input("开始日期", value=date.today() - timedelta(days=365 * 3))
        end_date = col2.date_input("结束日期", value=date.today())
        adjust = col3.selectbox("复权", ["前复权", "不复权", "后复权"])
        submitted = st.form_submit_button("拉取并保存")

    if submitted:
        if not symbol:
            st.error("请填写证券代码。")
        elif start_date > end_date:
            st.error("开始日期不能晚于结束日期。")
        else:
            try:
                summary = data_service.fetch_akshare(
                    symbol=symbol,
                    name=name,
                    asset_type="etf" if asset_type_label == "ETF" else "stock",
                    start_date=start_date.isoformat(),
                    end_date=end_date.isoformat(),
                    adjust=adjust,
                    source="sina" if source_label == "新浪" else "eastmoney",
                )
                st.success(
                    f"拉取成功：{summary.symbol}，{summary.rows} 行，"
                    f"{summary.start_date} 至 {summary.end_date}"
                )
            except Exception as exc:
                st.error(f"拉取失败：{exc}")
    st.caption("新浪源通常更稳定；股票支持复权参数，ETF 以新浪返回的日线为准。东方财富源支持 ETF 复权，但可能受网络代理影响。")

with tab_list:
    st.subheader("已保存数据")
    symbols = db_service.list_symbols()
    if symbols.empty:
        st.info("暂无数据。")
    else:
        st.dataframe(symbols, use_container_width=True, hide_index=True)
        delete_symbol = st.selectbox("选择要删除的数据", symbols["symbol"].tolist())
        if st.button("删除该证券全部数据", type="secondary"):
            db_service.delete_symbol_data(delete_symbol)
            st.success(f"已删除 {delete_symbol} 的行情数据。")
            st.rerun()
