# 期货量化交易系统 (TqSdk)

基于 [TqSdk (天勤)](https://github.com/shinnytech/tqsdk-python) 的期货CTA趋势跟踪量化交易系统。

## 快速开始

### 1. 安装

```bash
cd futures_quant
pip install -r requirements.txt
```

### 2. 注册天勤账号

1. 打开 [天勤官网](https://www.shinnytech.com/) 注册账号（免费）
2. 编辑 `config.yaml`，填入你的手机号和密码

### 3. 回测

```bash
# 默认回测螺纹钢、铁矿石、甲醇
python backtest.py

# 指定品种和回测区间
python backtest.py --symbol SHFE.rb2410 --start 20240101 --end 20240601

# 指定初始资金
python backtest.py --cash 500000
```

### 4. 模拟交易

```bash
python trade.py --demo
```

### 5. 实盘交易

先配置好 `config.yaml` 中的期货公司信息：

```yaml
account:
  username: "your_phone"
  password: "your_password"
  broker: "H海通期货_CTP"      # 你的期货公司
  investor: "123456"            # 资金账号
  trade_pwd: "******"           # 交易密码
```

然后运行：

```bash
python trade.py
```

## 策略说明

### CTA趋势跟踪 (cta_trend.py)

基于三均线排列的趋势跟踪策略：

| 组件 | 说明 |
|------|------|
| **趋势判断** | 快线(5日)上穿中线(20日)上穿慢线(60日) = 多头排列→做多 |
| **开仓** | 三均线首次形成多头/空头排列时入场 |
| **止损** | ATR的2倍作为动态止损位，盘中实时监控 |
| **平仓** | 趋势排列被破坏或触发止损时平仓 |
| **仓位管理** | 基于ATR计算每手风险，固定比例资金管理 |

### 支持品种

已预置各交易所合约乘数，可直接使用：

| 交易所 | 品种示例 |
|--------|---------|
| SHFE (上期所) | rb(螺纹钢), au(黄金), cu(铜) |
| DCE (大商所) | i(铁矿石), m(豆粕), j(焦炭) |
| CZCE (郑商所) | MA(甲醇), TA(P TA), FG(玻璃) |
| CFFEX (中金所) | IF(沪深300), T(国债) |

### 配置调参

编辑 `config.yaml` 中的 `trend_momentum` 部分：

```yaml
trend_momentum:
  fast_ma: 5          # 快线上调=更敏感
  mid_ma: 20          # 中线上调=趋势更稳定
  slow_ma: 60         # 慢线下调=更早确认趋势
  atr_multiplier: 2.0 # 上调用大止损空间,下调更严格
  max_positions: 3    # 最大持仓手数
  capital_fraction: 0.20  # 每品种资金占比
```

## 项目结构

```
futures_quant/
├── config.yaml        # 配置文件（账号、参数、风控）
├── cta_trend.py       # CTA趋势跟踪策略实现
├── backtest.py        # 回测启动脚本
├── trade.py           # 实盘/模拟交易启动脚本
├── requirements.txt   # Python依赖
└── README.md          # 本文件
```

## 注意事项

- **回测时** TqSdk 自动使用历史数据，无需额外下载
- **模拟交易** 使用天勤提供的模拟环境
- **实盘交易前** 务必先用模拟交易验证策略
- 建议先用 `--symbol` 指定1-2个品种测试，再逐步增加
