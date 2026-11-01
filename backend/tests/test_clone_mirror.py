"""克隆镜像前缀测试。

背景：部分网络环境访问不了 github.com 主域名（代理 502 或超时），但镜像站可用。
镜像前缀只影响**实际克隆用的地址**，`repository.url` 始终保存原始 GitHub 地址，
因此同一份数据换网络环境后无需重新录入仓库。
"""

from __future__ import annotations

import pytest

from app.offline.ingest import resolve_clone_url

GITHUB = "https://github.com/apache/activemq.git"
MIRROR = "https://ghfast.top/"


def test_no_prefix_keeps_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """未配置镜像时原样返回，不引入任何行为变化。"""
    from types import SimpleNamespace

    monkeypatch.setattr(
        "app.offline.ingest.get_settings",
        lambda: SimpleNamespace(git_mirror_prefix=""),
    )
    assert resolve_clone_url(GITHUB) == GITHUB


def test_prefix_is_applied() -> None:
    assert resolve_clone_url(GITHUB, MIRROR) == f"{MIRROR}{GITHUB}"


def test_prefix_without_trailing_slash() -> None:
    """前缀末尾有无 `/` 都要拼出同一个地址，不能出现 `//https://`。"""
    assert resolve_clone_url(GITHUB, "https://ghfast.top") == f"{MIRROR}{GITHUB}"


def test_prefix_with_multiple_trailing_slashes() -> None:
    assert resolve_clone_url(GITHUB, "https://ghfast.top///") == f"{MIRROR}{GITHUB}"


def test_whitespace_prefix_treated_as_empty() -> None:
    assert resolve_clone_url(GITHUB, "   ") == GITHUB


def test_http_url_is_rewritten() -> None:
    plain = "http://github.com/a/b.git"
    assert resolve_clone_url(plain, MIRROR) == f"{MIRROR}{plain}"


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:apache/activemq.git",  # SSH 形式：拼镜像没有意义
        "ssh://git@github.com/a/b.git",
        "/local/path/repo",
        "C:/repos/local",
    ],
)
def test_non_http_urls_are_untouched(url: str) -> None:
    """非 http(s) 地址不做改写：镜像前缀只代理 Web 协议。"""
    assert resolve_clone_url(url, MIRROR) == url


def test_existing_mirror_url_not_double_prefixed() -> None:
    """已是镜像形式时再拼一次会得到错误地址——记录当前行为，供调用方注意。

    实际使用中 `repository.url` 存的是原始地址，因此不会走到这里；
    该用例固定行为，避免将来有人误以为函数会去重。
    """
    already = f"{MIRROR}{GITHUB}"
    assert resolve_clone_url(already, MIRROR) == f"{MIRROR}{already}"
