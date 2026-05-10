"""
期货CTA趋势跟踪策略
基于TqSdk实现，支持回测和实盘

策略逻辑:
  1. 三均线趋势判断 (5/20/60日)    
  2. 均线多头排列 → 做多，空头排列 → 做空
  3. ATR动态止损 + 趋势反转平仓
  4. 基于ATR的资金管理(每笔风险固定)
"""

import numpy as np
import pandas as pd
from datetime import datetime


class CTATrendStrategy:
    """CTA趋势跟踪策略"""

    def __init__(self, api, config):
        """
        Args:
            api: TqApi 实例
            config: 策略配置 dict
        """
        self.api = api
        self.cfg = config.get('trend_momentum', {})
        self.risk_cfg = config.get('risk', {})
        self.total_cash = config.get('backtest', {}).get('init_cash', 1_000_000)

        # 策略参数
        self.fast_ma = self.cfg.get('fast_ma', 5)
        self.mid_ma = self.cfg.get('mid_ma', 20)
        self.slow_ma = self.cfg.get('slow_ma', 60)
        self.atr_mult = self.cfg.get('atr_multiplier', 2.0)
        self.max_pos = self.cfg.get('max_positions', 3)
        self.cap_frac = self.cfg.get('capital_fraction', 0.20)

        # 运行状态
        self.quotes = {}        # symbol -> quote
        self.klines = {}        # symbol -> kline_serial
        self.pos_tasks = {}     # symbol -> TargetPosTask
        self.entry_prices = {}  # symbol -> entry_price (用于止损)
        self.positions = {}     # symbol -> current_position

    def subscribe(self, symbols):
        """订阅行情数据"""
        for symbol in symbols:
            print(f"[订阅] {symbol}")
            # K线数据 (日线)
            kline = self.api.get_kline_serial(
                symbol,
                duration_seconds=86400,
                data_length=max(self.slow_ma, 60) + 20
            )
            self.klines[symbol] = kline

            # 实时行情
            quote = self.api.get_quote(symbol)
            self.quotes[symbol] = quote

            # 仓位管理
            from tqsdk import TargetPosTask
            self.pos_tasks[symbol] = TargetPosTask(self.api, symbol)

            self.entry_prices[symbol] = None
            self.positions[symbol] = 0

        self.symbols = symbols

    def on_bar(self, symbol):
        """处理新的K线数据"""
        kline = self.klines[symbol]
        if kline is None or len(kline) < self.slow_ma:
            return

        # --- 1. 计算均线 ---
        close = kline['close']
        ma_fast = close.rolling(self.fast_ma).mean()
        ma_mid = close.rolling(self.mid_ma).mean()
        ma_slow = close.rolling(self.slow_ma).mean()

        # --- 2. 计算ATR ---
        high = kline['high']
        low = kline['low']
        atr = self._calc_atr(high, low, close, 14)

        if atr is None or atr == 0:
            return

        last_close = close.iloc[-1]
        ma_f_v = ma_fast.iloc[-1]
        ma_m_v = ma_mid.iloc[-1]
        ma_s_v = ma_slow.iloc[-1]
        prev_ma_f = ma_fast.iloc[-2]
        prev_ma_m = ma_mid.iloc[-2]
        prev_ma_s = ma_slow.iloc[-2]

        # --- 3. 趋势判断 ---
        # 多头排列: fast > mid > slow
        is_bull = (ma_f_v > ma_m_v > ma_s_v)
        # 空头排列: fast < mid < slow
        is_bear = (ma_f_v < ma_m_v < ma_s_v)

        # 趋势刚刚形成(前一周期未完全排列)
        trend_just_started_bull = is_bull and not (prev_ma_f > prev_ma_m > prev_ma_s)
        trend_just_started_bear = is_bear and not (prev_ma_f < prev_ma_m < prev_ma_s)

        # --- 4. 信号判断 ---
        signal = 0  # 0=持仓观望, 1=做多, -1=做空

        if trend_just_started_bull:
            signal = 1
        elif trend_just_started_bear:
            signal = -1
        elif self.positions[symbol] > 0 and not is_bull:
            # 多头但趋势不再 → 平仓
            signal = -1  # 先平多
        elif self.positions[symbol] < 0 and not is_bear:
            signal = 1   # 先平空

        # --- 5. 止损检查 ---
        stop_loss = False
        if self.entry_prices[symbol] is not None and self.positions[symbol] != 0:
            entry = self.entry_prices[symbol]
            stop_dist = atr * self.atr_mult
            if self.positions[symbol] > 0:
                # 多头止损
                if last_close < entry - stop_dist:
                    stop_loss = True
                    signal = -1  # 平多
            else:
                # 空头止损
                if last_close > entry + stop_dist:
                    stop_loss = True
                    signal = 1   # 平空

        # --- 6. 仓位计算 ---
        target_pos = self.positions[symbol]

        if signal == 1:
            # 做多(或平空)
            if self.positions[symbol] <= 0:
                pos_size = self._calc_position_size(symbol, atr)
                target_pos = pos_size
                self.entry_prices[symbol] = last_close
                self.positions[symbol] = target_pos
                reason = "趋势做多" if not stop_loss else "止损平空"
                print(f"[开多] {symbol} 价格:{last_close:.1f} 仓位:{target_pos} ATR:{atr:.2f} {reason}")

        elif signal == -1:
            # 做空(或平多)
            if self.positions[symbol] >= 0:
                pos_size = self._calc_position_size(symbol, atr)
                target_pos = -pos_size
                self.entry_prices[symbol] = last_close
                self.positions[symbol] = target_pos
                reason = "趋势做空" if not stop_loss else "止损平多"
                print(f"[开空] {symbol} 价格:{last_close:.1f} 仓位:{target_pos} ATR:{atr:.2f} {reason}")

        # 执行调仓
        self.pos_tasks[symbol].set_target_volume(target_pos)

    def on_tick(self):
        """实时检查止损 (盘中盯盘)"""
        for symbol in self.symbols:
            if self.entry_prices[symbol] is None or self.positions[symbol] == 0:
                continue

            kline = self.klines[symbol]
            if kline is None or len(kline) < 14:
                continue

            high = kline['high']
            low = kline['low']
            close = kline['close']
            atr = self._calc_atr(high, low, close, 14)
            if atr is None or atr == 0:
                continue

            quote = self.quotes[symbol]
            last_price = quote['last_price']
            entry = self.entry_prices[symbol]
            stop_dist = atr * self.atr_mult

            # 盘中止损
            if self.positions[symbol] > 0 and last_price < entry - stop_dist:
                print(f"[盘中止损] {symbol} 开仓:{entry:.1f} 现价:{last_price:.1f}")
                self.pos_tasks[symbol].set_target_volume(0)
                self.positions[symbol] = 0
                self.entry_prices[symbol] = None

            elif self.positions[symbol] < 0 and last_price > entry + stop_dist:
                print(f"[盘中止损] {symbol} 开仓:{entry:.1f} 现价:{last_price:.1f}")
                self.pos_tasks[symbol].set_target_volume(0)
                self.positions[symbol] = 0
                self.entry_prices[symbol] = None

    def _calc_atr(self, high, low, close, n=14):
        """计算ATR (平均真实波幅)"""
        try:
            prev_close = close.shift(1)
            tr1 = high - low
            tr2 = (high - prev_close).abs()
            tr3 = (low - prev_close).abs()
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            atr = tr.rolling(n).mean().iloc[-1]
            return atr if not np.isnan(atr) else None
        except:
            return None

    def _calc_position_size(self, symbol, atr):
        """基于ATR和风险预算计算仓位"""
        quote = self.quotes.get(symbol)
        if quote is None or atr is None or atr == 0:
            return 1

        last_price = quote['last_price']
        if last_price is None or last_price == 0:
            return 1

        # 每笔风险 = 总资金 × 单笔最大亏损比例
        risk_per_trade = self.total_cash * self.risk_cfg.get('max_loss_per_trade', 0.02)

        # 每手风险价值 = ATR × 每点价格 × atr_mult
        # 简化: 假设每点1元(期货实际每品种不同，需查合约乘数)
        point_value = self._get_point_value(symbol)
        risk_per_contract = atr * point_value * self.atr_mult

        if risk_per_contract <= 0:
            return 1

        # 目标手数
        max_pos = max(1, int(risk_per_trade / risk_per_contract))
        # 不超过最大持仓限制
        return min(max_pos, self.max_pos)

    def _get_point_value(self, symbol):
        """获取合约每点价值(元)"""
        # 常见品种每点价值 (简化处理, 实际应通过API获取)
        mapping = {
            'SHFE': {'rb': 10, 'au': 1000, 'cu': 5, 'al': 5, 'zn': 5, 'ru': 10},
            'DCE': {'i': 100, 'm': 10, 'c': 10, 'p': 10, 'j': 100, 'jm': 60},
            'CZCE': {'MA': 10, 'TA': 5, 'FG': 20, 'ZC': 100, 'RM': 10, 'OI': 10},
            'CFFEX': {'IF': 300, 'IH': 300, 'IC': 200, 'T': 10000, 'TF': 10000},
            'INE': {'sc': 1000, 'lu': 10},
        }
        exchange = symbol.split('.')[0]
        product = ''.join(c for c in symbol.split('.')[1] if not c.isdigit())
        return mapping.get(exchange, {}).get(product, 10)

    def run(self):
        """启动策略主循环"""
        print("=" * 60)
        print(f"  CTA趋势跟踪策略启动")
        print(f"  品种: {len(self.symbols)} 个")
        print(f"  均线: {self.fast_ma}/{self.mid_ma}/{self.slow_ma}")
        print(f"  ATR止损: {self.atr_mult}倍")
        print("=" * 60)

        from tqsdk.exceptions import BacktestFinished

        while True:
            try:
                self.api.wait_update()
            except BacktestFinished:
                print("\n回测结束")
                break

            # 检查是否有新的日K线
            for symbol in self.symbols:
                kline = self.klines[symbol]
                if self.api.is_changing(kline.iloc[-1], "datetime"):
                    self.on_bar(symbol)

            # 盘中实时止损(每个tick检查)
            self.on_tick()
