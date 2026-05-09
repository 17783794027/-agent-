"""辅助工具函数"""

import re
import yaml
from pathlib import Path
from typing import Any, Dict, Optional


def load_config(config_path: str = None) -> Dict[str, Any]:
    """加载 YAML 配置文件

    Args:
        config_path: 配置文件路径，默认为 config/config.yaml

    Returns:
        配置字典
    """
    if config_path is None:
        config_path = str(Path(__file__).parent.parent.parent / "config" / "config.yaml")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    return config


def load_strategy_config(config_path: str = None) -> Dict[str, Any]:
    """加载策略配置文件

    Args:
        config_path: 策略配置文件路径

    Returns:
        策略配置字典
    """
    if config_path is None:
        config_path = str(Path(__file__).parent.parent.parent / "config" / "strategies.yaml")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    return config


def validate_stock_code(code: str) -> bool:
    """验证股票代码格式

    Args:
        code: 6位股票代码

    Returns:
        是否有效
    """
    return bool(re.match(r"^\d{6}$", code))


def validate_trade_amount(amount: int) -> bool:
    """验证交易数量（A股必须是100的整数倍）

    Args:
        amount: 交易股数

    Returns:
        是否有效
    """
    return amount > 0 and amount % 100 == 0


def convert_amount_to_str(amount: int) -> str:
    """将交易股数转为下单程序需要的字符串格式

    Args:
        amount: 股数

    Returns:
        格式化后的字符串
    """
    return str(amount)


def convert_price_to_str(price: float) -> str:
    """将价格转为下单程序需要的字符串格式

    Args:
        price: 价格

    Returns:
        格式化后的价格字符串
    """
    return f"{price:.2f}"
