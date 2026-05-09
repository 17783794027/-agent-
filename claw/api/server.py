"""Claw RESTful API 服务

提供同花顺交易操作的 RESTful 接口，支持远程控制和策略管理。
"""

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from flask import Flask, jsonify, request
from flask_cors import CORS

from claw.trader.ths_trader import THSTrader
from claw.strategy.ma_cross import MACrossStrategy
from claw.strategy.grid_trading import GridTradingStrategy
from claw.engine.live import LiveEngine
from claw.utils.helpers import load_config, load_strategy_config
from claw.utils.logger import get_logger, setup_logger

logger = get_logger(__name__)


def create_app() -> Flask:
    """创建 Flask 应用"""
    app = Flask(__name__)
    CORS(app)

    # 加载配置
    config = load_config()

    # 全局状态
    app.config["config"] = config
    app.config["trader"] = None
    app.config["engines"] = {}

    # ==================== 工具函数 ====================

    def get_trader() -> Optional[THSTrader]:
        """获取或创建交易接口实例"""
        trader = app.config.get("trader")
        if trader is None:
            ths_config = config.get("ths", {})
            trader = THSTrader(
                exe_path=ths_config.get("exe_path", "C:/THS/bin/xiadan.exe"),
                window_title=ths_config.get("window_title", "网上股票交易系统"),
                timeout=ths_config.get("timeout", 30),
                interval=ths_config.get("interval", 0.3),
            )
            app.config["trader"] = trader
        return trader

    def build_strategy(name: str, params: dict) -> Optional:
        """根据名称和参数构建策略实例"""
        strategy_map = {
            "ma_cross": MACrossStrategy,
            "grid_trading": GridTradingStrategy,
        }
        strategy_class = strategy_map.get(name)
        if strategy_class is None:
            return None
        return strategy_class(params=params)

    # ==================== 连接管理 ====================

    @app.route("/api/v1/connect", methods=["POST"])
    def connect():
        """连接到同花顺"""
        trader = get_trader()
        success = trader.connect()
        if success:
            return jsonify({"code": 0, "msg": "连接成功"})
        return jsonify({"code": -1, "msg": "连接失败，请确保同花顺已打开"}), 500

    @app.route("/api/v1/disconnect", methods=["POST"])
    def disconnect():
        """断开连接"""
        trader = app.config.get("trader")
        if trader:
            trader.disconnect()
            app.config["trader"] = None
        return jsonify({"code": 0, "msg": "已断开连接"})

    @app.route("/api/v1/status", methods=["GET"])
    def status():
        """获取连接状态"""
        trader = app.config.get("trader")
        connected = trader.is_connected if trader else False
        return jsonify({
            "code": 0,
            "data": {
                "connected": connected,
                "engines_running": sum(
                    1 for e in app.config["engines"].values()
                    if e.get("engine", None) and e["engine"]._is_running
                ),
            }
        })

    # ==================== 查询接口 ====================

    @app.route("/api/v1/balance", methods=["GET"])
    def get_balance():
        """获取资金信息"""
        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "未连接"}), 400
        balance = trader.get_balance()
        return jsonify({"code": 0, "data": {
            "total_assets": balance.total_assets,
            "available_cash": balance.available_cash,
            "frozen_cash": balance.frozen_cash,
            "market_value": balance.market_value,
        }})

    @app.route("/api/v1/positions", methods=["GET"])
    def get_positions():
        """获取持仓信息"""
        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "未连接"}), 400
        positions = trader.get_positions()
        return jsonify({
            "code": 0,
            "data": [{
                "stock_code": p.stock_code,
                "stock_name": p.stock_name,
                "current_amount": p.current_amount,
                "available_amount": p.available_amount,
                "cost_price": p.cost_price,
                "current_price": p.current_price,
                "market_value": p.market_value,
                "profit_loss": p.profit_loss,
                "profit_loss_ratio": p.profit_loss_ratio,
            } for p in positions]
        })

    @app.route("/api/v1/orders", methods=["GET"])
    def get_orders():
        """获取当日委托"""
        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "未连接"}), 400
        orders = trader.get_orders()
        return jsonify({
            "code": 0,
            "data": [{
                "entrust_no": o.entrust_no,
                "stock_code": o.stock_code,
                "stock_name": o.stock_name,
                "bs_flag": o.bs_flag,
                "entrust_price": o.entrust_price,
                "entrust_amount": o.entrust_amount,
                "deal_amount": o.deal_amount,
                "status": o.status,
            } for o in orders]
        })

    @app.route("/api/v1/deals", methods=["GET"])
    def get_deals():
        """获取当日成交"""
        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "未连接"}), 400
        deals = trader.get_deals()
        return jsonify({
            "code": 0,
            "data": [{
                "entrust_no": d.entrust_no,
                "stock_code": d.stock_code,
                "stock_name": d.stock_name,
                "bs_flag": d.bs_flag,
                "deal_price": d.deal_price,
                "deal_amount": d.deal_amount,
                "deal_balance": d.deal_balance,
            } for d in deals]
        })

    # ==================== 交易操作 ====================

    @app.route("/api/v1/buy", methods=["POST"])
    def buy():
        """买入股票"""
        data = request.get_json()
        stock_code = data.get("stock_code", "")
        price = float(data.get("price", 0))
        amount = int(data.get("amount", 0))

        if not stock_code or price <= 0 or amount <= 0:
            return jsonify({"code": -1, "msg": "参数错误"}), 400

        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "未连接"}), 400

        result = trader.buy(stock_code, price, amount)
        if result:
            return jsonify({"code": 0, "data": {"entrust_no": result}})
        return jsonify({"code": -1, "msg": "买入失败"}), 500

    @app.route("/api/v1/sell", methods=["POST"])
    def sell():
        """卖出股票"""
        data = request.get_json()
        stock_code = data.get("stock_code", "")
        price = float(data.get("price", 0))
        amount = int(data.get("amount", 0))

        if not stock_code or price <= 0 or amount <= 0:
            return jsonify({"code": -1, "msg": "参数错误"}), 400

        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "未连接"}), 400

        result = trader.sell(stock_code, price, amount)
        if result:
            return jsonify({"code": 0, "data": {"entrust_no": result}})
        return jsonify({"code": -1, "msg": "卖出失败"}), 500

    @app.route("/api/v1/cancel", methods=["POST"])
    def cancel():
        """撤单"""
        data = request.get_json()
        entrust_no = data.get("entrust_no", "")

        if not entrust_no:
            return jsonify({"code": -1, "msg": "委托编号不能为空"}), 400

        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "未连接"}), 400

        success = trader.cancel_order(entrust_no)
        if success:
            return jsonify({"code": 0, "msg": "撤单成功"})
        return jsonify({"code": -1, "msg": "撤单失败"}), 500

    # ==================== 策略管理 ====================

    @app.route("/api/v1/strategies", methods=["GET"])
    def list_strategies():
        """获取所有策略及其状态"""
        strategies_config = load_strategy_config()
        engine_states = app.config.get("engines", {})
        return jsonify({
            "code": 0,
            "data": {
                name: {
                    "name": name,
                    "enabled": cfg.get("enabled", False),
                    "params": cfg.get("params", {}),
                    "running": name in engine_states and engine_states[name].get("engine", None) is not None,
                }
                for name, cfg in strategies_config.items()
            }
        })

    @app.route("/api/v1/strategies/<name>/start", methods=["POST"])
    def start_strategy(name: str):
        """启动策略"""
        strategies_config = load_strategy_config()
        strategy_cfg = strategies_config.get(name)
        if strategy_cfg is None:
            return jsonify({"code": -1, "msg": f"策略 {name} 不存在"}), 404

        if not strategy_cfg.get("enabled", False):
            return jsonify({"code": -1, "msg": f"策略 {name} 未启用"}), 400

        # 检查是否已在运行
        engines = app.config["engines"]
        if name in engines and engines[name].get("engine") and engines[name]["engine"]._is_running:
            return jsonify({"code": -1, "msg": f"策略 {name} 已在运行"}), 400

        # 构建策略和引擎
        strategy = build_strategy(name, strategy_cfg.get("params", {}))
        if strategy is None:
            return jsonify({"code": -1, "msg": f"创建策略 {name} 失败"}), 500

        trader = get_trader()
        if not trader.is_connected:
            return jsonify({"code": -1, "msg": "请先连接同花顺"}), 400

        # 启动引擎（异步）
        import threading
        engine = LiveEngine(
            trader=trader,
            strategy=strategy,
            check_interval=config.get("strategy", {}).get("check_interval", 60),
        )

        thread = threading.Thread(target=engine.start, daemon=True)
        thread.start()

        engines[name] = {"engine": engine, "thread": thread}

        logger.info(f"策略 {name} 启动成功")
        return jsonify({"code": 0, "msg": f"策略 {name} 启动成功"})

    @app.route("/api/v1/strategies/<name>/stop", methods=["POST"])
    def stop_strategy(name: str):
        """停止策略"""
        engines = app.config["engines"]
        if name not in engines:
            return jsonify({"code": -1, "msg": f"策略 {name} 未在运行"}), 400

        engine = engines[name]["engine"]
        engine.stop()
        del engines[name]

        logger.info(f"策略 {name} 已停止")
        return jsonify({"code": 0, "msg": f"策略 {name} 已停止"})

    return app


def run_server():
    """启动 API 服务器"""
    config = load_config()
    api_config = config.get("api", {})
    app = create_app()

    host = api_config.get("host", "0.0.0.0")
    port = api_config.get("port", 5000)
    debug = api_config.get("debug", False)

    logger.info(f"启动 API 服务器: http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    setup_logger()
    run_server()
