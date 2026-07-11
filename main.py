# -*- coding: utf-8 -*-
"""
缠论分析系统 - CLI 入口

用法：
  python main.py 000001              # 分析平安银行日线
  python main.py 600519 --weekly     # 分析贵州茅台周线
  python main.py 300750 --days 500  # 分析宁德时代，获取500天数据
  python main.py --search 茅台      # 搜索股票
"""

import argparse
import sys
import os

# 确保可以导入 chanlun 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from chanlun.data_fetcher import fetch_stock_kline, search_stock
from chanlun.engine import ChanlunEngine
from chanlun.report import format_report, format_table


def generate_demo_data(symbol: str = "DEMO", days: int = 200) -> tuple:
    """生成模拟K线数据用于离线演示"""
    np.random.seed(hash(symbol) % 2**31)
    dates = pd.date_range(end="2026-07-10", periods=days, freq="B")

    # 模拟缠论走势：下跌 → 盘整（中枢）→ 上涨 → 背驰 → 回调
    phase1 = days // 5      # 下跌
    phase2 = days // 3      # 盘整/中枢
    phase3 = days - phase1 - phase2  # 上涨+背驰

    prices = [20.0]
    for i in range(1, days):
        if i < phase1:
            # 下跌
            change = np.random.normal(-0.015, 0.03)
        elif i < phase1 + phase2:
            # 震荡盘整
            change = np.random.normal(0.001, 0.015)
        else:
            # 上涨（力度递减模拟背驰）
            progress = (i - phase1 - phase2) / max(phase3, 1)
            change = np.random.normal(0.012 * (1 - progress * 0.8), 0.025)

        price = prices[-1] * (1 + change)
        price = max(price, 5.0)
        prices.append(round(price, 2))

    closes = np.array(prices)
    highs = closes * (1 + np.abs(np.random.normal(0.008, 0.008, days)))
    lows = closes * (1 - np.abs(np.random.normal(0.008, 0.008, days)))
    opens = closes * (1 + np.random.normal(0, 0.005, days))
    volumes = np.random.randint(50000, 500000, days).astype(float)
    amounts = volumes * closes * 100

    df = pd.DataFrame({
        "date": dates,
        "open": np.round(opens, 2),
        "high": np.round(highs, 2),
        "low": np.round(lows, 2),
        "close": np.round(closes, 2),
        "volume": volumes,
        "amount": amounts,
    })
    return df, f"{symbol}(模拟数据)"


def parse_args():
    parser = argparse.ArgumentParser(
        description="缠论分析系统 - Chanlun Trading System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python main.py 000001              分析平安银行日线
  python main.py 600519 --weekly     分析贵州茅台周线
  python main.py 300750 --days 500  分析宁德时代（500天）
  python main.py --search 茅台      搜索包含"茅台"的股票
  python main.py --list             列出最近分析过的示例
        """,
    )
    parser.add_argument("symbol", nargs="?", default=None, help="股票代码，如 000001")
    parser.add_argument("--period", "-p", default="daily", choices=["daily", "weekly", "monthly"],
                        help="K线周期（默认日线）")
    parser.add_argument("--days", "-d", type=int, default=300, help="获取最近多少天数据（默认300）")
    parser.add_argument("--mode", "-m", default="structure_proxy",
                        choices=["strict_chanlun", "structure_proxy", "proxy_research"],
                        help="定义模式（默认 structure_proxy）")
    parser.add_argument("--search", "-s", default=None, help="搜索股票（按代码或名称）")
    parser.add_argument("--output", "-o", default=None, help="输出到文件（如 report.txt）")
    parser.add_argument("--no-report", action="store_true", help="只显示简洁表格，不显示完整报告")
    parser.add_argument("--demo", action="store_true", help="使用模拟数据演示（无需网络）")
    return parser.parse_args()


def main():
    args = parse_args()

    print()
    print("=" * 60)
    print("  缠论分析系统 Chanlun Trading System v1.0")
    print("  ⚠️ 仅供技术研究与学习，不构成投资建议")
    print("=" * 60)

    # 搜索模式
    if args.search:
        print(f"\n搜索包含 '{args.search}' 的股票...")
        try:
            results = search_stock(args.search)
            if results:
                print(f"\n  找到 {len(results)} 个结果：")
                print(f"  {'代码':<10} {'名称':<20}")
                print(f"  {'-'*30}")
                for code, name in results:
                    print(f"  {code:<10} {name:<20}")
            else:
                print("  未找到匹配的股票")
        except Exception as e:
            print(f"  搜索失败：{e}")
        return

    # 分析模式
    if not args.symbol and not args.demo:
        print("\n请提供股票代码。用法：python main.py <股票代码>")
        print("示例：python main.py 000001")
        print("搜索股票：python main.py --search 茅台")
        print("离线演示：python main.py --demo")
        return

    # 演示模式或真实数据
    period = args.period
    symbol = args.symbol or "DEMO"

    if args.demo:
        print(f"\n  [演示模式] 使用模拟数据，标的：{symbol}")
        df, stock_name = generate_demo_data(symbol, days=args.days)
    else:
        # 获取数据
        try:
            df, stock_name = fetch_stock_kline(symbol, period=period, days=args.days)
        except Exception as e:
            print(f"\n  获取数据失败：{e}")
            print("  尝试使用模拟数据演示（添加 --demo 参数）...")
            return

    if df is None or len(df) < 30:
        print("\n  数据不足（至少需要30根K线），请增加 --days 参数。")
        return

    # 运行分析
    engine = ChanlunEngine()
    stats = engine.analyze(df, definition_mode=args.mode)

    last_price = float(df["close"].iloc[-1])

    # 输出报告
    if not args.no_report:
        report = format_report(
            engine=engine,
            stock_name=stock_name,
            stock_code=symbol,
            period=period,
            definition_mode=args.mode,
            last_price=last_price,
        )
        print("\n" + report)

    # 输出表格
    table = format_table(engine)
    print(table)

    # 输出到文件
    if args.output:
        full_report = format_report(
            engine=engine,
            stock_name=stock_name,
            stock_code=symbol,
            period=period,
            definition_mode=args.mode,
            last_price=last_price,
        )
        full_report += "\n\n" + table + "\n"
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(full_report)
        print(f"\n  报告已保存到：{args.output}")

    print()


if __name__ == "__main__":
    main()
