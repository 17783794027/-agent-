"""Claw - 同花顺量化交易自动化系统"""

__version__ = "0.1.0"
__author__ = "Claw Team"


def init_app():
    """初始化应用（创建目录、配置日志等）"""
    from claw.utils.helpers import init_app_dirs
    from claw.utils.logger import get_logger, setup_logger

    # 创建应用目录
    init_app_dirs()

    # 初始化日志
    from claw.utils.helpers import load_config
    config = load_config()
    log_cfg = config.get("logging", {})
    setup_logger("claw", log_cfg)

    logger = get_logger(__name__)
    logger.info(f"Claw v{__version__} 初始化完成")
    return config
