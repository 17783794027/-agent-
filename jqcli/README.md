# jqcli - JoinQuant 命令行工具

> **⚠️ 仅用于个人学习与研究，禁止用于商业用途。**
>
> 本项目参考了 [breakhearts/jqcli](https://github.com/breakhearts/jqcli) 的设计思路与功能架构，
> 在此基础上重新实现。感谢原作者的开源贡献。

自动化管理聚宽（JoinQuant）策略、回测和社区资源。

## 功能

| 模块 | 命令 | 功能 |
|------|------|------|
| **认证** | `auth login` | 登录聚宽 |
| | `auth status` | 检查本地认证状态 |
| | `auth logout` | 清除本地凭据 |
| **策略** | `strategy ls` | 列出策略 |
| | `strategy show` | 查看策略详情/源码 |
| | `strategy new` | 新建策略 |
| | `strategy rm` | 删除策略 |
| **回测** | `backtest run` | 发起回测 |
| | `backtest ls` | 列出回测记录 |
| | `backtest show` | 查看回测详情 |
| | `backtest stats` | 查看回测统计指标 |
| | `backtest logs` | 获取回测日志 |
| | `backtest result` | 获取收益曲线 |
| | `backtest wait` | 等待回测完成 |
| **社区** | `community latest` | 最新文章列表 |
| | `community detail` | 文章详情 |
| | `community clone` | 克隆文章策略 |

## 安装

```bash
cd jqcli
pip install -e .
```

依赖：Python 3.9+, click, requests, python-dotenv, rich

## 使用

### 认证

```bash
# 交互式登录
jqcli auth login

# 使用 .env 文件
jqcli --env-file .env auth status

# JSON 输出自动化
jqcli --env-file .env --non-interactive --format json auth login
```

### 策略管理

```bash
# 列出所有策略
jqcli --env-file .env strategy ls --all

# 查看策略源码
jqcli --env-file .env strategy show 12345 --output strategy.py

# 新建策略
jqcli --env-file .env strategy new "我的策略" --file strategy.py
```

### 回测

```bash
# 发起回测
jqcli --env-file .env backtest run <strategy_id> \
  --start 2024-01-01 --end 2024-12-31 --capital 1000000

# 查看回测统计
jqcli --env-file .env backtest stats <backtest_id>

# 获取日志
jqcli --env-file .env backtest logs <backtest_id> --type run

# 等待并获取结果
jqcli --env-file .env backtest wait <backtest_id> --poll 5
```

### 社区

```bash
# 最新文章
jqcli --env-file .env community latest --page 1

# 文章详情
jqcli --env-file .env community detail <article_id>

# 克隆策略
jqcli --env-file .env community clone <article_id>
```

## 配置

凭据优先级（从高到低）：
1. 命令行参数 `--token` / `--cookie` / `--username` / `--password`
2. 环境变量 `JQCLI_*`
3. `.env` 文件（通过 `--env-file` 指定）
4. 本地配置文件 `~/.config/jqcli/config.json`
