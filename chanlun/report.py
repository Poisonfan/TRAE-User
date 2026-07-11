# -*- coding: utf-8 -*-
"""
报告输出模块 - 将分析结果格式化为可读报告
"""

from typing import List
from .engine import ChanlunEngine, Center, Stroke, Signal


def format_report(
    engine: ChanlunEngine,
    stock_name: str,
    stock_code: str,
    period: str,
    definition_mode: str = "structure_proxy",
    last_price: float = None,
) -> str:
    """生成缠论分析报告"""
    lines = []
    sep = "=" * 60

    lines.append(sep)
    lines.append(f"  缠论结构分析报告")
    lines.append(f"  标的：{stock_name}（{stock_code}）  周期：{period}")
    lines.append(sep)
    lines.append("")
    lines.append(f"  ⚠️ 免责声明：仅供技术研究与学习，不构成投资建议。")
    lines.append(f"  定义模式：{definition_mode}（结构代理，非严格原文定义）")
    lines.append(f"  近似损失：日线代理无法验证低级别触发结构")
    lines.append("")

    # --- 自检门 ---
    lines.append("-" * 40)
    lines.append("  【自检门】")
    lines.append(f"  level_gate:  trade={period} / confirm=未设置 / trigger=未设置")
    lines.append(f"  structure_gate: K线{engine.klines}根 → 包含处理{len(engine.processed_klines)}根 → 分型{len(engine.fractals)}个 → 笔{len(engine.strokes)}笔")
    lines.append(f"  centers_found: {len(engine.centers)} 个中枢")
    lines.append("")

    # --- 中枢 ---
    lines.append("-" * 40)
    lines.append("  【中枢识别】")
    if not engine.centers:
        lines.append("  未识别到有效中枢（至少3笔重叠才成中枢）")
    else:
        for idx, center in enumerate(engine.centers[-3:], 1):  # 最多显示最近3个
            lines.append(f"  中枢{idx}：{center.start_date} ~ {center.end_date}")
            lines.append(f"    zg（上沿）= {center.zg:.2f}")
            lines.append(f"    zd（下沿）= {center.zd:.2f}")
            lines.append(f"    gg（最高）= {center.gg:.2f}")
            lines.append(f"    dd（最低）= {center.dd:.2f}")
            lines.append(f"    高度 = {center.height:.2f}")
            lines.append(f"    构成笔数 = {len(center.component_strokes)}")
    lines.append("")

    # --- 当前状态 ---
    lines.append("-" * 40)
    lines.append("  【当前状态】")
    if last_price:
        state = engine.get_current_state(last_price)
        state_names = {
            "uptrend": "上涨趋势",
            "downtrend": "下跌趋势",
            "center_oscillation": "中枢震荡",
            "center_breakout": "中枢突破（待确认）",
            "untradable_unclear": "不明/不可交易",
        }
        name = state_names.get(state["state"], state["state"])
        lines.append(f"  状态：{name}")
        lines.append(f"  {state['description']}")
    else:
        lines.append("  价格数据缺失，无法判断当前状态")
    lines.append("")

    # --- 笔列表 ---
    lines.append("-" * 40)
    lines.append("  【笔序列】（最近10笔）")
    recent_strokes = engine.strokes[-10:] if engine.strokes else []
    for i, s in enumerate(recent_strokes, 1):
        arrow = "↑" if s.direction.value == "上" else "↓"
        pct = ((s.end_price - s.start_price) / abs(s.start_price)) * 100 if s.start_price != 0 else 0
        lines.append(f"  第{i}笔 {arrow} {s.start_date} ~ {s.end_date}  "
                      f"{s.start_price:.2f} → {s.end_price:.2f}  ({pct:+.1f}%)  {s.bars}根K线")
    lines.append("")

    # --- 买卖信号 ---
    lines.append("-" * 40)
    lines.append("  【买卖点信号】")
    if not engine.signals:
        lines.append("  未检测到三类买卖点信号")
    else:
        # 按日期排序
        sorted_signals = sorted(engine.signals, key=lambda s: s.date)
        for sig in sorted_signals:
            icon = "🟢" if "B" in sig.type else "🔴"
            lines.append(f"  {icon} {sig.name}")
            lines.append(f"     日期：{sig.date}  价格：{sig.price:.2f}")
            lines.append(f"     依据：{sig.description}")
            lines.append(f"     {sig.invalidation}")
            lines.append("")

    # --- 动作建议 ---
    lines.append("-" * 40)
    lines.append("  【动作建议】")
    if not engine.signals:
        lines.append("  wait / observe —— 结构不清或无有效信号，等待")
    else:
        last_signal = sorted_signals[-1] if sorted_signals else None
        if last_signal:
            if "B" in last_signal.type:
                if last_signal.type == "1B":
                    lines.append("  buy_probe —— 一类买点为试探区域，需低级别确认，小仓位")
                elif last_signal.type == "2B":
                    lines.append("  buy_confirmed —— 二类买点确认性较高，可正常仓位")
                elif last_signal.type == "3B":
                    lines.append("  buy_confirmed / hold —— 三类买点右侧确认，持有或建仓")
            elif "S" in last_signal.type:
                if last_signal.type == "1S":
                    lines.append("  reduce / sell_exit —— 一类卖点，减仓或离场交易仓")
                elif last_signal.type == "2S":
                    lines.append("  reduce —— 二类卖点，减仓")
                elif last_signal.type == "3S":
                    lines.append("  reduce / sell_exit —— 三类卖点，回避或清仓")
            lines.append(f"  下一观察点：关注 {last_signal.invalidation}")
    lines.append("")

    lines.append(sep)
    lines.append("  缠论存在主观性与失效风险，盈亏自负。")
    lines.append("  本报告由缠论结构代理算法自动生成，非严格原文定义。")
    lines.append(sep)

    return "\n".join(lines)


def format_table(engine: ChanlunEngine) -> str:
    """生成简洁的表格输出"""
    lines = []
    lines.append(f"\n{'='*60}")
    lines.append(f"  信号汇总表")
    lines.append(f"{'='*60}")

    if engine.signals:
        lines.append(f"  {'类型':<6} {'日期':<12} {'价格':<10} {'说明':<30}")
        lines.append(f"  {'-'*58}")
        for sig in sorted(engine.signals, key=lambda s: s.date):
            lines.append(f"  {sig.type:<6} {sig.date:<12} {sig.price:<10.2f} {sig.name}")
    else:
        lines.append("  无信号")

    if engine.centers:
        lines.append(f"\n  {'中枢':<6} {'区间(zd~zg)':<24} {'gg~dd':<24} {'笔数':<6}")
        lines.append(f"  {'-'*60}")
        for i, c in enumerate(engine.centers, 1):
            lines.append(f"  #{i:<5} {c.zd:.2f} ~ {c.zg:.2f}       {c.dd:.2f} ~ {c.gg:.2f}       {len(c.component_strokes)}")

    return "\n".join(lines)
