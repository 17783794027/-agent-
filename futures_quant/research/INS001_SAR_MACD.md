---
ins_id: "INS-2025-001"
title: "SAR抛物线+MACD金叉策略分析"
source: "https://www.joinquant.com/view/community/detail/996c6e8610253e789e68c2c775c6a59a"
author: "知其雄守其雌"
date_analyzed: "2025-05-10"
code_status: "needs_review"  # pending / cloned / needs_review / reviewed
status: "review_with_agent"
---

# INS-2025-001: SAR抛物线+MACD金叉策略

## Phase A: 原文机制

### 核心逻辑
SAR抛物线指标 + MACD金叉双信号联合选股。

### 买卖规则
| 模块 | 规则 |
|------|------|
| 选股 | SAR < 当日收盘价 AND MACD金叉 |
| 买入执行 | 09:46 满足条件的股票全部买入 |
| 卖出规则 | 不在选股池时强制卖出 |
| 数据获取 | `get_price(stock, end_date=context.current_dt.date(), count=g.data_count, frequency='daily')` |

### 源码证据（关键代码片段）
```python
# 选股函数
def select_by_sar_macd(context):
    for stock in context.stock_pool:
        df = get_price(stock, end_date=context.current_dt.date(),
                      count=g.data_count, frequency='daily',
                      fields=['high', 'low', 'close'], fq='post')
        sar = ta.SAR(df['high'], df['low'], acceleration=0.02, maximum=0.2)
        dif, dea, macd = ta.MACD(df['close'], fast_period=12, slow_period=26, signal_period=9)
        
        # 买入条件：收盘价 > SAR 且 MACD金叉
        if df['close'].iloc[-1] > sar.iloc[-1] and macd.iloc[-1] > dea.iloc[-1]:
            buy_list.append(stock)
```

### 作者回测数据
> 原版回测数据特别惊艳（作者原话）
> 但评论指出疑似使用未来数据

### 已知问题
1. **未来函数** — `get_price` 在09:46获取了当日完整日K线数据，但交易时刻行情未走完
2. **`close[-1]`** — 使用了当日的收盘价，盘中不可知
3. **卖出逻辑单一** — 只能通过"不在选股池"触发卖出，缺乏主动止损

---

## Phase B: 变量分析

### 可迁移变量
| 变量 | 含义 | 可迁移性 | 聚宽API |
|------|------|----------|---------|
| sar_position | SAR与价格关系 | 中(需修复未来函数) | ta.SAR |
| macd_cross | MACD金叉/死叉 | 中(需修复未来函数) | ta.MACD |
| close_vs_sar | 收盘价在SAR之上 | 低(依赖收盘价) | 需改用前日数据 |

### 未来数据风险审计
- **风险等级: HIGH**
- 问题位置: `select_by_sar_macd` 函数
- 具体: `get_price` 的 `end_date=context.current_dt.date()` 包含了当天的完整K线
- 修复方案: 改用 `attribute_history` 或 `end_date=context.previous_date`

### 变量正交性分析
- SAR 与 MACD 属于不同类型的指标（趋势跟踪 vs 动量）
- 双信号同时触发可提高信号可靠性
- 但两者都依赖价格计算，存在信息重叠

---

## Phase C: 实验设计

### 实验假设 H1: 修复未来函数
| 字段 | 内容 |
|------|------|
| 基线 | 原作者策略 |
| 改动 | `get_price` → `attribute_history`，只使用前一日数据 |
| 变量 | sar_position_prev, macd_cross_prev |
| 成功判据 | 回测夏普 > 0.8，收益为正 |
| 失败判据 | 修复后收益归零或为负 |

### 实验假设 H2: 改用60分钟K线
| 字段 | 内容 |
|------|------|
| 基线 | 原作者策略 |
| 改动 | 日K线 → 60分钟K线，在11:00后判断当日信号 |
| 变量 | sar_position_60min, macd_cross_60min |
| 成功判据 | 夏普 > 1.0，交易次数 > 30 |
| 失败判据 | 修复后收益为负或交易次数太少 |

---

## 判决

**Status: `review_with_agent`**

理由：
- 思路有可取之处（SAR + MACD 双信号确认）
- 但源码存在明显的未来函数问题，需修复后重新评估
- 修复后可能收益大幅下降，需有心理准备

**下一步：**
1. 修复未来函数
2. 重新回测
3. 如果修复后收益归零，归档到失败库 REJECT-C
