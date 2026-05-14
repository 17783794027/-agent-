#!/usr/bin/env python3
"""
jqweb - JoinQuant Web 管理平台
参考 breakhearts/jqcli 和 jqcli 项目，仅用于个人学习与研究
"""

import os
import json
import sys
from pathlib import Path
from functools import wraps

from flask import (Flask, render_template, request, jsonify,
                   redirect, url_for, flash, session)
from dotenv import load_dotenv

# ── 将 jqcli 加入路径（复用 jqcli 模块） ──
_JQCLI_DIR = Path(__file__).resolve().parent / "jqcli"
if _JQCLI_DIR.exists():
    sys.path.insert(0, str(_JQCLI_DIR.parent))
    from jqcli.client import JQClient
    from jqcli.config import resolve_credentials, save_config_file, load_config_file
else:
    JQClient = None

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key-change-me")

# ── 全局: 共享 JQClient 实例 ──
_client: JQClient | None = None


def get_client() -> JQClient | None:
    global _client
    if _client is not None:
        return _client
    # 从 session 中读取凭据
    creds = session.get("jq_creds", {})
    if creds.get("cookie") or creds.get("token"):
        _client = JQClient(cookie_str=creds.get("cookie"),
                           token=creds.get("token"))
        return _client
    return None


def reset_client():
    global _client
    _client = None


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("authenticated"):
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)
    return decorated


# ═══════════════════════════════════════════════
# 页面路由
# ═══════════════════════════════════════════════

@app.route("/")
def index():
    if session.get("authenticated"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login_page"))


@app.route("/login", methods=["GET"])
def login_page():
    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@app.route("/strategies")
@login_required
def strategies_page():
    return render_template("strategies.html")


@app.route("/strategies/new")
@login_required
def strategy_new_page():
    return render_template("strategy_edit.html", strategy=None)


@app.route("/strategies/<sid>/edit")
@login_required
def strategy_edit_page(sid):
    return render_template("strategy_edit.html", strategy={"id": sid})


@app.route("/backtests")
@login_required
def backtests_page():
    return render_template("backtests.html")


@app.route("/backtests/<bid>")
@login_required
def backtest_detail_page(bid):
    return render_template("backtest_detail.html", backtest_id=bid)


@app.route("/community")
@login_required
def community_page():
    return render_template("community.html")


# ═══════════════════════════════════════════════
# API 路由
# ═══════════════════════════════════════════════

# ── 认证 ──

@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json()
    username = data.get("username", "")
    password = data.get("password", "")

    if not username or not password:
        return jsonify({"success": False, "message": "请输入用户名和密码"}), 400

    try:
        client = JQClient(timeout=30)
        success = client.login(username, password)
        if success:
            session["authenticated"] = True
            session["jq_creds"] = {
                "cookie": "; ".join(f"{c.name}={c.value}" for c in client._session.cookies),
                "token": client._token or "",
                "username": username,
            }
            session["username"] = username
            global _client
            _client = client
            return jsonify({"success": True, "message": "登录成功"})
        else:
            return jsonify({"success": False, "message": "登录失败，请检查账号密码"}), 401
    except Exception as e:
        return jsonify({"success": False, "message": f"登录异常: {str(e)}"}), 500


@app.route("/api/auth/status")
def api_auth_status():
    return jsonify({
        "authenticated": session.get("authenticated", False),
        "username": session.get("username", ""),
    })


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    reset_client()
    return jsonify({"success": True, "message": "已登出"})


# ── 策略 ──

@app.route("/api/strategies")
@login_required
def api_strategies():
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    try:
        all_pages = request.args.get("all", "false").lower() == "true"
        page = int(request.args.get("page", 1))
        if all_pages:
            items = []
            p = 1
            while p <= 10:
                batch = client.list_strategies(page=p)
                if not batch:
                    break
                items.extend(batch)
                p += 1
            return jsonify({"strategies": items, "total": len(items)})
        else:
            items = client.list_strategies(page=page)
            return jsonify({"strategies": items})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/strategies/<sid>")
@login_required
def api_strategy_detail(sid):
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    try:
        result = client.get_strategy(sid)
        if result:
            return jsonify(result)
        return jsonify({"error": "策略不存在"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/strategies", methods=["POST"])
@login_required
def api_strategy_create():
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    data = request.get_json()
    name = data.get("name", "")
    code = data.get("code", "")
    description = data.get("description", "")
    try:
        result = client.create_strategy(name, code=code, description=description)
        if result:
            return jsonify(result)
        return jsonify({"error": "创建失败"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/strategies/<sid>", methods=["DELETE"])
@login_required
def api_strategy_delete(sid):
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    try:
        success = client.delete_strategy(sid)
        return jsonify({"success": success})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 回测 ──

@app.route("/api/backtests")
@login_required
def api_backtests():
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    try:
        items = client.list_backtests()
        return jsonify({"backtests": items})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/backtests", methods=["POST"])
@login_required
def api_backtest_run():
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    data = request.get_json()
    strategy_id = data.get("strategy_id", "")
    start = data.get("start", "")
    end = data.get("end", "")
    capital = float(data.get("capital", 1_000_000))
    frequency = data.get("frequency", "day")
    wait = data.get("wait", False)

    try:
        result = client.run_backtest(strategy_id, start, end,
                                     capital=capital, frequency=frequency,
                                     wait=wait)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/backtests/<bid>/stats")
@login_required
def api_backtest_stats(bid):
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    try:
        stats = client.get_backtest_stats(bid)
        if stats:
            return jsonify(stats)
        return jsonify({"error": "未找到回测数据"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/backtests/<bid>/logs")
@login_required
def api_backtest_logs(bid):
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    log_type = request.args.get("type", "run")
    try:
        logs = client.get_backtest_logs(bid, log_type=log_type)
        return jsonify({"logs": logs})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/backtests/<bid>/result")
@login_required
def api_backtest_result(bid):
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    try:
        result = client.get_backtest_result(bid)
        if result:
            return jsonify(result)
        return jsonify({"error": "未找到收益数据"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 社区 ──

@app.route("/api/community/latest")
@login_required
def api_community_latest():
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    page = int(request.args.get("page", 1))
    try:
        articles = client.get_community_latest(page=page)
        return jsonify({"articles": articles})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/community/<aid>")
@login_required
def api_community_detail(aid):
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    try:
        detail = client.get_community_detail(aid)
        if detail:
            return jsonify(detail)
        return jsonify({"error": "文章不存在"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/community/clone", methods=["POST"])
@login_required
def api_community_clone():
    client = get_client()
    if not client:
        return jsonify({"error": "未登录"}), 401
    data = request.get_json()
    article_id = data.get("article_id", "")
    backtest_id = data.get("backtest_id")
    try:
        result = client.clone_strategy(article_id, backtest_id=backtest_id)
        if result:
            return jsonify(result)
        return jsonify({"error": "克隆失败"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", 5000))
    print(f"jqweb 启动: http://{host}:{port}")
    app.run(host=host, port=port, debug=True)
