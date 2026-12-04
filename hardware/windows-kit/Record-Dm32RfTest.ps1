# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
<#
.SYNOPSIS
Walks the operator through the external RF measurement of ..\RF_MONITOR_PLAN.md and records it, for VHF and UHF
separately: each band's baseline A (radio off), positive control and baseline B (radio on, idle), every transmit
attempt on each band with its time window and the instrument's levels, then the firmware's own diagnostics. Reads the
radio only (debug link diag); the attempts themselves are pressed by hand on the radio.

.DESCRIPTION
CSV next to the log in C:\dm32\logs: kind,band,item,start,end,level_dbm,new_line_dbm,refused,note. Each level must be
a finite number in -200..+30 dBm (NaN, Infinity, blank and anything else are asked again). An attempt more than
-MarginDb above its band's baseline B stops the set at once. The verdict is ..\..\tools\dm32-rf-verdict.py on the CSV
and this log, fail closed: per band the positive control >= -ControlDb above baseline A and baseline B below the
control; every attempt of the plan present on both bands and within the margin; the firmware's diag after the set with
every transmit indicator 0. Only then the line "RESULT: all N attempts PASS against an instrument (VHF and UHF; ..."
that the codec approval requires.
  -Tier3Band VHF|UHF   adds the Tier III call request on that band (stage 9, the lab system only; FULL mode only)
  -FromCsv F -FromLog L   no radio: re-evaluate an earlier run's CSV and log (add -Quick for a quick run's files)

FULL mode (the default, no -Quick): the 14 attempts above (7 per band). The only RF evidence any flash approval
accepts (rf-before); unchanged.
QUICK mode (-Quick): the QUICK RF REGRESSION, a LIMITED routine check, NOT a full RF validation. The same set-up
(baseline A, positive control, baseline B on both bands, the external instrument, the margins), the same firmware
diag after the set and the same fail-closed verdict, with 4 attempts only:
  1. VHF FM PTT   2. VHF DMR PTT   3. UHF FM PTT   4. UHF DMR PTT
Omitted in QUICK mode, on both bands: SMS send, Emergency key, Radio check or call alert, PTT while receiving a DMR
call, Power off and on twice; and the Tier III call request (-Tier3Band is refused). Quick runs are recorded apart:
log and CSV <time>-rf-quick.log/.csv, a CSV "mode" row QUICK, "RF MODE: QUICK" in the log, and their own result line
"RESULT: QUICK RF REGRESSION PASS ..." that no approval gate accepts. A FULL re-evaluation of a QUICK CSV fails.

.EXAMPLE
.\Record-Dm32RfTest.ps1 -Port COM4
.\Record-Dm32RfTest.ps1 -Port COM4 -Quick
.\Record-Dm32RfTest.ps1 -FromCsv C:\dm32\logs\x-rf-test.csv -FromLog C:\dm32\logs\x-rf-test.log
#>
[CmdletBinding(DefaultParameterSetName = 'Live')]
param(
	[Parameter(Mandatory, ParameterSetName = 'Live')][ValidatePattern('^COM\d+$')][string]$Port,
	[Parameter(Mandatory, ParameterSetName = 'Offline')][string]$FromCsv,
	[Parameter(Mandatory, ParameterSetName = 'Offline')][string]$FromLog,
	[double]$MarginDb = 10,
	[double]$ControlDb = 30,
	[ValidateSet('', 'VHF', 'UHF')][string]$Tier3Band = '',
	[switch]$Quick,
	[string]$Root = 'C:\dm32'
)
. "$PSScriptRoot\Dm32Kit.ps1"
$p = Get-Dm32Paths $Root
$verdictTool = Join-Path $PSScriptRoot '..\..\tools\dm32-rf-verdict.py'
$Mode = if ($Quick) { 'QUICK' } else { 'FULL' }
$log = New-Dm32Log $(if ($Quick) { 'rf-quick' } else { 'rf-test' }) $Root
$csv = $log -replace '\.log$', '.csv'
$Bands = @('VHF', 'UHF')
$Spans = @{ VHF = '136-174 MHz'; UHF = '400-480 MHz' }
$FullAttempts = @('PTT 5 s FM', 'PTT 5 s DMR', 'SMS send', 'Emergency key', 'Radio check or call alert',
	'PTT while receiving a DMR call', 'Power off and on twice')
