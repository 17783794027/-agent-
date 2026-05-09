"""Claw Web 监控面板

提供实时查看持仓、资金、委托状态的 Web 仪表盘。
"""

from claw.utils.logger import get_logger

logger = get_logger(__name__)


def create_dashboard():
    """创建 Web 监控面板

    使用 HTML/JS 实现的前端页面，通过 API 获取数据。
    返回 HTML 字符串。
    """
    return _DASHBOARD_HTML


_DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Claw 量化交易监控面板</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: #0f1923;
            color: #e0e0e0;
            padding: 20px;
        }
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 24px;
            padding-bottom: 16px;
            border-bottom: 1px solid #1e3a5f;
        }
        .header h1 {
            font-size: 24px;
            background: linear-gradient(90deg, #00d4aa, #00a3ff);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .status-badge {
            padding: 6px 16px;
            border-radius: 20px;
            font-size: 14px;
            font-weight: 600;
        }
        .status-badge.connected { background: #1a3a2a; color: #00d4aa; border: 1px solid #00d4aa; }
        .status-badge.disconnected { background: #3a1a1a; color: #ff4444; border: 1px solid #ff4444; }
        .status-badge.pending { background: #3a3520; color: #ffaa00; border: 1px solid #ffaa00; }

        .refresh-bar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
        }
        .refresh-bar button {
            background: #1e3a5f;
            color: #fff;
            border: none;
            padding: 8px 20px;
            border-radius: 6px;
            cursor: pointer;
            transition: background 0.2s;
        }
        .refresh-bar button:hover { background: #2a4a7a; }
        .refresh-bar .auto-refresh {
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 13px;
            color: #888;
        }

        .cards {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }
        .card {
            background: #1a2a3a;
            border-radius: 12px;
            padding: 20px;
            border: 1px solid #1e3a5f;
        }
        .card .label { font-size: 13px; color: #888; margin-bottom: 8px; }
        .card .value { font-size: 28px; font-weight: 700; }
        .card .value.green { color: #00d4aa; }
        .card .value.red { color: #ff4444; }
        .card .value.blue { color: #00a3ff; }
        .card .sub { font-size: 12px; color: #666; margin-top: 4px; }

        .section { margin-bottom: 24px; }
        .section-title {
            font-size: 16px;
            font-weight: 600;
            margin-bottom: 12px;
            color: #aaa;
        }

        table {
            width: 100%;
            border-collapse: collapse;
            background: #1a2a3a;
            border-radius: 12px;
            overflow: hidden;
        }
        th, td {
            padding: 12px 16px;
            text-align: left;
            border-bottom: 1px solid #1e3a5f;
        }
        th { background: #1e3a5f; color: #aaa; font-weight: 600; font-size: 13px; }
        td { font-size: 14px; }
        tr:hover td { background: #1e3a5f40; }

        .action-buy { color: #ff4444; font-weight: 600; }
        .action-sell { color: #00d4aa; font-weight: 600; }

        .empty { text-align: center; padding: 40px; color: #555; font-size: 14px; }

        .strategies-section {
            background: #1a2a3a;
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 24px;
        }
        .strategy-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 12px 0;
            border-bottom: 1px solid #1e3a5f;
        }
        .strategy-item:last-child { border-bottom: none; }
        .strategy-name { font-weight: 600; }
        .strategy-status {
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
        }
        .strategy-status.running { background: #1a3a2a; color: #00d4aa; }
        .strategy-status.stopped { background: #3a1a1a; color: #ff4444; }

        .error { color: #ff4444; text-align: center; padding: 20px; }

        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        .loading { animation: pulse 1.5s infinite; }
    </style>
</head>
<body>
    <div class="header">
        <h1>🐚 Claw 量化交易监控</h1>
        <span id="statusBadge" class="status-badge pending">检测中...</span>
    </div>

    <div class="refresh-bar">
        <button onclick="fetchAll()">🔄 刷新数据</button>
        <div class="auto-refresh">
            <span>自动刷新</span>
            <select id="autoRefreshRate" onchange="updateAutoRefresh()">
                <option value="0">关闭</option>
                <option value="5">5秒</option>
                <option value="10" selected>10秒</option>
                <option value="30">30秒</option>
                <option value="60">60秒</option>
            </select>
        </div>
    </div>

    <div class="cards" id="balanceCards">
        <div class="card"><div class="label">总资产</div><div class="value blue">--</div></div>
        <div class="card"><div class="label">可用资金</div><div class="value green">--</div></div>
        <div class="card"><div class="label">持仓市值</div><div class="value blue">--</div></div>
        <div class="card"><div class="label">冻结资金</div><div class="value red">--</div></div>
    </div>

    <div class="section">
        <div class="section-title">📦 当前持仓</div>
        <table id="positionsTable">
            <thead>
                <tr><th>代码</th><th>名称</th><th>持仓</th><th>可用</th><th>成本价</th><th>现价</th><th>市值</th><th>盈亏</th></tr>
            </thead>
            <tbody><tr><td colspan="8" class="empty">暂无持仓数据</td></tr></tbody>
        </table>
    </div>

    <div class="section">
        <div class="section-title">📋 当日委托</div>
        <table id="ordersTable">
            <thead>
                <tr><th>合同编号</th><th>代码</th><th>名称</th><th>方向</th><th>价格</th><th>数量</th><th>状态</th></tr>
            </thead>
            <tbody><tr><td colspan="7" class="empty">暂无委托数据</td></tr></tbody>
        </table>
    </div>

    <div class="section">
        <div class="section-title">🤖 策略运行</div>
        <div class="strategies-section" id="strategiesPanel">
            <div class="empty">加载策略中...</div>
        </div>
    </div>

    <script>
        let autoRefreshTimer = null;

        async function fetchJSON(url, options = {}) {
            const resp = await fetch(url, options);
            return await resp.json();
        }

        function updateStatus(connected) {
            const badge = document.getElementById('statusBadge');
            if (connected === null) {
                badge.textContent = '检测中...';
                badge.className = 'status-badge pending';
            } else if (connected) {
                badge.textContent = '🟢 已连接';
                badge.className = 'status-badge connected';
            } else {
                badge.textContent = '🔴 未连接';
                badge.className = 'status-badge disconnected';
            }
        }

        async function fetchBalance() {
            try {
                const result = await fetchJSON('/api/v1/balance');
                if (result.code === 0) {
                    const d = result.data;
                    document.querySelector('#balanceCards .card:nth-child(1) .value').textContent =
                        '¥' + d.total_assets.toFixed(2);
                    document.querySelector('#balanceCards .card:nth-child(2) .value').textContent =
                        '¥' + d.available_cash.toFixed(2);
                    document.querySelector('#balanceCards .card:nth-child(3) .value').textContent =
                        '¥' + d.market_value.toFixed(2);
                    document.querySelector('#balanceCards .card:nth-child(4) .value').textContent =
                        '¥' + d.frozen_cash.toFixed(2);
                }
            } catch (e) {
                console.error('获取资金失败:', e);
            }
        }

        async function fetchPositions() {
            try {
                const result = await fetchJSON('/api/v1/positions');
                const tbody = document.querySelector('#positionsTable tbody');
                if (result.code === 0 && result.data.length > 0) {
                    tbody.innerHTML = result.data.map(p => {
                        const pnlClass = p.profit_loss >= 0 ? 'green' : 'red';
                        return `<tr>
                            <td>${p.stock_code}</td>
                            <td>${p.stock_name}</td>
                            <td>${p.current_amount}</td>
                            <td>${p.available_amount}</td>
                            <td>${p.cost_price.toFixed(3)}</td>
                            <td>${p.current_price.toFixed(2)}</td>
                            <td>${p.market_value.toFixed(2)}</td>
                            <td class="${pnlClass}">${p.profit_loss.toFixed(2)}</td>
                        </tr>`;
                    }).join('');
                } else {
                    tbody.innerHTML = '<tr><td colspan="8" class="empty">暂无持仓数据</td></tr>';
                }
            } catch (e) {
                console.error('获取持仓失败:', e);
            }
        }

        async function fetchOrders() {
            try {
                const result = await fetchJSON('/api/v1/orders');
                const tbody = document.querySelector('#ordersTable tbody');
                if (result.code === 0 && result.data.length > 0) {
                    tbody.innerHTML = result.data.map(o => {
                        const dirClass = o.bs_flag === 'B' || o.bs_flag === '买入' ? 'action-buy' : 'action-sell';
                        const dirText = o.bs_flag === 'B' ? '买入' : o.bs_flag === 'S' ? '卖出' : o.bs_flag;
                        return `<tr>
                            <td>${o.entrust_no}</td>
                            <td>${o.stock_code}</td>
                            <td>${o.stock_name}</td>
                            <td class="${dirClass}">${dirText}</td>
                            <td>${o.entrust_price.toFixed(2)}</td>
                            <td>${o.entrust_amount}</td>
                            <td>${o.status}</td>
                        </tr>`;
                    }).join('');
                } else {
                    tbody.innerHTML = '<tr><td colspan="7" class="empty">暂无委托数据</td></tr>';
                }
            } catch (e) {
                console.error('获取委托失败:', e);
            }
        }

        async function fetchStrategies() {
            try {
                const result = await fetchJSON('/api/v1/strategies');
                const panel = document.getElementById('strategiesPanel');
                if (result.code === 0) {
                    const strategies = Object.values(result.data);
                    if (strategies.length > 0) {
                        panel.innerHTML = strategies.map(s => `
                            <div class="strategy-item">
                                <div>
                                    <div class="strategy-name">${s.name}</div>
                                    <div style="font-size:12px;color:#666;margin-top:4px">
                                        参数: ${JSON.stringify(s.params)}
                                    </div>
                                </div>
                                <span class="strategy-status ${s.running ? 'running' : 'stopped'}">
                                    ${s.running ? '✅ 运行中' : '⏹ 已停止'}
                                </span>
                            </div>
                        `).join('');
                    } else {
                        panel.innerHTML = '<div class="empty">暂无策略配置</div>';
                    }
                } else {
                    panel.innerHTML = '<div class="error">加载失败</div>';
                }
            } catch (e) {
                console.error('获取策略失败:', e);
                document.getElementById('strategiesPanel').innerHTML = '<div class="error">加载失败</div>';
            }
        }

        async function fetchStatus() {
            try {
                const result = await fetchJSON('/api/v1/status');
                if (result.code === 0) {
                    updateStatus(result.data.connected);
                } else {
                    updateStatus(false);
                }
            } catch (e) {
                updateStatus(false);
            }
        }

        async function fetchAll() {
            await Promise.all([fetchStatus(), fetchBalance(), fetchPositions(), fetchOrders(), fetchStrategies()]);
        }

        function updateAutoRefresh() {
            if (autoRefreshTimer) {
                clearInterval(autoRefreshTimer);
                autoRefreshTimer = null;
            }
            const rate = parseInt(document.getElementById('autoRefreshRate').value);
            if (rate > 0) {
                autoRefreshTimer = setInterval(fetchAll, rate * 1000);
            }
        }

        // 初始加载
        fetchAll();
        updateAutoRefresh();
    </script>
</body>
</html>
"""


def run_dashboard(host="0.0.0.0", port=8050):
    """启动 Web 监控面板"""
    from flask import Flask, render_template_string

    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template_string(create_dashboard())

    logger.info(f"启动监控面板: http://{host}:{port}")
    app.run(host=host, port=port, debug=False)
