"""
配置管理：支持 .env、环境变量、JSON 配置文件三级优先级

参考: breakhearts/jqcli (https://github.com/breakhearts/jqcli)
仅用于个人学习与研究。
"""

import json
import os
from pathlib import Path


def _config_dir() -> Path:
    """返回跨平台的配置目录"""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path.home() / ".config"
    return base / "jqcli"


CONFIG_FILE = _config_dir() / "config.json"


def load_env(env_file: str | None = None) -> dict:
    """加载 .env 文件（使用 python-dotenv）"""
    config = {}
    if env_file and Path(env_file).exists():
        try:
            from dotenv import dotenv_values
            config = dotenv_values(env_file)
        except ImportError:
            # 不用 dotenv 也行，手动解析
            with open(env_file, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        config[k.strip()] = v.strip().strip("\"'")
    return config


def load_config_file() -> dict:
    """加载 JSON 配置文件"""
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_config_file(data: dict):
    """保存到 JSON 配置文件"""
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(data, f, indent=2)


def resolve_credentials(
    env_file: str | None = None,
    cli_token: str | None = None,
    cli_cookie: str | None = None,
    cli_username: str | None = None,
    cli_password: str | None = None,
) -> dict:
    """
    凭据优先级（高到低）:
    1. 命令行参数 (cli_*)
    2. 环境变量
    3. .env 文件
    4. 本地配置文件 config.json
    """
    env_vars = load_env(env_file)
    config_file = load_config_file()

    def _pick(*sources):
        for s in sources:
            if s:
                return s
        return None

    return {
        "username": _pick(cli_username, os.environ.get("JQCLI_USERNAME"),
                          env_vars.get("JQCLI_USERNAME"), config_file.get("username")),
        "password": _pick(cli_password, os.environ.get("JQCLI_PASSWORD"),
                          env_vars.get("JQCLI_PASSWORD"), config_file.get("password")),
        "token": _pick(cli_token, os.environ.get("JQCLI_TOKEN"),
                       env_vars.get("JQCLI_TOKEN"), config_file.get("token")),
        "cookie": _pick(cli_cookie, os.environ.get("JQCLI_COOKIE"),
                        env_vars.get("JQCLI_COOKIE"), config_file.get("cookie")),
    }
