# 五福闹新春 v5.1 - 优化分析报告 (INS-2025-003)

基于烟花三月ETF的源码深度审计结果。

## 当前策略架构

```
ETF池(114固定+100动态) 
  → 流动性过滤(日均成交额>全市场/3000)
  → 动量得分(加权对数回归 × R²)
  → 7层过滤器(R²/均线/量比/风控/溢价/拉普拉斯/动量阈值)
  → 选得分最高1只 → 13:10调仓
  → 分钟级止损(固定5% + 可选日跌幅5%)
```

## 发现的问题

| # | 问题 | 风险 |
|---|------|------|
| 1 | 加权回归权重 `np.linspace(1,2)**2`，最新数据权重是最老的4倍 | 近期波动过拟合 |
| 2 | 7层过滤器同时生效，任一不通过就被剔除 | 交易太少，难以归因 |
| 3 | 固定池114只从不更新，选入时有成交额不代表一直有 | 时效性问题 |
| 4 | 持仓仅1只，胜率50% + 回撤30% | 波动大，持有体验差 |
| 5 | 走弱期只用4指数×MA10判断 | 易被单日波动误判 |
| 6 | `annualized_returns × r_squared` 乘积作为分数 | 高分可能来自极端值+低R² |

## 优化方案

### 优化1: 动量得分改用双因子排名融合

**现状**: `score = annualized_return × r_squared`（乘积）

**改后**: 分别对 `annualized_return` 和 `r_squared` 做 Z-score 标准化后加权求和

```python
# 改前
momentum_score = annualized_returns * r_squared

# 改后
z_return = (annualized_returns - mu_return) / sigma_return
z_r2 = (r_squared - mu_r2) / sigma_r2
momentum_score = 0.6 * z_return + 0.4 * z_r2
```

**好处**: 避免高分来自"年化很高但R²很低"的噪音信号

### 优化2: 过滤器改为评分制，不搞一刀切

**现状**: 7个过滤器全部是"通过/不通过"的硬门槛

**改后**: 
- **必过门槛**（3个）: 流动性、停牌、涨跌停
- **加分因子**（4个）: R²/均线/成交量/风控 → 每个通过加1分
- 最终按"动量得分 + 因子分×系数"排序

```python
# 改后排序逻辑
filter_score = sum([passed_r2, passed_ma, passed_volume, passed_loss])
final_score = momentum_score + filter_score * 0.5
```

**好处**: 不会因为某个过滤器不过就丢掉好ETF，过滤器和动量得分有trade-off

### 优化3: 从1只持仓改为3只

**现状**: `g.holdings_num = 1`，无论多少钱全仓一只

**改后**: 
- 资金<50万: 1只
- 50-200万: 3只
- >200万: 5只

```python
total_value = context.portfolio.total_value
if total_value < 500000:
    g.holdings_num = 1
elif total_value < 2000000:
    g.holdings_num = 3
else:
    g.holdings_num = 5
```

**好处**: 从概率上降低单只ETF黑天鹅的影响，预期回撤从30%降到15-20%

### 优化4: ETF池自动淘汰机制

**现状**: 固定池114只永远不变，有些已从日均几亿跌到几千万

**改后**: 每月初检查固定池中每只ETF的近20日日均成交额，若连续2个月低于当前门槛的50%，自动替换为同行业流动性更好的ETF（从动态池中选）

### 优化5: 走弱期判断改用多周期确认

**现状**: 单日MA10判断，易被单日大波动误触发或误退出

**改后**: 
- 进入条件: 连续3天至少3/4指数低于MA10 AND MA20也在下降
- 退出条件: 连续5天至少3/4指数站上MA10 AND MA5 > MA10

```python
# 改后
weak_entry = (below_count >= 3) and (ma20_slope < 0)  # MA20也在降
weak_exit = (above_count >= 3) and (trend_count >= 5)  # 连续5天确认
```

### 优化6: 止损改为ATR自适应

**现状**: 固定5%止损，震荡市频繁触发

**改后**: 

```python
atr = calculate_atr(etf, 14)
stop_loss_pct = max(0.03, min(0.08, atr / current_price * 3))
```

## 建议优先级

| 优先级 | 改动 | 预期效果 | 工作量 |
|--------|------|----------|--------|
| P0 | 双因子排序(优化1) | 🟢 减少噪音信号 | 小 |
| P0 | 过滤器改评分(优化2) | 🟢 增加交易次数 | 中 |
| P1 | 多只持仓(优化3) | 🟢 降低回撤 | 小 |
| P1 | ETF池淘汰(优化4) | 🟢 保持流动性 | 中 |
| P2 | 走弱期多周期(优化5) | 🟡 减少误触发 | 中 |
| P2 | ATR止损(优化6) | 🟡 止损更合理 | 小 |
