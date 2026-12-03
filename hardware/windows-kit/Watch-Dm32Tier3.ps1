# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Watches the DMR Tier III engine of the lab RX-only image, read-only: state transitions (off, hunt, camped, follow),
registration state, channel grants, followed calls, returns to the control channel, errors, and every transmit
indicator. Runs ..\..\tools\dm32-t3-watch.py, which polls the debug link's view sections t3, t3_roam, t3_ra and core.

.DESCRIPTION
The only debug-link command used is "view" (Dm32Kit.ps1 read-only list). It never stages, starts or stops the engine:
staging a lab system is a separate, deliberate step (..\TIER3_LAB_PLAN.md). Upstream has no event stream for the
engine, so a grant shorter than -EverySeconds shows only as a counter step.

Writes into C:\dm32\logs\<time>-t3watch\: t3-events.csv (time,ms,kind,detail) and t3-snapshots.jsonl (each view).
Exit 0: no transmit indicator. Exit 4: TX ALARM (t3.sent, t3.ra_tries, t3.last_tx_age_ms, t3.last_tx, t3.tx_built
or core last_tx_ms moved): radio off with the knob, stop the experiment. Exit 2: the debug link did not answer.
These are the firmware's own readings; the RF proof is Record-Dm32RfTest.ps1 with an instrument.

.EXAMPLE
.\Watch-Dm32Tier3.ps1 -Port COM4 -Seconds 1800
#>
param(
	[Parameter(Mandatory)][ValidatePattern('^COM\d+$')][string]$Port,
	[double]$EverySeconds = 1,
	[int]$Seconds = 600,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$log = New-Dm32Log 't3watch' $Root
$dir = $log -replace '\.log$', ''
$tool = Join-Path $p.Project 'tools\dm32-t3-watch.py'
if (-not (Test-Path $tool)) { Write-Dm32Log $log "[FAIL] $tool not found"; exit 2 }
if (-not (Test-Path $p.DebugTool)) { Write-Dm32Log $log "[FAIL] $($p.DebugTool) not found"; exit 2 }

# the same read-only check as every kit command, on the command the watcher runs
Assert-Dm32ReadOnly @($p.DebugTool, '--port', $Port, 'view', '--section', 't3', '--json')

$wargs = @($tool, '--port', $Port, '--debug-tool', $p.DebugTool, '--out', $dir, '--every', "$EverySeconds",
	'--seconds', "$Seconds")
Write-Dm32Log $log "Watching the Tier III engine for $Seconds s (Ctrl+C ends early). Events: $dir\t3-events.csv"
$ErrorActionPreference = 'Continue'
& py @wargs 2>&1 | ForEach-Object { Write-Dm32Log $log ("  " + "$_") }
$code = $LASTEXITCODE
if ($code -eq 4) {
	Write-Dm32Log $log 'TX ALARM: radio OFF with the knob now. Stop the experiment; then ..\install-kit\Restore-Dm32Stock.ps1 if asked.'
} elseif ($code -ne 0) {
	Write-Dm32Log $log "[FAIL] the watcher ended with exit $code."
} else {
	Write-Dm32Log $log 'RESULT: no transmit indicator seen (firmware-reported).'
}
exit $code
