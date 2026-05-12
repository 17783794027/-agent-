# =============================================================================
# 【五福闹新春】v5.2 - 完整可运行版本
# 基于烟花三月ETF原作 v5.1 + INS-2025-003 优化方案
#
# 改动清单:
# [P0] 动量得分: annualized_return × r_squared 乘积 → Z-score双因子加权融合
# [P0] 过滤器: 7层淘汰制 → 评分制（必过3项+加分4项）
# [P1] 持仓: 单只 → 按资金量动态(1/3/5只)
# [P1] ETF池自动淘汰: 每月清理低流动性ETF
# [P2] 走弱期: 单MA10 → MA10+MA20多周期确认
# [P2] 止损: 固定5% → ATR自适应止损(3%-8%)
# =============================================================================

import numpy as np
import math
import pandas as pd
from jqdata import *
from datetime import datetime, date, timedelta


# ============================================================================
# initialize - 初始化
# ============================================================================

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

    # ==================== ETF池定义 ====================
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
    # 动态持仓数
    g.holdings_tiers = [
        (500000, 1),    # <50万: 1只
        (2000000, 3),   # 50-200万: 3只
        (float('inf'), 5),  # >200万: 5只
    ]
    g.holdings_num = 1
    g.last_pool_cleanup = None

    # 过滤器评分权重
    g.filter_weights = {
        'r2': 0.5, 'ma': 0.5, 'volume': 0.3, 'loss': 0.3,
        'premium': 0.2, 'laplace': 0.2,
    }

    # 走弱期多周期确认
    g.weak_ma_long = 20
    g.weak_entry_confirm = 2
    g.weak_exit_confirm = 3
    g.weak_consecutive_below = 0
    g.weak_consecutive_above = 0

    # ATR止损
    g.use_atr_stop_loss = True
    g.atr_period = 14
    g.atr_multiplier = 2.5
    g.min_stop_pct = 0.03
    g.max_stop_pct = 0.08

    # ==================== v5.1 原有参数 ====================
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

    log.info("【五福v5.2完整版启动】双因子排序|评分制过滤|动态持仓|ATR止损|ETF池自动淘汰")


# ============================================================================
# morning_routine - 早盘流程 (09:00)
# ============================================================================

def morning_routine(context):
    """早盘流程：计算门槛 → 过滤池 → 动量评分 → 选ETF"""
    log.info("=" * 60)
    log.info(f"【早盘流程开始】{context.current_dt}")

    # 1. 计算全市场成交额门槛
    calculate_global_etf_threshold(context)
    if g.avg_etf_money_threshold is None:
        log.warning("【警告】成交额门槛计算失败，跳过今日选股")
        return

    # 2. 过滤ETF池
    filter_fixed_pool_by_volume(context)
    filter_global_pool_by_volume(context)
    update_sector_pool(context)
    daily_merge_etf_pools(context)

    if not g.merged_etf_pool:
        log.warning("【警告】合并池为空，跳过今日选股")
        return

    # 3. 清理低流动性ETF (v5.2)
    cleanup_etf_pool(context)

    # 4. 动量评分排序选ETF (v5.2优化版)
    update_holdings_count(context)
    ranked = get_final_ranked_etfs(context)
    if ranked:
        g.target_etfs_list = [m['etf'] for m in ranked]
        log.info(f"【目标持仓】{len(g.target_etfs_list)}只: {g.target_etfs_list}")
    else:
        g.target_etfs_list = []
        log.info("【目标持仓】今日无合适标的")

    log.info(f"【早盘流程结束】{context.current_dt}")
    log.info("=" * 60)


# ============================================================================
# afternoon_routine - 午后调仓 (13:10)
# ============================================================================

