#!/usr/bin/env python3
"""
期货CTA趋势跟踪 - 回测脚本 (简化版, 直接输出到控制台)
"""
import argparse, sys
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).parent))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", nargs="+", required=True)
    parser.add_argument("--start", type=int, default=20240601)
    parser.add_argument("--end", type=int, default=20250501)
    parser.add_argument("--cash", type=float, default=1000000)
    args = parser.parse_args()

    import yaml
    with open(Path(__file__).parent / 'config.yaml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    start_dt = date(args.start // 10000, (args.start % 10000) // 100, args.start % 100)
    end_dt = date(args.end // 10000, (args.end % 10000) // 100, args.end % 100)
    init_cash = args.cash

    print("=" * 50)
    print("  CTA回测")
    print(f"  品种: {args.symbol}")
    print(f"  区间: {start_dt} ~ {end_dt}")
    print(f"  资金: {init_cash:.0f}")
    print("=" * 50)

    from tqsdk import TqApi, TqSim, TqBacktest, TqAuth
    from cta_trend import CTATrendStrategy

    api = TqApi(
        TqSim(init_balance=init_cash),
        backtest=TqBacktest(start_dt=start_dt, end_dt=end_dt),
        auth=TqAuth(config['account']['username'], config['account']['password']),
    )

    strategy = CTATrendStrategy(api, config)
    strategy.total_cash = init_cash
    strategy.subscribe(args.symbol)
    strategy.run()

    account = api.get_account()
    balance = account.get('balance', 0)
    ret = (balance - init_cash) / init_cash * 100
    print(f"\n最终权益: {balance:.2f}")
    print(f"总收益率: {ret:.2f}%")
    api.close()

if __name__ == "__main__":
    main()
