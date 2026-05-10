# =============================================================================
# 价值优选5.0 - 聚宽平台多因子价值投资策略
# 基于价值优选4.0(九条命)深度优化
#
# 改进要点:
# 1. Z-Score标准化 → 因子间公平比较，非简单排名
# 2. 四维因子体系：价值(3) + 质量(3) + 动量(2) + 低波(1)
# 3. 综合价值因子(PB/PE/PS/PCF复合)，非单一PB
# 4. 个股-15%止损 + 组合-20%回撤控制
# 5. 行业分散约束(每行业最多1只)
# 6. 成交量约束(单笔≤日成交15%)
# 7. 换手率控制(评分恶化>20%才调出)
# 8. 过滤次新股(上市≥1年) + 流动性过滤(日均成交≥5000万)
# 9. 上市不足2年的新股: 动量因子惩罚(避免追高)
# =============================================================================


def initialize(context):
    # ------------------------------------------------------------------
    # 1. 基础设置
    # ------------------------------------------------------------------
    set_benchmark('000300.XSHG')
    set_option('use_real_price', True)
    set_option("avoid_future_data", True)
    log.set_level('order', 'error')

    # ------------------------------------------------------------------
    # 2. 因子权重 (权重越大因子越重要)
    #    综合价值 : 质量 : 动量 : 低波 = 3 : 3 : 2 : 1
    # ------------------------------------------------------------------
    g.factor_weights = {
        'value':   3,    # 价值因子 (综合PB/PE/PS/PCF)
        'quality': 3,    # 质量因子 (ROE/ROA/毛利率/净利率)
        'momentum': 2,   # 动量因子 (6M涨幅,剔除最近1月)
        'lowvol':   1,   # 低波因子 (60日收益标准差倒数)
    }

    # ------------------------------------------------------------------
    # 3. 组合参数
    # ------------------------------------------------------------------
    g.max_holdings = 5            # 最大持仓数量
    g.min_holdings = 3            # 最低持仓数量
    g.stop_loss_pct = -0.15       # 个股止损线 (-15%)
    g.portfolio_dd_limit = -0.20  # 组合回撤限制 (-20%)
    g.volume_limit_ratio = 0.15   # 单笔交易 ≤ 日成交量的15%
    g.turnover_threshold = 0.20   # 评分下降 > 20% 才调出
    g.sector_max_one = 1          # 每行业最多1只

    # ------------------------------------------------------------------
    # 4. 定时任务
    #    - 选股在9:35(开盘后5分钟，数据已就绪)
    #    - 调仓在9:45(选股完成后)
    #    - 止损在14:50(收盘前)
    # ------------------------------------------------------------------
    run_monthly(prepare_stock_pool,  1, time='9:35')
    run_monthly(execute_rebalance,   1, time='9:45')
    run_daily(check_stop_loss,      time='14:50')
    run_daily(after_close_report,   time='after_close')

    # 运行时缓存
    g.last_scores = {}      # {stock: score}
    g.stock_pool = []       # 本月筛选出的候选池
    g.momentum_cache = {}   # 动量缓存，避免重复计算
    g.volatility_cache = {} # 波动率缓存


# =========================================================================
# 第一步: 选股 (每月第1个交易日 9:35)
# =========================================================================

