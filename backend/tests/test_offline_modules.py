"""模块归一化规则测试（任务 7.10）。"""

from __future__ import annotations

from app.offline.modules import ROOT_MODULE, module_of, modules_of


def test_top_level_directory_is_the_module() -> None:
    assert module_of("core/src/Main.java") == "core"
    assert module_of("frontend/src/App.tsx") == "frontend"


def test_single_segment_path_is_root_module() -> None:
    assert module_of("README.md") == ROOT_MODULE
    assert module_of("pom.xml") == ROOT_MODULE


def test_leading_dot_slash_is_normalized() -> None:
    assert module_of("./backend/app/main.py") == "backend"


def test_empty_and_blank_paths_become_root_module() -> None:
    assert module_of("") == ROOT_MODULE
    assert module_of("   ") == ROOT_MODULE


def test_modules_are_deduplicated_and_sorted() -> None:
    paths = ["core/a.py", "core/b.py", "web/c.js", "README.md"]

    assert modules_of(paths) == [ROOT_MODULE, "core", "web"]


def test_modules_of_empty_iterable_is_empty() -> None:
    assert modules_of([]) == []
