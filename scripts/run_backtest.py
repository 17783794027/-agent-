#!/usr/bin/env python3
"""运行策略回测"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from claw.strategy.ma_cross import MACrossStrategy
from claw.strategy.grid_trading import GridTradingStrategy
from claw.engine.backtest import BacktestEngine
from claw.utils.helpers import load_config, load_strategy_config
from claw.utils.logger import setup_logger

logger = setup_logger()


def fetch_history_data(stock_code: str, start_date: str, end_date: str):
    """获取股票历史数据

    使用 akshare 获取 A 股历史行情数据

    Args:
        stock_code: 股票代码
        start_date: 开始日期 YYYYMMDD
        end_date: 结束日期 YYYYMMDD

    Returns:
        DataFrame with columns: date, open, high, low, close, volume, amount
    """
    try:
        import akshare as ak
    except ImportError:
        print("❌ 需要安装 akshare: pip install akshare")
        sys.exit(1)

    print(f"下载 {stock_code} 历史数据: {start_date} ~ {end_date}...")

    # 格式转换
    if stock_code.startswith("6"):
        symbol = f"sh{stock_code}"
    else:
        symbol = f"sz{stock_code}"

    # 获取日K数据
    df = ak.stock_zh_a_hist(
        symbol=stock_code,
        period="daily",
        start_date=start_date,
        end_date=end_date,
        adjust="qfq",  # 前复权
    )

    # 重命名列
    df = df.rename(columns={
        "日期": "date",
        "开盘": "open",
        "最高": "high",
        "最低": "low",
        "收盘": "close",
        "成交量": "volume",
        "成交额": "amount",
    })

    print(f"  获取到 {len(df)} 条数据")
    return df


def main():
    parser = argparse.ArgumentParser(description="Claw 策略回测")
    parser.add_argument(
        "--strategy", "-s",
        type=str,
        default="ma_cross",
        help="策略名称 (默认: ma_cross)"
    )
    parser.add_argument(
        "--stock", "-sc",
        type=str,
        default=None,
        help="股票代码，覆盖策略配置中的代码"
    )
    parser.add_argument(
        "--start",
        type=str,
        default=None,
        help="回测开始日期 (YYYYMMDD)"
    )
    parser.add_argument(
        "--end",
        type=str,
        default=None,
        help="回测结束日期 (YYYYMMDD)"
    )
    parser.add_argument(
        "--cash",
        type=float,
        default=None,
        help="初始资金"
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="保存回测结果到文件"
    )
    args = parser.parse_args()

    # 加载配置
    config = load_config()
    strategies_config = load_strategy_config()
    backtest_config = config.get("backtest", {})

    strategy_cfg = strategies_config.get(args.strategy)
    if strategy_cfg is None:
        print(f"❌ 策略 '{args.strategy}' 未配置")
        sys.exit(1)

    params = strategy_cfg.get("params", {}).copy()

    # 覆盖参数
    if args.stock:
        params["stock_code"] = args.stock
    if args.start:
        backtest_config["start_date"] = args.start
    if args.end:
        backtest_config["end_date"] = args.end
    if args.cash:
        backtest_config["initial_cash"] = args.cash

    stock_code = params.get("stock_code", "000001")
    start_date = backtest_config.get("start_date", "20240101").replace("-", "")
    end_date = backtest_config.get("end_date", "20241231").replace("-", "")
    initial_cash = backtest_config.get("initial_cash", 100000)

    print("=" * 50)
    print(f"   Claw 策略回测系统")
    print("=" * 50)
    print(f"\n  策略: {args.strategy}")
    print(f"  股票: {stock_code}")
    print(f"  区间: {start_date} ~ {end_date}")
    print(f"  资金: {initial_cash:.2f}\n")

    # 构建策略
    strategy_map = {
        "ma_cross": MACrossStrategy,
        "grid_trading": GridTradingStrategy,
    }
    strategy_class = strategy_map.get(args.strategy)
    if strategy_class is None:
        print(f"❌ 未知策略类型: {args.strategy}")
        sys.exit(1)

    strategy = strategy_class(params=params)

    # 获取数据
    df = fetch_history_data(stock_code, start_date, end_date)
    if df.empty:
        print("❌ 未获取到数据")
        sys.exit(1)

    # 运行回测
    engine = BacktestEngine(
        strategy=strategy,
        initial_cash=initial_cash,
        commission_rate=backtest_config.get("commission_rate", 0.00025),
        stamp_tax_rate=backtest_config.get("stamp_tax_rate", 0.001),
    )

    result = engine.run(df)

    # 打印报告
    BacktestEngine.print_report(result)

    # 保存结果
    if args.save:
        BacktestEngine.save_result(result)
        print("\n回测结果已保存到 data/backtest_results/ 目录")


if __name__ == "__main__":
    main()
