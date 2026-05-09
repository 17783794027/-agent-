"""回测引擎

在历史数据上模拟运行策略，评估策略表现。
"""

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from claw.strategy.base import BarData, Signal, StrategyBase
from claw.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class TradeRecord:
    """交易记录"""
    datetime: datetime = None
    action: str = ""              # buy / sell
    stock_code: str = ""
    price: float = 0.0
    amount: int = 0
    value: float = 0.0
    commission: float = 0.0
    stamp_tax: float = 0.0
    total_cost: float = 0.0
    reason: str = ""


@dataclass
class BacktestResult:
    """回测结果"""
    strategy_name: str = ""
    start_date: str = ""
    end_date: str = ""
    initial_cash: float = 0.0
    final_cash: float = 0.0
    final_assets: float = 0.0    # 总资产 (现金+持仓市值)
    total_return: float = 0.0     # 总收益率
    annual_return: float = 0.0    # 年化收益率
    max_drawdown: float = 0.0     # 最大回撤
    sharpe_ratio: float = 0.0     # 夏普比率
    total_trades: int = 0
    win_trades: int = 0
    lose_trades: int = 0
    win_rate: float = 0.0         # 胜率
    total_commission: float = 0.0
    trade_records: List[TradeRecord] = field(default_factory=list)
    equity_curve: List[float] = field(default_factory=list)


