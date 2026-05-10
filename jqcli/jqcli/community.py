"""
社区功能

参考: breakhearts/jqcli (https://github.com/breakhearts/jqcli)
仅用于个人学习与研究。
"""

from .client import JQClient


def latest_articles(client: JQClient, page: int = 1, page_size: int = 20,
                    stream: bool = False) -> list[dict] | str:
    """获取社区最新文章"""
    articles = client.get_community_latest(page=page, page_size=page_size)
    if stream:
        import json as j
        return "\n".join(j.dumps(a, ensure_ascii=False) for a in articles)
    return articles


def article_detail(client: JQClient, article_id: str) -> dict | None:
    """获取文章详情"""
    return client.get_community_detail(article_id)


def clone_strategy(client: JQClient, article_id: str,
                   backtest_id: str | None = None) -> dict | None:
    """克隆文章中的策略"""
    return client.clone_strategy(article_id, backtest_id=backtest_id)
