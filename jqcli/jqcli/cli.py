#!/usr/bin/env python3
"""
jqcli 命令行入口

参考: breakhearts/jqcli (https://github.com/breakhearts/jqcli)
仅用于个人学习与研究。
"""

import json
import sys
from pathlib import Path

import click

from . import __version__
from .auth import auth_status, auth_login, auth_logout
from .backtest import (run_backtest, list_backtests, show_backtest,
                       get_backtest_stats, get_backtest_logs,
                       get_backtest_result, wait_for_backtest)
from .client import JQClient
from .community import latest_articles, article_detail, clone_strategy
from .config import resolve_credentials
from .strategy import list_strategies, show_strategy, new_strategy, delete_strategy


class JQCLI:
    """持久的 CLI 状态"""

    def __init__(self, env_file: str | None, token: str | None,
                 cookie: str | None, username: str | None,
                 password: str | None, timeout: int):
        self.creds = resolve_credentials(env_file, token, cookie,
                                         username, password)
        self.timeout = timeout
        self._client: JQClient | None = None

    @property
    def client(self) -> JQClient:
        if self._client is None:
            self._client = JQClient(
                cookie_str=self.creds.get("cookie"),
                token=self.creds.get("token"),
                timeout=self.timeout,
            )
        return self._client


# ---- 全局选项 ----

@click.group(invoke_without_command=False)
@click.option("--config", "-c", "env_file", default=None,
              help="配置文件路径 (.env)")
@click.option("--token", default=None, help="聚宽 Token")
@click.option("--cookie", default=None, help="聚宽 Cookie")
@click.option("--username", "-u", default=None, help="聚宽用户名")
@click.option("--password", "-p", default=None, help="聚宽密码")
@click.option("--timeout", default=30, type=int, help="请求超时秒数")
@click.option("--format", "output_format", type=click.Choice(["table", "json"]),
              default="table", help="输出格式")
@click.option("--non-interactive", is_flag=True, help="非交互模式")
@click.option("--quiet", "-q", is_flag=True, help="安静模式")
@click.option("--debug", is_flag=True, help="调试模式")
@click.version_option(version=__version__)
@click.pass_context
def cli(ctx, env_file, token, cookie, username, password, timeout,
        output_format, non_interactive, quiet, debug):
    """jqcli - JoinQuant 命令行工具"""
    ctx.ensure_object(dict)
    ctx.obj["jqcli"] = JQCLI(env_file, token, cookie,
                             username, password, timeout)
    ctx.obj["format"] = output_format
    ctx.obj["non_interactive"] = non_interactive
    ctx.obj["quiet"] = quiet
    ctx.obj["debug"] = debug


# ---- 辅助函数 ----

def output(ctx, data):
    """格式化输出"""
    fmt = ctx.obj.get("format", "table")
    if fmt == "json" or ctx.obj.get("non_interactive"):
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        _table_output(data)


def _table_output(data):
    """简单的表格输出"""
    if isinstance(data, list):
        if not data:
            click.echo("(无数据)")
            return
        keys = list(data[0].keys())
        # 格式化
        rows = []
        for item in data:
            rows.append([str(item.get(k, "")) for k in keys])
        col_widths = [max(len(str(r[i])) for r in rows + [keys]) for i in range(len(keys))]
        sep = "  ".join("-" * w for w in col_widths)
        header = "  ".join(k.ljust(w) for k, w in zip(keys, col_widths))
        click.echo(header)
        click.echo(sep)
        for row in rows:
            click.echo("  ".join(v.ljust(w) for v, w in zip(row, col_widths)))
    elif isinstance(data, dict):
        for k, v in data.items():
            click.echo(f"{k}: {v}")
    else:
        click.echo(str(data))


def error_exit(msg: str, code: str = "error"):
    """错误退出"""
    click.echo(json.dumps({"error": msg, "code": code}, ensure_ascii=False),
               err=True)
    sys.exit(1)


# ---- auth 命令组 ----