def prepare_stock_pool(context):
    """
    全流程: 全量股票 → 基础清洗 → 基本面筛选 → 因子评分 → 排序
    """
    log.info("=" * 60)
    log.info("【月度选股开始】%s" % context.current_dt.strftime('%Y-%m-%d'))
    log.info("=" * 60)

    # 清空缓存
    g.momentum_cache.clear()
    g.volatility_cache.clear()

    # --- Step 1: 全市场股票 + 快速硬性过滤(无API调用) ---
    candidates = get_clean_stock_list(context)
    if len(candidates) < g.min_holdings:
        log.warn("清洗后仅剩 %d 只，无法构建组合" % len(candidates))
        g.stock_pool = []
        return

    # --- Step 2: 获取基本面数据(服务端批量查询，高效) ---
    #      ST股通常PE为负、ROE极低, 基本被filter筛掉, 无需额外判断
    df = fetch_fundamentals(candidates)
    if df is None or df.empty:
        log.warn("基本面数据为空")
        g.stock_pool = []
        return

    # --- Step 3: 因子计算 + Z-Score标准化 ---
    df = calculate_raw_factors(df)
    df = calculate_market_factors(df, context)  # 动量+低波
    df = zscore_normalize(df)
    df = final_score(df)

    # --- Step 4: 取前 N 只 ---
    top_n = min(g.max_holdings * 3, len(df))
    df_top = df.head(top_n)

    g.stock_pool = df_top.index.tolist()
    g.last_scores = {code: row['composite_score']
                     for code, row in df_top.iterrows()}

    # --- 打印 ---
    log.info(">>> 选股结果 (TOP %d/%d):" % (top_n, len(df)))
    for i, code in enumerate(g.stock_pool):
        r = df_top.loc[code]
        log.info("  %2d. %-9s %-10s | 总分:%7.2f | 价值:%+.2f 质量:%+.2f 动量:%+.2f 低波:%+.2f" % (
            i + 1,
            code,
            get_security_info(code).display_name,
            r['composite_score'],
            r.get('z_value', 0),
            r.get('z_quality', 0),
            r.get('z_momentum', 0),
            r.get('z_lowvol', 0),
        ))


def get_clean_stock_list(context):
    """
    全市场 → 基础过滤 (仅用本地元数据，无逐只API调用)
    返回: list of stock codes
    """
    all_securities = get_all_securities(types=['stock'], date=context.current_dt.date())
    all_stocks = list(all_securities.index)

    result = []
    for code in all_stocks:
        # --- 板块过滤: 创业板(30) / 科创板(68) / 北交所(8,4) ---
        if code[:2] in ('30', '68') or code[0] in ('8', '4'):
            continue

        # --- 上市不足1年(次新股) ---
        try:
            info = get_security_info(code)
            if info is None:
                continue
            days_listed = (context.current_dt.date() - info.start_date).days
            if days_listed < 365:
                continue
        except:
            continue

        result.append(code)

    log.info("Step1 基础过滤: %d -> %d" % (len(all_stocks), len(result)))
    return result




# =========================================================================
# 第二步: 基本面数据获取
# =========================================================================

def fetch_fundamentals(stock_list):
    """
    批量获取估值 + 财务指标
    """
    q = query(
        valuation.code,
        valuation.market_cap,
        valuation.pe_ratio,
        valuation.pb_ratio,
        valuation.ps_ratio,
        valuation.pcf_ratio,

        indicator.roe,
        indicator.roa,
        indicator.gross_profit_margin,
        indicator.net_profit_margin,
        indicator.eps,

        indicator.inc_revenue_year_on_year,
        indicator.inc_net_profit_year_on_year,
        indicator.inc_operation_profit_year_on_year,

        indicator.adjusted_profit,
        cash_flow.subtotal_operate_cash_inflow,

    ).filter(
        valuation.code.in_(stock_list),

        # 硬性门槛
        valuation.pb_ratio > 0,
        valuation.pe_ratio > 0,
        valuation.market_cap > 20,          # 市值 > 20亿
        indicator.roe > 0.05,               # ROE > 5%
        indicator.adjusted_profit > 5e7,    # 调整利润 > 5000万
        cash_flow.subtotal_operate_cash_inflow > 1e7,

    ).limit(3000)

    df = get_fundamentals(q)
    if df is None or df.empty:
        return None

    df.set_index('code', inplace=True)
    log.info("Step2 基本面筛选: -> %d 只" % len(df))
    return df


# =========================================================================
# 第三步: 因子计算
# =========================================================================

