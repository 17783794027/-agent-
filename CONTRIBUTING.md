# 贡献指南

感谢您对 Claw 项目的关注！欢迎通过 Issue 和 Pull Request 参与贡献。

## 贡献方向

### 1. 新交易接口

`claw/trader/` 目录支持扩展其他券商/终端的交易接口：

```python
from claw.trader.base import TraderBase

class NewBrokerTrader(TraderBase):
    """自定义券商交易接口"""
    # 实现所有抽象方法即可
```

### 2. 新量化策略

`claw/strategy/` 目录用于存放策略实现：

```python
from claw.strategy.base import StrategyBase, Signal

class MomentumStrategy(StrategyBase):
    def on_bar(self, bar):
        # 实现 on_bar 方法
        pass
```

### 3. Bug 修复与优化

- 同花顺版本变更导致的控件定位失效
- 验证码识别准确率提升
- 交易性能优化（操作间隔、重试机制等）

## 开发规范

### 代码风格

- 遵循 [PEP 8](https://peps.python.org/pep-0008/) 规范
- 使用 `ruff` 或 `flake8` 进行代码检查
- 类型注解：所有函数参数和返回值需要类型标注

### 提交规范

使用 [Conventional Commits](https://www.conventionalcommits.org/)：

```
feat: 新增网格交易策略
fix: 修复同花顺买入按钮无法点击的问题
docs: 更新 API 文档
refactor: 重构回测引擎计算逻辑
test: 添加均线策略单元测试
```

### 分支管理

- `main` — 稳定版本
- `dev` — 开发分支
- `feat/*` — 功能分支
- `fix/*` — 修复分支

## Pull Request 流程

1. Fork 本仓库
2. 从 `dev` 创建功能分支 `feat/your-feature`
3. 提交代码
4. 运行测试：`python -m pytest tests/`
5. 发起 Pull Request 到 `dev` 分支

## 测试

```bash
# 安装测试依赖
pip install pytest

# 运行所有测试
python -m pytest tests/ -v

# 运行特定测试
python -m pytest tests/test_strategies.py -v
```
