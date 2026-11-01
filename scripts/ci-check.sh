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

  # 用 JUnit 报告判断结果，而不是退出码：
  # 本机沙箱会在 pytest 清理临时目录时拦截批量删除并返回非 0，
  # 此时测试其实全部通过——直接看退出码会误报失败。
  local xml="$REPO_ROOT/.pytest-report.xml"
  rm -f "$xml"
  ( cd "$REPO_ROOT/backend" && "$py" -m pytest -q -p no:cacheprovider --junitxml="$xml" >/tmp/ci-pytest.log 2>&1 )
  local summary
  summary=$("$py" - "$xml" <<'PY'
import sys
import xml.etree.ElementTree as ET

try:
    root = ET.parse(sys.argv[1]).getroot()
except Exception:
    print("NO_REPORT")
    raise SystemExit(0)
suite = root if root.tag == "testsuite" else root.find("testsuite")
a = suite.attrib
print(
    f"tests={a.get('tests')} failures={a.get('failures')} "
    f"errors={a.get('errors')} skipped={a.get('skipped')}"
)
PY
)
  if [ "$summary" = "NO_REPORT" ]; then
    fail "pytest（未生成报告）"
    tail -20 /tmp/ci-pytest.log
  elif echo "$summary" | grep -qE "failures=0( |$)" && echo "$summary" | grep -qE "errors=0( |$)"; then
    pass "pytest -q  ($summary)"
  else
    fail "pytest -q  ($summary)"
    tail -30 /tmp/ci-pytest.log
  fi
  rm -f "$xml"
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

  check_archive_lag
}

# 已完成却没归档的 change：任务全勾、代码也已经进 dev，但目录还留在
# openspec/changes/ 下，主规格因此停留在旧版本。
#
# 为什么放在本地脚本而不是 CI：
# CI 的 actions/checkout 默认 fetch-depth=1（浅克隆），拿不到 origin/dev 的树，
# 无法区分「这个 PR 还没合并所以还没归档（正常）」和「早就合并了一直没归档（漏了）」。
# 而且 PR 的 base 未必是 dev，据此判断会更不准。
#
# 判据刻意用「目录是否已存在于 origin/dev」而不是「任务是否全勾」：
# 只按完成度判断会把每个刚做完、正在提 PR 的 change 都误报成漏归档。
check_archive_lag() {
  echo "[规范] 检查「已完成但未归档」的 change"
  cd "$REPO_ROOT" || return

  if ! git rev-parse --verify --quiet origin/dev >/dev/null; then
    printf "  \033[33m-\033[0m %s\n" "跳过：本地没有 origin/dev 引用，先 git fetch"
    return
  fi

  local py="$REPO_ROOT/backend/.venv/Scripts/python.exe"
  [ -x "$py" ] || py="$REPO_ROOT/backend/.venv/bin/python"
  if [ ! -x "$py" ]; then
    printf "  \033[33m-\033[0m %s\n" "跳过：未找到 backend/.venv 的 python"
    return
  fi

  local report
  report=$("$py" - <<'PY'
import glob
import os
import re
import subprocess

lagging = []
for path in sorted(glob.glob("openspec/changes/*/tasks.md")):
    name = os.path.basename(os.path.dirname(path))
    text = open(path, encoding="utf-8").read()
    done = len(re.findall(r"^- \[x\]", text, re.M))
    todo = len(re.findall(r"^- \[ \]", text, re.M))
    if not done or todo:
        continue  # 还没做完，正常

    # 做完只是必要条件；还必须已经合并进 dev，否则只是「PR 还在路上」
    probe = "origin/dev:openspec/changes/%s/proposal.md" % name
    merged = subprocess.run(
        ["git", "cat-file", "-e", probe],
        capture_output=True,
    ).returncode == 0
    if merged:
        lagging.append((name, done))

if lagging:
    for name, done in lagging:
        print("LAG\t%s\t%d" % (name, done))
else:
    print("OK")
PY
)

  if [ "$report" = "OK" ]; then
    pass "没有滞后归档的 change"
    return
  fi

  fail "有已完成且已合并、但仍未归档的 change"
  echo "  这些 change 的任务已全部勾选、代码也已在 dev 上，但目录还在"
  echo "  openspec/changes/ 下，所以 openspec/specs/ 落后于已实现的功能："
  echo
  echo "$report" | while IFS=$'\t' read -r tag name done; do
    [ "$tag" = "LAG" ] && printf "    - %-38s %s 项任务全勾\n" "$name" "$done"
  done
  echo
  echo "  处理方式：openspec archive <change-name> --yes"
  echo "  （若该 change 新建了能力域，先归它，再归向它追加需求的 change）"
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