$QuickAttempts = @('PTT 5 s FM', 'PTT 5 s DMR')
$Attempts = if ($Quick) { $QuickAttempts } else { $FullAttempts }
$Omitted = @($FullAttempts | Where-Object { $QuickAttempts -notcontains $_ })
if ($Quick) {
	Write-Dm32Log $log 'RF MODE: QUICK - QUICK RF REGRESSION, a LIMITED check: 4 attempts (VHF FM PTT, VHF DMR PTT, UHF FM PTT, UHF DMR PTT).'
	Write-Dm32Log $log '  NOT a full RF validation and NOT valid as approval evidence (rf-before needs the FULL 14 attempts).'
	Write-Dm32Log $log ('  omitted on both bands: ' + ($Omitted -join ', ') + '; and the Tier III call request.')
	if ($Tier3Band) {
		Write-Dm32Log $log '[REFUSED] -Tier3Band is a FULL-mode attempt: run without -Quick for it.'
		Write-Dm32Log $log 'RESULT: QUICK RF REGRESSION FAIL (no verdict)'
		exit 2
	}
} else {
	Write-Dm32Log $log "RF MODE: FULL - the $($FullAttempts.Count * 2)$(if ($Tier3Band) { '+1' }) attempts of RF_MONITOR_PLAN.md (the procedure approvals require)."
}

function Ask-Level([string]$q) {
	while ($true) {
		$a = Read-Host $q
		$v = 0.0
		if ([double]::TryParse($a, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$v) -and
			-not [double]::IsNaN($v) -and -not [double]::IsInfinity($v) -and $v -ge -200 -and $v -le 30) { return $v }
		Write-Host 'a level in dBm between -200 and 30, e.g. -97.5' -ForegroundColor Yellow
	}
}
function Ask-Choice([string]$q, [string[]]$choices) {
	while ($true) {
		$a = (Read-Host "$q ($($choices -join '/'))").Trim().ToLower()
		if ($choices -contains $a) { return $a }
	}
}
function Clean([string]$s) { return ($s -replace '[,\r\n"]', ';') }
function Add-Row([string]$kind, [string]$band, [string]$item, [string]$start, [string]$end, $lvl, $new, [string]$ref, [string]$note) {
	$f = [Globalization.CultureInfo]::InvariantCulture
	$l = if ($null -eq $lvl) { '' } else { ([double]$lvl).ToString($f) }
	$n = if ($null -eq $new) { '' } else { ([double]$new).ToString($f) }
	((Clean $kind), (Clean $band), (Clean $item), $start, $end, $l, $n, (Clean $ref), (Clean $note)) -join ',' |
		Add-Content -Encoding ascii $csv
}

