# Claw 环境搭建指南

> 详细的环境配置与安装步骤

## 系统要求

| 项目     | 要求                    |
| -------- | ----------------------- |
| 操作系统 | Windows 10 / Windows 11 |
| Python   | 3.8 — 3.11              |
| 同花顺   | 通用版客户端            |

---

## 第一步：安装 Python 依赖

```bash
# 推荐在虚拟环境中安装
python -m venv venv
.\venv\Scripts\activate

pip install -r requirements.txt
```

## 第二步：安装 Tesseract-OCR

验证码识别依赖 OCR 引擎。

1. 下载安装包：https://github.com/tesseract-ocr/tesseract/releases
2. 安装时勾选 **简体中文** 语言包
3. 将安装目录添加到系统 PATH 环境变量
4. 验证安装：

```bash
tesseract --version
tesseract --list-langs   # 应包含 chi_sim
```

## 第三步：配置同花顺

### 确认下单程序版本

1. 打开同花顺客户端 → 进入交易界面
2. 在下单程序窗口的标题栏右键 → 查看版本信息
3. 记录版本号，常见路径：
   - `C:\THS\bin\xiadan.exe`
   - `C:\同花顺\bin\xiadan.exe`
   - 券商定制版路径可能不同

### 修改配置文件

编辑 `config/config.yaml`：

```yaml
ths:
  exe_path: "C:/THS/bin/xiadan.exe"      # ← 改为你的实际路径
  window_title: "网上股票交易系统"         # ← 如窗口标题不同则修改
```

> **如何获取窗口标题**：打开同花顺下单程序后，运行 `scripts/test_connection.py`，失败时会打印当前所有窗口标题供参考。

## 第四步：验证连接

```bash
python scripts/test_connection.py
```

预期输出：

```
==================================================
   Claw - 同花顺连接测试
==================================================

[1] 正在连接同花顺...
✅ 连接成功！

[2] 获取资金信息...
   总资产: 100000.00
   可用资金: 50000.00
   持仓市值: 50000.00
...
```

## 第五步：运行回测（无需同花顺）

在没有同花顺的环境下也可测试策略效果：

```bash
# 回测均线交叉策略
python scripts/run_backtest.py --strategy ma_cross --stock 000001

# 回测网格交易策略
python scripts/run_backtest.py --strategy grid_trading --stock 000333

# 保存回测结果
python scripts/run_backtest.py --strategy ma_cross --stock 000001 --save
```

## 第六步：启动实盘交易

```bash
# 确保同花顺已打开并进入交易界面
python scripts/run_trader.py --strategy ma_cross

# 模拟模式（不实际下单，用于测试流程）
python scripts/run_trader.py --strategy ma_cross --mock
```

## 第七步：启动 API + 监控面板

```bash
python scripts/run_server.py
```

- API 服务：http://localhost:5000
- 监控面板：http://localhost:8050
