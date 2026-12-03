# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads only: the post-install tests of the codec image (research/23), or the same readings as a baseline before it.
Codec presence, the DMR voice counters, every transmit indicator, every task's stack (the audio task's above all: the
codec runs on it), the RTOS heap, the watchdog's idle gap, UART overruns and flagged characters, the crash record.

.DESCRIPTION
Debug-link commands, all in the kit's read-only list: version; diag; view --section dmr --section dmr_stats;
view --section tasks; view --section watchdog --section crash; view --section t3; crash. The verdict is
..\..\tools\dm32-codec-runtime.py on this script's own log: every required reading must be present and in range, a
missing one is a FAIL (fail closed).
  -Expect none    the lab image without the codec: version codec=absent (upstream: the board has a vocoder and the
                  slot check failed), dmr.codec=0, diag "codec none". codec=none means an image built without DMR:
                  not the lab image, so it FAILS.
  -Expect codec   after the codec install: codec= exactly the codec-id of ..\install-kit\CODEC_MANIFEST.txt (dm32-049),
                  dmr.codec=1, diag "codec 049", and a conventional DMR call received during the run. absent, none,
                  present, unknown or a missing value FAIL.
  -PttUe          reads diag, asks you to press PTT three times (the lab image refuses it), reads diag again: ue must
                  rise by 1 to 6 (the PTT key shares UART0's receive line, upstream hardware-dm32.md 6.2) and every
                  transmit indicator must stay 0.
  -FromLog FILE   no radio: re-evaluate an earlier log of this script (for example the first baseline run).
Writes a log and a CSV in C:\dm32\logs.

.EXAMPLE
.\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect none -PttUe
.\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect codec -PttUe
.\Test-Dm32CodecRuntime.ps1 -Expect none -FromLog C:\dm32\logs\20261203-201500-codec-runtime-none.log
#>
[CmdletBinding(DefaultParameterSetName = 'Live')]
param(
	[Parameter(Mandatory, ParameterSetName = 'Live')][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory, ParameterSetName = 'Offline')][string]$FromLog,
	[Parameter(Mandatory)][ValidateSet('codec', 'none')][string]$Expect,
	[switch]$PttUe,
	[int]$MinStackFree = 64,
	[int]$MinAudioFree = 512,
	[int]$MinHeapFree = 2048,
	[int]$MaxGapMs = 1000,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$verdictTool = Join-Path $PSScriptRoot '..\..\tools\dm32-codec-runtime.py'
$manifest = Join-Path $PSScriptRoot '..\install-kit\CODEC_MANIFEST.txt'
$log = New-Dm32Log "codec-runtime-$Expect" $Root
$csv = $log -replace '\.log$', '.csv'

function Invoke-Dm32Debug([string[]]$cmd) {
	$a = @($p.DebugTool, '--port', $Port) + $cmd
	Assert-Dm32ReadOnly $a
	Write-Dm32Log $log ("> py " + ($a -join ' '))
	$out = Invoke-Dm32Native 'py' $a
	foreach ($l in $out) { Write-Dm32Log $log ("  " + $l) }
}

if ($PSCmdlet.ParameterSetName -eq 'Live') {
	Invoke-Dm32Debug @('version')
	Invoke-Dm32Debug @('diag')
	Invoke-Dm32Debug @('view', '--section', 'dmr', '--section', 'dmr_stats')
	Invoke-Dm32Debug @('view', '--section', 'tasks')
	Invoke-Dm32Debug @('view', '--section', 'watchdog', '--section', 'crash')
	Invoke-Dm32Debug @('view', '--section', 't3')
	if ($PttUe) {
		Write-Host ''
		Read-Host 'UART check: press PTT three times now, about one second each (the radio refuses), then press Enter'
		Write-Dm32Log $log '[INFO] three PTT presses done'
		Invoke-Dm32Debug @('diag')
	}
	Invoke-Dm32Debug @('crash')
	$source = $log
} else {
	if (-not (Test-Path $FromLog)) { Write-Dm32Log $log "[FAIL] no file $FromLog"; Write-Dm32Log $log 'RESULT: FAIL (no verdict)'; exit 2 }
	Write-Dm32Log $log "[INFO] re-evaluating $FromLog (no radio)"
	$source = $FromLog
}

Write-Dm32Log $log ''
$va = @($verdictTool, '--log', $source, '--expect', $Expect, '--manifest', $manifest, '--csv', $csv,
	'--min-stack-free', "$MinStackFree", '--min-audio-free', "$MinAudioFree", '--min-heap-free', "$MinHeapFree",
	'--max-gap-ms', "$MaxGapMs")
if ($PttUe) { $va += @('--ptt-presses', '3') }
$vout = Invoke-Dm32Native 'py' $va
$rc = $LASTEXITCODE
foreach ($l in $vout) { Write-Dm32Log $log $l }
if ($null -eq $rc -or -not ($vout -match '^RESULT: ')) {
	Write-Dm32Log $log 'RESULT: FAIL (the verdict tool did not run)'
	$rc = 2
}
Write-Dm32Log $log "CSV: $csv"
exit $rc
