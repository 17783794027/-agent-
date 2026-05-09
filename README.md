<div align="center">

# 🦀 Claw

**同花顺量化交易自动化系统**

> 通过 Python 自动化操作同花顺客户端，实现量化策略的程序化交易

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)](https://python.org)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-success?logo=windows&logoColor=white)]()
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)](CONTRIBUTING.md)

</div>

---

## 📖 简介

**Claw** 是一个基于 **同花顺客户端** 的 Python 量化交易自动化系统。它通过 `pywinauto` GUI 自动化技术，模拟人工操作同花顺下单程序，实现了**自动买入、卖出、撤单、查询**等完整交易流程，并内置量化策略框架，支持**回测**与**实盘**交易。

> ⚠️ **风险提示**：本系统通过 GUI 自动化操作同花顺，**非官方 API**，仅供学习研究使用，不构成任何投资建议。实盘使用请自行承担风险。

### 核心特性

| 特性             | 说明                                                            |
| ---------------- | --------------------------------------------------------------- |
| 🔌 **同花顺自动化** | 通过 pywinauto 模拟键盘鼠标操作，支持买入/卖出/撤单/查询         |
| 📊 **策略框架**     | 抽象策略基类，内置均线交叉、网格交易两种经典策略，可快速扩展      |
| 🔙 **回测引擎**     | 基于历史数据的策略回测，输出收益率、最大回撤、夏普比率等指标      |
| 🎯 **实盘引擎**     | 自动识别 A 股交易时段，定时获取行情、执行策略信号                 |
| 🌐 **RESTful API**  | Flask 提供 12+ 个 HTTP 接口，支持远程调用和第三方集成              |
| 📈 **监控面板**     | 内置 Web 仪表盘，实时可视化持仓、资金、委托和策略运行状态         |

---

## 🚀 快速开始

```bash
# 1. 克隆项目
git clone https://github.com/your-username/claw.git
cd claw

# 2. 安装依赖
pip install -r requirements.txt

# 3. 安装 Tesseract-OCR（用于验证码识别）
#    下载: https://github.com/tesseract-ocr/tesseract/releases

# 4. 修改配置文件
#    编辑 config/config.yaml，配置同花顺下单程序路径

# 5. 测试连接
python scripts/test_connection.py

# 6. 运行回测（无需同花顺）
python scripts/run_backtest.py --strategy ma_cross --stock 000001

# 7. 启动实盘交易
python scripts/run_trader.py --strategy ma_cross
```

> 📖 **详细安装步骤**请参考 [`SETUP.md`](SETUP.md)

---

## 🏗️ 项目架构

```
claw/
├── trader/                 # 交易接口层
│   ├── base.py             #   ├── 抽象基类 + 数据类
│   └── ths_trader.py       #   └── 同花顺 GUI 自动化实现
├── strategy/               # 策略框架
│   ├── base.py             #   ├── 策略基类 + 信号/数据类
│   ├── ma_cross.py         #   ├── 均线交叉策略（金叉买入/死叉卖出）
│   └── grid_trading.py     #   └── 网格交易策略（区间套利）
├── engine/                 # 交易引擎
│   ├── backtest.py         #   ├── 回测引擎
│   └── live.py             #   └── 实盘引擎（定时+交易时段判断）
├── api/                    # RESTful API
│   └── server.py           #   └── Flask 服务 (12+ 个接口)
├── monitor/                # Web 监控
│   └── dashboard.py        #   └── 内置监控面板
└── utils/                  # 工具模块
    ├── logger.py           #     ├── 日志配置
    └── helpers.py          #     └── 配置加载、校验等
```

---

## 🔧 内置策略

### 均线交叉策略 (`ma_cross`)

当短期均线上穿长期均线时发出买入信号（金叉），下穿时发出卖出信号（死叉）。

```yaml
# config/strategies.yaml
ma_cross:
  params:
    short_window: 5        # 短期均线周期
    long_window: 20        # 长期均线周期
    stock_code: "000001"
    trade_amount: 100      # 每笔交易股数
```

### 网格交易策略 (`grid_trading`)

在设定的价格区间内，将资金分成多个网格，跌到网格线买入、涨到网格线卖出。

```yaml
grid_trading:
  params:
    stock_code: "000333"
    upper_price: 70.0      # 网格上限
    lower_price: 50.0      # 网格下限
    grid_count: 10         # 网格数量
    base_amount: 100       # 每网基准股数
```

---

## 🌐 API 接口

启动 API 服务后：

```bash
python scripts/run_server.py
# API: http://localhost:5000
# 监控面板: http://localhost:8050
```

| 端点                            | 方法   | 说明           |
| ------------------------------- | ------ | -------------- |
| `/api/v1/connect`               | POST   | 连接同花顺     |
| `/api/v1/disconnect`            | POST   | 断开连接       |
| `/api/v1/status`                | GET    | 连接状态       |
| `/api/v1/balance`               | GET    | 查询资金       |
| `/api/v1/positions`             | GET    | 查询持仓       |
| `/api/v1/orders`                | GET    | 查询委托       |
| `/api/v1/deals`                 | GET    | 查询成交       |
| `/api/v1/buy`                   | POST   | 买入           |
| `/api/v1/sell`                  | POST   | 卖出           |
| `/api/v1/cancel`                | POST   | 撤单           |
| `/api/v1/strategies`            | GET    | 策略列表       |
| `/api/v1/strategies/<name>/start` | POST | 启动策略       |
| `/api/v1/strategies/<name>/stop`  | POST | 停止策略       |

---

## 📊 监控面板

启动后访问 `http://localhost:8050`，可实时查看：

- 账户资金概览（总资产、可用资金、持仓市值）
- 当前持仓详情（成本价、现价、盈亏）
- 当日委托记录（状态追踪）
- 策略运行状态

---

## 👨‍💻 自定义策略

继承 `StrategyBase` 实现 `on_bar` 方法即可创建新策略：

```python
from claw.strategy.base import StrategyBase, Signal

class MyStrategy(StrategyBase):
    def on_bar(self, bar):
        """处理每根 K 线，返回交易信号"""
        if bar.close > self.params.get("threshold", 10):
            return Signal(
                action="buy",
                stock_code=self.params["stock_code"],
                price=bar.close,
                amount=100,
                reason="价格突破阈值"
            )
        return None
```

然后在 `config/strategies.yaml` 中注册即可。

---

## 🔗 参考项目

Claw 参考了以下优秀开源项目：

| 项目                                                              | 说明                         |
| ----------------------------------------------------------------- | ---------------------------- |
| [easytrader](https://github.com/shidenggui/easytrader)            | 最早的券商自动化交易库       |
| [THSTrader](https://gitee.com/xinxue205/THSTrader)                | 同花顺最新版客户端 Python API |
| [easyths](https://github.com/noimank/easyths)                     | 基于 UI Automation 同花顺自动化 |
| [jqktrader](https://github.com/alanmc-123/jqktrader)             | 改进版同花顺自动化交易工具   |

---

## 📄 许可证

本项目基于 [MIT License](LICENSE) 开源。

<div align="center">

**如果这个项目对你有帮助，欢迎 ⭐ Star 支持！**

</div>
