"""策略基类

定义量化策略的统一接口，所有策略需继承 StrategyBase 并实现 on_bar 方法。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class BarData:
    """K线数据"""
    symbol: str = ""
    datetime: datetime = None
    open: float = 0.0
    high: float = 0.0
    low: float = 0.0
    close: float = 0.0
    volume: int = 0
    amount: float = 0.0

    def __post_init__(self):
        if self.datetime is None:
            self.datetime = datetime.now()


@dataclass
class Signal:
    """交易信号"""
    action: str = ""              # buy/sell
    stock_code: str = ""
    price: float = 0.0
    amount: int = 0
    reason: str = ""              # 信号产生的原因
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


@dataclass
class StrategyState:
    """策略运行时状态"""
    name: str = ""
    is_running: bool = False
    current_position: int = 0     # 当前持仓
    total_trades: int = 0         # 总交易次数
    total_pnl: float = 0.0        # 总盈亏
    last_signal: Optional[Signal] = None


class StrategyBase(ABC):
    """策略基类

    所有策略需实现:
    - on_bar(bar: BarData) -> Optional[Signal]: 处理新的K线数据
    - name: 策略名称属性
    """

    def __init__(self, name: str = "", params: dict = None):
        self._name = name or self.__class__.__name__
        self.params = params or {}
        self.state = StrategyState(name=self._name)

    @property
    def name(self) -> str:
        return self._name

    @abstractmethod
    def on_bar(self, bar: BarData) -> Optional[Signal]:
        """处理新的 K 线数据，返回交易信号

        Args:
            bar: K 线数据

        Returns:
            交易信号，无信号返回 None
        """
        ...

    def on_start(self):
        """策略启动时的回调"""
        self.state.is_running = True
        self.state.current_position = 0
        self.state.total_trades = 0
        self.state.total_pnl = 0.0

    def on_stop(self):
        """策略停止时的回调"""
        self.state.is_running = False

    def on_tick(self, tick_data: dict):
        """处理实时 tick 数据（可选实现）"""
        pass

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "name": self._name,
            "is_running": self.state.is_running,
            "current_position": self.state.current_position,
            "total_trades": self.state.total_trades,
            "total_pnl": self.state.total_pnl,
            "params": self.params,
        }

    def get_params(self) -> dict:
        """获取策略参数"""
        return self.params
