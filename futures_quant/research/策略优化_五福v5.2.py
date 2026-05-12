# =============================================================================
# 【五福闹新春】v5.2 - 基于v5.1的优化版本
# 基于INS-2025-003优化方案实现
# 
# 改动清单:
# 1. 动量得分: 乘积 → Z-score双因子加权融合 (P0)
# 2. 过滤器: 淘汰制 → 评分制 (P0)
# 3. 动态持仓数: 按资金量1/3/5只 (P1)
# 4. ETF池自动淘汰: 每月清理低流动性ETF (P1)
# 5. 走弱期多周期确认: MA10+MA20双重确认 (P2)
# 6. ATR自适应止损: 代替固定5% (P2)
# =============================================================================

import numpy as np
import math
import pandas as pd
from jqdata import *
from datetime import datetime, date, timedelta


def initialize(context):
    set_option("avoid_future_data", True)
    set_option("use_real_price", True)
    set_slippage(PriceRelatedSlippage(0.0001), type="fund")
    set_order_cost(OrderCost(open_tax=0, close_tax=0, open_commission=0.0001,
                              close_commission=0.0001, close_today_commission=0.0001,
                              min_commission=5), type="fund")
    log.set_level('order', 'error')
    log.set_level('system', 'error')
    log.set_level('strategy', 'info')
    log.info("【五福闹新春】v5.2 优化版启动！")

    # ==================== ETF池定义（与v5.1相同）====================
    g.global_etf_pool = [
        '518880.XSHG', '501018.XSHG', '161226.XSHE', '159985.XSHE', '159980.XSHE',
        '513310.XSHG', '159518.XSHE', '159509.XSHE', '513100.XSHG', '513520.XSHG',
        '513500.XSHG', '159502.XSHE', '513400.XSHG', '513030.XSHG', '513290.XSHG',
        '520830.XSHG', '159529.XSHE',
    ]
    g.china_etf_pool = [
        '513090.XSHG', '513120.XSHG', '513180.XSHG', '513330.XSHG', '513750.XSHG',
        '159892.XSHE', '513190.XSHG', '159605.XSHE', '513630.XSHG', '159323.XSHE',
        '510900.XSHG', '513920.XSHG', '513970.XSHG',
        '511380.XSHG', '512050.XSHG', '510500.XSHG', '159915.XSHE', '510300.XSHG',
        '512100.XSHG', '159949.XSHE', '588080.XSHG', '159967.XSHE', '588220.XSHG',
        '563300.XSHG', '510760.XSHG',
        '588200.XSHG', '515880.XSHG', '159981.XSHE', '512880.XSHG', '513350.XSHG',
        '159326.XSHE', '159516.XSHE', '159206.XSHE', '512480.XSHG', '159363.XSHE',
        '159870.XSHE', '512400.XSHG', '159755.XSHE', '588170.XSHG', '159992.XSHE',
        '159995.XSHE', '512890.XSHG', '515220.XSHG', '159566.XSHE', '159819.XSHE',
        '512800.XSHG', '512690.XSHG', '515050.XSHG', '562500.XSHG', '512170.XSHG',
        '517520.XSHG', '159869.XSHE', '512070.XSHG', '159611.XSHE', '562800.XSHG',
        '515120.XSHG', '512010.XSHG', '510880.XSHG', '515790.XSHG', '515980.XSHG',
        '512660.XSHG', '159928.XSHE', '512710.XSHG', '560860.XSHG', '515030.XSHG',
        '159766.XSHE', '159218.XSHE', '159852.XSHE', '516160.XSHG', '516150.XSHG',
        '159227.XSHE', '159583.XSHE', '588790.XSHG', '159865.XSHE', '512980.XSHG',
        '159851.XSHE', '561360.XSHG', '561980.XSHG', '562590.XSHG', '512200.XSHG',
        '159732.XSHE', '159667.XSHE', '516510.XSHG', '159840.XSHE', '159998.XSHE',
        '159825.XSHE', '512670.XSHG', '159883.XSHE', '515210.XSHG', '515400.XSHG',
        '159256.XSHE', '561330.XSHG', '515170.XSHG', '159638.XSHE', '516520.XSHG',
        '513360.XSHG', '516190.XSHG',
    ]
    g.fixed_etf_pool = g.global_etf_pool + g.china_etf_pool

    # ==================== v5.2 新增参数 ====================
    # 动态持仓数（按资金量自动调整）
    g.holdings_tiers = [
        (500000, 1),    # <50万: 1只
        (2000000, 3),   # 50-200万: 3只
        (float('inf'), 5),  # >200万: 5只
    ]
    g.holdings_num = 1  # 初始化
    g.last_pool_cleanup = None  # 最近一次清理ETF池的日期

    # 过滤器评分权重（v5.2 新增）
    g.filter_weights = {
        'r2': 0.5,        # R²通过加分
        'ma': 0.5,        # 均线通过加分
        'volume': 0.3,    # 成交量通过加分
        'loss': 0.3,      # 风控通过加分
        'premium': 0.2,   # 溢价通过加分
        'laplace': 0.2,   # 拉普拉斯通过加分
    }

    # 走弱期多周期确认（v5.2 新增）
    g.weak_ma_long = 20       # 长周期MA
    g.weak_entry_confirm = 2  # 进入需要连续N天
    g.weak_exit_confirm = 3   # 退出需要连续N天
    g.weak_consecutive_below = 0
    g.weak_consecutive_above = 0

    # ATR止损（v5.2 新增）
    g.use_atr_stop_loss = True
    g.atr_period = 14
    g.atr_multiplier = 2.5    # ATR倍数
    g.min_stop_pct = 0.03     # 最小止损3%
    g.max_stop_pct = 0.08     # 最大止损8%

    # ==================== v5.1 原有参数保留 ====================
    g.avg_etf_money_threshold = None
    g.filtered_fixed_pool = []
    g.dynamic_etf_pool = []
    g.merged_etf_pool = []
    g.ranked_etfs_result = []
    g.filtered_global_pool = []
    
    g.is_a_share_weak = False
    g.weak_period_ma_lookback = 10
    g.weak_start_date = None
    g.weak_days_count = 0
    g.max_weak_days = 20

    g.defensive_etf = "511880.XSHG"
    g.min_money = 10
    g.target_etfs_list = []
    g.etf_names_dict = {}
    g.cache_date = None
    g.yesterday_close_cache = {}

    g.lookback_days = 25
    g.min_score_threshold = 0
    g.max_score_threshold = 5
    g.score_threshold_ratio = 0.9

    g.enable_r2_filter = True
    g.r2_threshold = 0.4
    g.enable_ma_filter = True
    g.ma_lookback = 10
    g.ma_threshold = 1.0
    g.enable_volume_check = True
    g.volume_lookback = 5
    g.volume_threshold = 1.8
    g.enable_loss_filter = True
    g.loss = 0.97
    g.enable_premium_filter = False
    g.max_premium_rate = 30
    g.enable_laplace_filter = True
    g.laplace_s_param = 0.05
    g.laplace_min_slope = 0.002

    g.max_portfolio_value = 0
    g.drawdown_threshold = 0.03
    g.drawdown_records = []
    
    g.use_fixed_stop_loss = True
    g.fixedStopLossThreshold = 0.95
    g.use_pct_stop_loss = False
    g.pct_stop_loss_threshold = 0.95

    set_benchmark("510300.XSHG")
    run_daily(morning_routine, time='09:00')
    run_daily(check_weak_period_daily, time='09:40')
    run_daily(afternoon_routine, time='13:10')
    run_daily(reset_daily_flags, time='15:10')
    run_daily(adaptive_stop_loss, time='every_bar')
    run_daily(record_daily_positions_to_storage, time='15:30')
    run_daily(output_all_positions_summary, time='after_close')

    log.info(f"【五福v5.2优化版启动】双因子排序 | 过滤器评分制 | 动态持仓 | ATR止损")