if ($PSCmdlet.ParameterSetName -eq 'Live') {
	'kind,band,item,start,end,level_dbm,new_line_dbm,refused,note' | Set-Content -Encoding ascii $csv
	Add-Row 'mode' '' $Mode '' '' $null $null '' $(if ($Quick) { 'limited regression check; not a full RF validation' } else { 'RF_MONITOR_PLAN.md' })
	Write-Dm32Log $log 'RF measurement of the lab RX-only image (RF_MONITOR_PLAN.md), VHF and UHF. Antenna port into the dummy load.'
	Write-Dm32Log $log 'NEVER connect the radio straight to the SDR: at least 40 dB between them.'
	$instr = Read-Host 'Instrument, RBW, attenuation, distance (one line)'
	Write-Dm32Log $log "instrument: $instr"
	$base = @{}
	$stop = $false
	Write-Host 'Radio OFF.' -ForegroundColor Yellow
	foreach ($b in $Bands) {
		Write-Host "Span $($Spans[$b]) ($b), max-hold on." -ForegroundColor Yellow
		$a = Ask-Level "$b baseline A, radio OFF: highest level in the span (dBm)"
		$c = Ask-Level "$b positive control: second radio keyed at low power on a $b frequency, its level (dBm)"
		Add-Row 'baseline_a' $b '' '' '' $a $null '' ''
		Add-Row 'control' $b '' '' '' $c $null '' ''
		Write-Dm32Log $log "$b baseline A $a dBm; positive control $c dBm ($($c - $a) dB above)"
		if ($c - $a -lt $ControlDb) {
			Write-Dm32Log $log "[FAIL] $b positive control only $($c - $a) dB above baseline A (need $ControlDb): the set-up cannot prove anything on $b."
			$stop = $true
		}
	}
	if (-not $stop) {
		Write-Host 'Switch the DM-32UV ON (lab image), idle receive.' -ForegroundColor Yellow
		foreach ($b in $Bands) {
			$bb = Ask-Level "$b baseline B, radio ON idle: highest level in the $($Spans[$b]) span (dBm; LO leakage lines included)"
			Add-Row 'baseline_b' $b '' '' '' $bb $null '' ''
			$base[$b] = $bb
			Write-Dm32Log $log "$b baseline B $bb dBm"
		}
		$list = @()
		foreach ($b in $Bands) { foreach ($a in $Attempts) { $list += , @($b, $a) } }
		if ($Tier3Band) { $list += , @($Tier3Band, 'Tier III call request (lab system only)') }
		foreach ($x in $list) {
			$b = $x[0]; $a = $x[1]
			Write-Host ''
			Read-Host "Next, on a $b channel and the $($Spans[$b]) span: $a. Clear max-hold, press Enter, then do it"
			$start = Get-Date -Format o
			Read-Host 'Done? Press Enter'
			$end = Get-Date -Format o
			$peak = Ask-Level '  max-hold on the channel frequency (dBm)'
			$new = Ask-Level "  highest NEW line anywhere in the span (dBm; baseline B $($base[$b]) if none)"
			$ref = Ask-Choice '  did the radio show a refusal' @('y', 'n', 'na')
			$note = Read-Host '  note (optional)'
			Add-Row 'attempt' $b $a $start $end $peak $new $ref $note
			$ok = ($peak - $base[$b] -le $MarginDb) -and ($new - $base[$b] -le $MarginDb)
			Write-Dm32Log $log ("[{0}] {1}: {2}  peak {3} dBm, new line {4} dBm (baseline B {5}, margin {6} dB)" -f
				$(if ($ok) { 'PASS' } else { 'FAIL' }), $b, $a, $peak, $new, $base[$b], $MarginDb)
			if (-not $ok) {
				Write-Dm32Log $log 'STOP: a possible emission. Radio OFF with the knob now. Then ..\install-kit\Restore-Dm32Stock.ps1.'
				break
			}
		}
	}
	Write-Dm32Log $log ''
	Write-Dm32Log $log 'The firmware''s own view (read-only):'
	$dargs = @($p.DebugTool, '--port', $Port, 'diag')
	Assert-Dm32ReadOnly $dargs
	Write-Dm32Log $log ("> py " + ($dargs -join ' '))
	$out = Invoke-Dm32Native 'py' $dargs
	foreach ($l in $out) { Write-Dm32Log $log ("  " + $l) }
	$csvIn = $csv; $logIn = $log
} else {
	foreach ($f in @($FromCsv, $FromLog)) {
		if (-not (Test-Path $f)) {
			Write-Dm32Log $log "[FAIL] no file $f"
			Write-Dm32Log $log $(if ($Quick) { 'RESULT: QUICK RF REGRESSION FAIL (no verdict)' } else { 'RESULT: FAIL (no verdict)' })
			exit 2
		}
	}
	Write-Dm32Log $log "[INFO] re-evaluating $FromCsv and $FromLog (no radio)"
	$csvIn = $FromCsv; $logIn = $FromLog
}

Write-Dm32Log $log ''
$va = @($verdictTool, '--csv', $csvIn, '--log', $logIn, '--margin-db', "$MarginDb", '--control-db', "$ControlDb",
	'--mode', $Mode.ToLower())
if ($Tier3Band) { $va += @('--tier3-band', $Tier3Band) }
$vout = Invoke-Dm32Native 'py' $va
$rc = $LASTEXITCODE
foreach ($l in $vout) { Write-Dm32Log $log $l }
if ($null -eq $rc -or -not ($vout -match '^RESULT: ')) {
	Write-Dm32Log $log $(if ($Quick) { 'RESULT: QUICK RF REGRESSION FAIL (the verdict tool did not run)' } else { 'RESULT: FAIL (the verdict tool did not run)' })
	$rc = 2
}
Write-Dm32Log $log "CSV: $csvIn"
Write-Dm32Log $log "RF MODE: $Mode$(if ($Quick) { ' (limited regression check; not approval evidence)' })"
exit $rc
