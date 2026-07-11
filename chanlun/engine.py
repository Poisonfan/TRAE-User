# -*- coding: utf-8 -*-
"""
缠论核心引擎 - K线包含处理 → 分型识别 → 笔构建 → 线段识别 → 中枢判定
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
from enum import Enum


class FractalType(Enum):
    """分型类型"""
    TOP = "顶分型"
    BOTTOM = "底分型"


class Direction(Enum):
    """方向"""
    UP = "上"
    DOWN = "下"
    UNKNOWN = "未知"


@dataclass
class KLine:
    """单根K线"""
    index: int
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0
    amount: float = 0

    @property
    def body_high(self):
        return max(self.open, self.close)

    @property
    def body_low(self):
        return min(self.open, self.close)

    @property
    def is_up(self):
        return self.close >= self.open

    @property
    def range_high(self):
        return self.high

    @property
    def range_low(self):
        return self.low


@dataclass
class Fractal:
    """分型"""
    type: FractalType
    index: int          # 在处理后的K线序列中的索引
    date: str
    high: float
    low: float
    element_indices: Tuple[int, int, int] = ()  # 三根K线的原始索引


@dataclass
class Stroke:
    """笔"""
    direction: Direction
    start_index: int    # 起始分型索引
    end_index: int      # 结束分型索引
    start_date: str
    end_date: str
    start_price: float
    end_price: float
    high: float
    low: float
    bars: int = 0       # 包含的K线数量


@dataclass
class Center:
    """中枢"""
    start_index: int
    end_index: int
    zg: float            # 中枢上沿
    zd: float            # 中枢下沿
    gg: float            # 构成段的最高点
    dd: float            # 构成段的最低点
    component_strokes: List[int] = field(default_factory=list)  # 构成中枢的笔索引
    start_date: str = ""
    end_date: str = ""

    @property
    def height(self):
        return self.zg - self.zd


@dataclass
class Signal:
    """买卖信号"""
    type: str            # "1B"/"1S"/"2B"/"2S"/"3B"/"3S"
    name: str            # "一类买点" 等
    date: str
    price: float
    index: int
    description: str = ""
    invalidation: str = ""  # 失效条件


class ChanlunEngine:
    """缠论分析引擎"""

    def __init__(self):
        self.klines: List[KLine] = []
        self.processed_klines: List[KLine] = []  # 包含处理后的K线
        self.fractals: List[Fractal] = []
        self.strokes: List[Stroke] = []
        self.segments: List[Stroke] = []  # 线段复用 Stroke 结构
        self.centers: List[Center] = []
        self.signals: List[Signal] = []
        self.macd_hist: List[float] = []

    def load_dataframe(self, df: pd.DataFrame):
        """从 DataFrame 加载K线数据"""
        self.klines = []
        for i, row in df.iterrows():
            kl = KLine(
                index=i,
                date=str(row["date"])[:10],
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row.get("volume", 0)),
                amount=float(row.get("amount", 0)),
            )
            self.klines.append(kl)

    def compute_macd(self, fast: int = 12, slow: int = 26, signal_period: int = 9):
        """计算 MACD 柱子"""
        if len(self.processed_klines) < slow:
            return
        closes = np.array([k.close for k in self.processed_klines])
        ema_fast = self._ema(closes, fast)
        ema_slow = self._ema(closes, slow)
        dif = ema_fast - ema_slow
        dea = self._ema(dif, signal_period)
        self.macd_hist = list(2 * (dif - dea))

    @staticmethod
    def _ema(data, period):
        ema = np.zeros_like(data, dtype=float)
        ema[0] = data[0]
        k = 2 / (period + 1)
        for i in range(1, len(data)):
            ema[i] = data[i] * k + ema[i - 1] * (1 - k)
        return ema

    def process_inclusion(self):
        """
        K线包含处理
        包含关系：一根K线的高低区间完全被相邻K线包住或包住相邻K线
        """
        if len(self.klines) < 3:
            self.processed_klines = self.klines[:]
            return

        self.processed_klines = [self.klines[0]]
        direction = Direction.UNKNOWN

        for i in range(1, len(self.klines)):
            prev = self.processed_klines[-1]
            curr = self.klines[i]

            # 判断是否有包含关系
            if (prev.high >= curr.high and prev.low <= curr.low) or \
               (curr.high >= prev.high and curr.low <= prev.low):
                # 有包含关系，需要合并
                if direction == Direction.UNKNOWN:
                    # 向前找方向
                    if len(self.processed_klines) >= 2:
                        p_prev = self.processed_klines[-2]
                        if p_prev.close > prev.close:
                            direction = Direction.UP
                        else:
                            direction = Direction.DOWN
                    else:
                        direction = Direction.UP if curr.close >= prev.close else Direction.DOWN

                if direction == Direction.UP:
                    merged = KLine(
                        index=prev.index,
                        date=prev.date,
                        open=prev.open,
                        high=max(prev.high, curr.high),
                        low=max(prev.low, curr.low),
                        close=curr.close,
                        volume=prev.volume + curr.volume,
                        amount=prev.amount + curr.amount,
                    )
                else:
                    merged = KLine(
                        index=prev.index,
                        date=prev.date,
                        open=prev.open,
                        high=min(prev.high, curr.high),
                        low=min(prev.low, curr.low),
                        close=curr.close,
                        volume=prev.volume + curr.volume,
                        amount=prev.amount + curr.amount,
                    )
                self.processed_klines[-1] = merged
            else:
                # 无包含关系
                if curr.close > prev.close:
                    direction = Direction.UP
                else:
                    direction = Direction.DOWN
                self.processed_klines.append(curr)

    def find_fractals(self):
        """识别顶分型和底分型"""
        self.fractals = []
        n = len(self.processed_klines)
        if n < 3:
            return

        for i in range(1, n - 1):
            left = self.processed_klines[i - 1]
            mid = self.processed_klines[i]
            right = self.processed_klines[i + 1]

            # 顶分型：中间K线高点最高且低点最高
            if mid.high >= left.high and mid.high >= right.high and \
               mid.low >= left.low and mid.low >= right.low:
                self.fractals.append(Fractal(
                    type=FractalType.TOP,
                    index=i,
                    date=mid.date,
                    high=mid.high,
                    low=mid.low,
                    element_indices=(left.index, mid.index, right.index),
                ))

            # 底分型：中间K线低点最低且高点最低
            elif mid.low <= left.low and mid.low <= right.low and \
                 mid.high <= left.high and mid.high <= right.high:
                self.fractals.append(Fractal(
                    type=FractalType.BOTTOM,
                    index=i,
                    date=mid.date,
                    high=mid.high,
                    low=mid.low,
                    element_indices=(left.index, mid.index, right.index),
                ))

    def build_strokes(self, min_bars: int = 4):
        """
        构建笔
        连接交替的顶底分型，要求分型之间有足够的K线间隔
        """
        self.strokes = []
        if len(self.fractals) < 2:
            return

        # 过滤太近的分型：合并连续同类型分型，保留更极端的
        filtered_fractals = []
        for f in self.fractals:
            if filtered_fractals and filtered_fractals[-1].type == f.type:
                if f.type == FractalType.TOP and f.high > filtered_fractals[-1].high:
                    filtered_fractals[-1] = f
                elif f.type == FractalType.BOTTOM and f.low < filtered_fractals[-1].low:
                    filtered_fractals[-1] = f
            else:
                filtered_fractals.append(f)

        # 构建笔：交替顶底分型，要求最小间隔
        for i in range(1, len(filtered_fractals)):
            prev_f = filtered_fractals[i - 1]
            curr_f = filtered_fractals[i]

            # 必须是顶底交替
            if prev_f.type == curr_f.type:
                continue

            # 检查最小间隔
            gap = abs(curr_f.index - prev_f.index)
            if gap < min_bars:
                continue

            if prev_f.type == FractalType.BOTTOM:
                direction = Direction.UP
                start_price = prev_f.low
                end_price = curr_f.high
            else:
                direction = Direction.DOWN
                start_price = prev_f.high
                end_price = curr_f.low

            high = max(start_price, end_price)
            low = min(start_price, end_price)

            stroke = Stroke(
                direction=direction,
                start_index=prev_f.index,
                end_index=curr_f.index,
                start_date=prev_f.date,
                end_date=curr_f.date,
                start_price=start_price,
                end_price=end_price,
                high=high,
                low=low,
                bars=gap + 1,
            )
            self.strokes.append(stroke)

    def find_centers(self, min_components: int = 3):
        """
        识别中枢
        至少连续 min_components 笔（或线段）的价格重叠区域
        """
        self.centers = []
        if len(self.strokes) < min_components:
            return

        i = 0
        while i <= len(self.strokes) - min_components:
            # 取连续3笔（或更多）判断重叠
            window = min(min_components, len(self.strokes) - i)
            while window <= len(self.strokes) - i:
                strokes_in_window = self.strokes[i:i + window]
                highs = [s.high for s in strokes_in_window]
                lows = [s.low for s in strokes_in_window]
                zg = min(highs)
                zd = max(lows)

                if zd <= zg:  # 有效重叠
                    gg = max(highs)
                    dd = min(lows)

                    # 尝试扩展中枢
                    end_idx = i + window
                    while end_idx < len(self.strokes):
                        s = self.strokes[end_idx]
                        new_zg = min(zg, s.high)
                        new_zd = max(zd, s.low)
                        if new_zd <= new_zg:
                            zg = new_zg
                            zd = new_zd
                            gg = max(gg, s.high)
                            dd = min(dd, s.low)
                            end_idx += 1
                        else:
                            break

                    center = Center(
                        start_index=self.strokes[i].start_index,
                        end_index=self.strokes[end_idx - 1].end_index,
                        zg=zg,
                        zd=zd,
                        gg=gg,
                        dd=dd,
                        component_strokes=list(range(i, end_idx)),
                        start_date=self.strokes[i].start_date,
                        end_date=self.strokes[end_idx - 1].end_date,
                    )
                    self.centers.append(center)
                    i = end_idx  # 跳过已使用的中枢成分
                    break
                else:
                    window += 1
            else:
                i += 1

    def detect_divergence(self, stroke_a: Stroke, stroke_b: Stroke) -> dict:
        """
        判断两段走势之间的背驰
        比较价格幅度、MACD面积等
        """
        result = {"has_divergence": False, "type": None, "details": ""}

        if stroke_a.direction != stroke_b.direction:
            return result

        # 比较价格幅度
        price_range_a = abs(stroke_a.end_price - stroke_a.start_price)
        price_range_b = abs(stroke_b.end_price - stroke_b.start_price)

        # 比较 MACD 面积（简化）
        if self.macd_hist and len(self.macd_hist) > max(stroke_a.end_index, stroke_b.end_index):
            macd_area_a = sum(
                abs(self.macd_hist[j])
                for j in range(min(stroke_a.start_index, stroke_a.end_index),
                               max(stroke_a.start_index, stroke_a.end_index) + 1)
                if 0 <= j < len(self.macd_hist)
            )
            macd_area_b = sum(
                abs(self.macd_hist[j])
                for j in range(min(stroke_b.start_index, stroke_b.end_index),
                               max(stroke_b.start_index, stroke_b.end_index) + 1)
                if 0 <= j < len(self.macd_hist)
            )
        else:
            macd_area_a = price_range_a  # 退化到价格比较
            macd_area_b = price_range_b

        # 背驰判断
        if stroke_a.direction == Direction.UP:
            if price_range_b < price_range_a and macd_area_b < macd_area_a:
                result = {
                    "has_divergence": True,
                    "type": "顶背离",
                    "details": f"上涨段B({price_range_b:.2f})力度弱于A({price_range_a:.2f})，MACD面积缩减",
                }
        else:
            if price_range_b < price_range_a and macd_area_b < macd_area_a:
                result = {
                    "has_divergence": True,
                    "type": "底背离",
                    "details": f"下跌段B({price_range_b:.2f})力度弱于A({price_range_a:.2f})，MACD面积缩减",
                }

        return result

    def detect_buy_sell_signals(self):
        """
        检测三类买卖点
        """
        self.signals = []
        if len(self.strokes) < 3 or len(self.centers) == 0:
            return

        for center in self.centers:
            center_end_idx = center.end_index

            # 获取中枢之后的笔
            post_strokes = [s for s in self.strokes if s.start_index >= center.start_index]

            for i, stroke in enumerate(self.strokes):
                # --- 一买/一卖检测：趋势背驰 ---
                if i >= 2:
                    prev_prev = self.strokes[i - 2]
                    prev = self.strokes[i - 1]
                    curr = self.strokes[i]

                    # 只检查同方向的交替走势
                    if curr.direction == Direction.DOWN and prev_prev.direction == Direction.DOWN:
                        div = self.detect_divergence(prev_prev, curr)
                        if div["has_divergence"]:
                            signal = Signal(
                                type="1B",
                                name="一类买点（趋势底背离）",
                                date=curr.end_date,
                                price=curr.low,
                                index=curr.end_index,
                                description=f"下跌趋势末端背驰：{div['details']}",
                                invalidation=f"失效条件：价格跌破 {curr.low:.2f}",
                            )
                            self.signals.append(signal)

                    elif curr.direction == Direction.UP and prev_prev.direction == Direction.UP:
                        div = self.detect_divergence(prev_prev, curr)
                        if div["has_divergence"]:
                            signal = Signal(
                                type="1S",
                                name="一类卖点（趋势顶背离）",
                                date=curr.end_date,
                                price=curr.high,
                                index=curr.end_index,
                                description=f"上涨趋势末端背驰：{div['details']}",
                                invalidation=f"失效条件：价格突破 {curr.high:.2f}",
                            )
                            self.signals.append(signal)

                # --- 三买/三卖检测：中枢离开+不回 ---
                if stroke.start_index >= center.start_index and stroke.end_index <= center.end_index + 20:
                    # 三买：向上离开中枢后回抽不回中枢
                    if stroke.direction == Direction.UP and stroke.low > center.zg:
                        # 检查是否已经从上面回抽过
                        for j in range(i + 1, min(i + 3, len(self.strokes))):
                            pullback = self.strokes[j]
                            if pullback.direction == Direction.DOWN and pullback.low > center.zg:
                                signal = Signal(
                                    type="3B",
                                    name="三类买点（离开中枢不回）",
                                    date=pullback.end_date,
                                    price=pullback.low,
                                    index=pullback.end_index,
                                    description=f"价格离开中枢({center.zg:.2f})上方，回抽低点 {pullback.low:.2f} 未回中枢",
                                    invalidation=f"失效条件：价格跌破中枢上沿 {center.zg:.2f}",
                                )
                                self.signals.append(signal)
                                break

                    # 三卖：向下离开中枢后反弹不回中枢
                    elif stroke.direction == Direction.DOWN and stroke.high < center.zd:
                        for j in range(i + 1, min(i + 3, len(self.strokes))):
                            rebound = self.strokes[j]
                            if rebound.direction == Direction.UP and rebound.high < center.zd:
                                signal = Signal(
                                    type="3S",
                                    name="三类卖点（离开中枢不回）",
                                    date=rebound.end_date,
                                    price=rebound.high,
                                    index=rebound.end_index,
                                    description=f"价格离开中枢({center.zd:.2f})下方，反弹高点 {rebound.high:.2f} 未回中枢",
                                    invalidation=f"失效条件：价格突破中枢下沿 {center.zd:.2f}",
                                )
                                self.signals.append(signal)
                                break

            # --- 二买/二卖检测：一买/一卖后的回抽测试 ---
            for i, sig in enumerate(self.signals):
                if sig.type == "1B":
                    # 找一买之后的回抽
                    for stroke in self.strokes:
                        if stroke.start_index >= sig.index and stroke.direction == Direction.UP:
                            # 一买后上涨段
                            up_end = stroke.end_index
                            up_high = stroke.high
                            # 找之后的下跌回抽
                            for stroke2 in self.strokes:
                                if stroke2.start_index >= up_end and stroke2.direction == Direction.DOWN:
                                    if stroke2.low > sig.price:  # 回抽没有跌破一买低点
                                        signal = Signal(
                                            type="2B",
                                            name="二类买点（一买回测不破）",
                                            date=stroke2.end_date,
                                            price=stroke2.low,
                                            index=stroke2.end_index,
                                            description=f"一类买点后回抽低点 {stroke2.low:.2f} 未跌破一买低点 {sig.price:.2f}",
                                            invalidation=f"失效条件：价格跌破 {sig.price:.2f}",
                                        )
                                        self.signals.append(signal)
                                    break
                            break

                elif sig.type == "1S":
                    for stroke in self.strokes:
                        if stroke.start_index >= sig.index and stroke.direction == Direction.DOWN:
                            down_end = stroke.end_index
                            down_low = stroke.low
                            for stroke2 in self.strokes:
                                if stroke2.start_index >= down_end and stroke2.direction == Direction.UP:
                                    if stroke2.high < sig.price:
                                        signal = Signal(
                                            type="2S",
                                            name="二类卖点（一卖反弹不破）",
                                            date=stroke2.end_date,
                                            price=stroke2.high,
                                            index=stroke2.end_index,
                                            description=f"一类卖点后反弹高点 {stroke2.high:.2f} 未突破一卖高点 {sig.price:.2f}",
                                            invalidation=f"失效条件：价格突破 {sig.price:.2f}",
                                        )
                                        self.signals.append(signal)
                                    break
                            break

        # 去重：按日期+类型去重
        seen = set()
        unique_signals = []
        for sig in self.signals:
            key = (sig.date, sig.type)
            if key not in seen:
                seen.add(key)
                unique_signals.append(sig)
        self.signals = unique_signals

    def analyze(self, df: pd.DataFrame, definition_mode: str = "structure_proxy"):
        """
        完整分析流程
        """
        print(f"\n  [1/6] 加载K线数据 ({len(df)} 根)...")
        self.load_dataframe(df)

        print(f"  [2/6] K线包含处理：{len(self.klines)} → {len(self.processed_klines)} 根")
        self.process_inclusion()

        print(f"  [3/6] 识别分型...")
        self.find_fractals()
        top_count = sum(1 for f in self.fractals if f.type == FractalType.TOP)
        bot_count = sum(1 for f in self.fractals if f.type == FractalType.BOTTOM)
        print(f"         发现 {len(self.fractals)} 个分型（顶:{top_count}, 底:{bot_count}）")

        print(f"  [4/6] 构建笔...")
        self.build_strokes()
        print(f"         形成 {len(self.strokes)} 笔")

        print(f"  [5/6] 计算MACD + 识别中枢...")
        self.compute_macd()
        self.find_centers()
        print(f"         识别 {len(self.centers)} 个中枢")

        print(f"  [6/6] 检测买卖点...")
        self.detect_buy_sell_signals()
        buy_signals = [s for s in self.signals if "B" in s.type]
        sell_signals = [s for s in self.signals if "S" in s.type]
        print(f"         发现 {len(buy_signals)} 个买点信号, {len(sell_signals)} 个卖点信号")

        return {
            "definition_mode": definition_mode,
            "klines": len(self.klines),
            "processed_klines": len(self.processed_klines),
            "fractals": len(self.fractals),
            "strokes": len(self.strokes),
            "centers": len(self.centers),
            "signals": len(self.signals),
        }

    def get_current_state(self, last_price: float) -> dict:
        """判断当前价格相对最新中枢的状态"""
        if not self.centers:
            return {"state": "untradable_unclear", "description": "未识别到有效中枢，结构不明"}

        latest_center = self.centers[-1]

        if last_price > latest_center.gg:
            return {
                "state": "uptrend",
                "description": f"价格({last_price:.2f})在中枢上方(gg={latest_center.gg:.2f})，偏多",
                "center": latest_center,
            }
        elif last_price < latest_center.dd:
            return {
                "state": "downtrend",
                "description": f"价格({last_price:.2f})在中枢下方(dd={latest_center.dd:.2f})，偏空",
                "center": latest_center,
            }
        elif last_price >= latest_center.zd and last_price <= latest_center.zg:
            return {
                "state": "center_oscillation",
                "description": f"价格({last_price:.2f})在中枢内(zd={latest_center.zd:.2f}~zg={latest_center.zg:.2f})，中枢震荡",
                "center": latest_center,
            }
        else:
            return {
                "state": "center_breakout",
                "description": f"价格({last_price:.2f})在中枢边界附近，待确认方向",
                "center": latest_center,
            }
