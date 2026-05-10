#!/usr/bin/env python3
"""
期货CTA趋势跟踪 - 实盘脚本

用法:
    python trade.py                         # 实盘交易(需先配好config.yaml)
    python trade.py --symbol SHFE.rb2410    # 指定品种
    python trade.py --demo                  # 模拟交易
"""
import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))


def load_config(path="config.yaml"):
    config_path = Path(__file__).parent / path
    if not config_path.exists():
        print(f"❌ 配置文件不存在: {config_path}")
        sys.exit(1)
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def main():
    parser = argparse.ArgumentParser(description="期货CTA趋势跟踪实盘")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--symbol", nargs="+", help="交易品种")
    parser.add_argument("--demo", action="store_true", help="模拟交易")
    args = parser.parse_args()

    config = load_config(args.config)
    symbols = args.symbol or config.get('strategy', {}).get('symbols', [])
    if not symbols:
        print("❌ 未指定交易品种")
        sys.exit(1)

    acct = config['account']

    # 检查账号配置
    if not args.demo and not acct.get('broker'):
        print("⚠️  未配置期货公司柜台，使用模拟交易")
        print("   如需实盘，请在 config.yaml 中配置 broker/investor/trade_pwd")
        args.demo = True

    print("=" * 60)
    print(f"  期货CTA趋势跟踪 - {'模拟' if args.demo else '实盘'}交易")
    print("=" * 60)
    print(f"  品种: {symbols}")
    print(f"  账号: {acct['username']}")
    print("=" * 60)

    # --- 初始化TqSdk ---
    from tqsdk import TqApi, TqAccount, TqAuth

    if args.demo:
        # 模拟交易
        api = TqApi(auth=TqAuth(acct['username'], acct['password']))
        print("✅ 模拟交易模式")
    else:
        # 实盘交易
        api = TqApi(
            TqAccount(acct['broker'], acct['investor'], acct['trade_pwd']),
            auth=TqAuth(acct['username'], acct['password']),
        )
        print("✅ 实盘交易模式")

    # --- 运行策略 ---
    from cta_trend import CTATrendStrategy

    strategy = CTATrendStrategy(api, config)
    strategy.subscribe(symbols)

    print("\n🚀 策略已启动，按 Ctrl+C 停止\n")

    try:
        strategy.run()
    except KeyboardInterrupt:
        print("\n\n收到停止信号，正在平仓...")
        for symbol in symbols:
            strategy.pos_tasks[symbol].set_target_volume(0)
        api.wait_update()
        print("✅ 已平仓，策略停止")
    finally:
        api.close()


if __name__ == "__main__":
    main()
