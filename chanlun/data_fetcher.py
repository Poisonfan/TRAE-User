# -*- coding: utf-8 -*-
"""
数据获取模块 - 使用 akshare 获取 A 股 K 线数据
"""

import akshare as ak
import pandas as pd
from datetime import datetime, timedelta
import warnings

warnings.filterwarnings("ignore")


def fetch_stock_kline(symbol: str, period: str = "daily", days: int = 300) -> pd.DataFrame:
    """
    获取 A 股 K 线数据

    Args:
        symbol: 股票代码，如 "000001"（平安银行）或 "600519"（贵州茅台）
        period: 周期 "daily" / "weekly" / "monthly"
        days: 获取最近多少天的数据（默认300）

    Returns:
        DataFrame with columns: date, open, high, low, close, volume
    """
    # 获取股票名称映射
    try:
        stock_info = ak.stock_individual_info_em(symbol=symbol)
        name = stock_info[stock_info["item"] == "股票简称"]["value"].values[0]
    except Exception:
        name = symbol

    print(f"  正在获取 {name}({symbol}) {period} K线数据...")

    # 使用东方财富接口获取日K线
    if period == "daily":
        end_date = datetime.now().strftime("%Y%m%d")
        start_date = (datetime.now() - timedelta(days=days)).strftime("%Y%m%d")
        df = ak.stock_zh_a_hist(
            symbol=symbol,
            period="daily",
            start_date=start_date,
            end_date=end_date,
            adjust="qfq",  # 前复权
        )
    elif period == "weekly":
        end_date = datetime.now().strftime("%Y%m%d")
        start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
        df = ak.stock_zh_a_hist(
            symbol=symbol,
            period="weekly",
            start_date=start_date,
            end_date=end_date,
            adjust="qfq",
        )
    elif period == "monthly":
        end_date = datetime.now().strftime("%Y%m%d")
        start_date = (datetime.now() - timedelta(days=days * 4)).strftime("%Y%m%d")
        df = ak.stock_zh_a_hist(
            symbol=symbol,
            period="monthly",
            start_date=start_date,
            end_date=end_date,
            adjust="qfq",
        )
    else:
        raise ValueError(f"不支持的周期: {period}，请使用 daily / weekly / monthly")

    # 标准化列名
    df = df.rename(
        columns={
            "日期": "date",
            "开盘": "open",
            "最高": "high",
            "最低": "low",
            "收盘": "close",
            "成交量": "volume",
            "成交额": "amount",
            "涨跌幅": "pct_change",
        }
    )

    df = df[["date", "open", "high", "low", "close", "volume", "amount"]].copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    print(f"  获取成功：{len(df)} 根K线，范围 {df['date'].iloc[0].strftime('%Y-%m-%d')} ~ {df['date'].iloc[-1].strftime('%Y-%m-%d')}")
    return df, name


def get_stock_list() -> pd.DataFrame:
    """获取沪深 A 股列表"""
    df = ak.stock_zh_a_spot_em()
    return df[["代码", "名称"]]


def search_stock(keyword: str) -> list:
    """搜索股票（按代码或名称模糊匹配）"""
    df = get_stock_list()
    mask = df["代码"].str.contains(keyword) | df["名称"].str.contains(keyword)
    results = df[mask].head(10)
    return list(results[["代码", "名称"]].itertuples(index=False, name=None))