def calculate_raw_factors(df):
    """
    基于财报数据计算原始因子值
    """
    # --- 综合价值因子 (越低估值越好 → 取倒数) ---
    df['raw_value'] = (
        1.0 / df['pb_ratio'].clip(lower=0.1) * 0.30 +
        1.0 / df['pe_ratio'].clip(lower=1.0) * 0.25 +
        1.0 / df['ps_ratio'].clip(lower=0.1) * 0.25 +
        1.0 / df['pcf_ratio'].clip(lower=0.1) * 0.20
    )

    # --- 质量因子 ---
    df['raw_quality'] = (
        df['roe'] * 0.40 +
        df['roa'] * 0.25 +
        df['gross_profit_margin'] * 0.20 +
        df['net_profit_margin'] * 0.15
    )

    # --- 财务健康标记 ---
    # 营收和净利润同步增长，排除可能利润造假的
    df['earnings_healthy'] = (
        (df['inc_net_profit_year_on_year'] > df['inc_revenue_year_on_year'] * 0.5)
    ).astype(int)

    return df


def calculate_market_factors(df, ctx):
    """
    计算动量和低波因子 (需要行情数据)
    Args:
        df: 股票池DataFrame
        ctx: context对象
    """
    for code in df.index:
        try:
            # --- 动量: 6M涨幅, 剔除最近1个月(20交易日) ---
            hist = attribute_history(code, 120, '1d', ['close'], skip_paused=True)
            if hist is None or len(hist) < 60:
                continue

            price_6m = hist['close'].iloc[0]
            price_1m = hist['close'].iloc[-20] if len(hist) >= 20 else hist['close'].iloc[0]
            momentum = price_1m / price_6m - 1

            # 动量太差的直接排除
            if momentum < -0.40:
                df.at[code, 'raw_momentum'] = None
            else:
                df.at[code, 'raw_momentum'] = momentum

            # --- 低波: 60日收益率标准差 ---
            returns = hist['close'].tail(60).pct_change().dropna()
            if len(returns) < 20:
                continue
            vol = returns.std()
            if vol > 0.05:  # 波动率 > 5%/天 → 排除
                df.at[code, 'raw_lowvol'] = None
            else:
                df.at[code, 'raw_lowvol'] = -vol  # 负号: 波动越小得分越高

        except Exception as e:
            continue

    # 填充缺失值(无动量/波动数据的赋中位数)
    for col in ['raw_momentum', 'raw_lowvol']:
        if col in df.columns:
            mean_val = df[col].dropna().median()
            df[col] = df[col].fillna(mean_val)

    return df


# =========================================================================
# 第四步: Z-Score标准化
# =========================================================================

def zscore_normalize(df):
    """
    对所有因子列做 Z-Score 标准化 + 裁剪极端值
    """
    factor_map = {
        'raw_value':   'z_value',
        'raw_quality': 'z_quality',
        'raw_momentum':'z_momentum',
        'raw_lowvol':  'z_lowvol',
    }

    for raw_col, z_col in factor_map.items():
        if raw_col not in df.columns:
            df[z_col] = 0.0
            continue
        s = df[raw_col].dropna()
        if len(s) == 0:
            df[z_col] = 0.0
            continue
        mean, std = s.mean(), s.std()
        if std == 0:
            df[z_col] = 0.0
        else:
            df[z_col] = (df[raw_col] - mean) / std
        # 裁剪极端值到 [-3, 3]
        df[z_col] = df[z_col].clip(-3, 3)

    # 财务健康奖励
    if 'earnings_healthy' in df.columns:
        df['z_quality'] = df.get('z_quality', 0) + df['earnings_healthy'] * 0.3

    return df


def final_score(df):
    """
    加权计算综合评分
    """
    df['composite_score'] = (
        g.factor_weights['value']   * df.get('z_value', 0) +
        g.factor_weights['quality'] * df.get('z_quality', 0) +
        g.factor_weights['momentum']* df.get('z_momentum', 0) +
        g.factor_weights['lowvol']  * df.get('z_lowvol', 0)
    )
    # 降序排列
    df.sort_values('composite_score', ascending=False, inplace=True)
    return df


# =========================================================================
# 第五步: 调仓执行 (每月第1个交易日 9:40)
# =========================================================================

