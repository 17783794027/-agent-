#!/usr/bin/env python3
"""启动实盘交易"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from claw.trader.ths_trader import THSTrader
from claw.strategy.ma_cross import MACrossStrategy
from claw.strategy.grid_trading import GridTradingStrategy
from claw.engine.live import LiveEngine
from claw.utils.helpers import load_config, load_strategy_config
from claw.utils.logger import setup_logger

logger = setup_logger()


def main():
    parser = argparse.ArgumentParser(description="Claw 实盘交易启动脚本")
    parser.add_argument(
        "--strategy", "-s",
        type=str,
        default=None,
        help="策略名称 (ma_cross / grid_trading)"
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="模拟模式（不实际下单）"
    )
    parser.add_argument(
        "--interval", "-i",
        type=int,
        default=None,
        help="策略检查间隔(秒)"
    )
    args = parser.parse_args()

    # 加载配置
    config = load_config()
    strategies_config = load_strategy_config()

    # 确定使用哪个策略
    strategy_name = args.strategy or config.get("strategy", {}).get("default", "ma_cross")
    strategy_cfg = strategies_config.get(strategy_name)
    if strategy_cfg is None:
        print(f"❌ 策略 '{strategy_name}' 未在 config/strategies.yaml 中配置")
        print(f"   可用策略: {', '.join(strategies_config.keys())}")
        sys.exit(1)

    if not strategy_cfg.get("enabled", False):
        print(f"⚠️  策略 '{strategy_name}' 未启用，请在 strategies.yaml 中设置 enabled: true")
        sys.exit(1)

    print("=" * 50)
    print(f"   Claw 实盘交易引擎")
    print("=" * 50)
    print(f"\n  策略: {strategy_name}")
    print(f"  参数: {strategy_cfg['params']}")

    # 创建策略
    strategy_map = {
        "ma_cross": MACrossStrategy,
        "grid_trading": GridTradingStrategy,
    }
    strategy_class = strategy_map.get(strategy_name)
    if strategy_class is None:
        print(f"❌ 未知策略类型: {strategy_name}")
        sys.exit(1)

    strategy = strategy_class(params=strategy_cfg["params"])

    # 创建交易接口
    ths_config = config.get("ths", {})
    trader = THSTrader(
        exe_path=ths_config.get("exe_path", "C:/THS/bin/xiadan.exe"),
        window_title=ths_config.get("window_title", "网上股票交易系统"),
    )

    if not args.mock:
        print("\n正在连接同花顺...")
        if not trader.connect():
            print("❌ 连接失败！请确保同花顺已打开并进入交易界面")
            sys.exit(1)
        print("✅ 连接成功")
    else:
        print("\n🔧 模拟模式开启，不会实际下单")

    # 创建引擎
    check_interval = args.interval or config.get("strategy", {}).get("check_interval", 60)
    engine = LiveEngine(
        trader=trader,
        strategy=strategy,
        check_interval=check_interval,
    )

    print(f"\n🚀 启动实盘交易...")
    print(f"   检查间隔: {check_interval}秒")
    print(f"   按 Ctrl+C 停止\n")

    try:
        engine.start()
    except KeyboardInterrupt:
        print("\n\n收到中断信号，正在停止...")
    finally:
        engine.stop()

    print("实盘交易已停止")


if __name__ == "__main__":
    main()
