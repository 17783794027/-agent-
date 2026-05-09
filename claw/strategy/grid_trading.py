"""网格交易策略

在设定的价格区间内，将资金分成多个网格，跌到网格下限买入，涨到网格上限卖出。
"""

from typing import List, Optional

from claw.strategy.base import StrategyBase, BarData, Signal


class GridTradingStrategy(StrategyBase):
    """网格交易策略

    参数:
        stock_code: 股票代码
        upper_price: 网格上限价格
        lower_price: 网格下限价格
        grid_count: 网格数量
        base_amount: 每网基准股数
        max_position: 最大持仓股数
    """

    def __init__(self, params: dict = None):
        super().__init__(name="grid_trading", params=params)
        self.stock_code = self.params.get("stock_code", "000333")
        self.upper_price = self.params.get("upper_price", 70.0)
        self.lower_price = self.params.get("lower_price", 50.0)
        self.grid_count = self.params.get("grid_count", 10)
        self.base_amount = self.params.get("base_amount", 100)
        self.max_position = self.params.get("max_position", 1000)

        # 网格位置
        self.grid_prices: List[float] = []
        self.last_price: float = 0.0
        self.last_grid_index: int = -1  # 上次价格所在的网格区间

    def on_start(self):
        super().on_start()
        self._init_grids()

    def _init_grids(self):
        """初始化网格价格"""
        self.grid_prices.clear()
        step = (self.upper_price - self.lower_price) / self.grid_count
        for i in range(self.grid_count + 1):
            self.grid_prices.append(self.lower_price + i * step)
        self.last_price = 0.0
        self.last_grid_index = -1

    def _get_grid_index(self, price: float) -> int:
        """获取价格所在的网格区间索引"""
        for i, p in enumerate(self.grid_prices):
            if price <= p:
                return i
        return len(self.grid_prices) - 1

    def on_bar(self, bar: BarData) -> Optional[Signal]:
        """处理K线数据，检查网格触发条件

        价格下跌穿透网格线 -> 买入
        价格上涨穿透网格线 -> 卖出
        """
        price = bar.close

        # 首次运行，初始化位置
        if self.last_price == 0.0:
            self.last_price = price
            self.last_grid_index = self._get_grid_index(price)
            return None

        current_index = self._get_grid_index(price)
        signal = None

        # 价格下跌：触发买入
        if current_index < self.last_grid_index:
            layers_down = self.last_grid_index - current_index
            buy_amount = min(self.base_amount * layers_down, self.max_position - self.state.current_position)

            if buy_amount >= 100 and self.state.current_position < self.max_position:
                signal = Signal(
                    action="buy",
                    stock_code=self.stock_code,
                    price=price,
                    amount=(buy_amount // 100) * 100,
                    reason=f"网格买入: 价格 {price:.2f} 从网格 {self.last_grid_index} 跌至网格 {current_index}",
                )
                self.state.current_position += signal.amount

        # 价格上涨：触发卖出
        elif current_index > self.last_grid_index:
            layers_up = current_index - self.last_grid_index
            sell_amount = min(self.base_amount * layers_up, self.state.current_position)

            if sell_amount >= 100 and self.state.current_position > 0:
                signal = Signal(
                    action="sell",
                    stock_code=self.stock_code,
                    price=price,
                    amount=sell_amount,
                    reason=f"网格卖出: 价格 {price:.2f} 从网格 {self.last_grid_index} 涨至网格 {current_index}",
                )
                self.state.current_position -= signal.amount

        self.last_price = price
        self.last_grid_index = current_index

        if signal:
            self.state.total_trades += 1
            self.state.last_signal = signal

        return signal