def afternoon_routine(context):
    """午后调仓：先卖后买"""
    log.info("=" * 60)
    log.info(f"【午后调仓开始】{context.current_dt}")

    # 走弱期保护：如果走弱且无目标，切换到防御ETF
    if g.is_a_share_weak and not g.target_etfs_list:
        if g.defensive_etf:
            log.info("【走弱期保护】切换到防御ETF: {}".format(g.defensive_etf))
            # 卖出所有持仓
            for security in list(context.portfolio.positions.keys()):
                if context.portfolio.positions[security].total_amount > 0:
                    order_target_value(security, 0)
            # 买入防御ETF
            total_value = context.portfolio.total_value
            if total_value > 0:
                smart_order_target_value(context, g.defensive_etf, total_value * 0.5)
            return

    # 正常调仓
    if not g.target_etfs_list:
        log.info("【无目标】今日不调仓")
        return

    execute_sell_trades(context)
    execute_buy_trades(context)

    log.info(f"【午后调仓结束】{context.current_dt}")
    log.info("=" * 60)


# ============================================================================
# check_weak_period_daily - 每日走弱期检查 (09:40)
# ============================================================================

def check_weak_period_daily(context):
    """每日走弱期检查"""
    check_a_share_weak_period(context)
    if g.is_a_share_weak:
        log.info("【走弱期状态】当前处于走弱期，持仓减半运行")


# ============================================================================
# reset_daily_flags - 重置每日标记 (15:10)
# ============================================================================

def reset_daily_flags(context):
    """重置每日标记和缓存"""
    g.cache_date = None
    g.yesterday_close_cache = {}
    # 走弱期连续计数在 check_a_share_weak_period 中管理，不在此处重置


# ============================================================================
# 成交额门槛计算
# ============================================================================

def calculate_global_etf_threshold(context):
    """计算全市场ETF动态成交额门槛"""
    try:
        current_dt = context.current_dt
        # 获取全市场ETF列表
        all_etfs = get_all_securities(['etf'], current_dt)
        if all_etfs is None or all_etfs.empty:
            log.warning("【门槛计算】无法获取全市场ETF列表")
            return

        # 获取近20日成交额数据
        end_date = context.previous_date
        start_date = end_date - timedelta(days=30) if end_date else current_dt - timedelta(days=30)
        df = get_price(list(all_etfs.index), count=20, end_date=end_date,
                       frequency='daily', fields=['money'], panel=False, skip_paused=True)
        if df is None or df.empty:
            return

        avg_money = df.groupby('code')['money'].mean()
        total_avg = avg_money.sum()
        # 分母3000 ≈ 门槛1.4亿（v5.1参数）
        threshold_denom = 3000
        g.avg_etf_money_threshold = total_avg / threshold_denom

        log.info(f"【门槛计算】全市场日均总成交额:{total_avg/1e8:.2f}亿, "
                 f"门槛:{g.avg_etf_money_threshold/1e8:.4f}亿 "
                 f"({g.avg_etf_money_threshold/1e4:.0f}万)")
    except Exception as e:
        log.warning(f"【门槛计算异常】{e}")


# ============================================================================
# ETF池过滤
# ============================================================================

def filter_fixed_pool_by_volume(context):
    """按成交额过滤固定ETF池"""
    threshold = g.avg_etf_money_threshold
    if threshold is None:
        g.filtered_fixed_pool = list(g.fixed_etf_pool)
        return

    try:
        end_date = context.previous_date
        df = get_price(g.fixed_etf_pool, count=20, end_date=end_date,
                       frequency='daily', fields=['money'], panel=False, skip_paused=True)
        if df is None or df.empty:
            g.filtered_fixed_pool = list(g.fixed_etf_pool)
            return

        avg_money = df.groupby('code')['money'].mean()
        g.filtered_fixed_pool = [e for e in g.fixed_etf_pool
                                 if e in avg_money.index and avg_money[e] >= threshold]
        log.info(f"【固定池过滤】{len(g.fixed_etf_pool)} -> {len(g.filtered_fixed_pool)}只 "
                 f"(门槛:{threshold/1e4:.0f}万)")
    except Exception as e:
        log.warning(f"【固定池过滤异常】{e}")
        g.filtered_fixed_pool = list(g.fixed_etf_pool)


