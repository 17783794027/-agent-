#!/usr/bin/env python3
"""测试同花顺连接脚本"""

import sys
from pathlib import Path

# 将项目根目录加入 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from claw.trader.ths_trader import THSTrader
from claw.utils.helpers import load_config
from claw.utils.logger import setup_logger


def main():
    setup_logger()

    config = load_config()
    ths_config = config.get("ths", {})

    print("=" * 50)
    print("   Claw - 同花顺连接测试")
    print("=" * 50)

    # 创建交易接口
    trader = THSTrader(
        exe_path=ths_config.get("exe_path", "C:/THS/bin/xiadan.exe"),
        window_title=ths_config.get("window_title", "网上股票交易系统"),
    )

    # 测试连接
    print("\n[1] 正在连接同花顺...")
    if not trader.connect():
        print("❌ 连接失败！请确保：")
        print("   1. 同花顺已打开")
        print("   2. 已进入交易界面（打开下单程序）")
        print("   3. config/config.yaml 中的 exe_path 配置正确")
        sys.exit(1)
    print("✅ 连接成功！")

    # 测试资金查询
    print("\n[2] 获取资金信息...")
    balance = trader.get_balance()
    print(f"   总资产: {balance.total_assets:.2f}")
    print(f"   可用资金: {balance.available_cash:.2f}")
    print(f"   持仓市值: {balance.market_value:.2f}")

    # 测试持仓查询
    print("\n[3] 获取持仓信息...")
    positions = trader.get_positions()
    if positions:
        print(f"   {'代码':>8} {'名称':>8} {'持仓':>8} {'成本':>10} {'现价':>10} {'盈亏':>10}")
        print("   " + "-" * 56)
        for p in positions:
            print(f"   {p.stock_code:>8} {p.stock_name:>8} "
                  f"{p.current_amount:>8} {p.cost_price:>10.3f} "
                  f"{p.current_price:>10.2f} {p.profit_loss:>10.2f}")
    else:
        print("   无持仓或获取失败")

    # 测试委托查询
    print("\n[4] 获取当日委托...")
    orders = trader.get_orders()
    if orders:
        for o in orders[:5]:
            flag = "买入" if o.bs_flag == "B" else "卖出"
            print(f"   {o.entrust_no} {o.stock_code} {o.stock_name} "
                  f"{flag} {o.entrust_price:.2f}x{o.entrust_amount} [{o.status}]")
    else:
        print("   无当日委托")

    # 断开连接
    print("\n[5] 断开连接...")
    trader.disconnect()

    print("\n" + "=" * 50)
    print("   测试完成！")
    print("=" * 50)


if __name__ == "__main__":
    main()
