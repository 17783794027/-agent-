#!/usr/bin/env python3
"""启动 API 服务和监控面板"""

import argparse
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from claw.api.server import create_app
from claw.monitor.dashboard import run_dashboard
from claw.utils.helpers import load_config
from claw.utils.logger import setup_logger

logger = setup_logger()


def main():
    parser = argparse.ArgumentParser(description="Claw API 服务")
    parser.add_argument("--api-port", type=int, default=None, help="API 端口")
    parser.add_argument("--monitor-port", type=int, default=None, help="监控面板端口")
    parser.add_argument("--no-monitor", action="store_true", help="不启动监控面板")
    args = parser.parse_args()

    config = load_config()
    api_config = config.get("api", {})
    monitor_config = config.get("monitor", {})

    api_port = args.api_port or api_config.get("port", 5000)
    api_host = api_config.get("host", "0.0.0.0")

    print("=" * 50)
    print("   Claw API 服务启动")
    print("=" * 50)

    # 启动监控面板（可选）
    if not args.no_monitor and monitor_config.get("enabled", True):
        monitor_port = args.monitor_port or monitor_config.get("port", 8050)

        monitor_thread = threading.Thread(
            target=run_dashboard,
            args=(api_host, monitor_port),
            daemon=True,
        )
        monitor_thread.start()
        print(f"\n📊 监控面板: http://localhost:{monitor_port}")

    # 启动 API 服务
    print(f"🌐 API 服务: http://{api_host}:{api_port}")
    print(f"   按 Ctrl+C 停止\n")

    app = create_app()
    app.run(host=api_host, port=api_port, debug=api_config.get("debug", False))


if __name__ == "__main__":
    main()