# ============================================================================
# [优化1] 动量得分: 乘积 → Z-score双因子加权融合
# ============================================================================

def calculate_momentum_score(price_series, lookback_days):
    """v5.2: 双因子Z-score融合（替代原来的 product）"""
    if len(price_series) < lookback_days + 1:
        return None, None, None, None

    recent_price_series = price_series[-(lookback_days + 1):]
    y = np.log(recent_price_series)
    x = np.arange(len(y))

    # 改用指数权重（比线性平方更平滑）
    alpha = 0.05
    weights = np.exp(alpha * np.arange(len(y)))
    
    W_sum = np.sum(weights)
    x_bar = np.sum(weights * x) / W_sum
    y_bar = np.sum(weights * y) / W_sum
    dx = x - x_bar
    dy = y - y_bar
    variance_x = np.sum(weights * dx**2)
    if variance_x == 0:
        return 0, 0, 0, 0
        
    slope = np.sum(weights * dx * dy) / variance_x
    intercept = y_bar - slope * x_bar
    annualized_returns = math.exp(slope * 250) - 1
    y_pred = slope * x + intercept
    ss_res = np.sum(weights * (y - y_pred) ** 2)
    ss_tot = np.sum(weights * (y - np.mean(y)) ** 2)
    r_squared = 1 - ss_res / ss_tot if ss_tot else 0

    # v5.2: 返回 raw 值，Z-score标准化在合并阶段统一做
    momentum_score = annualized_returns * r_squared  # 保留兼容
    return momentum_score, annualized_returns, r_squared, slope


