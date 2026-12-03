# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads the lab RX-only image's run-time state over the debug link (LAB_RX_ONLY_TEST_GUIDE.md): version, diagnostics,
every task's least free stack, the RTOS heap's least free, the watchdog's idle gaps (the CPU-load proxy), resets and
the crash record. Read-only commands only. For use AFTER the image is on the radio; useless before.

.DESCRIPTION
Runs upstream's tools\rfoundry_debug.py with: version; diag; view --section tasks; view --section watchdog --section
reset --section crash; crash (show only); support. Dm32Kit.ps1 refuses any other command (crash clear, storage claim,
reg writes, key presses, settings).
Not used: upstream's HIL pytest harness. It sets a RAM TX limit and may change saved settings (auto-lock, language)
before its tests (tests/hil/hil_plugin.py), so it is not read-only.

Thresholds (upstream tests/hil/test_task_stacks.py): every task >= 64 bytes of stack never used; heap least free >=
2048 bytes; no untracked task. There is no CPU-load figure on the DM-32UV (configUSE_TRACE_FACILITY 0): the watchdog's
watchdog.max_gap_ms (the longest the idle task did not run) is the proxy.

.EXAMPLE
.\Measure-Dm32Runtime.ps1 -Port COM4 -Repeat 6 -IntervalSeconds 600
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[int]$Repeat = 1,
	[int]$IntervalSeconds = 600,
	[int]$MinStackFree = 64,
	[int]$MinHeapFree = 2048,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log 'runtime' $Root
$csv = $log -replace '\.log$', '.csv'
'time,min_free,min_task,heap_free,heap_min_free,irq_free,untracked,max_gap_ms,idle_age_ms' | Set-Content -Encoding ascii $csv

function Read-Kv([string[]]$lines) {
	$kv = @{}
	foreach ($l in $lines) {
		foreach ($m in [regex]::Matches($l, '([A-Za-z_][\w.]*)=(\S+)')) { $kv[$m.Groups[1].Value] = $m.Groups[2].Value }
	}
	return $kv
}
function Invoke-Dm32Debug([string[]]$cmd) {
	$a = @($p.DebugTool, '--port', $Port) + $cmd
	Assert-Dm32ReadOnly $a
	Write-Dm32Log $log ("> py " + ($a -join ' '))
	$out = Invoke-Dm32Native 'py' $a
	foreach ($l in $out) { Write-Dm32Log $log ("  " + $l) }
	return , ([string[]]$out)
}

$bad = 0
Invoke-Dm32Debug @('version') | Out-Null
Invoke-Dm32Debug @('diag') | Out-Null
for ($n = 1; $n -le $Repeat; $n++) {
	$t = Read-Kv (Invoke-Dm32Debug @('view', '--section', 'tasks'))
	$w = Read-Kv (Invoke-Dm32Debug @('view', '--section', 'watchdog', '--section', 'reset', '--section', 'crash'))
	$row = @((Get-Date -Format o), $t['tasks.min_free'], $t['tasks.min_task'], $t['tasks.heap_free'], $t['tasks.heap_min_free'],
		$t['tasks.irq_free'], $t['tasks.untracked'], $w['watchdog.max_gap_ms'], $w['watchdog.idle_age_ms'])
	($row -join ',') | Add-Content -Encoding ascii $csv
	if ($t.ContainsKey('tasks.built') -and $t['tasks.built'] -eq '0') {
		Write-Dm32Log $log '[INFO] built without CONFIG_TASK_STACKS: no stack figures'
	} else {
		$ok1 = $t.ContainsKey('tasks.min_free') -and [int]$t['tasks.min_free'] -ge $MinStackFree
		$ok2 = $t.ContainsKey('tasks.heap_min_free') -and [int]$t['tasks.heap_min_free'] -ge $MinHeapFree
		$ok3 = $t.ContainsKey('tasks.untracked') -and $t['tasks.untracked'] -eq '0'
		Write-Dm32Log $log ("[{0}] least free stack {1} B ({2}), heap least free {3} B, untracked {4}" -f
			$(if ($ok1 -and $ok2 -and $ok3) { 'PASS' } else { 'FAIL' }), $t['tasks.min_free'], $t['tasks.min_task'],
			$t['tasks.heap_min_free'], $t['tasks.untracked'])
		if (-not ($ok1 -and $ok2 -and $ok3)) { $bad++ }
	}
	Write-Dm32Log $log ("[INFO] watchdog: idle task's longest absence {0} ms (CPU-load proxy), now {1} ms" -f
		$w['watchdog.max_gap_ms'], $w['watchdog.idle_age_ms'])
	if ($n -lt $Repeat) { Start-Sleep -Seconds $IntervalSeconds }
}
Invoke-Dm32Debug @('crash') | Out-Null
Invoke-Dm32Debug @('support') | Out-Null
Write-Dm32Log $log "CSV: $csv"
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
