# run-tests.ps1
# 一键运行三个 Skill 脚本的全部测试用例，日志输出到 tests/logs/。
# 用法：在仓库根目录执行  pwsh -File tests/run-tests.ps1
# 说明：每个用例的“预期退出码”用于判定 PASS/FAIL；脚本本身的退出码：0=成功，1=检测到问题/错误，2=参数错误。

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$csvSummary = Join-Path $root "agents/data-agent/skills/csv-summary/csv_summary.py"
$mdLint     = Join-Path $root "agents/checker/skills/md-lint/md_lint.py"
$mdExport   = Join-Path $root "agents/writer/skills/md-to-pdf/md_export.py"
$dataDir    = Join-Path $PSScriptRoot "data"

# 用例定义：编号、说明、脚本、参数、预期退出码
$cases = @(
    @{ Id="DATA-01"; Desc="正常项目进度表：行数/分类分布统计"; Script=$csvSummary; Args=@((Join-Path $dataDir "project-progress.csv")); Expect=0 },
    @{ Id="DATA-02"; Desc="含数值列的周任务表：合计与平均值"; Script=$csvSummary; Args=@((Join-Path $dataDir "weekly-tasks.csv")); Expect=0 },
    @{ Id="DATA-03"; Desc="异常输入：文件不存在，应报错并退出1"; Script=$csvSummary; Args=@((Join-Path $dataDir "not-exist.csv")); Expect=1 },
    @{ Id="CHECK-01"; Desc="合规汇报：标题层级/表格/TODO 全部通过"; Script=$mdLint; Args=@((Join-Path $dataDir "report-good.md")); Expect=0 },
    @{ Id="CHECK-02"; Desc="问题汇报：跳级标题/表格列数不一致/TODO"; Script=$mdLint; Args=@((Join-Path $dataDir "report-bad.md")); Expect=1 },
    @{ Id="WRITE-01"; Desc="Markdown 导出 HTML（可打印为 PDF）"; Script=$mdExport; Args=@((Join-Path $dataDir "report-good.md")); Expect=0 }
)

$summary = @()
foreach ($c in $cases) {
    $logPath = Join-Path $logDir ("skill-{0}.log" -f $c.Id)
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $cmdLine = "python `"$($c.Script)`" " + (($c.Args | ForEach-Object { "`"$_`"" }) -join " ")
    $output = & python $c.Script @($c.Args) 2>&1 | Out-String
    $code = $LASTEXITCODE
    $verdict = if ($code -eq $c.Expect) { "PASS" } else { "FAIL" }

    $header = @"
============================================================
用例编号: $($c.Id)
测试目的: $($c.Desc)
执行时间: $ts
执行命令: $cmdLine
Python 版本: $(python --version 2>&1)
预期退出码: $($c.Expect)    实际退出码: $code
测试结论: $verdict
============================================================
"@
    [IO.File]::WriteAllText($logPath, ($header + "`r`n" + $output), (New-Object Text.UTF8Encoding($false)))
    $summary += [pscustomobject]@{ 编号=$c.Id; 目的=$c.Desc; 退出码=$code; 结论=$verdict; 日志=("logs/skill-{0}.log" -f $c.Id) }
    Write-Host "[$verdict] $($c.Id) exit=$code"
}

$summaryPath = Join-Path $logDir "skill-test-summary.md"
$md = "| 编号 | 测试目的 | 退出码 | 结论 | 日志 |`n|---|---|---|---|---|`n"
foreach ($s in $summary) { $md += "| $($s.编号) | $($s.目的) | $($s.退出码) | $($s.结论) | $($s.日志) |`n" }
[IO.File]::WriteAllText($summaryPath, $md, (New-Object Text.UTF8Encoding($false)))
Write-Host "`n汇总已写入: $summaryPath"