@cli.group()
def auth():
    """认证管理"""
    pass


@auth.command("status")
@click.pass_context
def auth_status_cmd(ctx):
    """检查本地认证状态"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    data = auth_status(jqcli.creds)
    output(ctx, data)


@auth.command("login")
@click.option("--username", "-u", prompt=True, help="聚宽用户名")
@click.option("--password", "-p", prompt=True, hide_input=True, help="聚宽密码")
@click.pass_context
def auth_login_cmd(ctx, username, password):
    """登录聚宽"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    result = auth_login(jqcli.client, username, password)
    output(ctx, result)


@auth.command("logout")
@click.pass_context
def auth_logout_cmd(ctx):
    """登出（清除本地凭据）"""
    result = auth_logout()
    output(ctx, result)


# ---- strategy 命令组 ----

@cli.group()
def strategy():
    """策略管理"""
    pass


@strategy.command("ls")
@click.option("--all", "all_pages", is_flag=True, help="列出所有策略")
@click.pass_context
def strategy_ls_cmd(ctx, all_pages):
    """列出策略"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        strategies = list_strategies(jqcli.client, all_pages=all_pages)
        output(ctx, strategies if strategies else [])
    except Exception as e:
        error_exit(str(e), "api_error")


@strategy.command("show")
@click.argument("strategy_id")
@click.option("--output", "-o", default=None, help="保存源码到文件")
@click.pass_context
def strategy_show_cmd(ctx, strategy_id, output):
    """查看策略详情（含源码）"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = show_strategy(jqcli.client, strategy_id, output=output)
        if result:
            output(ctx, result)
        else:
            error_exit("策略不存在或无权访问", "not_found")
    except Exception as e:
        error_exit(str(e), "api_error")


@strategy.command("new")
@click.argument("name")
@click.option("--file", "-f", default=None, help="源码文件路径")
@click.option("--description", "-d", default="", help="策略描述")
@click.pass_context
def strategy_new_cmd(ctx, name, file, description):
    """新建策略"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = new_strategy(jqcli.client, name, file=file, description=description)
        if result:
            output(ctx, result)
        else:
            error_exit("新建策略失败", "api_error")
    except Exception as e:
        error_exit(str(e), "api_error")


@strategy.command("rm")
@click.argument("strategy_id")
@click.option("--yes", is_flag=True, help="跳过确认")
@click.pass_context
def strategy_rm_cmd(ctx, strategy_id, yes):
    """删除策略"""
    if not yes and not ctx.obj.get("non_interactive"):
        click.confirm(f"确定删除策略 {strategy_id}?", abort=True)
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        success = delete_strategy(jqcli.client, strategy_id)
        output(ctx, {"success": success})
    except Exception as e:
        error_exit(str(e), "api_error")


# ---- backtest 命令组 ----

@cli.group()
def backtest():
    """回测管理"""
    pass


@backtest.command("run")
@click.argument("strategy_id")
@click.option("--start", required=True, help="开始日期 YYYY-MM-DD")
@click.option("--end", required=True, help="结束日期 YYYY-MM-DD")
@click.option("--capital", default=1_000_000, type=float, help="初始资金")
@click.option("--frequency", type=click.Choice(["day", "minute"]),
              default="day", help="回测频率")
@click.option("--wait", is_flag=True, help="等待回测完成")
@click.pass_context
def backtest_run_cmd(ctx, strategy_id, start, end, capital,
                     frequency, wait):
    """发起回测"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = run_backtest(jqcli.client, strategy_id, start, end,
                              capital=capital, frequency=frequency,
                              wait=wait)
        output(ctx, result)
    except Exception as e:
        error_exit(str(e), "api_error")