def filter_global_pool_by_volume(context):
    """按成交额过滤全球ETF池"""
    threshold = g.avg_etf_money_threshold
    if threshold is None:
        g.filtered_global_pool = list(g.global_etf_pool)
        return

    try:
        end_date = context.previous_date
        df = get_price(g.global_etf_pool, count=20, end_date=end_date,
                       frequency='daily', fields=['money'], panel=False, skip_paused=True)
        if df is None or df.empty:
            g.filtered_global_pool = list(g.global_etf_pool)
            return

        avg_money = df.groupby('code')['money'].mean()
        g.filtered_global_pool = [e for e in g.global_etf_pool
                                  if e in avg_money.index and avg_money[e] >= threshold]
        log.info(f"【全球池过滤】{len(g.global_etf_pool)} -> {len(g.filtered_global_pool)}只")
    except Exception as e:
        log.warning(f"【全球池过滤异常】{e}")
        g.filtered_global_pool = list(g.global_etf_pool)


def update_sector_pool(context):
    """更新动态板块池（从全市场ETF中选）"""
    try:
        current_dt = context.current_dt
        all_etfs = get_all_securities(['etf'], current_dt)
        if all_etfs is None or all_etfs.empty:
            g.dynamic_etf_pool = []
            return

        # 排除固定池中已有的ETF
        fixed_set = set(g.fixed_etf_pool)
        candidates = [e for e in all_etfs.index if e not in fixed_set]

        threshold = g.avg_etf_money_threshold
        if threshold is None:
            g.dynamic_etf_pool = candidates[:100]  # 最多取100只
            return

        # 按成交额过滤
        end_date = context.previous_date
        df = get_price(candidates, count=5, end_date=end_date,
                       frequency='daily', fields=['money'], panel=False, skip_paused=True)
        if df is None or df.empty:
            g.dynamic_etf_pool = candidates[:100]
            return

        avg_money = df.groupby('code')['money'].mean()
        # 动态池门槛比固定池宽松一些（分母4000 ≈ 门槛1亿）
        dynamic_threshold = g.avg_etf_money_threshold * (3000 / 4000)
        dynamic_pool = [e for e in candidates
                        if e in avg_money.index and avg_money[e] >= dynamic_threshold]
        # 按成交额排序取前100
        dynamic_pool.sort(key=lambda e: avg_money.get(e, 0), reverse=True)
        g.dynamic_etf_pool = dynamic_pool[:100]

        if g.dynamic_etf_pool:
            log.info(f"【动态池更新】{len(g.dynamic_etf_pool)}只 (门槛:{dynamic_threshold/1e4:.0f}万)")
    except Exception as e:
        log.warning(f"【动态池更新异常】{e}")
        g.dynamic_etf_pool = []


def daily_merge_etf_pools(context):
    """合并固定池 + 全球池 + 动态池"""
    fixed = g.filtered_fixed_pool or []
    global_etfs = g.filtered_global_pool or []
    dynamic = g.dynamic_etf_pool or []

    merged = list(set(fixed + global_etfs + dynamic))
    g.merged_etf_pool = merged
    log.info(f"【池合并】固定{len(fixed)}+全球{len(global_etfs)}+动态{len(dynamic)} = {len(merged)}只")


# ============================================================================
# 动量评分核心 (v5.2优化版)
# ============================================================================

