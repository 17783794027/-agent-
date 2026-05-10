"""
认证管理

参考: breakhearts/jqcli (https://github.com/breakhearts/jqcli)
仅用于个人学习与研究。
"""

from .client import JQClient
from .config import load_config_file, save_config_file


def auth_status(config: dict) -> dict:
    """检查认证状态"""
    creds = {k: v for k, v in config.items() if v}
    has_any = bool(creds.get("token") or creds.get("cookie") or
                   (creds.get("username") and creds.get("password")))
    return {
        "authenticated": has_any,
        "methods": list(creds.keys()),
    }


def auth_login(client: JQClient, username: str, password: str) -> dict:
    """登录聚宽"""
    success = client.login(username, password)
    return {
        "success": success,
        "message": "登录成功" if success else "登录失败，请检查用户名密码",
    }


def auth_logout() -> dict:
    """登出：清除本地凭据"""
    config = load_config_file()
    for key in ("cookie", "token", "username", "password"):
        config.pop(key, None)
    save_config_file(config)
    return {"success": True, "message": "已清除本地凭据"}
