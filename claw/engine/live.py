"""实盘交易引擎

定时获取行情数据，运行策略生成信号，通过交易接口执行下单。
"""

import time
from datetime import datetime, time as dt_time
from typing import Dict, List, Optional

import pandas as pd

from claw.strategy.base import BarData, StrategyBase
from claw.trader.base import TraderBase
from claw.utils.logger import get_logger
from claw.utils.helpers import load_config

logger = get_logger(__name__)


class LiveEngine:
    """实盘交易引擎

    在交易时段定时获取行情，运行策略，执行交易信号。

    Usage:
        engine = LiveEngine(
            trader=trader_instance,
            strategy=ma_strategy_instance,
            check_interval=60,
        )
        engine.start()
    """

    def __init__(
        self,
        trader: TraderBase,
        strategy: StrategyBase,
        check_interval: int = 60,
        config: dict = None,
    ):
        """
        Args:
            trader: 交易接口实例
            strategy: 策略实例
            check_interval: 策略检查间隔(秒)
            config: 配置字典
        """
        self.trader = trader
        self.strategy = strategy
        self.check_interval = check_interval
        self.config = config or load_config()

        self._is_running = False
        self._last_check_time: Optional[datetime] = None

    def start(self):
        """启动实盘交易引擎"""
        if self._is_running:
            logger.warning("引擎已在运行")
            return

        if not self.trader.is_connected:
            if not self.trader.connect():
                logger.error("无法连接到交易终端，引擎启动失败")
                return

        self._is_running = True
        self.strategy.on_start()

        logger.info(f"实盘引擎启动 - 策略: {self.strategy.name}, "
                     f"检查间隔: {self.check_interval}s")

        try:
            self._run_loop()
        except KeyboardInterrupt:
            logger.info("收到中断信号，停止引擎")
        except Exception as e:
            logger.error(f"引擎运行异常: {e}")
        finally:
            self.stop()

    def stop(self):
        """停止实盘交易引擎"""
        self._is_running = False
        self.strategy.on_stop()

        if self.trader.is_connected:
            self.trader.disconnect()

        logger.info("实盘引擎已停止")

    def _run_loop(self):
        """主循环"""
        while self._is_running:
            try:
                now = datetime.now()

                # 检查是否在交易时间
                if self._is_trading_time(now):
                    # 获取实时行情
                    bar = self._get_realtime_bar()
                    if bar:
                        # 运行策略
                        signal = self.strategy.on_bar(bar)
                        if signal:
                            # 执行交易
                            self._execute_signal(signal)

                        self._last_check_time = now

                # 等待下一个检查周期
                time.sleep(self.check_interval)

            except Exception as e:
                logger.error(f"引擎循环异常: {e}")
                time.sleep(10)

    @staticmethod
    def _is_trading_time(dt: datetime) -> bool:
        """判断是否在A股交易时间

        A股交易时间:
            上午: 9:30 - 11:30
            下午: 13:00 - 15:00
        """
        t = dt.time()
        weekday = dt.weekday()

        # 非交易日
        if weekday >= 5:
            return False

        # 上午盘
        if dt_time(9, 25) <= t <= dt_time(11, 30):
            return True
        # 下午盘
        if dt_time(13, 0) <= t <= dt_time(15, 0):
            return True

        return False

    def _get_realtime_bar(self) -> Optional[BarData]:
        """获取实时行情数据（使用 akshare 或其它数据源）"""
        try:
            import akshare as ak

            stock_code = self.strategy.params.get("stock_code", "000001")
            # 将股票代码转为东方财富格式
            if stock_code.startswith("6"):
                symbol = f"sh{stock_code}"
            else:
                symbol = f"sz{stock_code}"

            # 获取实时数据
            df = ak.stock_zh_a_spot_em()

            # 筛选目标股票
            target = df[df["代码"] == stock_code]
            if target.empty:
                logger.warning(f"未找到股票: {stock_code}")
                return None

            row = target.iloc[0]

            return BarData(
                symbol=stock_code,
                datetime=datetime.now(),
                open=float(row.get("今开", 0)),
                high=float(row.get("最高", 0)),
                low=float(row.get("最低", 0)),
                close=float(row.get("最新价", 0)),
                volume=int(row.get("成交量", 0)),
            )

        except ImportError:
            logger.warning("akshare 未安装，使用模拟行情数据")
            return self._mock_bar()

        except Exception as e:
            logger.error(f"获取行情失败: {e}")
            return None

    def _mock_bar(self) -> BarData:
        """生成模拟行情数据（用于测试）"""
        import random
        return BarData(
            symbol=self.strategy.params.get("stock_code", "000001"),
            datetime=datetime.now(),
            open=10.0,
            high=10.5,
            low=9.8,
            close=10.0 + random.uniform(-0.5, 0.5),
            volume=100000,
        )

    def _execute_signal(self, signal):
        """执行交易信号（通过交易接口下单）"""
        logger.info(f"[策略信号] {signal.action.upper()} {signal.stock_code} "
                     f"价格={signal.price:.2f} 数量={signal.amount} "
                     f"原因: {signal.reason}")

        if signal.action == "buy":
            result = self.trader.buy(
                stock_code=signal.stock_code,
                price=signal.price,
                amount=signal.amount,
            )
        elif signal.action == "sell":
            result = self.trader.sell(
                stock_code=signal.stock_code,
                price=signal.price,
                amount=signal.amount,
            )
        else:
            logger.warning(f"未知信号类型: {signal.action}")
            return

        if result:
            logger.info(f"下单成功: 委托编号={result}")
        else:
            logger.error(f"下单失败: {signal.action} {signal.stock_code}")

    def get_status(self) -> dict:
        """获取引擎运行状态"""
        return {
            "is_running": self._is_running,
            "strategy": self.strategy.to_dict(),
            "last_check": self._last_check_time.isoformat() if self._last_check_time else None,
        }