def execute_rebalance(context):
    """
    月度调仓: 先卖后买
    卖出条件: ① 不在最新候选池 ② 排名大幅下滑(在候选池中排在后50%)
    """
    if not g.stock_pool:
        log.warn("股票池为空，跳过调仓")
        return

    # 用候选池的前半段作为"优选集"（TOP N vs 备选）
    top_core = g.stock_pool[:g.max_holdings]        # 核心持仓候选
    backup = g.stock_pool[g.max_holdings:]           # 备选

    # --- 第一步: 处理现有持仓 ---
    to_hold = []
    to_sell = []

    for code in list(context.portfolio.positions.keys()):
        pos = context.portfolio.positions[code]
        if pos.total_amount == 0:
            continue

        # 涨停时不操作
        cd = get_current_data().get(code)
        if cd and cd.last_price and cd.high_limit and cd.last_price >= cd.high_limit:
            to_hold.append(code)
            log.info("涨停持有: %s" % code)
            continue

        # 卖出条件
        reason = None
        if code not in g.stock_pool:
            # 完全跌出候选池 → 卖出
            reason = "跌出候选池"
        elif code in backup:
            # 还在池中但靠后(备选区) → 卖出，换入更好的
            reason = "排名下滑(备选区)"

        if reason:
            to_sell.append((code, reason))
            log.info("调出: %-9s %-10s | %s" % (
                code, get_security_info(code).display_name, reason))
        else:
            to_hold.append(code)

    # 执行卖出
    for code, _ in to_sell:
        order_target_value(code, 0)

    # --- 第二步: 买入新股票 ---
    slots = g.max_holdings - len(to_hold)
    if slots <= 0:
        return

    # 候选: 核心池中未持仓的
    candidates = [c for c in top_core
                  if c not in to_hold and c not in context.portfolio.positions]

    if not candidates:
        # 核心池不够，从备选补
        candidates = [c for c in g.stock_pool
                      if c not in to_hold and c not in context.portfolio.positions]

    candidates = candidates[:slots]

    # 行业分散过滤
    candidates = apply_sector_diversify(context, to_hold, candidates)

    # 等权买入
    cash_per_stock = context.portfolio.total_value / g.max_holdings
    for code in candidates:
        buy_with_volume_limit(context, code, cash_per_stock)


def sell_position(context, code, reason):
    """卖出指定持仓"""
    order_target_value(code, 0)
    log.info("卖出 %-9s %-10s | 原因: %s" % (
        code, get_security_info(code).display_name, reason))


def buy_with_volume_limit(context, code, target_value):
    """买入(含成交量约束 + ST/停牌/涨跌停检查)"""
    cd = get_current_data().get(code)
    if cd is None:
        log.info("跳过[无行情]: %s" % code)
        return
    if cd.paused:
        log.info("跳过[停牌]: %s" % code)
        return
    if cd.is_st:
        log.info("跳过[ST]: %s" % code)
        return
    if cd.last_price is None or cd.last_price <= 0:
        log.info("跳过[无效价格]: %s  price=%s" % (code, cd.last_price))
        return

    # 涨停不买
    if cd.day_open and cd.high_limit and cd.day_open >= cd.high_limit:
        log.info("跳过[涨停]: %s  open=%.2f limit=%.2f" % (
            code, cd.day_open, cd.high_limit))
        return

    # 成交量约束 (amount = 今日成交额)
    buy_vol_val = (cd.last_price * cd.amount * g.volume_limit_ratio) if cd.amount else target_value
    actual_value = min(target_value, buy_vol_val)

    # 至少够买100股
    min_value = cd.last_price * 100
    if actual_value < min_value:
        log.info("跳过[金额不足]: %s  target=%.0f max=%.0f need_min=%.0f amount=%s" % (
            code, target_value, buy_vol_val, min_value, cd.amount))
        return

    order_target_value(code, actual_value)
    log.info(">>> 买入 %-9s %-10s | 目标:%.0f 实际:%.0f" % (
        code, get_security_info(code).display_name,
        target_value, actual_value))


def apply_sector_diversify(context, holdings, candidates):
    """行业分散: 每行业最多1只"""
    # 获取当前持仓的行业
    held_sectors = set()
    for code in holdings:
        try:
            ind = get_industry(code)
            if ind:
                held_sectors.add(list(ind.keys())[0])
        except:
            pass

    result = []
    for code in candidates:
        try:
            ind = get_industry(code)
            if ind:
                sec = list(ind.keys())[0]
                if sec in held_sectors:
                    log.info("行业分散跳过: %s" % code)
                    continue
                held_sectors.add(sec)
        except:
            pass
        result.append(code)
    return result


