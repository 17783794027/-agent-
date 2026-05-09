"""辅助工具函数"""

import os
import re
import yaml
from pathlib import Path
from typing import Any, Dict, Optional

import pytesseract
from PIL import Image

from claw.utils.logger import get_logger

logger = get_logger(__name__)


# ============================================================
#  应用根目录、数据目录、配置目录
# ============================================================

def get_app_root() -> Path:
    """获取项目根目录"""
    return Path(__file__).parent.parent.parent


def get_config_dir() -> Path:
    """获取配置目录"""
    return get_app_root() / "config"


def get_data_dir(subdir: str = "") -> Path:
    """获取数据目录

    Args:
        subdir: 子目录名称，如 "logs", "backtest_results"

    Returns:
        数据目录路径（自动创建）
    """
    data_dir = get_app_root() / "data"
    if subdir:
        data_dir = data_dir / subdir
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def init_app_dirs():
    """初始化应用所需的全部目录"""
    dirs = [
        get_data_dir("logs"),
        get_data_dir("backtest_results"),
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    logger.info(f"应用目录已就绪，根目录: {get_app_root()}")


# ============================================================
#  配置加载（支持 local_config.yaml 覆盖默认配置）
# ============================================================

def _load_yaml(filepath: Path) -> Dict[str, Any]:
    """加载 YAML 文件

    Args:
        filepath: YAML 文件路径

    Returns:
        配置字典，文件不存在返回空字典
    """
    if not filepath.exists():
        logger.debug(f"配置文件不存在: {filepath}")
        return {}
    with open(filepath, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _deep_merge(base: dict, override: dict) -> dict:
    """深度合并两个字典（override 覆盖 base）

    Args:
        base: 基础配置
        override: 覆盖配置

    Returns:
        合并后的字典
    """
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(config_path: str = None) -> Dict[str, Any]:
    """加载 YAML 配置文件（支持本地覆盖）

    加载顺序：
    1. config/config.yaml（默认配置，受版本控制）
    2. config/local_config.yaml（本地配置，被 gitignore）
    本地配置中相同的 key 会覆盖默认配置。

    Args:
        config_path: 指向 config.yaml 的路径，为 None 时默认加载

    Returns:
        合并后的配置字典
    """
    if config_path is None:
        config_file = get_config_dir() / "config.yaml"
    else:
        config_file = Path(config_path)

    # 加载默认配置
    config = _load_yaml(config_file)
    if not config:
        logger.warning(f"默认配置为空: {config_file}")

    # 加载本地配置并合并（覆盖）
    local_file = get_config_dir() / "local_config.yaml"
    local_config = _load_yaml(local_file)
    if local_config:
        logger.info(f"已加载本地配置覆盖: {local_file}")
        config = _deep_merge(config, local_config)
    else:
        logger.info("未找到本地配置，使用默认配置。"
                     f"如需自定义，请复制 {get_config_dir() / 'local_config.example.yaml'} 为 local_config.yaml")

    return config


def load_strategy_config(config_path: str = None) -> Dict[str, Any]:
    """加载策略配置文件

    同样支持 local_config.yaml 覆盖策略配置。

    Args:
        config_path: 策略配置文件路径

    Returns:
        策略配置字典
    """
    if config_path is None:
        config_file = get_config_dir() / "strategies.yaml"
    else:
        config_file = Path(config_path)

    return _load_yaml(config_file)


# ============================================================
#  股票代码 / 数量校验
# ============================================================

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


# ============================================================
#  验证码识别
# ============================================================

def recognize_captcha(image_path: str, lang: str = "chi_sim+eng") -> Optional[str]:
    """识别同花顺验证码

    Args:
        image_path: 验证码截图路径
        lang: OCR 语言（chi_sim=中文, eng=英文）

    Returns:
        识别出的文本，失败返回 None
    """
    try:
        img = Image.open(image_path)
        # 灰度化 + 二值化
        img = img.convert("L")
        threshold = 140
        img = img.point(lambda x: 255 if x > threshold else 0)
        text = pytesseract.image_to_string(img, lang=lang).strip()
        return text
    except Exception as e:
        logger.error(f"验证码识别失败: {e}")
        return None