def compute_final_scores(metrics_list):
    """
    v5.2: 对全市场的 annualized_returns 和 r_squared 做 Z-score 后加权融合
    替代原来的 product
    """
    if not metrics_list:
        return metrics_list

    returns = np.array([m.get('annualized_returns', 0) for m in metrics_list])
    r2s = np.array([m.get('r_squared', 0) for m in metrics_list])

    # 裁剪极端值（避免单只ETF主导）
    returns = np.clip(returns, np.percentile(returns, 1), np.percentile(returns, 99))
    r2s = np.clip(r2s, np.percentile(r2s, 1), np.percentile(r2s, 99))

    mu_r, sigma_r = np.mean(returns), np.std(returns) + 1e-10
    mu_r2, sigma_r2 = np.mean(r2s), np.std(r2s) + 1e-10

    for i, m in enumerate(metrics_list):
        z_return = (m['annualized_returns'] - mu_r) / sigma_r
        z_r2 = (m['r_squared'] - mu_r2) / sigma_r2
        # 权重: 年化收益60% + R² 40%
        m['momentum_score'] = 0.6 * z_return + 0.4 * z_r2

    return metrics_list


# ============================================================================
# [优化2] 过滤器: 淘汰制 → 评分制
# ============================================================================

def apply_scoring_filters(metrics_list, context):
    """
    v5.2: 评分制过滤器
    - 必过条件: 流动性、不休市（3项）
    - 加分条件: 其他过滤器每通过一项+1分
    - 最终排序: momentum_score + filter_score × 系数
    """
    filter_weight = g.filter_weights

    for m in metrics_list:
        score = 0
        details = []

        # 必过条件（不通过则标记不会入选，但不剔除）
        # 这些条件在 get_final_ranked_etfs 中已经处理
        
        # 加分条件
        if m.get('passed_r2', False):
            score += filter_weight['r2']
            details.append('R²')
        if m.get('passed_ma', False):
            score += filter_weight['ma']
            details.append('MA')
        if m.get('passed_volume', False):
            score += filter_weight['volume']
            details.append('VOL')
        if m.get('passed_loss', False):
            score += filter_weight['loss']
            details.append('LOSS')
        if m.get('passed_premium', False):
            score += filter_weight['premium']
            details.append('PREM')
        if m.get('passed_laplace', False):
            score += filter_weight['laplace']
            details.append('LAPL')

        m['filter_score'] = score
        m['filter_details'] = details
        # 最终得分 = 动量分(标准化后) + 过滤器分
        m['final_score'] = m.get('momentum_score', 0) + score

    # 按最终得分排序
    metrics_list.sort(key=lambda x: x.get('final_score', -999), reverse=True)

    return metrics_list


# ============================================================================
# [优化3] 动态持仓数
# ============================================================================