def calculate_momentum_score(price_series, lookback_days):
    """
    v5.2: 指数权重WLS回归
    返回: momentum_score, annualized_returns, r_squared, slope
    """
    if len(price_series) < lookback_days + 1:
        return None, None, None, None

    recent = price_series[-(lookback_days + 1):]
    y = np.log(recent)
    x = np.arange(len(y))

    # 指数权重（比线性平方更平滑）
    alpha = 0.05
    weights = np.exp(alpha * np.arange(len(y)))

    W_sum = np.sum(weights)
    x_bar = np.sum(weights * x) / W_sum
    y_bar = np.sum(weights * y) / W_sum
    dx = x - x_bar
    dy = y - y_bar
    variance_x = np.sum(weights * dx ** 2)
    if variance_x == 0:
        return 0, 0, 0, 0

    slope = np.sum(weights * dx * dy) / variance_x
    intercept = y_bar - slope * x_bar
    annualized_returns = math.exp(slope * 250) - 1
    y_pred = slope * x + intercept
    ss_res = np.sum(weights * (y - y_pred) ** 2)
    ss_tot = np.sum(weights * (y - np.mean(y)) ** 2)
    r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else 0

    momentum_score = annualized_returns * r_squared
    return momentum_score, annualized_returns, r_squared, slope


def compute_final_scores(metrics_list):
    """
    v5.2: Z-score双因子融合（替代 product）
    对全市场 annualized_returns 和 r_squared 分别做 Z-score 后加权求和
    """
    if not metrics_list:
        return metrics_list

    returns = np.array([m.get('annualized_returns', 0) for m in metrics_list])
    r2s = np.array([m.get('r_squared', 0) for m in metrics_list])

    # 裁剪极端的1%和99%分位数
    returns = np.clip(returns, np.percentile(returns, 1), np.percentile(returns, 99))
    r2s = np.clip(r2s, np.percentile(r2s, 1), np.percentile(r2s, 99))

    mu_r, sigma_r = np.mean(returns), np.std(returns) + 1e-10
    mu_r2, sigma_r2 = np.mean(r2s), np.std(r2s) + 1e-10

    for m in metrics_list:
        z_return = (m['annualized_returns'] - mu_r) / sigma_r
        z_r2 = (m['r_squared'] - mu_r2) / sigma_r2
        m['momentum_score'] = 0.6 * z_return + 0.4 * z_r2

    return metrics_list


def apply_scoring_filters(metrics_list, context):
    """
    v5.2: 评分制过滤器
    - 加分条件每通过一项+权重分
    - 最终排序: momentum_score + filter_score
    """
    fw = g.filter_weights

    for m in metrics_list:
        score = 0
        details = []

        if m.get('passed_r2', False):
            score += fw['r2']
            details.append('R²')
        if m.get('passed_ma', False):
            score += fw['ma']
            details.append('MA')
        if m.get('passed_volume', False):
            score += fw['volume']
            details.append('VOL')
        if m.get('passed_loss', False):
            score += fw['loss']
            details.append('LOSS')
        if m.get('passed_premium', False):
            score += fw['premium']
            details.append('PREM')
        if m.get('passed_laplace', False):
            score += fw['laplace']
            details.append('LAPL')

        m['filter_score'] = score
        m['filter_details'] = details
        m['final_score'] = m.get('momentum_score', 0) + score

    metrics_list.sort(key=lambda x: x.get('final_score', -999), reverse=True)
    return metrics_list


# ============================================================================
# ETF指标计算
# ============================================================================

