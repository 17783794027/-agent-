"""
回测管理

参考: breakhearts/jqcli (https://github.com/breakhearts/jqcli)
仅用于个人学习与研究。
"""

import time

from .client import JQClient


def run_backtest(client: JQClient, strategy_id: str,
                 start: str, end: str, capital: float = 1_000_000,
                 frequency: str = "day", wait: bool = False) -> dict:
    """发起回测"""
    return client.run_backtest(strategy_id, start, end,
                               capital=capital, frequency=frequency, wait=wait)


def list_backtests(client: JQClient) -> list[dict]:
    """列出回测记录"""
    return client.list_backtests()


def show_backtest(client: JQClient, backtest_id: str) -> dict | None:
    """查看回测详情"""
    return client.get_backtest_stats(backtest_id)


def get_backtest_stats(client: JQClient, backtest_id: str) -> dict | None:
    """获取回测统计指标"""
    return client.get_backtest_stats(backtest_id)


def get_backtest_logs(client: JQClient, backtest_id: str,
                      log_type: str = "run") -> str:
    """获取回测日志"""
    return client.get_backtest_logs(backtest_id, log_type=log_type)


def get_backtest_result(client: JQClient, backtest_id: str) -> dict | None:
    """获取回测收益曲线"""
    return client.get_backtest_result(backtest_id)


def wait_for_backtest(client: JQClient, backtest_id: str,
                      poll: int = 3, timeout: int = 300) -> dict:
    """等待回测完成并返回统计"""
    start = time.time()
    while time.time() - start < timeout:
        stats = client.get_backtest_stats(backtest_id)
        status = (stats or {}).get("status", "")
        if status in ("done", "success", "completed", "finished"):
            return {"success": True, "stats": stats}
        if status in ("error", "failed", "cancelled"):
            return {"success": False, "stats": stats, "error": f"回测状态: {status}"}
        time.sleep(poll)
    return {"success": False, "error": "等待超时"}