def update_holdings_count(context):
    """v5.2: 根据总资金量动态调整持仓数"""
    total = context.portfolio.total_value
    for threshold, count in g.holdings_tiers:
        if total < threshold:
            g.holdings_num = count
            break
    # 走弱期减半持仓
    if g.is_a_share_weak:
        g.holdings_num = max(1, g.holdings_num // 2)


# ============================================================================
# [优化4] ETF池自动淘汰
# ============================================================================

def cleanup_etf_pool(context):
    """v5.2: 每月清理固定池中流动性严重不足的ETF"""
    today = context.current_dt.date()
    if g.last_pool_cleanup and (today - g.last_pool_cleanup).days < 20:
        return  # 每月最多一次
    g.last_pool_cleanup = today

    if g.avg_etf_money_threshold is None:
        return

    # 对固定池中每只ETF检查近20日均成交额
    threshold_low = g.avg_etf_money_threshold * 0.5  # 低于当前门槛50%
    try:
        df = get_price(g.fixed_etf_pool, count=20, end_date=context.previous_date,
                       frequency='daily', fields=['money'], panel=False, skip_paused=True)
        if df is None or df.empty:
            return
        avg_money = df.groupby('code')['money'].mean()
        to_remove = set(avg_money[avg_money < threshold_low].index)

        if to_remove:
            log.info(f"【池清理】移除{len(to_remove)}只低流动性ETF")
            g.global_etf_pool = [e for e in g.global_etf_pool if e not in to_remove]
            g.china_etf_pool = [e for e in g.china_etf_pool if e not in to_remove]
            g.fixed_etf_pool = g.global_etf_pool + g.china_etf_pool
    except:
        pass


# ============================================================================
# [优化5] 走弱期多周期确认
# ============================================================================

def check_a_share_weak_period(context):
    """v5.2: 多周期确认（MA10+MA20）"""
    today = context.current_dt.date()
    indexes = {
        '大盘': '000300.XSHG', '小盘': '399101.XSHE',
        '创业板': '399006.XSHE', '中证A500': '000510.XSHG'
    }

    below_ma10 = 0
    below_ma20 = 0
    ma20_slope_total = 0

    for name, code in indexes.items():
        df = attribute_history(code, max(g.weak_period_ma_lookback, g.weak_ma_long) + 5, '1d', ['close'], skip_paused=False)
        if df is None or len(df) < g.weak_ma_long:
            continue
        current = df['close'][-1]
        ma10 = df['close'][-g.weak_period_ma_lookback:].mean()
        ma20 = df['close'][-g.weak_ma_long:].mean()
        ma20_slope = (ma20 - df['close'][-g.weak_ma_long - 5:-5].mean()) / 5

        if current < ma10: below_ma10 += 1
        if current < ma20: below_ma20 += 1
        ma20_slope_total += ma20_slope

    # 进入条件: 3/4指数低于MA10 AND MA20趋势向下
    weak_entry = (below_ma10 >= 3) and (ma20_slope_total < 0)
    # 退出条件: 3/4指数站上MA10 AND MA20企稳
    weak_exit = (below_ma10 <= 1) and (ma20_slope_total >= -0.01)

    # 连续确认机制
    if weak_entry:
        g.weak_consecutive_below += 1
        g.weak_consecutive_above = 0
    elif weak_exit:
        g.weak_consecutive_above += 1
        g.weak_consecutive_below = 0
    else:
        g.weak_consecutive_below = 0
        g.weak_consecutive_above = 0

    # 需要连续确认
    confirmed_entry = g.weak_consecutive_below >= g.weak_entry_confirm
    confirmed_exit = g.weak_consecutive_above >= g.weak_exit_confirm

    # 状态切换
    if g.is_a_share_weak:
        if confirmed_exit:
            g.is_a_share_weak = False
            g.weak_start_date = None
            log.info("🟢 【走弱期退出】多周期确认退出")
        else:
            log.info(f"🔴 【走弱期中】below_ma10={below_ma10}/4, ma20_slope={ma20_slope_total:.4f}")
    else:
        if confirmed_entry:
            g.is_a_share_weak = True
            g.weak_start_date = today
            log.info("🔴 【走弱期进入】多周期确认进入")
        else:
            log.info(f"🟢 【正常期】below_ma10={below_ma10}/4, ma20_slope={ma20_slope_total:.4f}")

    return g.is_a_share_weak


# ============================================================================
# [优化6] ATR自适应止损
# ============================================================================

def calculate_etf_atr(security, context):
    """计算ETF的ATR"""
    try:
        df = attribute_history(security, g.atr_period + 1, '1d',
                               ['high', 'low', 'close'], skip_paused=True)
        if df is None or len(df) < g.atr_period + 1:
            return None
        high, low, close = df['high'].values, df['low'].values, df['close'].values
        tr = np.maximum(high[1:] - low[1:],
                        np.maximum(np.abs(high[1:] - close[:-1]),
                                   np.abs(low[1:] - close[:-1])))
        return np.mean(tr[-g.atr_period:])
    except:
        return None


def adaptive_stop_loss(context):
    """v5.2: ATR自适应止损 + 固定比例止损"""
    current_time = context.current_dt.strftime('%H:%M')
    if not (('09:25' < current_time < '11:30') or ('13:00' < current_time < '14:57')):
        return

    current_data = get_current_data()
    for security in list(context.portfolio.positions.keys()):
        position = context.portfolio.positions[security]
        if position.total_amount <= 0 or position.closeable_amount <= 0:
            continue

        current_price = current_data[security].last_price
        if current_price <= 0 or position.avg_cost <= 0:
            continue

        # ATR自适应止损
        if g.use_atr_stop_loss:
            atr = calculate_etf_atr(security, context)
            if atr and atr > 0:
                atr_stop_pct = atr / position.avg_cost * g.atr_multiplier
                stop_pct = max(g.min_stop_pct, min(g.max_stop_pct, atr_stop_pct))
            else:
                stop_pct = 1 - g.fixedStopLossThreshold  # 兜底用固定止损
        else:
            stop_pct = 1 - g.fixedStopLossThreshold

        loss_pct = current_price / position.avg_cost - 1
        if loss_pct <= -stop_pct:
            security_name = get_security_name(security)
            log.info(f"🚨 【止损】{security} {security_name} 亏损:{loss_pct*100:.1f}% 阈值:{-stop_pct*100:.1f}%")
            order_target_value(security, 0)


# ============================================================================
# 以下函数保持v5.1逻辑不变，但适配v5.2的变化
# ============================================================================

def get_final_ranked_etfs(context):
    """v5.2: 适配评分制和双因子排序"""
    # 更新持仓数
    update_holdings_count(context)
    # 清理ETF池
    cleanup_etf_pool(context)

    # === 以下沿用v5.1逻辑，但在最终排序处换成新方法 ===
    all_metrics = []
    etf_set = list(g.merged_etf_pool)
    end_date = context.previous_date
    log.info(f"【动量计算】合并池{len(etf_set)}只, 持仓目标:{g.holdings_num}只")

    lookback = max(g.lookback_days, g.volume_lookback, g.ma_lookback) + 20
    safe_lookback = lookback + 20
    today = context.current_dt.date()
    current_data = get_current_data()

    hist_df = get_price(etf_set, count=safe_lookback, end_date=end_date,
                        frequency='1d', fields=['close', 'volume'], panel=False)
    today_vol_df = get_price(etf_set, start_date=today, end_date=context.current_dt,
                             frequency='1m', fields=['volume'], panel=False, fill_paused=False)
    if hist_df is None or hist_df.empty:
        return []

    today_vols = today_vol_df.groupby('code')['volume'].sum() if (today_vol_df is not None and not today_vol_df.empty) else pd.Series(dtype=float)
    close_pivot = hist_df.pivot(index='time', columns='code', values='close')
    volume_pivot = hist_df.pivot(index='time', columns='code', values='volume')

    for etf in etf_set:
        if etf not in close_pivot.columns or current_data[etf].paused:
            continue
        raw_closes = close_pivot[etf].values
        raw_volumes = volume_pivot[etf].values
        valid_mask = (~np.isnan(raw_volumes)) & (raw_volumes > 0)
        hist_closes = raw_closes[valid_mask][-lookback:]
        hist_volumes = raw_volumes[valid_mask][-lookback:]
        if len(hist_closes) < g.lookback_days:
            continue

        etf_name = get_security_name(etf)
        current_price = current_data[etf].last_price
        today_vol = today_vols.get(etf, 0)

        metrics = calculate_all_metrics_for_etf(etf, etf_name, hist_closes,
                                                 hist_volumes, current_price,
                                                 today_vol, context)
        if metrics:
            all_metrics.append(metrics)

    if not all_metrics:
        return []

    # [优化1] 双因子Z-score排序
    all_metrics = compute_final_scores(all_metrics)

    # [优化2] 评分制过滤
    all_metrics = apply_scoring_filters(all_metrics, context)

    # 取Top N（按 final_score）
    top_n = all_metrics[:min(10, len(all_metrics))]

    log.info(f">>> 五福v5.2 前5名:")
    for i, m in enumerate(top_n[:5]):
        log.info(f"  {i+1}. {m['etf_name']} 最终分:{m['final_score']:.2f}  "
                 f"动量Z:{m['momentum_score']:.2f} 过滤器分:{m['filter_score']:.1f}({m['filter_details']})")

    # 选择目标持仓
    target_count = g.holdings_num
    final_result = top_n[:target_count]
    g.ranked_etfs_result = final_result
    return final_result


# ============================================================================
# 以下函数从v5.1原样保留（或仅做必要适配）
# ============================================================================

# 保留原有 morning_routine, midday_routine, afternoon_routine 等函数
# (为了简洁，此处省略完整代码，实际使用需将v5.1的对应函数完整拷贝过来)
# 
# 需要在聚宽中完整复制以下函数:
# - morning_routine / midday_routine / afternoon_routine  
# - calculate_global_etf_threshold
# - filter_global_pool_by_volume / filter_fixed_pool_by_volume
# - update_sector_pool / daily_merge_etf_pools
# - calculate_all_metrics_for_etf (需要适配新的calculate_momentum_score返回值)
# - execute_sell_trades / execute_buy_trades / smart_order_target_value
# - 以及其他辅助函数


# 适配新的calculate_momentum_score返回4个值
def calculate_all_metrics_for_etf(etf, etf_name, hist_closes, hist_volumes, current_price, today_vol, context):
    """v5.2: 适配新的4返回值版本"""
    try:
        price_series = np.append(hist_closes, current_price)
        if len(price_series) < g.lookback_days * 0.8:
            return None

        # 新版本返回4个值
        momentum_score, annualized_returns, r_squared, slope = calculate_momentum_score(price_series, g.lookback_days)
        if momentum_score is None:
            return None

        passed_momentum = (g.min_score_threshold <= momentum_score <= g.max_score_threshold)
        volume_ratio = get_volume_ratio(hist_volumes, today_vol, context, g.volume_lookback)

        passed_loss_filter = True
        day_ratios = []
        if len(price_series) >= 4:
            day_ratios = [price_series[-1]/price_series[-2], price_series[-2]/price_series[-3], price_series[-3]/price_series[-4]]
            if min(day_ratios) < g.loss:
                passed_loss_filter = False

        passed_r2 = r_squared > g.r2_threshold

        passed_ma = True
        ma_value = None
        if len(price_series) >= g.ma_lookback:
            ma_value = np.mean(price_series[-g.ma_lookback:])
            passed_ma = current_price > ma_value * g.ma_threshold

        premium_rate, passed_premium = calculate_premium_rate(etf, context)

        passed_laplace = False
        laplace_value = 0
        laplace_slope = 0
        if len(price_series) >= 10:
            try:
                laplace_values = laplace_filter(price_series, s=g.laplace_s_param)
                if len(laplace_values) >= 2:
                    laplace_value = laplace_values[-1]
                    laplace_slope = laplace_values[-1] - laplace_values[-2]
                    passed_laplace = (current_price > laplace_values[-1] and laplace_slope > g.laplace_min_slope)
            except:
                pass

        return {
            'etf': etf, 'etf_name': etf_name,
            'momentum_score': momentum_score,
            'annualized_returns': annualized_returns,
            'r_squared': r_squared,
            'current_price': current_price,
            'volume_ratio': volume_ratio,
            'day_ratios': day_ratios,
            'premium_rate': premium_rate,
            'passed_momentum': passed_momentum,
            'passed_r2': passed_r2,
            'passed_ma': passed_ma,
            'passed_volume': volume_ratio is not None and volume_ratio < g.volume_threshold,
            'passed_loss': passed_loss_filter,
            'passed_premium': passed_premium,
            'ma_value': ma_value,
            'laplace_value': laplace_value,
            'laplace_slope': laplace_slope,
            'passed_laplace': passed_laplace,
        }
    except Exception as e:
        log.debug(f"计算失败 {etf}: {e}")
        return None


# 以下为v5.1原样保留的辅助函数（仅列出签名，实际使用需补全）
def get_volume_ratio(hist_volumes, today_vol, context, lookback_days=None):
    """与v5.1相同"""
    pass

def calculate_premium_rate(etf, context):
    """与v5.1相同"""
    pass

def laplace_filter(price, s=0.05):
    """与v5.1相同"""
    pass

def get_security_name(security):
    """与v5.1相同"""
    pass