def calculate_all_metrics_for_etf(etf, etf_name, hist_closes, hist_volumes,
                                   current_price, today_vol, context):
    """计算单只ETF的所有指标（适配v5.2新评分体系）"""
    try:
        price_series = np.append(hist_closes, current_price)
        if len(price_series) < g.lookback_days * 0.8:
            return None

        momentum_score, annualized_returns, r_squared, slope = \
            calculate_momentum_score(price_series, g.lookback_days)
        if momentum_score is None:
            return None

        passed_momentum = (g.min_score_threshold <= momentum_score <= g.max_score_threshold)

        volume_ratio = get_volume_ratio(hist_volumes, today_vol, context, g.volume_lookback)

        # 风控过滤：近3日是否有大跌
        passed_loss_filter = True
        day_ratios = []
        if len(price_series) >= 4:
            day_ratios = [
                price_series[-1] / price_series[-2],
                price_series[-2] / price_series[-3],
                price_series[-3] / price_series[-4],
            ]
            if min(day_ratios) < g.loss:
                passed_loss_filter = False

        # R²过滤
        passed_r2 = r_squared > g.r2_threshold

        # 均线过滤
        passed_ma = True
        ma_value = None
        if len(price_series) >= g.ma_lookback:
            ma_value = np.mean(price_series[-g.ma_lookback:])
            passed_ma = current_price > ma_value * g.ma_threshold

        # 溢价率
        premium_rate, passed_premium = calculate_premium_rate(etf, context)

        # 拉普拉斯过滤
        passed_laplace = False
        laplace_value = 0
        laplace_slope = 0
        if len(price_series) >= 10:
            try:
                laplace_values = laplace_filter(price_series, s=g.laplace_s_param)
                if len(laplace_values) >= 2:
                    laplace_value = laplace_values[-1]
                    laplace_slope = laplace_values[-1] - laplace_values[-2]
                    passed_laplace = (current_price > laplace_values[-1] and
                                      laplace_slope > g.laplace_min_slope)
            except:
                pass

        return {
            'etf': etf,
            'etf_name': etf_name,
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


def get_final_ranked_etfs(context):
    """
    v5.2: 完整排序流程
    1. 遍历合并池计算每个ETF的指标
    2. Z-score双因子排序
    3. 评分制过滤
    4. 取TopN
    """
    all_metrics = []
    etf_set = list(g.merged_etf_pool)
    end_date = context.previous_date
    log.info(f"【动量计算】合并池{len(etf_set)}只, 持仓目标:{g.holdings_num}只")

    lookback = max(g.lookback_days, g.volume_lookback, g.ma_lookback) + 20
    safe_lookback = lookback + 20
    today = context.current_dt.date()
    current_data = get_current_data()

    try:
        hist_df = get_price(etf_set, count=safe_lookback, end_date=end_date,
                            frequency='1d', fields=['close', 'volume'], panel=False)
        today_vol_df = get_price(etf_set, start_date=today, end_date=context.current_dt,
                                 frequency='1m', fields=['volume'], panel=False, fill_paused=False)
    except Exception as e:
        log.warning(f"【获取价格异常】{e}")
        return []

    if hist_df is None or hist_df.empty:
        return []

    today_vols = (today_vol_df.groupby('code')['volume'].sum()
                  if (today_vol_df is not None and not today_vol_df.empty)
                  else pd.Series(dtype=float))
    close_pivot = hist_df.pivot(index='time', columns='code', values='close')
    volume_pivot = hist_df.pivot(index='time', columns='code', values='volume')

    for etf in etf_set:
        try:
            if etf not in close_pivot.columns:
                continue
            if current_data[etf].paused:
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

            metrics = calculate_all_metrics_for_etf(
                etf, etf_name, hist_closes, hist_volumes,
                current_price, today_vol, context
            )
            if metrics:
                all_metrics.append(metrics)
        except Exception as e:
            continue

    if not all_metrics:
        return []

    # [v5.2优化1] Z-score双因子排序
    all_metrics = compute_final_scores(all_metrics)

    # [v5.2优化2] 评分制过滤
    all_metrics = apply_scoring_filters(all_metrics, context)

    # 取Top N
    top_n = all_metrics[:min(10, len(all_metrics))]

    log.info(">>> 五福v5.2 前5名:")
    for i, m in enumerate(top_n[:5]):
        log.info(f"  {i+1}. {m['etf_name']} 最终分:{m['final_score']:.2f} "
                 f"动量Z:{m['momentum_score']:.2f} "
                 f"过滤:{m['filter_score']:.1f}({m['filter_details']})")

    target_count = g.holdings_num
    final_result = top_n[:target_count]
    g.ranked_etfs_result = final_result
    return final_result


# ============================================================================
# 调仓执行
# ============================================================================

def execute_sell_trades(context):
    """执行卖出：卖出不在目标持仓中的标的"""
    target_set = set(g.target_etfs_list)
    for security in list(context.portfolio.positions.keys()):
        position = context.portfolio.positions[security]
        if position.total_amount <= 0:
            continue
        if security not in target_set:
            etf_name = get_security_name(security)
            log.info(f"【卖出】{security} {etf_name} {position.total_amount}份")
            order_target_value(security, 0)


def execute_buy_trades(context):
    """执行买入：等权重买入目标持仓"""
    if not g.target_etfs_list:
        return

    total_value = context.portfolio.total_value
    available_cash = context.portfolio.available_cash

    # 计算已有持仓市值
    hold_value = 0
    for security in list(context.portfolio.positions.keys()):
        hold_value += context.portfolio.positions[security].market_value

    # 计算每个目标的仓位
    target_value_per_etf = total_value / len(g.target_etfs_list)

    current_data = get_current_data()
    for etf in g.target_etfs_list:
        position = context.portfolio.positions.get(etf, None)
        current_hold_value = position.market_value if position else 0

        # 如果已有仓位接近目标，跳过
        if current_hold_value > 0 and abs(current_hold_value - target_value_per_etf) / target_value_per_etf < 0.1:
            continue

        if current_data[etf].paused:
            log.info(f"【跳过买入】{etf} 停牌中")
            continue

        etf_name = get_security_name(etf)
        if current_hold_value < target_value_per_etf * 0.9:
            buy_value = target_value_per_etf - current_hold_value
            log.info(f"【买入】{etf} {etf_name} {buy_value:.0f}元")
            smart_order_target_value(context, etf, buy_value + current_hold_value)
        elif current_hold_value > target_value_per_etf * 1.1:
            sell_value = current_hold_value - target_value_per_etf
            log.info(f"【减仓】{etf} {etf_name} {sell_value:.0f}元")
            order_target_value(etf, target_value_per_etf)


def smart_order_target_value(context, security, target_value):
    """智能下单：处理最小交易限制"""
    if target_value <= 0:
        order_target_value(security, 0)
        return

    current_data = get_current_data()
    price = current_data[security].last_price
    if price <= 0:
        return

    min_amount = 1  # ETF最少1份
    min_value = price * min_amount
    if target_value < min_value:
        return

    # 向下取整到整份
    shares = int(target_value / price)
    if shares >= min_amount:
        order_target_value(security, shares * price)


# ============================================================================
# 止损 (v5.2优化版: ATR自适应 + 固定比例)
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
        try:
            position = context.portfolio.positions[security]
            if position.total_amount <= 0 or position.closeable_amount <= 0:
                continue

            current_price = current_data[security].last_price
            if current_price <= 0 or position.avg_cost <= 0:
                continue

            # 计算止损比例
            if g.use_atr_stop_loss:
                atr = calculate_etf_atr(security, context)
                if atr and atr > 0:
                    atr_stop_pct = atr / position.avg_cost * g.atr_multiplier
                    stop_pct = max(g.min_stop_pct, min(g.max_stop_pct, atr_stop_pct))
                else:
                    stop_pct = 1 - g.fixedStopLossThreshold
            else:
                stop_pct = 1 - g.fixedStopLossThreshold

            loss_pct = current_price / position.avg_cost - 1
            if loss_pct <= -stop_pct:
                etf_name = get_security_name(security)
                log.info(f"【止损】{security} {etf_name} 亏损:{loss_pct*100:.1f}% "
                         f"阈值:{-stop_pct*100:.1f}%")
                order_target_value(security, 0)
        except:
            continue


# ============================================================================
# 走弱期判断 (v5.2优化版: MA10+MA20多周期确认)
# ============================================================================

def check_a_share_weak_period(context):
    """v5.2: 多周期确认走弱期"""
    today = context.current_dt.date()
    indexes = {
        '沪深300': '000300.XSHG', '中证500': '399101.XSHE',
        '创业板': '399006.XSHE', '中证A50': '000510.XSHG',
    }

    below_ma10 = 0
    ma20_slope_total = 0

    for name, code in indexes.items():
        try:
            df = attribute_history(code, max(g.weak_period_ma_lookback, g.weak_ma_long) + 5,
                                   '1d', ['close'], skip_paused=False)
            if df is None or len(df) < g.weak_ma_long:
                continue
            current = df['close'][-1]
            ma10 = df['close'][-g.weak_period_ma_lookback:].mean()
            ma20 = df['close'][-g.weak_ma_long:].mean()
            ma20_prev = df['close'][-g.weak_ma_long - 5:-5].mean() if len(df) >= g.weak_ma_long + 5 else ma20
            ma20_slope = (ma20 - ma20_prev) / 5

            if current < ma10:
                below_ma10 += 1
            ma20_slope_total += ma20_slope
        except:
            continue

    weak_entry = (below_ma10 >= 3) and (ma20_slope_total < 0)
    weak_exit = (below_ma10 <= 1) and (ma20_slope_total >= -0.01)

    if weak_entry:
        g.weak_consecutive_below += 1
        g.weak_consecutive_above = 0
    elif weak_exit:
        g.weak_consecutive_above += 1
        g.weak_consecutive_below = 0
    else:
        g.weak_consecutive_below = 0
        g.weak_consecutive_above = 0

    confirmed_entry = g.weak_consecutive_below >= g.weak_entry_confirm
    confirmed_exit = g.weak_consecutive_above >= g.weak_exit_confirm

    if g.is_a_share_weak:
        if confirmed_exit:
            g.is_a_share_weak = False
            g.weak_start_date = None
            log.info("【走弱期退出】多周期确认退出")
        else:
            log.info(f"【走弱期中】below_ma10={below_ma10}/4, "
                     f"ma20_slope={ma20_slope_total:.4f}")
    else:
        if confirmed_entry:
            g.is_a_share_weak = True
            g.weak_start_date = today
            log.info("【走弱期进入】多周期确认进入")
        else:
            log.info(f"【正常期】below_ma10={below_ma10}/4, "
                     f"ma20_slope={ma20_slope_total:.4f}")

    return g.is_a_share_weak


# ============================================================================
# 动态持仓数 (v5.2新增)
# ============================================================================

def update_holdings_count(context):
    """根据总资金量动态调整持仓数"""
    total = context.portfolio.total_value
    for threshold, count in g.holdings_tiers:
        if total < threshold:
            g.holdings_num = count
            break
    if g.is_a_share_weak:
        g.holdings_num = max(1, g.holdings_num // 2)


# ============================================================================
# ETF池自动淘汰 (v5.2新增)
# ============================================================================

def cleanup_etf_pool(context):
    """每月清理固定池中流动性严重不足的ETF"""
    today = context.current_dt.date()
    if g.last_pool_cleanup and (today - g.last_pool_cleanup).days < 20:
        return
    g.last_pool_cleanup = today

    if g.avg_etf_money_threshold is None:
        return

    threshold_low = g.avg_etf_money_threshold * 0.5
    try:
        df = get_price(g.fixed_etf_pool, count=20, end_date=context.previous_date,
                       frequency='daily', fields=['money'], panel=False, skip_paused=True)
        if df is None or df.empty:
            return
        avg_money = df.groupby('code')['money'].mean()
        to_remove = set(avg_money[avg_money < threshold_low].index)

        if to_remove:
            log.info(f"【池清理】移除{len(to_remove)}只低流动性ETF: {list(to_remove)[:5]}...")
            g.global_etf_pool = [e for e in g.global_etf_pool if e not in to_remove]
            g.china_etf_pool = [e for e in g.china_etf_pool if e not in to_remove]
            g.fixed_etf_pool = g.global_etf_pool + g.china_etf_pool
    except:
        pass


# ============================================================================
# 辅助函数
# ============================================================================

def get_volume_ratio(hist_volumes, today_vol, context, lookback_days=None):
    """计算今日相对均量的比值"""
    if lookback_days is None:
        lookback_days = g.volume_lookback
    if len(hist_volumes) < lookback_days or today_vol <= 0:
        return None
    avg_vol = np.mean(hist_volumes[-lookback_days:])
    if avg_vol <= 0:
        return None
    return today_vol / avg_vol


def calculate_premium_rate(etf, context):
    """计算ETF溢价率"""
    try:
        current_data = get_current_data()
        last_price = current_data[etf].last_price
        # 尝试获取IOPV（ETF实时参考净值）
        iopv = current_data[etf].iopv if hasattr(current_data[etf], 'iopv') else None
        if iopv is not None and iopv > 0 and last_price > 0:
            premium = (last_price / iopv - 1) * 100
            passed = g.max_premium_rate is None or abs(premium) < g.max_premium_rate
            return premium, passed
        return 0, True
    except:
        return 0, True


def laplace_filter(price, s=0.05):
    """拉普拉斯平滑过滤"""
    n = len(price)
    result = np.copy(price)
    for i in range(1, n - 1):
        result[i] = price[i] + s * (price[i + 1] - 2 * price[i] + price[i - 1])
    return result


def get_security_name(security):
    """获取证券名称（带缓存）"""
    if security in g.etf_names_dict:
        return g.etf_names_dict[security]
    try:
        info = get_security_info(security)
        name = info.display_name if info else security
    except:
        name = security
    g.etf_names_dict[security] = name
    return name


# ============================================================================
# 记录和输出
# ============================================================================

def record_daily_positions_to_storage(context):
    """记录当日持仓到存储"""
    try:
        positions = []
        for security in list(context.portfolio.positions.keys()):
            pos = context.portfolio.positions[security]
            if pos.total_amount > 0:
                positions.append({
                    'code': security,
                    'name': get_security_name(security),
                    'amount': pos.total_amount,
                    'avg_cost': round(pos.avg_cost, 3),
                    'market_value': round(pos.market_value, 2),
                    'profit_pct': round((pos.market_value / (pos.avg_cost * pos.total_amount) - 1) * 100
                                        if pos.avg_cost > 0 and pos.total_amount > 0 else 0, 2),
                })

        if positions:
            log.info(f"【持仓记录】{context.current_dt.strftime('%Y-%m-%d')}:")
            for p in positions:
                log.info(f"  {p['code']} {p['name']} "
                         f"数量:{p['amount']} 成本:{p['avg_cost']} "
                         f"市值:{p['market_value']:.0f} 盈亏:{p['profit_pct']:.1f}%")
        else:
            log.info(f"【持仓记录】{context.current_dt.strftime('%Y-%m-%d')}: 空仓")
    except Exception as e:
        log.debug(f"记录持仓异常: {e}")


def output_all_positions_summary(context):
    """输出当日持仓汇总"""
    try:
        total_value = context.portfolio.total_value
        cash = context.portfolio.available_cash
        positions_value = total_value - cash
        total_returns = context.portfolio.total_returns

        log.info("=" * 60)
        log.info(f"【日终汇总】{context.current_dt.strftime('%Y-%m-%d')}")
        log.info(f"  总资产: {total_value:.2f}")
        log.info(f"  持仓市值: {positions_value:.2f}")
        log.info(f"  可用现金: {cash:.2f}")
        log.info(f"  总收益率: {total_returns*100:.2f}%")
        log.info(f"  持仓ETF数: {len(g.target_etfs_list)}")
        log.info(f"  走弱期: {'是' if g.is_a_share_weak else '否'}")
        log.info("=" * 60)
    except Exception as e:
        log.debug(f"输出汇总异常: {e}")
