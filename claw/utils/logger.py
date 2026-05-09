"""日志工具模块"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional


# 全局日志记录器引用
_loggers: dict = {}


def setup_logger(name: str = "claw", config: dict = None) -> logging.Logger:
    """配置并返回日志记录器

    Args:
        name: 日志记录器名称
        config: 日志配置字典

    Returns:
        配置好的 Logger 实例
    """
    logger = logging.getLogger(name)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 默认配置
    log_config = {
        "level": "INFO",
        "file": "data/logs/claw.log",
        "max_bytes": 10 * 1024 * 1024,
        "backup_count": 5,
        "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    }

    if config:
        log_config.update(config)

    level = getattr(logging, log_config["level"].upper(), logging.INFO)
    logger.setLevel(level)

    # 日志格式
    formatter = logging.Formatter(log_config["format"])

    # 控制台输出
    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 文件输出（仅在指定了 file 路径时启用）
    log_file = log_config.get("file")
    if log_file:
        log_path = Path(log_file)
        # 如果路径是相对路径，相对于项目根目录
        if not log_path.is_absolute():
            from claw.utils.helpers import get_app_root
            log_path = get_app_root() / log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)

        if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
            file_handler = RotatingFileHandler(
                filename=str(log_path),
                maxBytes=log_config["max_bytes"],
                backupCount=log_config["backup_count"],
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

    _loggers[name] = logger
    return logger


def get_logger(name: str = "claw") -> logging.Logger:
    """获取已配置的日志记录器

    Args:
        name: 日志记录器名称

    Returns:
        Logger 实例（未配置则返回默认）
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        # 如果没配置过，给一个简单的 stderr 兜底
        logging.basicConfig(level=logging.INFO, force=True)
    return logger
