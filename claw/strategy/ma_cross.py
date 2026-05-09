"""均线交叉策略

当短期均线上穿长期均线时买入（金叉），下穿时卖出（死叉）。
"""

from typing import Optional

import numpy as np

from claw.strategy.base import StrategyBase, BarData, Signal


class MACrossStrategy(StrategyBase):
    """均线交叉策略

    参数:
        short_window: 短期均线周期 (默认 5)
        long_window: 长期均线周期 (默认 20)
        stock_code: 交易标的代码
        trade_amount: 每笔交易股数
    """

    def __init__(self, params: dict = None):
        super().__init__(name="ma_cross", params=params)
        self.short_window = self.params.get("short_window", 5)
        self.long_window = self.params.get("long_window", 20)
        self.stock_code = self.params.get("stock_code", "000001")
        self.trade_amount = self.params.get("trade_amount", 100)

        # 历史数据缓存
        self.close_prices: list = []
        self.short_ma: list = []
        self.long_ma: list = []
        self.prev_short_ma: float = 0.0
        self.prev_long_ma: float = 0.0

    def on_start(self):
        super().on_start()
        self.close_prices.clear()
        self.short_ma.clear()
        self.long_ma.clear()
        self.prev_short_ma = 0.0
        self.prev_long_ma = 0.0

    def on_bar(self, bar: BarData) -> Optional[Signal]:
        """处理K线数据，产生交易信号

        金叉: short_ma 上穿 long_ma -> 买入
        死叉: short_ma 下穿 long_ma -> 卖出
        """
        self.close_prices.append(bar.close)

        # 计算均线
        if len(self.close_prices) >= self.short_window:
            short_val = np.mean(self.close_prices[-self.short_window:])
            self.short_ma.append(short_val)
        else:
            return None

        if len(self.close_prices) >= self.long_window:
            long_val = np.mean(self.close_prices[-self.long_window:])
            self.long_ma.append(long_val)
        else:
            return None

        if len(self.short_ma) < 2 or len(self.long_ma) < 2:
            self.prev_short_ma = self.short_ma[-1] if self.short_ma else 0.0
            self.prev_long_ma = self.long_ma[-1] if self.long_ma else 0.0
            return None

        short_ma = self.short_ma[-1]
        long_ma = self.long_ma[-1]

        signal = None

        # 金叉: 上穿
        if (self.prev_short_ma <= self.prev_long_ma and short_ma > long_ma):
            signal = Signal(
                action="buy",
                stock_code=self.stock_code,
                price=bar.close,
                amount=self.trade_amount,
                reason=f"金叉信号: MA{self.short_window}={short_ma:.2f} 上穿 MA{self.long_window}={long_ma:.2f}",
            )
            self.state.current_position += self.trade_amount

        # 死叉: 下穿（有持仓时卖出）
        elif (self.prev_short_ma >= self.prev_long_ma and short_ma < long_ma
              and self.state.current_position > 0):
            signal = Signal(
                action="sell",
                stock_code=self.stock_code,
                price=bar.close,
                amount=min(self.trade_amount, self.state.current_position),
                reason=f"死叉信号: MA{self.short_window}={short_ma:.2f} 下穿 MA{self.long_window}={long_ma:.2f}",
            )
            self.state.current_position -= self.trade_amount

        self.prev_short_ma = short_ma
        self.prev_long_ma = long_ma

        if signal:
            self.state.total_trades += 1
            self.state.last_signal = signal

        return signal
