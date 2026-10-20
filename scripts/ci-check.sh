#!/usr/bin/env bash
# 本地复现 CI 的全部门禁，避免推上去才发现红。
#
# 起因：2026-10-20 的 PR #21 被 CI 拦下，因为只跑了 `ruff check`，
# 漏跑 `ruff format --check` —— 后者是 CI 的独立步骤，失败会直接终止后续 pytest。
#
# 用法：
#   bash scripts/ci-check.sh          # 跑全部
#   bash scripts/ci-check.sh backend  # 只跑后端
#   bash scripts/ci-check.sh frontend # 只跑前端
#   bash scripts/ci-check.sh openspec # 只跑规范校验
#
# 依赖：backend/.venv（后端）、frontend/node_modules（前端）、openspec CLI（规范）

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-all}"
FAILED=0

pass() { printf "  \033[32m✓\033[0m %s\n" "$1"; }
fail() { printf "  \033[31m✗\033[0m %s\n" "$1"; FAILED=1; }

step() {
  local name="$1"
  shift
  if "$@" >/tmp/ci-step.log 2>&1; then
    pass "$name"
  else
    fail "$name"
    echo "----- 输出（末 30 行）-----"
    tail -30 /tmp/ci-step.log
    echo "--------------------------"
  fi
}

check_backend() {
  echo "[后端] ruff + pytest（Python 3.11 环境差异需注意）"
  local py="$REPO_ROOT/backend/.venv/Scripts/python.exe"
  [ -x "$py" ] || py="$REPO_ROOT/backend/.venv/bin/python"
  if [ ! -x "$py" ]; then
    fail "未找到 backend/.venv 的 python"
    return
  fi
  cd "$REPO_ROOT/backend" || return
  step "ruff check" "$py" -m ruff check .
  # CI 的独立步骤；漏跑这一步是 PR #21 被拦的原因
  step "ruff format --check" "$py" -m ruff format --check .
  step "pytest -q" "$py" -m pytest -q
}

check_frontend() {
  echo "[前端] lint + test"
  cd "$REPO_ROOT/frontend" || return
  if [ ! -d node_modules ]; then
    fail "未找到 frontend/node_modules，请先 npm install"
    return
  fi
  step "npm run lint" npm run lint
  step "npm run test -- --run" npm run test -- --run
  # build 不在 CI 里，但类型错误靠它暴露，本地值得跑
  step "npm run build（本地额外项）" npm run build
}

check_openspec() {
  echo "[规范] openspec validate --all --strict"
  cd "$REPO_ROOT" || return
  # Windows 下 openspec 装成 openspec.cmd，且**没有可执行位**（rw-r--r--），
  # 用 -x 判断会误判为「未安装」；bash 调用 .cmd 会走 Windows 关联执行，故用 -e。
  local cli=""
  if command -v openspec >/dev/null 2>&1; then
    cli="openspec"
  elif [ -e "$HOME/.local/bin/openspec.cmd" ]; then
    cli="$HOME/.local/bin/openspec.cmd"
  elif [ -e "$HOME/.local/bin/openspec" ]; then
    cli="$HOME/.local/bin/openspec"
  fi

  if [ -n "$cli" ]; then
    step "openspec validate" "$cli" validate --all --strict --no-interactive
  else
    fail "未安装 openspec CLI"
  fi
}

echo "=============================================="
case "$TARGET" in
  all)      check_openspec; check_backend; check_frontend ;;
  backend)  check_backend ;;
  frontend) check_frontend ;;
  openspec) check_openspec ;;
  *) echo "未知目标：$TARGET（可选 all / backend / frontend / openspec）"; exit 2 ;;
esac
echo "=============================================="
if [ "$FAILED" -eq 0 ]; then
  echo "全部通过"
  exit 0
else
  echo "有检查未通过，先修复再推送"
  exit 1
fi
