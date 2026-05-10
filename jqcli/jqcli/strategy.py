"""
策略管理

参考: breakhearts/jqcli (https://github.com/breakhearts/jqcli)
仅用于个人学习与研究。
"""

from .client import JQClient


def list_strategies(client: JQClient, all_pages: bool = False) -> list[dict]:
    """列出策略"""
    if all_pages:
        all_items = []
        page = 1
        while True:
            items = client.list_strategies(page=page)
            if not items:
                break
            all_items.extend(items)
            page += 1
            if page > 10:
                break
        return all_items
    return client.list_strategies(page=1)


def show_strategy(client: JQClient, strategy_id: str, output: str | None = None) -> dict | None:
    """查看策略详情"""
    result = client.get_strategy(strategy_id)
    if result and output:
        with open(output, "w", encoding="utf-8") as f:
            f.write(result.get("code", ""))
        result["saved_to"] = output
    return result


def new_strategy(client: JQClient, name: str, file: str | None = None,
                 description: str = "") -> dict | None:
    """新建策略"""
    code = ""
    if file:
        with open(file, encoding="utf-8") as f:
            code = f.read()
    return client.create_strategy(name, code=code, description=description)


def delete_strategy(client: JQClient, strategy_id: str) -> bool:
    """删除策略"""
    return client.delete_strategy(strategy_id)