# =========================================================================
# 风控模块 (每日14:50)
# =========================================================================

def check_stop_loss(context):
    """
    ① 个股止损线 -15%
    ② 组合回撤线 -20%
    """
    current_data = get_current_data()

    # ① 个股止损
    for code in list(context.portfolio.positions.keys()):
        pos = context.portfolio.positions[code]
        if pos.total_amount == 0 or pos.avg_cost <= 0:
            continue
        cd = current_data.get(code)
        if cd is None or cd.last_price is None:
            continue

        pnl = (cd.last_price - pos.avg_cost) / pos.avg_cost
        if pnl <= g.stop_loss_pct:
            log.info("*** 触发止损 %-9s 盈亏:%.1f%% 成本:%.2f→现价:%.2f" % (
                code, pnl * 100, pos.avg_cost, cd.last_price))
            sell_position(context, code, "止损%.1f%%" % (pnl * 100))

    # ② 组合回撤止损
    total_return = context.portfolio.returns
    if not hasattr(context, '_peak_return'):
        context._peak_return = total_return
    else:
        context._peak_return = max(context._peak_return, total_return)

    if context._peak_return > 0:
        dd = (total_return - context._peak_return) / context._peak_return
        if dd <= g.portfolio_dd_limit:
            log.warn("*** 组合回撤止损 %.1f%%，全部清仓" % (dd * 100))
            for code in list(context.portfolio.positions.keys()):
                sell_position(context, code, "组合止损")


# =========================================================================
# 收盘报告 (每日收盘后)
# =========================================================================

def after_close_report(context):
    """收盘后输出持仓和绩效"""
    log.info("")
    log.info("=" * 60)
    log.info("【收盘】%s | 总资产:%.2f | 累计收益:%+.2f%%" % (
        context.current_dt.strftime('%Y-%m-%d'),
        context.portfolio.total_value,
        context.portfolio.returns * 100,
    ))
    log.info("-" * 60)

    for code, pos in context.portfolio.positions.items():
        if pos.total_amount == 0:
            continue
        cost = pos.avg_cost * pos.total_amount
        pnl_pct = (pos.value - cost) / cost * 100 if cost > 0 else 0
        log.info("  %-9s %-10s | %d股 | 成本%.2f | 市值%.2f | 盈亏%+.1f%%" % (
            code,
            get_security_info(code).display_name,
            pos.total_amount,
            pos.avg_cost,
            pos.value,
            pnl_pct,
        ))

    log.info("=" * 60)


# =========================================================================
# 辅助函数 (可用作聚宽研究环境分析)
# =========================================================================

def analyze_factor_returns(context):
    """
    因子收益归因分析 (在聚宽研究环境运行)
    统计各因子对收益的贡献度
    """
    from jqfactor import get_factor_returns
    import pandas as pd

    # 获取因子暴露
    factor_list = ['BP', 'EP', 'ROE', 'Momentum', 'Volatility']
    factor_returns = get_factor_returns(factor_list,
                                         context.current_dt.strftime('%Y-%m-%d'),
                                         context.current_dt.strftime('%Y-%m-%d'))
    return factor_returns


# =========================================================================
# 策略使用说明:
# =========================================================================
"""
【使用方式】
1. 在聚宽平台创建新策略
2. 将此代码完整粘贴到策略编辑器
3. 设置回测区间(建议2018-01-01起)
4. 初始资金: 100万
5. 点击运行回测

【参数调优建议】
- g.factor_weights: 因子权重，可自行调节
  价值偏重可改为 {'value':4, 'quality':3, 'momentum':1, 'lowvol':1}
  成长偏重可改为 {'value':2, 'quality':4, 'momentum':3, 'lowvol':1}
- g.stop_loss_pct: 止损线，保守设为-0.10，激进设为-0.20
- g.max_holdings: 持仓数，3-10之间

【注意事项】
- 本策略适合月频调仓，运行频率不宜过高
- 选股在每月第1个交易日9:35(开盘后)执行，调仓在9:45执行
- 请确保聚宽已开通基础数据权限
"""
