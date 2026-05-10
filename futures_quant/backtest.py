#!/usr/bin/env python3
"""
期货CTA趋势跟踪 - 回测脚本

用法:
    python backtest.py --symbol DCE.c2501                     # 单品种
    python backtest.py --symbol SHFE.rb2410 DCE.i2409         # 多品种
    python backtest.py --symbol DCE.c2501 --start 20240601 --end 20250501 --cash 500000
"""
import argparse
import sys
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).parent))


def load_config(path="config.yaml"):
    config_path = Path(__file__).parent / path
    if not config_path.exists():
        print(f"配置文件不存在: {config_path}")
        sys.exit(1)
    import yaml
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def main():
    parser = argparse.ArgumentParser(description="期货CTA趋势跟踪回测")
    parser.add_argument("--symbol", nargs="+", required=True, help="品种代码, 如 DCE.c2501")
    parser.add_argument("--start", type=int, default=20240601, help="开始日期 YYYYMMDD")
    parser.add_argument("--end", type=int, default=20250501, help="结束日期 YYYYMMDD")
    parser.add_argument("--cash", type=float, default=1000000, help="初始资金")
    args = parser.parse_args()

    config = load_config()

    # 转换日期
    start_dt = date(args.start // 10000, (args.start % 10000) // 100, args.start % 100)
    end_dt = date(args.end // 10000, (args.end % 10000) // 100, args.end % 100)
    init_cash = args.cash

    print("=" * 50)
    print("  期货CTA趋势跟踪 - 回测")
    print("=" * 50)
    print(f"  品种: {args.symbol}")
    print(f"  区间: {start_dt} ~ {end_dt}")
    print(f"  资金: {init_cash:.0f}")
    print("=" * 50)

    # --- 初始化TqSdk ---
    from tqsdk import TqApi, TqSim, TqBacktest, TqAuth

    api = TqApi(
        TqSim(init_balance=init_cash),
        backtest=TqBacktest(start_dt=start_dt, end_dt=end_dt),
        auth=TqAuth(config['account']['username'], config['account']['password']),
    )

    # --- 创建策略 ---
    from cta_trend import CTATrendStrategy

    strategy = CTATrendStrategy(api, config)
    strategy.total_cash = init_cash
    strategy.subscribe(args.symbol)

    # --- 重定向输出到文件 ---
    log_file = open("backtest_result.txt", "w", encoding="utf-8")
    old_stdout = sys.stdout
    sys.stdout = log_file

    try:
        strategy.run()
    except KeyboardInterrupt:
        print("\n回测已停止")
    except Exception as e:
        if "BacktestFinished" in str(type(e)):
            print("\n回测正常结束")
        else:
            print(f"\n回测出错: {e}")
            import traceback
            traceback.print_exc()

    # --- 输出结果 ---
    account = api.get_account()
    final_balance = account.get('balance', 0)

    print("\n" + "=" * 50)
    print("  回测结果")
    print("=" * 50)
    print(f"  初始资金: {init_cash:>12.2f}")
    print(f"  最终权益: {final_balance:>12.2f}")
    print(f"  可用资金: {account.get('available', 0):>12.2f}")

    total_return = (final_balance - init_cash) / init_cash * 100
    print(f"  总收益率: {total_return:>11.2f}%")

    # --- 恢复输出 ---
    sys.stdout = old_stdout
    log_file.close()
    api.close()

    print(f"\n结果已保存到: backtest_result.txt")
    print(f"总收益率: {total_return:.2f}%")


if __name__ == "__main__":
    main()
