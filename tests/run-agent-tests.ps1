# run-agent-tests.ps1
# 通过 OpenClaw CLI 对 5 个单 Agent 各跑 1 个测试用例，原始 JSON 与可读 Markdown 日志同时落盘。
# 用法：
#   pwsh -File tests/run-agent-tests.ps1              # 已存在原始日志的用例自动跳过
#   pwsh -File tests/run-agent-tests.ps1 -Force       # 强制全部重跑
# 前置：Gateway 正在运行（http://127.0.0.1:18789），且已用 openclaw onboard 配置好模型。

param([switch]$Force)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:Path = "D:\develop\node.js;" + $env:Path

$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $PSScriptRoot "logs"
$promptDir = Join-Path $PSScriptRoot "prompts"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# 用例定义：编号、Agent id、提示词文件、测试目的
$cases = @(
    @{ Id="M-01"; Agent="manager";    Prompt="manager-01.txt";    Purpose="需求接收与任务拆解" },
    @{ Id="P-01"; Agent="planner";    Prompt="planner-01.txt";    Purpose="生成汇报大纲与数据需求清单" },
    @{ Id="D-01"; Agent="data-agent"; Prompt="data-agent-01.txt"; Purpose="读取 CSV 并输出结构化统计" },
    @{ Id="W-01"; Agent="writer";     Prompt="writer-01.txt";     Purpose="依据大纲与数据撰写汇报片段" },
    @{ Id="C-01"; Agent="checker";    Prompt="checker-01.txt";    Purpose="审核完整性与 Markdown 格式" }
)

$summary = @()
foreach ($c in $cases) {
    $rawPath = Join-Path $logDir ("agent-{0}-01.raw.json" -f $c.Agent)
    $mdPath  = Join-Path $logDir ("agent-{0}-01.md" -f $c.Agent)
    $promptPath = Join-Path $promptDir $c.Prompt

    if ((Test-Path $rawPath) -and -not $Force) {
        Write-Host "[SKIP] $($c.Id) $($c.Agent) 已有原始日志"
    } else {
        Write-Host "[RUN ] $($c.Id) $($c.Agent) ..."
        $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
        & openclaw agent --agent $c.Agent --message-file $promptPath --json `
            --session-key ("test-{0}-01" -f $c.Agent) --timeout 300 `
            2>&1 | Out-File -FilePath $rawPath -Encoding utf8
    }

    # 解析 JSON（容忍前后混入的日志行：截取第一个 { 到最后一个 }）
    $rawText = Get-Content $rawPath -Raw -Encoding UTF8
    $start = $rawText.IndexOf("{"); $end = $rawText.LastIndexOf("}")
    $model = "unknown"; $duration = "-"; $status = "parse-error"; $runId = "-"; $text = ""
    if ($start -ge 0 -and $end -gt $start) {
        try {
            $j = $rawText.Substring($start, $end - $start + 1) | ConvertFrom-Json
            if ($j.ok -eq $false) {
                $status = "error"
                $runId = $j.runId
                $text = "[Agent 调用失败] $($j.error.type): $($j.error.message)"
            } else {
                $status = $j.status; $runId = $j.runId
                $text = ($j.result.payloads | ForEach-Object { $_.text }) -join "`r`n`r`n"
                $model = $j.result.meta.agentMeta.model
                $duration = [math]::Round($j.result.meta.durationMs / 1000, 1).ToString() + " s"
            }
        } catch { $text = "JSON 解析失败，原始内容见 .raw.json：`r`n" + $rawText }
    }

    $prompt = Get-Content $promptPath -Raw -Encoding UTF8
    $md = @"
# 测试日志 $($c.Id) — $($c.Agent)

| 项目 | 内容 |
|---|---|
| 测试目的 | $($c.Purpose) |
| 执行时间 | $((Get-Item $rawPath).LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')) |
| 模型 | $model |
| 耗时 | $duration |
| 运行状态 | $status |
| runId | $runId |

## 一、输入提示词

```text
$prompt
```

## 二、Agent 输出

$text
"@
    [IO.File]::WriteAllText($mdPath, $md, (New-Object Text.UTF8Encoding($false)))
    $summary += [pscustomobject]@{ 编号=$c.Id; Agent=$c.Agent; 目的=$c.Purpose; 模型=$model; 耗时=$duration; 状态=$status; 日志=("logs/agent-{0}-01.md" -f $c.Agent) }
    Write-Host "       -> $mdPath"
}

$sumPath = Join-Path $logDir "agent-test-summary.md"
$table = "| 编号 | Agent | 测试目的 | 模型 | 耗时 | 状态 | 日志 |`n|---|---|---|---|---|---|---|`n"
foreach ($s in $summary) { $table += "| $($s.编号) | $($s.Agent) | $($s.目的) | $($s.模型) | $($s.耗时) | $($s.状态) | $($s.日志) |`n" }
[IO.File]::WriteAllText($sumPath, $table, (New-Object Text.UTF8Encoding($false)))
Write-Host "`n汇总: $sumPath"
