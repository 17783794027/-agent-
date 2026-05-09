"""交易接口基类

定义统一的交易接口抽象，支持不同券商/交易终端的接入。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class BalanceInfo:
    """资金账户信息"""
    total_assets: float = 0.0        # 总资产
    available_cash: float = 0.0      # 可用资金
    frozen_cash: float = 0.0         # 冻结资金
    market_value: float = 0.0        # 持仓市值
    profit_loss: float = 0.0         # 总盈亏


@dataclass
class PositionInfo:
    """持仓信息"""
    stock_code: str = ""             # 股票代码
    stock_name: str = ""             # 股票名称
    current_amount: int = 0          # 当前持仓数量
    available_amount: int = 0        # 可用数量
    cost_price: float = 0.0          # 成本价
    current_price: float = 0.0       # 当前价
    market_value: float = 0.0        # 市值
    profit_loss: float = 0.0         # 盈亏
    profit_loss_ratio: float = 0.0   # 盈亏比例


@dataclass
class OrderInfo:
    """委托信息"""
    entrust_no: str = ""             # 合同编号
    stock_code: str = ""             # 股票代码
    stock_name: str = ""             # 股票名称
    bs_flag: str = ""                # 买卖标志（B=买入, S=卖出）
    entrust_price: float = 0.0       # 委托价格
    entrust_amount: int = 0          # 委托数量
    deal_amount: int = 0             # 成交数量
    deal_price: float = 0.0          # 成交价格
    status: str = ""                 # 状态（已报/部成/已成/已撤等）
    entrust_date: str = ""           # 委托日期
    entrust_time: str = ""           # 委托时间


@dataclass
class DealInfo:
    """成交信息"""
    entrust_no: str = ""             # 合同编号
    stock_code: str = ""             # 股票代码
    stock_name: str = ""             # 股票名称
    bs_flag: str = ""                # 买卖标志
    deal_price: float = 0.0          # 成交价格
    deal_amount: int = 0             # 成交数量
    deal_balance: float = 0.0        # 成交金额
    deal_date: str = ""              # 成交日期
    deal_time: str = ""              # 成交时间


class TraderBase(ABC):
    """交易接口基类"""

    @abstractmethod
    def connect(self) -> bool:
        """连接到交易终端"""
        ...

    @abstractmethod
    def disconnect(self) -> bool:
        """断开连接"""
        ...

    @abstractmethod
    def get_balance(self) -> BalanceInfo:
        """获取资金信息"""
        ...

    @abstractmethod
    def get_positions(self) -> List[PositionInfo]:
        """获取持仓信息"""
        ...

    @abstractmethod
    def get_orders(self) -> List[OrderInfo]:
        """获取当日委托"""
        ...

    @abstractmethod
    def get_deals(self) -> List[DealInfo]:
        """获取当日成交"""
        ...

    @abstractmethod
    def buy(self, stock_code: str, price: float, amount: int) -> Optional[str]:
        """买入股票

        Args:
            stock_code: 股票代码
            price: 买入价格
            amount: 买入数量(股)

        Returns:
            委托合同编号，失败返回 None
        """
        ...

    @abstractmethod
    def sell(self, stock_code: str, price: float, amount: int) -> Optional[str]:
        """卖出股票

        Args:
            stock_code: 股票代码
            price: 卖出价格
            amount: 卖出数量(股)

        Returns:
            委托合同编号，失败返回 None
        """
        ...

    @abstractmethod
    def cancel_order(self, entrust_no: str) -> bool:
        """撤单

        Args:
            entrust_no: 委托合同编号

        Returns:
            是否成功
        """
        ...
