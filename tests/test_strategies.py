"""Claw 单元测试"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from claw.strategy.ma_cross import MACrossStrategy
from claw.strategy.grid_trading import GridTradingStrategy
from claw.strategy.base import BarData, Signal


class TestMACrossStrategy(unittest.TestCase):
    """测试均线交叉策略"""

    def setUp(self):
        params = {
            "short_window": 3,
            "long_window": 5,
            "stock_code": "000001",
            "trade_amount": 100,
        }
        self.strategy = MACrossStrategy(params=params)

    def _make_bar(self, close: float) -> BarData:
        return BarData(
            symbol="000001",
            close=close,
            open=close,
            high=close + 0.1,
            low=close - 0.1,
            volume=10000,
        )

    def test_golden_cross(self):
        """测试金叉信号"""
        self.strategy.on_start()

        # 模拟下跌趋势然后反转形成金叉
        prices = [10.0, 9.8, 9.5, 9.3, 9.0, 9.2, 9.5, 9.8, 10.2]
        signals = []
        for p in prices:
            sig = self.strategy.on_bar(self._make_bar(p))
            if sig:
                signals.append(sig)

        # 至少应该有一个信号（金叉）
        has_buy = any(s.action == "buy" for s in signals)
        self.assertTrue(has_buy, "应该产生买入信号")

    def test_death_cross(self):
        """测试死叉信号"""
        self.strategy.on_start()

        # 模拟上涨趋势然后反转形成死叉
        prices = [10.0, 10.5, 11.0, 11.5, 12.0, 11.5, 11.0, 10.5, 10.0]
        # 先买入建立仓位
        self.strategy.state.current_position = 100

        signals = []
        for p in prices:
            sig = self.strategy.on_bar(self._make_bar(p))
            if sig:
                signals.append(sig)

        # 应该产生卖出信号
        has_sell = any(s.action == "sell" for s in signals)
        self.assertTrue(has_sell, "应该产生卖出信号")


class TestGridTradingStrategy(unittest.TestCase):
    """测试网格交易策略"""

    def setUp(self):
        params = {
            "stock_code": "000333",
            "upper_price": 60.0,
            "lower_price": 40.0,
            "grid_count": 4,
            "base_amount": 100,
            "max_position": 500,
        }
        self.strategy = GridTradingStrategy(params=params)

    def _make_bar(self, close: float) -> BarData:
        return BarData(
            symbol="000333",
            close=close,
            open=close,
            high=close + 0.5,
            low=close - 0.5,
            volume=50000,
        )

    def test_price_drop_triggers_buy(self):
        """测试价格下跌触发买入"""
        self.strategy.on_start()

        # 初始在价格中间
        signals = []
        for p in [50.0, 45.0]:
            sig = self.strategy.on_bar(self._make_bar(p))
            if sig:
                signals.append(sig)

        has_buy = any(s.action == "buy" for s in signals)
        self.assertTrue(has_buy, "价格下跌应该触发买入")

    def test_price_rise_triggers_sell(self):
        """测试价格上涨触发卖出"""
        self.strategy.on_start()
        self.strategy.state.current_position = 400  # 有持仓

        signals = []
        for p in [50.0, 55.0]:
            sig = self.strategy.on_bar(self._make_bar(p))
            if sig:
                signals.append(sig)

        has_sell = any(s.action == "sell" for s in signals)
        self.assertTrue(has_sell, "价格上涨应该触发卖出")


if __name__ == "__main__":
    unittest.main()
