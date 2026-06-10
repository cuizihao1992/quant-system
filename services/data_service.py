from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Literal

import pandas as pd

from services import db_service


AssetType = Literal["stock", "etf"]


@dataclass(frozen=True)
class ImportSummary:
    symbol: str
    rows: int
    start_date: str
    end_date: str


REQUIRED_COLUMNS = ["datetime", "open", "high", "low", "close", "volume"]


def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def normalize_market_data(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df.columns = [str(col).strip().lower() for col in df.columns]

    rename_map = {
        "date": "datetime",
        "日期": "datetime",
        "开盘": "open",
        "最高": "high",
        "最低": "low",
        "收盘": "close",
        "成交量": "volume",
        "成交额": "amount",
    }
    df = df.rename(columns=rename_map)

    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"缺少必要字段: {', '.join(missing)}")

    df = df[REQUIRED_COLUMNS + (["amount"] if "amount" in df.columns else [])].copy()
    if "amount" not in df.columns:
        df["amount"] = None

    df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
    for column in ["open", "high", "low", "close", "volume", "amount"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.dropna(subset=["datetime", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates(subset=["datetime"], keep="last")
    df = df.sort_values("datetime").reset_index(drop=True)
    df["datetime"] = df["datetime"].dt.strftime("%Y-%m-%d")

    if df.empty:
        raise ValueError("没有有效行情数据")
    if (df[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("价格字段必须大于 0")
    if (df["volume"] < 0).any():
        raise ValueError("成交量不能小于 0")

    return df


def normalize_adjust(adjust: str) -> str:
    value = adjust.strip().lower()
    if value in {"qfq", "front", "forward"} or "前" in adjust:
        return "qfq"
    if value in {"hfq", "back", "backward"} or "后" in adjust:
        return "hfq"
    if value in {"", "none", "no", "raw"} or "不" in adjust:
        return ""
    raise ValueError("复权参数仅支持：不复权、前复权、后复权、none、qfq、hfq")


def import_csv(symbol: str, name: str, asset_type: AssetType, file_content: bytes) -> ImportSummary:
    normalized_symbol = normalize_symbol(symbol)
    raw = pd.read_csv(BytesIO(file_content))
    df = normalize_market_data(raw)
    db_service.upsert_symbol(normalized_symbol, name.strip() or normalized_symbol, asset_type, "CSV")
    db_service.save_market_data(normalized_symbol, df)
    return ImportSummary(
        symbol=normalized_symbol,
        rows=len(df),
        start_date=str(df["datetime"].min()),
        end_date=str(df["datetime"].max()),
    )


def market_prefix(symbol: str) -> str:
    code = normalize_symbol(symbol).split(".")[0]
    if code.startswith(("5", "6", "9")):
        return f"sh{code}"
    return f"sz{code}"


def fetch_akshare(
    symbol: str,
    name: str,
    asset_type: AssetType,
    start_date: str,
    end_date: str,
    adjust: str,
    source: str = "eastmoney",
) -> ImportSummary:
    import akshare as ak

    normalized_symbol = normalize_symbol(symbol)
    query_symbol = normalized_symbol.split(".")[0]
    start = start_date.replace("-", "")
    end = end_date.replace("-", "")
    adjust_arg = normalize_adjust(adjust)

    source_key = source.strip().lower()

    try:
        if source_key == "sina":
            sina_symbol = market_prefix(normalized_symbol)
            if asset_type == "etf":
                raw = ak.fund_etf_hist_sina(symbol=sina_symbol)
            else:
                raw = ak.stock_zh_a_daily(
                    symbol=sina_symbol,
                    start_date=start,
                    end_date=end,
                    adjust=adjust_arg,
                )
        else:
            if asset_type == "etf":
                raw = ak.fund_etf_hist_em(
                    symbol=query_symbol,
                    period="daily",
                    start_date=start,
                    end_date=end,
                    adjust=adjust_arg,
                )
            else:
                raw = ak.stock_zh_a_hist(
                    symbol=query_symbol,
                    period="daily",
                    start_date=start,
                    end_date=end,
                    adjust=adjust_arg,
                )
    except Exception as exc:
        raise RuntimeError("AkShare 数据拉取失败，请切换数据源后重试，或先使用 CSV 导入。") from exc

    df = normalize_market_data(raw)
    if source_key == "sina" and asset_type == "etf":
        df = df[(df["datetime"] >= start_date) & (df["datetime"] <= end_date)].copy()
        if df.empty:
            raise ValueError("新浪 ETF 接口返回的数据不在所选日期范围内")

    source_label = "Sina" if source_key == "sina" else "Eastmoney"
    db_service.upsert_symbol(normalized_symbol, name.strip() or normalized_symbol, asset_type, f"AkShare-{source_label}-{adjust}")
    db_service.save_market_data(normalized_symbol, df)
    return ImportSummary(
        symbol=normalized_symbol,
        rows=len(df),
        start_date=str(df["datetime"].min()),
        end_date=str(df["datetime"].max()),
    )
