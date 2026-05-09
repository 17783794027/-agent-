"""同花顺交易接口实现

通过 pywinauto 模拟操作同花顺下单程序，实现自动化交易。
参考了 THSTrader、easytrader 等项目的实现方式。
"""

import time
import re
from pathlib import Path
from typing import Dict, List, Optional

import pywinauto
from pywinauto import Application, timings
from pywinauto.keyboard import send_keys

from claw.trader.base import (
    TraderBase,
    BalanceInfo,
    PositionInfo,
    OrderInfo,
    DealInfo,
)
from claw.utils.logger import get_logger
from claw.utils.helpers import convert_amount_to_str, convert_price_to_str

logger = get_logger(__name__)


class THSTrader(TraderBase):
    """同花顺交易接口实现

    通过 pywinauto 操作同花顺下单程序 (xiadan.exe) 实现自动化交易。

    Usage:
        trader = THSTrader(exe_path="C:/THS/bin/xiadan.exe")
        trader.connect()
        balance = trader.get_balance()
        order_no = trader.buy("000001", 12.50, 100)
    """

    # 控件标识符常量（根据同花顺版本可能需要调整）
    CONTROLS = {
        # 主窗口
        "main_title": "网上股票交易系统",
        # 买入
        "buy_tab": "买入",
        "buy_menu": "买入[F1]",
        "buy_stock_code": "股票代码",
        "buy_price": "买入价格",
        "buy_amount": "买入数量",
        "buy_button": "买入下单",
        # 卖出
        "sell_tab": "卖出",
        "sell_menu": "卖出[F2]",
        "sell_stock_code": "股票代码",
        "sell_price": "卖出价格",
        "sell_amount": "卖出数量",
        "sell_button": "卖出下单",
        # 撤单
        "cancel_tab": "撤单",
        "cancel_menu": "撤单[F3]",
        "cancel_button": "撤单",
        # 查询
        "query_tab": "查询",
        "query_balance": "资金股票",
        "query_orders": "当日委托",
        "query_deals": "当日成交",
        # 确认对话框
        "confirm_dialog": "提示信息",
        "confirm_button": "是(Y)",
        # 委托结果
        "result_dialog": "委托信息",
    }

    def __init__(
        self,
        exe_path: str = "C:/THS/bin/xiadan.exe",
        window_title: str = "网上股票交易系统",
        timeout: int = 30,
        interval: float = 0.3,
    ):
        """初始化同花顺交易接口

        Args:
            exe_path: 下单程序路径
            window_title: 窗口标题
            timeout: 操作超时(秒)
            interval: 操作间隔(秒)
        """
        self.exe_path = Path(exe_path)
        self.window_title = window_title
        self.timeout = timeout
        self.interval = interval
        self.app: Optional[Application] = None
        self.main_window = None
        self._connected = False

    def connect(self) -> bool:
        """连接到同花顺下单程序

        Returns:
            是否连接成功
        """
        try:
            if self.exe_path.exists():
                logger.info(f"连接到同花顺下单程序: {self.exe_path}")
                self.app = Application(backend="win32").connect(
                    path=str(self.exe_path)
                )
            else:
                logger.info(f"尝试连接到已有窗口: {self.window_title}")
                self.app = Application(backend="win32").connect(
                    title_re=self.window_title
                )

            self.main_window = self.app.window(title=self.window_title)
            self.main_window.wait("visible", timeout=self.timeout)
            self._connected = True
            logger.info("同花顺连接成功")
            return True

        except Exception as e:
            logger.error(f"连接同花顺失败: {e}")
            return False

    def disconnect(self) -> bool:
        """断开连接"""
        self._connected = False
        self.app = None
        self.main_window = None
        logger.info("已断开同花顺连接")
        return True

    @property
    def is_connected(self) -> bool:
        return self._connected

    # ==================== 核心交易操作 ====================

    def buy(self, stock_code: str, price: float, amount: int) -> Optional[str]:
        """买入股票

        Args:
            stock_code: 6位股票代码
            price: 买入价格
            amount: 买入数量(100的整数倍)

        Returns:
            委托编号，失败返回 None
        """
        if not self._ensure_connected():
            return None

        if amount % 100 != 0:
            logger.error(f"买入数量必须为100的整数倍: {amount}")
            return None

        logger.info(f"买入操作: {stock_code} 价格={price} 数量={amount}")

        try:
            self._switch_tab("buy")
            self._enter_stock_code(stock_code)
            self._enter_price(price, "买入价格")
            self._enter_amount(amount, "买入数量")

            # 点击买入按钮
            self.main_window.child_window(
                title=self.CONTROLS["buy_button"]
            ).click()

            time.sleep(self.interval)

            # 处理确认对话框
            entrust_no = self._handle_confirm_dialog()
            if entrust_no:
                logger.info(f"买入成功, 委托编号: {entrust_no}")
            else:
                logger.warning("买入操作可能未成功")

            return entrust_no

        except Exception as e:
            logger.error(f"买入操作异常: {e}")
            return None

    def sell(self, stock_code: str, price: float, amount: int) -> Optional[str]:
        """卖出股票"""
        if not self._ensure_connected():
            return None

        if amount % 100 != 0:
            logger.error(f"卖出数量必须为100的整数倍: {amount}")
            return None

        logger.info(f"卖出操作: {stock_code} 价格={price} 数量={amount}")

        try:
            self._switch_tab("sell")
            self._enter_stock_code(stock_code)
            self._enter_price(price, "卖出价格")
            self._enter_amount(amount, "卖出数量")

            self.main_window.child_window(
                title=self.CONTROLS["sell_button"]
            ).click()

            time.sleep(self.interval)

            entrust_no = self._handle_confirm_dialog()
            if entrust_no:
                logger.info(f"卖出成功, 委托编号: {entrust_no}")
            else:
                logger.warning("卖出操作可能未成功")

            return entrust_no

        except Exception as e:
            logger.error(f"卖出操作异常: {e}")
            return None

    def cancel_order(self, entrust_no: str) -> bool:
        """撤单"""
        if not self._ensure_connected():
            return False

        logger.info(f"撤单操作: {entrust_no}")

        try:
            self._switch_tab("cancel")

            # 在撤单列表中查找并选中对应委托
            self._select_order_in_list(entrust_no)

            # 点击撤单按钮
            self.main_window.child_window(
                title=self.CONTROLS["cancel_button"]
            ).click()

            time.sleep(self.interval)

            self._handle_confirm_dialog()
            logger.info(f"撤单成功: {entrust_no}")
            return True

        except Exception as e:
            logger.error(f"撤单操作异常: {e}")
            return False

    # ==================== 查询操作 ====================

    def get_balance(self) -> BalanceInfo:
        """获取资金账户信息"""
        if not self._ensure_connected():
            return BalanceInfo()

        try:
            self._switch_tab("query")

            # 资金信息通常在页面上方指定区域
            balance_text = self._get_static_text("资金余额")
            available_text = self._get_static_text("可用金额")
            market_text = self._get_static_text("证券市值")
            asset_text = self._get_static_text("总资产")

            return BalanceInfo(
                total_assets=self._parse_float(asset_text),
                available_cash=self._parse_float(available_text),
                frozen_cash=self._parse_float(balance_text) - self._parse_float(available_text) if balance_text and available_text else 0.0,
                market_value=self._parse_float(market_text),
            )

        except Exception as e:
            logger.error(f"获取资金信息失败: {e}")
            return BalanceInfo()

    def get_positions(self) -> List[PositionInfo]:
        """获取持仓信息"""
        if not self._ensure_connected():
            return []

        try:
            self._switch_tab("query")
            return self._parse_position_table()

        except Exception as e:
            logger.error(f"获取持仓信息失败: {e}")
            return []

    def get_orders(self) -> List[OrderInfo]:
        """获取当日委托"""
        if not self._ensure_connected():
            return []

        try:
            self._switch_to_query_sub("当日委托")
            return self._parse_orders_table()

        except Exception as e:
            logger.error(f"获取委托信息失败: {e}")
            return []

    def get_deals(self) -> List[DealInfo]:
        """获取当日成交"""
        if not self._ensure_connected():
            return []

        try:
            self._switch_to_query_sub("当日成交")
            return self._parse_deals_table()

        except Exception as e:
            logger.error(f"获取成交信息失败: {e}")
            return []

    # ==================== 私有辅助方法 ====================

    def _ensure_connected(self) -> bool:
        """确保已连接"""
        if not self._connected or self.main_window is None:
            logger.error("未连接到同花顺，请先调用 connect()")
            return False
        return True

    def _switch_tab(self, tab: str):
        """切换主功能标签页"""
        control_name = f"{tab}_tab"
        tab_title = self.CONTROLS.get(control_name, tab.capitalize())

        logger.debug(f"切换到标签: {tab_title}")

        try:
            # 尝试通过快捷键切换
            key_map = {"buy": "{F1}", "sell": "{F2}", "cancel": "{F3}", "query": "{F5}"}
            if tab in key_map:
                self.main_window.set_focus()
                send_keys(key_map[tab])
                time.sleep(self.interval)
                return
        except Exception:
            pass

        # 备用：通过点击标签切换
        try:
            tab_ctrl = self.main_window.child_window(title=tab_title)
            if tab_ctrl.exists():
                tab_ctrl.click()
                time.sleep(self.interval)
        except Exception as e:
            logger.warning(f"切换标签 {tab} 失败: {e}")

    def _enter_stock_code(self, code: str):
        """输入股票代码"""
        logger.debug(f"输入股票代码: {code}")
        edit = self.main_window.child_window(title=self.CONTROLS["buy_stock_code"])
        edit.set_focus()
        edit.select()
        send_keys(code)
        time.sleep(self.interval)

    def _enter_price(self, price: float, control_title: str):
        """输入价格"""
        price_str = convert_price_to_str(price)
        logger.debug(f"输入价格 {control_title}: {price_str}")
        edit = self.main_window.child_window(title=control_title)
        edit.set_focus()
        edit.select()
        send_keys(price_str)
        time.sleep(self.interval)

    def _enter_amount(self, amount: int, control_title: str):
        """输入数量"""
        amount_str = convert_amount_to_str(amount)
        logger.debug(f"输入数量 {control_title}: {amount_str}")
        edit = self.main_window.child_window(title=control_title)
        edit.set_focus()
        edit.select()
        send_keys(amount_str)
        time.sleep(self.interval)

    def _handle_confirm_dialog(self) -> Optional[str]:
        """处理确认对话框，提取委托编号"""
        try:
            time.sleep(1)

            # 查找确认对话框
            for _ in range(10):
                try:
                    dlg = self.app.window(title=self.CONTROLS["confirm_dialog"])
                    if dlg.exists():
                        # 提取对话框内容中的委托编号
                        text = dlg.static_texts()
                        dlg_text = " ".join([t.texts() for t in text if t.texts()])

                        entrust_no = self._extract_entrust_no(dlg_text)
                        logger.debug(f"确认对话框内容: {dlg_text}")

                        # 点击确定
                        dlg.child_window(title="是(Y)").click()
                        return entrust_no
                except Exception:
                    pass

                # 也可能是委托信息对话框
                try:
                    dlg = self.app.window(title=self.CONTROLS["result_dialog"])
                    if dlg.exists():
                        dlg.close()
                        return None
                except Exception:
                    pass

                time.sleep(0.5)

            return None

        except Exception as e:
            logger.error(f"处理确认对话框失败: {e}")
            return None

    def _extract_entrust_no(self, text: str) -> Optional[str]:
        """从对话框文本中提取委托编号"""
        # 多种格式匹配
        patterns = [
            r"合同编号[：:]\s*(\d+)",
            r"委托编号[：:]\s*(\d+)",
            r"(\d{6,10})",  # 纯数字 6-10位
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return None

    def _get_static_text(self, keyword: str) -> Optional[str]:
        """获取指定关键字旁边的静态文本值"""
        try:
            # 查找包含关键字的 static 控件
            for ctrl in self.main_window.static_texts():
                texts = ctrl.texts()
                for t in texts:
                    if keyword in t:
                        # 尝试取后面的数值部分
                        text_after = t.split(keyword)[-1]
                        return text_after.strip()
        except Exception:
            pass
        return None

    def _parse_float(self, text: Optional[str]) -> float:
        """从文本中解析浮点数"""
        if not text:
            return 0.0
        try:
            # 提取数字
            match = re.search(r"[-+]?\d+\.?\d*", text.replace(",", ""))
            if match:
                return float(match.group())
        except (ValueError, AttributeError):
            pass
        return 0.0

    def _parse_position_table(self) -> List[PositionInfo]:
        """解析持仓表格数据"""
        positions = []
        try:
            # 通过控件获取表格数据
            table = self.main_window.child_window(class_name="SysListView32")
            if table.exists():
                rows = table.texts()
                for row in rows:
                    if not row or "合计" in row or "证券代码" in row:
                        continue
                    cols = row.split("\t") if "\t" in row else row.split()
                    if len(cols) >= 6:
                        pos = PositionInfo(
                            stock_code=cols[0] if len(cols) > 0 else "",
                            stock_name=cols[1] if len(cols) > 1 else "",
                            current_amount=self._parse_int(cols[2]) if len(cols) > 2 else 0,
                            available_amount=self._parse_int(cols[3]) if len(cols) > 3 else 0,
                            cost_price=self._parse_float(cols[4]) if len(cols) > 4 else 0.0,
                            current_price=self._parse_float(cols[5]) if len(cols) > 5 else 0.0,
                            market_value=self._parse_float(cols[6]) if len(cols) > 6 else 0.0,
                            profit_loss=self._parse_float(cols[7]) if len(cols) > 7 else 0.0,
                            profit_loss_ratio=self._parse_float(cols[8]) if len(cols) > 8 else 0.0,
                        )
                        positions.append(pos)

        except Exception as e:
            logger.error(f"解析持仓表格失败: {e}")

        return positions

    def _parse_orders_table(self) -> List[OrderInfo]:
        """解析委托表格"""
        orders = []
        try:
            table = self.main_window.child_window(class_name="SysListView32")
            if table.exists():
                rows = table.texts()
                for row in rows:
                    if not row or "合同编号" in row or "合计" in row:
                        continue
                    cols = row.split("\t") if "\t" in row else row.split()
                    if len(cols) >= 7:
                        order = OrderInfo(
                            entrust_no=cols[0] if len(cols) > 0 else "",
                            stock_code=cols[1] if len(cols) > 1 else "",
                            stock_name=cols[2] if len(cols) > 2 else "",
                            bs_flag=cols[3] if len(cols) > 3 else "",
                            entrust_price=self._parse_float(cols[4]) if len(cols) > 4 else 0.0,
                            entrust_amount=self._parse_int(cols[5]) if len(cols) > 5 else 0,
                            deal_amount=self._parse_int(cols[6]) if len(cols) > 6 else 0,
                            status=cols[7] if len(cols) > 7 else "",
                        )
                        orders.append(order)

        except Exception as e:
            logger.error(f"解析委托表格失败: {e}")

        return orders

    def _parse_deals_table(self) -> List[DealInfo]:
        """解析成交表格"""
        deals = []
        try:
            table = self.main_window.child_window(class_name="SysListView32")
            if table.exists():
                rows = table.texts()
                for row in rows:
                    if not row or "合同编号" in row or "合计" in row:
                        continue
                    cols = row.split("\t") if "\t" in row else row.split()
                    if len(cols) >= 7:
                        deal = DealInfo(
                            entrust_no=cols[0] if len(cols) > 0 else "",
                            stock_code=cols[1] if len(cols) > 1 else "",
                            stock_name=cols[2] if len(cols) > 2 else "",
                            bs_flag=cols[3] if len(cols) > 3 else "",
                            deal_price=self._parse_float(cols[4]) if len(cols) > 4 else 0.0,
                            deal_amount=self._parse_int(cols[5]) if len(cols) > 5 else 0,
                            deal_balance=self._parse_float(cols[6]) if len(cols) > 6 else 0.0,
                        )
                        deals.append(deal)

        except Exception as e:
            logger.error(f"解析成交表格失败: {e}")

        return deals

    def _parse_int(self, text: str) -> int:
        """从文本中解析整数"""
        try:
            return int(re.sub(r"\D", "", text))
        except (ValueError, AttributeError):
            return 0

    def _select_order_in_list(self, entrust_no: str):
        """在列表中选中指定委托"""
        try:
            table = self.main_window.child_window(class_name="SysListView32")
            if table.exists():
                rows = table.texts()
                for i, row in enumerate(rows):
                    if entrust_no in row:
                        # 点击该行选中
                        table.click_input(coords=(10, 30 + i * 20))
                        time.sleep(self.interval)
                        return
        except Exception as e:
            logger.warning(f"选中委托 {entrust_no} 失败: {e}")

    def _switch_to_query_sub(self, sub_title: str):
        """切换到查询的子标签页"""
        try:
            # 先切换到查询标签
            self._switch_tab("query")
            time.sleep(self.interval)

            # 点击子标签
            sub_tab = self.main_window.child_window(title=sub_title)
            if sub_tab.exists():
                sub_tab.click()
                time.sleep(self.interval)
        except Exception as e:
            logger.warning(f"切换到查询子标签 {sub_title} 失败: {e}")
