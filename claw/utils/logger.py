"""日志工具模块"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logger(name: str = "claw", config: dict = None) -> logging.Logger:
    """配置并返回日志记录器

    Args:
        name: 日志记录器名称
        config: 日志配置字典

    Returns:
        配置好的 Logger 实例
    """
    logger = logging.getLogger(name)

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
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 文件输出
    log_file = Path(log_config["file"])
    log_file.parent.mkdir(parents=True, exist_ok=True)

    file_handler = RotatingFileHandler(
        filename=str(log_file),
        maxBytes=log_config["max_bytes"],
        backupCount=log_config["backup_count"],
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


def get_logger(name: str = "claw") -> logging.Logger:
    """获取已配置的日志记录器"""
    return logging.getLogger(name)
