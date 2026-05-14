"""
JoinQuant HTTP 客户端封装

参考: breakhearts/jqcli (https://github.com/breakhearts/jqcli)
仅用于个人学习与研究。
"""

import re
import json
import time
from typing import Any
from urllib.parse import urljoin

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import save_config_file, load_config_file


BASE_URL = "https://www.joinquant.com"


class JQClient:
    """封装聚宽网页接口的 HTTP 客户端"""

    def __init__(self, cookie_str: str | None = None, token: str | None = None,
                 timeout: int = 30):
        self.timeout = timeout
        self._session = requests.Session()

        # 重试策略
        retries = Retry(total=3, backoff_factor=0.5,
                        allowed_methods=["GET", "POST", "PUT", "DELETE"])
        self._session.mount("https://", HTTPAdapter(max_retries=retries))

        # 默认请求头
        self._session.headers.update({
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/124.0.0.0 Safari/537.36"),
            "Accept": "text/html,application/json,*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })

        self._token: str | None = None
        self._authenticated = False

        if cookie_str:
            self._session.headers["Cookie"] = cookie_str
        if token:
            self._token = token
            self._session.headers["x-requested-with"] = "XMLHttpRequest"

    # ---- 底层请求 ----

    def get(self, path: str, **kwargs) -> requests.Response:
        url = urljoin(BASE_URL, path)
        return self._session.get(url, timeout=self.timeout, **kwargs)

    def post(self, path: str, data: dict | None = None,
             json_data: dict | None = None, **kwargs) -> requests.Response:
        url = urljoin(BASE_URL, path)
        headers = kwargs.pop("headers", {})
        if self._token and not data:
            headers.setdefault("x-requested-with", "XMLHttpRequest")
        return self._session.post(url, data=data, json=json_data,
                                  headers=headers, timeout=self.timeout, **kwargs)

    # ---- 认证 ----

    def login(self, username: str, password: str) -> bool:
        """使用真实聚宽登录接口登录"""
        login_url = "/view/user/login"
        resp = self.post(login_url, data={
            "username": username,
            "password": password,
        })
        if resp.status_code != 200:
            return False

        # 登录成功后 token 存在 cookie 中
        # 从 session cookies 中提取 token
        token = None
        for cookie in self._session.cookies:
            if cookie.name == "token" and cookie.value:
                token = cookie.value
                break

        if token:
            self._token = token
            self._authenticated = True
            cookie_str = "; ".join(
                f"{c.name}={c.value}" for c in self._session.cookies
            )
            config = load_config_file()
            config.update({"cookie": cookie_str, "token": token,
                           "username": username})
            save_config_file(config)
            return True

        # 兜底：从 body 中提取 token
        text = resp.text
        token = self._extract_token(text) or self._extract_token_from_html(text)
        if token:
            self._token = token
            self._authenticated = True
            cookie_str = "; ".join(
                f"{c.name}={c.value}" for c in self._session.cookies
            )
            config = load_config_file()
            config.update({"cookie": cookie_str, "token": token,
                           "username": username})
            save_config_file(config)
            return True

        return False

    def check_auth(self) -> bool:
        """检查本地凭据是否有效（不远程校验）"""
        return bool(self._token or self._session.cookies)

    def is_authenticated(self) -> bool:
        return self._authenticated or self.check_auth()

    def save_session(self):
        """保存当前 session 到配置文件"""
        cookie_str = "; ".join(
            f"{c.name}={c.value}" for c in self._session.cookies
        )
        config = load_config_file()
        config["cookie"] = cookie_str
        if self._token:
            config["token"] = self._token
        save_config_file(config)

    # ---- Token 提取 ----

    @staticmethod
    def _extract_token(text: str) -> str | None:
        """从登录响应 JSON 中提取 token"""
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data.get("token") or data.get("data", {}).get("token")
        except (json.JSONDecodeError, AttributeError):
            pass
        return None

    @staticmethod
    def _extract_token_from_html(html: str) -> str | None:
        """从 HTML 页面中提取 token / algorithmId"""
        # 匹配 window.token = "xxx";
        m = re.search(r'window\.token\s*=\s*["\']([^"\']+)["\']', html)
        if m:
            return m.group(1)
        return None

    @staticmethod
    def _extract_algorithm_id(html: str) -> str | None:
        """从策略详情页提取 algorithmId"""
        m = re.search(r'algorithmId\s*[:=]\s*["\']?(\d+)["\']?', html)
        if m:
            return m.group(1)
        return None

    @staticmethod
    def _extract_csrf_token(html: str) -> str | None:
        """提取 CSRF token"""
        m = re.search(r'name=["\']_csrf["\'][^>]+value=["\']([^"\']+)', html)
        if m:
            return m.group(1)
        m = re.search(r'csrf_token["\']?\s*[:=]\s*["\']([^"\']+)', html)
        if m:
            return m.group(1)
        return None

    # ---- 策略 API ----

    def list_strategies(self, page: int = 1, page_size: int = 20) -> list[dict]:
        """列出策略"""
        html = self.get(f"/view/strategy/list?page={page}&pageSize={page_size}").text
        return self._parse_strategy_list(html)

    @staticmethod
    def _parse_strategy_list(html: str) -> list[dict]:
        """解析策略列表 HTML"""
        strategies = []
        # 尝试从 JSON 数据中提取
        try:
            m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
            if m:
                data = json.loads(m.group(1))
                items = (data.get("strategyList", {})
                         .get("strategies", []) or
                         data.get("strategies", []))
                for item in items:
                    strategies.append({
                        "id": item.get("id", ""),
                        "name": item.get("name", ""),
                        "description": item.get("description", ""),
                        "updated": item.get("updatedAt", item.get("updateTime", "")),
                        "created": item.get("createdAt", item.get("createTime", "")),
                    })
                return strategies
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass

        # 降级：从表格行中解析
        for row in re.finditer(
            r'<tr[^>]*>.*?<td[^>]*>.*?<a[^>]*href="[^"]*/(\d+)"[^>]*>([^<]+)</a>',
            html, re.DOTALL
        ):
            strategies.append({
                "id": row.group(1),
                "name": row.group(2).strip(),
            })
        return strategies

    def get_strategy(self, strategy_id: str) -> dict | None:
        """获取策略详情（含源码）"""
        resp = self.get(f"/view/strategy/{strategy_id}")
        if resp.status_code != 200:
            return None
        html = resp.text
        return self._parse_strategy_detail(html, strategy_id)

    @staticmethod
    def _parse_strategy_detail(html: str, sid: str) -> dict | None:
        """解析策略详情页"""
        result = {"id": sid, "name": "", "code": "", "description": ""}

        # 策略名称
        m = re.search(r'<title>([^<]+)', html)
        if m:
            result["name"] = m.group(1).replace(" - 聚宽", "").strip()

        # 策略代码（从 textarea 或 script 中提取）
        m = re.search(
            r'<textarea[^>]*id=["\']?code["\']?[^>]*>([\s\S]*?)</textarea>', html
        )
        if m:
            result["code"] = m.group(1).strip()

        return result

    # ---- 回测 API ----

    def run_backtest(self, strategy_id: str, start_date: str, end_date: str,
                     capital: float = 1_000_000, frequency: str = "day",
                     wait: bool = False) -> dict:
        """发起回测"""
        data = {
            "strategyId": strategy_id,
            "startDate": start_date,
            "endDate": end_date,
            "initialCash": str(capital),
            "frequency": frequency,
        }
        if self._token:
            data["_token"] = self._token

        resp = self.post("/view/backtest/run", data=data)
        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}", "success": False}

        result = self._parse_run_backtest(resp.text)
        if result and result.get("success") and wait:
            backtest_id = result.get("backtestId", result.get("id"))
            if backtest_id:
                self._wait_for_backtest(backtest_id)
        return result or {"success": False, "error": "解析失败"}

    @staticmethod
    def _parse_run_backtest(text: str) -> dict | None:
        """解析回测发起结果"""
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

        m = re.search(r'backtestId["\']?\s*[:=]\s*["\']?(\d+)', text)
        if m:
            return {"success": True, "backtestId": m.group(1)}
        return None

    def _wait_for_backtest(self, backtest_id: str, poll_interval: int = 3,
                           timeout: int = 300):
        """轮询等待回测完成"""
        start = time.time()
        while time.time() - start < timeout:
            stats = self.get_backtest_stats(backtest_id)
            status = (stats or {}).get("status", "")
            if status in ("done", "success", "completed", "finished"):
                return
            if status in ("error", "failed", "cancelled"):
                return
            time.sleep(poll_interval)

    def list_backtests(self, page: int = 1) -> list[dict]:
        """列出回测记录"""
        html = self.get(f"/view/backtest/list?page={page}").text
        return self._parse_backtest_list(html)

    @staticmethod
    def _parse_backtest_list(html: str) -> list[dict]:
        """解析回测列表"""
        backtests = []
        try:
            m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
            if m:
                data = json.loads(m.group(1))
                items = (data.get("backtestList", {})
                         .get("backtests", []) or [])
                for item in items:
                    backtests.append({
                        "id": item.get("id", ""),
                        "strategy_name": item.get("strategyName", ""),
                        "status": item.get("status", ""),
                        "created": item.get("createdAt", ""),
                        "total_returns": item.get("totalReturns", ""),
                        "annual_returns": item.get("annualReturns", ""),
                        "max_drawdown": item.get("maxDrawdown", ""),
                        "sharpe": item.get("sharpe", ""),
                    })
                return backtests
        except (json.JSONDecodeError, AttributeError):
            pass
        return backtests

    def get_backtest_stats(self, backtest_id: str) -> dict | None:
        """获取回测统计指标"""
        resp = self.get(f"/view/backtest/{backtest_id}")
        if resp.status_code != 200:
            return None
        return self._parse_backtest_stats(resp.text)

    @staticmethod
    def _parse_backtest_stats(html: str) -> dict | None:
        """解析回测详情页指标"""
        stats = {}
        m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(1))
                bt = data.get("backtest", {}).get("detail", {})
                stats = {
                    "status": bt.get("status", ""),
                    "total_returns": bt.get("totalReturns", ""),
                    "annual_returns": bt.get("annualReturns", ""),
                    "max_drawdown": bt.get("maxDrawdown", ""),
                    "sharpe": bt.get("sharpe", ""),
                    "alpha": bt.get("alpha", ""),
                    "beta": bt.get("beta", ""),
                    "win_rate": bt.get("winRate", ""),
                    "total_trades": bt.get("totalTrades", ""),
                }
                return stats
            except (json.JSONDecodeError, AttributeError):
                pass
        return stats if stats else None

    def get_backtest_logs(self, backtest_id: str, log_type: str = "run") -> str:
        """获取回测日志（run 或 error）"""
        params = f"?backtestId={backtest_id}&type={log_type}"
        resp = self.get(f"/view/backtest/logs{params}")
        if resp.status_code == 200:
            return resp.text
        return ""

    # ---- 社区 API ----

    def get_community_latest(self, page: int = 1, page_size: int = 20) -> list[dict]:
        """获取社区最新文章"""
        html = self.get(
            f"/view/community/latest?page={page}&pageSize={page_size}"
        ).text
        return self._parse_community_list(html)

    @staticmethod
    def _parse_community_list(html: str) -> list[dict]:
        """解析社区文章列表"""
        articles = []
        try:
            m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
            if m:
                data = json.loads(m.group(1))
                items = (data.get("community", {})
                         .get("articles", []) or [])
                for item in items:
                    articles.append({
                        "id": item.get("id", ""),
                        "title": item.get("title", ""),
                        "author": item.get("author", ""),
                        "created": item.get("createdAt", ""),
                        "likes": item.get("likeCount", 0),
                        "comments": item.get("commentCount", 0),
                    })
                return articles
        except (json.JSONDecodeError, AttributeError):
            pass
        return articles

    def get_community_detail(self, article_id: str) -> dict | None:
        """获取社区文章详情"""
        resp = self.get(f"/view/community/detail/{article_id}")
        if resp.status_code != 200:
            return None
        return self._parse_community_detail(resp.text, article_id)

    @staticmethod
    def _parse_community_detail(html: str, aid: str) -> dict:
        """解析文章详情"""
        result = {"id": aid, "title": "", "content": "", "author": ""}
        m = re.search(r'<title>([^<]+)', html)
        if m:
            result["title"] = m.group(1).replace(" - 聚宽", "").strip()
        m = re.search(r'<div[^>]*class=["\'].*?article-content.*?["\'][^>]*>([\s\S]*?)</div>', html)
        if m:
            result["content"] = m.group(1).strip()
        return result

    def clone_strategy(self, article_id: str, backtest_id: str | None = None) -> dict | None:
        """克隆文章中的策略到个人策略列表"""
        data = {"articleId": article_id}
        if backtest_id:
            data["backtestId"] = backtest_id
        if self._token:
            data["_token"] = self._token
        resp = self.post("/view/community/clone", data=data)
        if resp.status_code == 200:
            try:
                return json.loads(resp.text)
            except json.JSONDecodeError:
                return {"success": True, "message": "克隆请求已发送"}
        return None

    def create_strategy(self, name: str, code: str = "",
                        description: str = "") -> dict | None:
        """新建策略"""
        data = {"name": name, "code": code, "description": description}
        if self._token:
            data["_token"] = self._token
        resp = self.post("/view/strategy/new", data=data)
        if resp.status_code == 200:
            try:
                result = json.loads(resp.text)
                return result
            except json.JSONDecodeError:
                m = re.search(r'id["\']?\s*[:=]\s*["\']?(\d+)', resp.text)
                if m:
                    return {"success": True, "id": m.group(1)}
        return None

    def delete_strategy(self, strategy_id: str) -> bool:
        """删除策略"""
        data = {"strategyId": strategy_id}
        if self._token:
            data["_token"] = self._token
        resp = self.post(f"/view/strategy/{strategy_id}/delete", data=data)
        return resp.status_code == 200

    def get_backtest_result(self, backtest_id: str) -> dict | None:
        """获取回测收益曲线数据"""
        resp = self.get(f"/view/backtest/{backtest_id}/result")
        if resp.status_code != 200:
            return None
        try:
            return json.loads(resp.text)
        except json.JSONDecodeError:
            return None
