# 一键运行单元测试（后端 + 前端），并刷新覆盖率报告
# 用法：直接执行 unit_test\tests\run_unit_tests.cmd（推荐，会以 Bypass 策略调用本脚本）
#       或 powershell -ExecutionPolicy Bypass -File unit_test\tests\run_unit_tests.ps1

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
& chcp.com 65001 | Out-Null
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path (Join-Path $root "backend"))) { $root = (Get-Location).Path }

$coverageRoot = Join-Path $root "unit_test\coverage_report"
New-Item -ItemType Directory -Force -Path $coverageRoot | Out-Null

Write-Host "== 后端单元测试 ==" -ForegroundColor Cyan
Push-Location $root
try {
    & ".\backend\.venv\Scripts\python.exe" -m pytest unit_test/tests/backend -q `
        --cov=app.offline.features --cov=app.offline.szz --cov=app.offline.metrics `
        --cov=app.offline.samples --cov=app.offline.normalization --cov=app.offline.semantic `
        --cov=app.offline.hyperparams --cov=app.offline.training --cov=app.offline.datasets `
        --cov=app.models.prediction --cov=app.offline.inference --cov=app.services.cleaning --cov-branch `
        --cov-report=term `
        --cov-report="html:$coverageRoot\backend"
    if ($LASTEXITCODE -ne 0) { throw "后端单元测试未通过" }
}
finally { Pop-Location }

Write-Host "== 前端单元测试 ==" -ForegroundColor Cyan
Push-Location (Join-Path $root "frontend")
try {
    npx vitest run "unit_test/tests/frontend" --coverage.enabled --coverage.provider=v8 `
        --coverage.reporter=text --coverage.reporter=html `
        --coverage.reportsDirectory="$coverageRoot\frontend" `
        --coverage.include=src/utils/risk.ts `
        --coverage.include=src/utils/modelTable.ts `
        --coverage.include=src/state/consoleState.ts
    if ($LASTEXITCODE -ne 0) { throw "前端单元测试未通过" }
}
finally { Pop-Location }

Write-Host "`n全部通过。报告：" -ForegroundColor Green
Write-Host "  后端：unit_test\coverage_report\backend\index.html"
Write-Host "  前端：unit_test\coverage_report\frontend\index.html"