@backtest.command("ls")
@click.pass_context
def backtest_ls_cmd(ctx):
    """列出回测记录"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        records = list_backtests(jqcli.client)
        output(ctx, records if records else [])
    except Exception as e:
        error_exit(str(e), "api_error")


@backtest.command("show")
@click.argument("backtest_id")
@click.pass_context
def backtest_show_cmd(ctx, backtest_id):
    """查看回测详情"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = show_backtest(jqcli.client, backtest_id)
        if result:
            output(ctx, result)
        else:
            error_exit("回测记录不存在", "not_found")
    except Exception as e:
        error_exit(str(e), "api_error")


@backtest.command("stats")
@click.argument("backtest_id")
@click.pass_context
def backtest_stats_cmd(ctx, backtest_id):
    """获取回测统计指标"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = get_backtest_stats(jqcli.client, backtest_id)
        if result:
            output(ctx, result)
        else:
            error_exit("回测记录不存在", "not_found")
    except Exception as e:
        error_exit(str(e), "api_error")


@backtest.command("logs")
@click.argument("backtest_id")
@click.option("--type", "log_type", type=click.Choice(["run", "error"]),
              default="run", help="日志类型")
@click.pass_context
def backtest_logs_cmd(ctx, backtest_id, log_type):
    """获取回测日志"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        logs = get_backtest_logs(jqcli.client, backtest_id, log_type=log_type)
        click.echo(logs if logs else "(无日志)")
    except Exception as e:
        error_exit(str(e), "api_error")


@backtest.command("result")
@click.argument("backtest_id")
@click.pass_context
def backtest_result_cmd(ctx, backtest_id):
    """获取回测收益曲线数据"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = get_backtest_result(jqcli.client, backtest_id)
        if result:
            output(ctx, result)
        else:
            error_exit("未找到收益数据", "not_found")
    except Exception as e:
        error_exit(str(e), "api_error")


@backtest.command("wait")
@click.argument("backtest_id")
@click.option("--poll", default=3, type=int, help="轮询间隔(秒)")
@click.option("--timeout", default=300, type=int, help="超时(秒)")
@click.pass_context
def backtest_wait_cmd(ctx, backtest_id, poll, timeout):
    """等待回测完成"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = wait_for_backtest(jqcli.client, backtest_id,
                                   poll=poll, timeout=timeout)
        output(ctx, result)
    except Exception as e:
        error_exit(str(e), "api_error")


# ---- community 命令组 ----

@cli.group()
def community():
    """社区功能"""
    pass


@community.command("latest")
@click.option("--page", default=1, type=int, help="页码")
@click.option("--page-size", default=20, type=int, help="每页数量")
@click.option("--stream", is_flag=True, help="NDJSON 流式输出")
@click.pass_context
def community_latest_cmd(ctx, page, page_size, stream):
    """获取社区最新文章"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        articles = latest_articles(jqcli.client, page=page,
                                   page_size=page_size, stream=stream)
        if stream:
            click.echo(articles)
        else:
            output(ctx, articles if articles else [])
    except Exception as e:
        error_exit(str(e), "api_error")


@community.command("detail")
@click.argument("article_id")
@click.pass_context
def community_detail_cmd(ctx, article_id):
    """获取文章详情"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = article_detail(jqcli.client, article_id)
        if result:
            output(ctx, result)
        else:
            error_exit("文章不存在", "not_found")
    except Exception as e:
        error_exit(str(e), "api_error")


@community.command("clone")
@click.argument("article_id")
@click.option("--backtest-id", default=None, help="要克隆的回测ID")
@click.pass_context
def community_clone_cmd(ctx, article_id, backtest_id):
    """克隆文章中的策略"""
    jqcli: JQCLI = ctx.obj["jqcli"]
    try:
        result = clone_strategy(jqcli.client, article_id,
                                backtest_id=backtest_id)
        if result:
            output(ctx, result)
        else:
            error_exit("克隆失败", "api_error")
    except Exception as e:
        error_exit(str(e), "api_error")


def main():
    """入口函数"""
    try:
        cli()
    except click.Abort:
        sys.exit(1)
    except Exception as e:
        click.echo(json.dumps({"error": str(e), "code": "unexpected"},
                              ensure_ascii=False), err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
