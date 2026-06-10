from __future__ import annotations

import streamlit as st

from services.config_service import CONFIG_PATH, load_config


st.set_page_config(page_title="系统设置", layout="wide")

st.title("系统设置")

config = load_config()
st.subheader("当前配置")
st.json(config)

st.subheader("数据格式")
st.code(
    """datetime,open,high,low,close,volume
2024-01-02,3.912,3.945,3.889,3.931,123456789""",
    language="csv",
)

st.caption(f"配置文件位置：{CONFIG_PATH}")
