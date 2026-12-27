# run-scenario.ps1 — 实验四一键运行脚本（Windows PowerShell）
# 用法：
#   .\scripts\run-scenario.ps1 -Scenario tech-q2
#   .\scripts\run-scenario.ps1 -Scenario admin-q1
#   .\scripts\run-scenario.ps1 -Scenario tech-q2 -Mock
param(
    [ValidateSet("tech-q2", "admin-q1")]
    [string]$Scenario = "tech-q2",
    [switch]$Mock,
    [string]$RunId
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

# 兼容本机 Node 安装目录（若当前 PATH 中没有 node）
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    $candidate = "D:\develop\node.js"
    if (Test-Path (Join-Path $candidate "node.exe")) {
        $env:Path = "$candidate;" + $env:Path
        Write-Host "[run] 已临时前置 Node 目录：$candidate" -ForegroundColor Cyan
    } else {
        Write-Error "未找到 node，请先安装 Node.js >=24.16 或 >=26.1，或把其目录加入 PATH。"
        exit 2
    }
}

Write-Host "[run] 数据层自测..." -ForegroundColor Cyan
python tests/test-data-tools.py
if ($LASTEXITCODE -ne 0) { Write-Error "数据层自测失败，终止。"; exit 1 }

$argsList = @("-m", "orchestrator", "--scenario", $Scenario)
if ($Mock) { $argsList += "--mock" }
if ($RunId) { $argsList += @("--run-id", $RunId) }

Write-Host "[run] 启动协作流程：python $($argsList -join ' ')" -ForegroundColor Cyan
python @argsList
exit $LASTEXITCODE