class BacktestEngine:
    """回测引擎

    在历史数据上运行策略，生成回测报告。

    Usage:
        engine = BacktestEngine(
            strategy=MACrossStrategy(params={...}),
            initial_cash=100000,
            commission_rate=0.00025,
            stamp_tax_rate=0.001,
        )
        result = engine.run(df)
        engine.print_report(result)
    """

    def __init__(
        self,
        strategy: StrategyBase,
        initial_cash: float = 100000.0,
        commission_rate: float = 0.00025,
        stamp_tax_rate: float = 0.001,
    ):
        """
        Args:
            strategy: 策略实例
            initial_cash: 初始资金
            commission_rate: 佣金费率
            stamp_tax_rate: 印花税率
        """
        self.strategy = strategy
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.commission_rate = commission_rate
        self.stamp_tax_rate = stamp_tax_rate

        # 运行时状态
        self.position: Dict[str, int] = {}         # 持仓: stock_code -> amount
        self.trade_records: List[TradeRecord] = []
        self.equity_curve: List[float] = []
        self.peak_asset = initial_cash

    def run(self, df: pd.DataFrame) -> BacktestResult:
        """运行回测

        Args:
            df: 包含 columns=['date', 'open', 'high', 'low', 'close', 'volume', 'amount'] 的 DataFrame

        Returns:
            回测结果
        """
        logger.info(f"开始回测策略: {self.strategy.name}")
        logger.info(f"数据范围: {df['date'].min()} ~ {df['date'].max()}")
        logger.info(f"初始资金: {self.initial_cash:.2f}")

        # 重置状态
        self.cash = self.initial_cash
        self.position.clear()
        self.trade_records.clear()
        self.equity_curve.clear()
        self.peak_asset = self.initial_cash

        self.strategy.on_start()

        total_return_rates = []
        max_drawdown = 0.0
        win_trades = 0
        lose_trades = 0

        for _, row in df.iterrows():
            date = row.get("date", row.get("datetime"))
            if isinstance(date, str):
                bar_time = datetime.strptime(date, "%Y-%m-%d")
            else:
                bar_time = date

            bar = BarData(
                symbol=self.strategy.params.get("stock_code", ""),
                datetime=bar_time,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=int(row.get("volume", 0)),
                amount=float(row.get("amount", 0.0)),
            )

            # 获取策略信号
            signal = self.strategy.on_bar(bar)

            if signal:
                self._execute_signal(signal, bar)

            # 记录权益曲线
            market_value = self._calc_market_value(bar.close)
            total_asset = self.cash + market_value

            return_rate = (total_asset - self.initial_cash) / self.initial_cash
            total_return_rates.append(return_rate)
            self.equity_curve.append(total_asset)

            # 计算最大回撤
            self.peak_asset = max(self.peak_asset, total_asset)
            drawdown = (self.peak_asset - total_asset) / self.peak_asset
            max_drawdown = max(max_drawdown, drawdown)

        self.strategy.on_stop()

        # 统计
        final_assets = self.cash + self._calc_market_value(
            float(df.iloc[-1]["close"])
        )
        total_return = (final_assets - self.initial_cash) / self.initial_cash
        trade_count = len(self.trade_records)

        for t in self.trade_records:
            if t.action == "sell" and t.total_cost > t.value:
                # 有盈利
                if t.value - t.total_cost > 0:
                    win_trades += 1
                else:
                    lose_trades += 1

        win_rate = win_trades / max(trade_count, 1)

        # 年化收益率
        days = len(df)
        annual_return = (1 + total_return) ** (252 / max(days, 1)) - 1

        # 夏普比率（简化版）
        if len(total_return_rates) > 1:
            returns_series = pd.Series(total_return_rates).diff().dropna()
            sharpe = (
                (returns_series.mean() * 252)
                / max(returns_series.std() * (252 ** 0.5), 0.0001)
            )
        else:
            sharpe = 0.0

        result = BacktestResult(
            strategy_name=self.strategy.name,
            start_date=str(df["date"].iloc[0]) if "date" in df.columns else "",
            end_date=str(df["date"].iloc[-1]) if "date" in df.columns else "",
            initial_cash=self.initial_cash,
            final_cash=self.cash,
            final_assets=final_assets,
            total_return=total_return,
            annual_return=annual_return,
            max_drawdown=max_drawdown,
            sharpe_ratio=sharpe,
            total_trades=trade_count,
            win_trades=win_trades,
            lose_trades=lose_trades,
            win_rate=win_rate,
            trade_records=self.trade_records,
            equity_curve=self.equity_curve,
        )

        logger.info(f"回测完成: 总收益率={total_return*100:.2f}%, "
                     f"年化={annual_return*100:.2f}%, "
                     f"最大回撤={max_drawdown*100:.2f}%")

        return result

    def _execute_signal(self, signal: Signal, bar: BarData):
        """执行交易信号"""
        stock_code = signal.stock_code
        price = signal.price
        amount = signal.amount

        if signal.action == "buy":
            value = price * amount
            commission = value * self.commission_rate
            total_cost = value + commission

            if self.cash >= total_cost:
                self.cash -= total_cost
                self.position[stock_code] = self.position.get(stock_code, 0) + amount

                record = TradeRecord(
                    datetime=bar.datetime,
                    action="buy",
                    stock_code=stock_code,
                    price=price,
                    amount=amount,
                    value=value,
                    commission=commission,
                    total_cost=total_cost,
                    reason=signal.reason,
                )
                self.trade_records.append(record)
                logger.debug(f"[回测买入] {stock_code} {price:.2f}x{amount} "
                              f"成本={total_cost:.2f} 剩余现金={self.cash:.2f}")

        elif signal.action == "sell":
            current_pos = self.position.get(stock_code, 0)
            sell_amount = min(amount, current_pos)
            if sell_amount > 0:
                value = price * sell_amount
                commission = value * self.commission_rate
                stamp_tax = value * self.stamp_tax_rate
                total_income = value - commission - stamp_tax

                self.cash += total_income
                self.position[stock_code] = current_pos - sell_amount

                record = TradeRecord(
                    datetime=bar.datetime,
                    action="sell",
                    stock_code=stock_code,
                    price=price,
                    amount=sell_amount,
                    value=value,
                    commission=commission,
                    stamp_tax=stamp_tax,
                    total_cost=total_income,
                    reason=signal.reason,
                )
                self.trade_records.append(record)
                logger.debug(f"[回测卖出] {stock_code} {price:.2f}x{sell_amount} "
                              f"收入={total_income:.2f} 剩余现金={self.cash:.2f}")

    def _calc_market_value(self, current_price: float) -> float:
        """计算持仓市值"""
        total = 0.0
        for code, amount in self.position.items():
            total += amount * current_price
        return total

    @staticmethod
    def print_report(result: BacktestResult):
        """打印回测报告"""
        print("\n" + "=" * 50)
        print(f"  策略名称: {result.strategy_name}")
        print(f"  回测区间: {result.start_date} ~ {result.end_date}")
        print("-" * 50)
        print(f"  初始资金: {result.initial_cash:>12.2f}")
        print(f"  最终资产: {result.final_assets:>12.2f}")
        print(f"  总收益率: {result.total_return * 100:>11.2f}%")
        print(f"  年化收益: {result.annual_return * 100:>11.2f}%")
        print(f"  最大回撤: {result.max_drawdown * 100:>11.2f}%")
        print(f"  夏普比率: {result.sharpe_ratio:>11.4f}")
        print("-" * 50)
        print(f"  总交易数: {result.total_trades:>12d}")
        print(f"  胜  率:   {result.win_rate * 100:>11.2f}%")
        print(f"  盈利交易: {result.win_trades:>12d}")
        print(f"  亏损交易: {result.lose_trades:>12d}")
        print("=" * 50)

        if result.trade_records:
            print("\n最近交易记录:")
            print(f"{'时间':>20} {'操作':>5} {'代码':>8} {'价格':>10} {'数量':>8} {'金额':>12}")
            print("-" * 65)
            for t in result.trade_records[-10:]:
                print(f"{t.datetime.strftime('%Y-%m-%d %H:%M'):>20} "
                      f"{t.action:>5} {t.stock_code:>8} "
                      f"{t.price:>10.2f} {t.amount:>8d} "
                      f"{t.value:>12.2f}")

    @staticmethod
    def save_result(result: BacktestResult, filepath: str = None):
        """保存回测结果到文件"""
        if filepath is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = f"data/backtest_results/{result.strategy_name}_{timestamp}.json"

        Path(filepath).parent.mkdir(parents=True, exist_ok=True)

        data = {
            "strategy_name": result.strategy_name,
            "start_date": result.start_date,
            "end_date": result.end_date,
            "initial_cash": result.initial_cash,
            "final_assets": result.final_assets,
            "total_return": result.total_return,
            "annual_return": result.annual_return,
            "max_drawdown": result.max_drawdown,
            "sharpe_ratio": result.sharpe_ratio,
            "total_trades": result.total_trades,
            "win_rate": result.win_rate,
            "equity_curve": result.equity_curve,
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        logger.info(f"回测结果已保存: {filepath}")
