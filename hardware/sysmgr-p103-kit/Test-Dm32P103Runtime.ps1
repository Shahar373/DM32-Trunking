# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Reads only: the run-time check after the Phase 10.3 update (-Image p103), after the rollback (-Image p10) or after
the secondary recovery (-Image sysmgr). Which firmware runs (debug link version git=), the codec (codec=dm32-049),
DMR voice counters, every transmit indicator, every task's stack, the RTOS heap, the watchdog, the crash record.

.DESCRIPTION
Runs ..\windows-kit\Test-Dm32CodecRuntime.ps1 -Expect codec (its read-only debug-link commands and its verdict tool,
unchanged; a conventional DMR call must be received during the run) and adds:
  - version git= must be, from SYSMGR_P103_MANIFEST.txt: firmware-git (-Image p103, 31278dd3), baseline-firmware-git
    (-Image p10, 928a40b9, the installed Phase 10 image) or secondary-firmware-git (-Image sysmgr, 4dd4e9d4, Phase 9);
  - the heap and stack readings are reported in the RESULT line for the acceptance record.
  -FromLog FILE   no radio: re-evaluate an earlier capture or log of Test-Dm32CodecRuntime.ps1.

.EXAMPLE
.\Test-Dm32P103Runtime.ps1 -Port COM4 -Image p103 -PttUe
.\Test-Dm32P103Runtime.ps1 -Image p103 -FromLog C:\dm32\logs\20261210-101500-codec-runtime-codec.log
#>
[CmdletBinding(DefaultParameterSetName = 'Live')]
param(
	[Parameter(Mandatory, ParameterSetName = 'Live')][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory, ParameterSetName = 'Offline')][string]$FromLog,
	[Parameter(Mandatory)][ValidateSet('p103', 'p10', 'sysmgr')][string]$Image,
	[switch]$PttUe,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32SysmgrP103.ps1"
$p = Get-Dm32P103Paths $Root
$log = New-Dm32Log "p103-runtime-$Image" $Root
$key = switch ($Image) { 'p103' { 'firmware-git' } 'p10' { 'baseline-firmware-git' } default { 'secondary-firmware-git' } }
$git = Get-Dm32P103Manifest $p $key

$before = @(Get-ChildItem $p.Logs -Filter '*codec-runtime-codec.log' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
$a = @{ Expect = 'codec'; Root = $Root }
if ($PSCmdlet.ParameterSetName -eq 'Live') { $a['Port'] = $Port } else { $a['FromLog'] = $FromLog }
if ($PttUe) { $a['PttUe'] = $true }
Write-Dm32Log $log ("> " + $p.RuntimeTest + ' ' + (($a.Keys | Sort-Object | ForEach-Object { "-$_ $($a[$_])" }) -join ' '))
& $p.RuntimeTest @a | Out-Null
$rc = $LASTEXITCODE
$rtLog = Get-ChildItem $p.Logs -Filter '*codec-runtime-codec.log' | Where-Object { $before -notcontains $_.FullName } |
	Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $rtLog) {
	Write-Dm32Log $log '[FAIL] Test-Dm32CodecRuntime.ps1 wrote no log'
	Write-Dm32Log $log 'RESULT: FAIL (no verdict)'
	exit 2
}
Write-Dm32Log $log "runtime log: $($rtLog.FullName) (exit $rc)"
$verdict = Get-Content $rtLog.FullName | Where-Object { $_ -match '^RESULT: ' } | Select-Object -Last 1
Write-Dm32Log $log "  $verdict"
$source = if ($PSCmdlet.ParameterSetName -eq 'Live') { $rtLog.FullName } else { $FromLog }
$text = if (Test-Path $source) { Get-Content $source } else { @() }
function Get-Reading([string]$Key) {
	$l = $text | Where-Object { $_ -match ('^\s*' + [regex]::Escape($Key) + '=(\S+)') } | Select-Object -Last 1
	if ($l -and $l -match ('=(\S+)\s*$')) { return $Matches[1] }
	return ''
}
$have = Get-Reading 'git'
$bad = 0
if ($rc -ne 0 -or -not $verdict -or $verdict -notmatch $Dm32RuntimePassPattern) {
	Write-Dm32Log $log '[FAIL] Test-Dm32CodecRuntime.ps1 -Expect codec did not PASS (see its log)'
	$bad++
} else {
	Write-Dm32Log $log '[PASS] Test-Dm32CodecRuntime.ps1 -Expect codec'
}
if ($have -eq $git) {
	Write-Dm32Log $log "[PASS] version git=${have}: the $Image image"
} else {
	Write-Dm32Log $log "[FAIL] version git=$have, expected $git (-Image $Image): another firmware runs"
	$bad++
}
$heap = Get-Reading 'tasks.heap_free'
$heapMin = Get-Reading 'tasks.heap_min_free'
$stack = Get-Reading 'tasks.min_free'
$audio = Get-Reading 'tasks.free.audio'
Write-Dm32Log $log "readings: heap free $heap B, heap least free $heapMin B, least free stack (any task) $stack B, audio task free stack $audio B"
Write-Dm32Log $log ''
if ($bad -eq 0) {
	Write-Dm32Log $log "RESULT: PASS $Image runtime (git=$have, codec=dm32-049, heap least free $heapMin B, least free stack $stack B, audio stack free $audio B)"
} else {
	Write-Dm32Log $log "RESULT: FAIL $Image runtime ($bad check(s))"
}
Write-Dm32Log $log "Log: $log"
exit [int]($bad -ne 0)
